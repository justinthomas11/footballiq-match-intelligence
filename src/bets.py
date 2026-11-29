"""
src/bets.py — upcoming fixtures and high-confidence picks
==========================================================
Fixtures and current odds come from football-data.co.uk/fixtures.csv.

Pick rule (fixed before looking at test results, backtested in train.py):
    an outcome is a HIGH-CONFIDENCE PICK when
        market probability (margin removed) >= MARKET_MIN   and
        FootballIQ probability              >= MODEL_MIN
    i.e. both the betting market and the model rate it a strong favourite.

Honest framing: on the top-4 leagues the model does not beat the market, so this is
a "consensus favourite" filter. Its backtested profit depends on taking the best
price on offer (football-data's Max odds); at average odds it is roughly break-even.
"""

from __future__ import annotations

import io
import logging

import numpy as np
import pandas as pd
import requests

from src import data_update as du
from src.leagues import TOP4

logger = logging.getLogger(__name__)
FIXTURES_URL = f"{du.URL}/fixtures.csv"
MARKET_MIN = 0.60
MODEL_MIN = 0.55
OUTCOMES = ["home", "draw", "away"]
COLS = {"Div": "Division", "Date": "MatchDate", "Time": "MatchTime", "HomeTeam": "HomeTeam", "AwayTeam": "AwayTeam",
        "AvgH": "avg_home", "AvgD": "avg_draw", "AvgA": "avg_away",
        "MaxH": "max_home", "MaxD": "max_draw", "MaxA": "max_away"}


def parse_fixtures(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw[[c for c in COLS if c in raw.columns]].rename(columns=COLS)
    df["MatchDate"] = pd.to_datetime(df["MatchDate"], dayfirst=True, errors="coerce")
    for c in df.columns.difference(["Division", "MatchDate", "MatchTime", "HomeTeam", "AwayTeam"]):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("HomeTeam", "AwayTeam", "Division"):
        df[c] = df[c].astype(str).str.strip()
    return df.dropna(subset=["MatchDate"]).reset_index(drop=True)


def fetch_fixtures() -> pd.DataFrame:
    r = requests.get(FIXTURES_URL, timeout=30)
    r.raise_for_status()
    return parse_fixtures(pd.read_csv(io.BytesIO(r.content), encoding="utf-8-sig"))


def best_price(row) -> dict:
    """Best odds on offer per outcome (Max), falling back to the market average."""
    out = {}
    for k in OUTCOMES:
        mx, av = row.get(f"max_{k}"), row.get(f"avg_{k}")
        out[k] = float(mx) if pd.notna(mx) and mx > 1 else (float(av) if pd.notna(av) and av > 1 else np.nan)
    return out


def is_pick(market_p: float, model_p: float) -> bool:
    return market_p >= MARKET_MIN and model_p >= MODEL_MIN


def board(fixtures: pd.DataFrame, state, bundle=None, leagues=TOP4, today=None) -> pd.DataFrame:
    """
    One row per (fixture, outcome) for fixtures from today on that are not yet in the
    results, with model and market probabilities, best price, edge and the pick flag.
    """
    from src.markets import goal_markets
    from src.predict import forecast  # local import keeps this module light for tests

    known = state.snapshot.index
    recent = state.matches[state.matches.MatchDate >= state.data_end - pd.Timedelta(days=30)]
    played = set(zip(recent.HomeTeam, recent.AwayTeam, recent.MatchDate))
    rows = []
    today = pd.Timestamp(today or pd.Timestamp.today().normalize())
    upcoming = fixtures[fixtures.Division.isin(leagues) & (fixtures.MatchDate >= today)]
    for f in upcoming.itertuples(index=False):
        f = f._asdict()
        if f["HomeTeam"] not in known or f["AwayTeam"] not in known:
            logger.info(f"skip fixture with unknown team: {f['HomeTeam']} v {f['AwayTeam']}")
            continue
        if (f["HomeTeam"], f["AwayTeam"], f["MatchDate"]) in played:
            continue
        avg = {k: f.get(f"avg_{k}") for k in OUTCOMES}
        if not all(pd.notna(v) and v > 1 for v in avg.values()):
            continue
        inv = {k: 1 / v for k, v in avg.items()}
        market = {k: v / sum(inv.values()) for k, v in inv.items()}
        probs, xg_h, xg_a, score, _ = forecast(f["HomeTeam"], f["AwayTeam"], state, bundle, f["MatchDate"])
        gm = goal_markets(score)
        price = best_price(f)
        for k in OUTCOMES:
            p = probs[k]
            rows.append({
                "league": f["Division"], "date": f["MatchDate"], "time": f.get("MatchTime"),
                "home": f["HomeTeam"], "away": f["AwayTeam"], "outcome": k,
                "selection": {"home": f["HomeTeam"], "draw": "Draw", "away": f["AwayTeam"]}[k],
                "model_prob": p, "market_prob": market[k], "avg_odds": avg[k], "best_odds": price[k],
                "edge_best": p * price[k] - 1 if np.isfinite(price[k]) else np.nan,
                "xg_home": xg_h, "xg_away": xg_a, "over_2_5": gm["over_2_5"], "btts": gm["btts"],
                "pick": is_pick(market[k], p),
            })
    return pd.DataFrame(rows)


def backtest_picks(P_model: np.ndarray, df: pd.DataFrame) -> dict:
    """
    Flat 1-unit stake on every outcome the pick rule selects, settled at the best
    price (Max odds, else average) and, separately, at average odds.
    df needs y, OddHome/Draw/Away and MaxHome/Draw/Away.
    """
    avg = df[["OddHome", "OddDraw", "OddAway"]].to_numpy(float)
    mx = df[["MaxHome", "MaxDraw", "MaxAway"]].to_numpy(float)
    best = np.where(np.isfinite(mx) & (mx > 1), mx, avg)
    inv = 1 / avg
    market = inv / inv.sum(axis=1, keepdims=True)
    bet = (market >= MARKET_MIN) & (P_model >= MODEL_MIN)
    won = np.eye(3, dtype=bool)[df["y"].to_numpy()]
    rng = np.random.default_rng(42)
    out = {"rule": f"Market at least {MARKET_MIN:.0%} and FootballIQ at least {MODEL_MIN:.0%}", "bets": int(bet.sum()),
           "hit_rate": float((bet & won).sum() / max(bet.sum(), 1))}
    for label, odds in (("best_price", best), ("average_price", avg)):
        profit = (np.where(bet & won, odds - 1, 0) - np.where(bet & ~won, 1, 0))[bet]
        boot = [rng.choice(profit, len(profit)).mean() for _ in range(2000)] if len(profit) else [0.0]
        out[label] = {"roi": float(profit.mean()) if len(profit) else 0.0,
                      "profit_units": float(profit.sum()),
                      "roi_95ci": [float(x) for x in np.percentile(boot, [2.5, 97.5])]}
    return out
