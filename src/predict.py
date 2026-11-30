"""
src/predict.py — FootballIQ prediction pipeline
================================================
    state  = build_state(load_all())          # rebuild team state from (live) data
    result = predict("Arsenal", "Chelsea", state, odds={"home": 1.9, "draw": 3.6, "away": 4.2})

The model bundle holds weights only; Elo, form and league context come from the
match data passed to build_state(), so predictions use current ratings even when
the model was trained weeks ago.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src import features as F
from src import markets

BASE_DIR = Path(__file__).resolve().parent.parent
BUNDLE = BASE_DIR / "models" / "footballiq.joblib"
INACTIVE_DAYS = 365
MIN_MATCHES = 10


@dataclass
class State:
    matches: pd.DataFrame   # prepared matches (pre-match Elo attached)
    snapshot: pd.DataFrame  # one row per team, see features.team_snapshot
    leagues: pd.DataFrame   # one row per division, see features.league_snapshot
    data_end: pd.Timestamp


@lru_cache(maxsize=2)
def _load(path: Path, mtime: float) -> dict:
    return joblib.load(path)


def load_bundle(path: Path = BUNDLE) -> dict:
    """Cached, but reloaded automatically after a retrain rewrites the file."""
    if not path.exists():
        raise FileNotFoundError(f"{path} missing. Run `python train.py` first.")
    return _load(path, path.stat().st_mtime)


def build_state(raw: pd.DataFrame) -> State:
    df = F.prepare(raw)
    return State(matches=df, snapshot=F.team_snapshot(df), leagues=F.league_snapshot(df),
                 data_end=df.MatchDate.max())


def active_teams(state: State, days: int = INACTIVE_DAYS) -> pd.DataFrame:
    """Teams that played within `days` of the latest match, with their league."""
    s = state.snapshot
    return s[s.LastMatch >= state.data_end - pd.Timedelta(days=days)]


def recent_results(state: State, team: str, n: int = 5, venue: str | None = None) -> list[dict]:
    """Latest results for `team`, oldest first. venue: None, 'home' or 'away'."""
    m = state.matches
    mask = {"home": m.HomeTeam == team, "away": m.AwayTeam == team}.get(
        venue, (m.HomeTeam == team) | (m.AwayTeam == team))
    out = []
    for r in m[mask].tail(n).itertuples():
        home = r.HomeTeam == team
        gf, ga = (r.FTHome, r.FTAway) if home else (r.FTAway, r.FTHome)
        out.append({"date": str(r.MatchDate.date()), "opponent": r.AwayTeam if home else r.HomeTeam,
                    "venue": "H" if home else "A", "score": f"{int(gf)}-{int(ga)}",
                    "result": "W" if gf > ga else ("D" if gf == ga else "L")})
    return out


def head_to_head(state: State, home: str, away: str, n: int = 6) -> dict:
    m = state.matches
    games = m[((m.HomeTeam == home) & (m.AwayTeam == away)) | ((m.HomeTeam == away) & (m.AwayTeam == home))]
    sign = np.where(games.HomeTeam == home, 1, -1) * (games.FTHome - games.FTAway)
    return {"played": int(len(games)), "home_team_wins": int((sign > 0).sum()),
            "draws": int((sign == 0).sum()), "away_team_wins": int((sign < 0).sum()),
            "recent": [{"date": str(r.MatchDate.date()),
                        "fixture": f"{r.HomeTeam} {int(r.FTHome)}-{int(r.FTAway)} {r.AwayTeam}"}
                       for r in games.tail(n).itertuples()]}


def elo_history(state: State, team: str) -> pd.Series:
    """Rating carried into each match, indexed by date."""
    m = state.matches
    h = m.loc[m.HomeTeam == team, ["MatchDate", "HomeRating"]].set_axis(["date", "elo"], axis=1)
    a = m.loc[m.AwayTeam == team, ["MatchDate", "AwayRating"]].set_axis(["date", "elo"], axis=1)
    return pd.concat([h, a]).sort_values("date").set_index("date").elo


def _warnings(state: State, home: str, away: str, match_date: pd.Timestamp) -> list[str]:
    s, out = state.snapshot, []
    if s.at[home, "Division"] != s.at[away, "Division"]:
        out.append(f"{home} ({s.at[home, 'Division']}) and {away} ({s.at[away, 'Division']}) play in "
                   "different leagues. Elo is earned within each league, so ratings across "
                   "leagues are not on a shared scale.")
    for t in (home, away):
        if s.at[t, "Matches"] < MIN_MATCHES:
            out.append(f"{t} has only {int(s.at[t, 'Matches'])} matches in the data; its rating is unreliable.")
        idle = (match_date - s.at[t, "LastMatch"]).days
        if idle > 120:
            out.append(f"{t} last played {idle} days before this fixture; its form and rating may be stale.")
    return out


DISAGREE = 0.10  # model vs market gap above which the market has been clearly more accurate (metrics.json)


def confidence_label(p_top: float) -> str:
    return "High" if p_top > 0.55 else ("Medium" if p_top > 0.42 else "Low")


def forecast(home_team: str, away_team: str, state: State, bundle: dict | None = None,
             match_date: str | date | None = None) -> tuple[dict, float, float, np.ndarray, pd.DataFrame]:
    """The model part only: (1X2 probabilities, home xG, away xG, scoreline matrix, features)."""
    bundle = bundle or load_bundle()
    for t in (home_team, away_team):
        if t not in state.snapshot.index:
            raise KeyError(f"Unknown team: {t!r}")
    if home_team == away_team:
        raise ValueError("Home and away team must differ.")
    X = F.fixture_features(state.snapshot, state.leagues, home_team, away_team,
                           pd.Timestamp(match_date or date.today()), state.matches)
    z = np.log(np.clip(bundle["outcome"].predict_proba(X)[0], 1e-15, 1)) / bundle["temperature"]
    p = np.exp(z - z.max())
    probs = dict(zip(F.OUTCOMES, map(float, p / p.sum())))
    lam_h = float(bundle["goals_home"].predict(X)[0])
    lam_a = float(bundle["goals_away"].predict(X)[0])
    return probs, lam_h, lam_a, markets.score_matrix(lam_h, lam_a), X


def predict(home_team: str, away_team: str, state: State, bundle: dict | None = None,
            match_date: str | date | None = None, odds: dict | None = None) -> dict:
    """Everything the app/API shows for one fixture. odds: decimal {'home','draw','away'} (optional)."""
    bundle = bundle or load_bundle()
    when = pd.Timestamp(match_date or date.today())
    probs, lam_h, lam_a, score, X = forecast(home_team, away_team, state, bundle, when)

    top = max(probs, key=probs.get)
    snap = state.snapshot
    out = {
        "fixture": {"home_team": home_team, "away_team": away_team, "match_date": str(when.date()),
                    "home_league": snap.at[home_team, "Division"], "away_league": snap.at[away_team, "Division"]},
        "probabilities": probs,
        "fair_odds": {k: round(1 / v, 2) for k, v in probs.items()},
        "predicted_outcome": {"home": "Home Win", "draw": "Draw", "away": "Away Win"}[top],
        "confidence": confidence_label(probs[top]),
        "expected_goals": {"home": lam_h, "away": lam_a},
        "goal_markets": markets.goal_markets(score),
        "score_matrix": score[:6, :6].round(4).tolist(),
        "elo": {"home": float(snap.at[home_team, "Rating"]), "away": float(snap.at[away_team, "Rating"])},
        "form": {
            "home_overall": recent_results(state, home_team),
            "home_at_home": recent_results(state, home_team, venue="home"),
            "away_overall": recent_results(state, away_team),
            "away_away": recent_results(state, away_team, venue="away"),
        },
        "head_to_head": head_to_head(state, home_team, away_team),
        "features": {k: (None if pd.isna(v) else float(v)) for k, v in X.iloc[0].items()},
        "warnings": _warnings(state, home_team, away_team, when),
        "data_through": str(state.data_end.date()),
        "model_trained_through": bundle.get("data_end"),
    }
    if odds and all(float(odds.get(k) or 0) > 1 for k in F.OUTCOMES):
        o = {k: float(odds[k]) for k in F.OUTCOMES}
        implied, overround = markets.implied_probs(o)
        out["market"] = {"odds": o, "implied": implied, "overround": overround,
                         "value": markets.value_bets(probs, o)}
        k = max(F.OUTCOMES, key=lambda k: abs(probs[k] - implied[k]))
        if abs(probs[k] - implied[k]) > DISAGREE:
            name = {"home": f"{home_team} to win", "draw": "a draw", "away": f"{away_team} to win"}[k]
            out["warnings"].append(
                f"The market rates {name} at {implied[k]:.0%}, FootballIQ at {probs[k]:.0%}. When the two "
                f"differed by more than {DISAGREE * 100:.0f} points in the backtest, the market was clearly more accurate, "
                "usually because of team news (injuries, suspensions, rotation) the model cannot see.")
    return out


def run_prediction(home_team: str, away_team: str, state: State, use_llm: bool = False, **kw) -> dict:
    """predict() plus the optional Claude briefing."""
    result = predict(home_team, away_team, state, **kw)
    if use_llm:
        from src.llm_analyst import analyse
        from src.rag_context import build_rag_context
        result["rag_context"] = build_rag_context(result)
        result["llm_report"] = analyse(result["rag_context"])
    return result
