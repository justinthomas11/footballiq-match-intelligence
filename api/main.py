"""
api/main.py — FootballIQ REST API (+ serves the React frontend)
================================================================
    uvicorn api.main:app            # API at /api/*, docs at /docs, React app at / once web/ is built

Keeps itself current: a background task pulls new results every REFRESH_SECONDS and
rebuilds ratings and form; the model file is reloaded automatically after a retrain.
"""

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from api.models import MatchInput
from src import bets, data_update, leagues
from src.predict import active_teams, build_state, elo_history, load_bundle, run_prediction

ROOT = Path(__file__).resolve().parent.parent
WEB_DIST = ROOT / "web" / "dist"
REFRESH_SECONDS = 2 * 3600
FIXTURE_TTL = 3600
STATE: dict = {}
logger = logging.getLogger(__name__)


def _refresh_state():
    merged, added = data_update.refresh(STATE["state"].matches)
    STATE["state"] = build_state(merged)
    STATE["refreshed_at"] = time.time()
    return added


async def _refresh_loop():
    while True:
        await asyncio.sleep(REFRESH_SECONDS)
        try:
            added = await asyncio.to_thread(_refresh_state)
            logger.info(f"background refresh: +{added} matches")
        except Exception as exc:  # source down: keep serving current state
            logger.warning(f"background refresh failed: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_bundle()
    STATE["state"] = build_state(data_update.load_all())
    STATE["refreshed_at"] = time.time()
    task = asyncio.create_task(_refresh_loop())
    yield
    task.cancel()


app = FastAPI(title="FootballIQ", version="3.0", lifespan=lifespan,
              description="Leak-free match probabilities, goal markets and high-confidence picks.")
api = APIRouter(prefix="/api")


def _clean(obj):
    """JSON-safe: NaN -> None, numpy scalars -> python."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        return None if not np.isfinite(obj) else float(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (pd.Timestamp,)):
        return str(obj.date())
    return obj


@api.get("/health")
def health():
    s = STATE["state"]
    return {"status": "ok", "data_through": str(s.data_end.date()), "teams": int(len(s.snapshot))}


@api.get("/leagues")
def league_list():
    codes = leagues.order(active_teams(STATE["state"]).Division.unique())
    return [{"code": c, "name": leagues.name(c), "priority": c in leagues.TOP4} for c in codes]


@api.get("/teams")
def teams(league: str | None = None):
    t = active_teams(STATE["state"])
    if league:
        t = t[t.Division == league]
    return [{"team": name, "league": row.Division, "elo": round(float(row.Rating), 1)}
            for name, row in t.sort_values("Rating", ascending=False).iterrows()]


@api.get("/rankings")
def rankings(league: str = "E0"):
    s = STATE["state"]
    t = active_teams(s)
    t = t[t.Division == league].sort_values("Rating", ascending=False)
    out = []
    for name, row in t.iterrows():
        h = elo_history(s, name)
        out.append({"team": name, "elo": float(row.Rating),
                    "change_5": float(h.iloc[-1] - h.iloc[-6]) if len(h) > 5 else None,
                    "ppg_5": row.PPG5, "gf": row.GF, "ga": row.GA, "last_match": str(row.LastMatch.date())})
    return _clean(out)


@api.get("/elo-history")
def elo(team: str, days: int = 3 * 365):
    s = STATE["state"]
    if team not in s.snapshot.index:
        raise HTTPException(404, f"Unknown team: {team!r}")
    h = elo_history(s, team)
    h = h[h.index >= s.data_end - pd.Timedelta(days=days)]
    return [{"date": str(d.date()), "elo": round(float(v), 1)} for d, v in h.items()]


@api.post("/predict")
def predict(match: MatchInput):
    try:
        r = run_prediction(match.home_team, match.away_team, STATE["state"], use_llm=match.llm,
                           match_date=match.match_date, odds=match.odds.model_dump() if match.odds else None)
        return _clean(r)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _fixtures() -> pd.DataFrame:
    cached = STATE.get("fixtures")
    if cached is None or time.time() - cached[0] > FIXTURE_TTL:
        STATE["fixtures"] = (time.time(), bets.fetch_fixtures())
    return STATE["fixtures"][1]


@api.get("/fixtures")
def fixtures(leagues_csv: str = ",".join(leagues.TOP4)):
    """Upcoming fixtures with model + market probabilities; outcomes flagged as picks."""
    try:
        fx = _fixtures()
    except Exception as exc:
        raise HTTPException(503, f"Fixtures unavailable from football-data.co.uk: {exc}") from exc
    b = bets.board(fx, STATE["state"], leagues=[c for c in leagues_csv.split(",") if c])
    out = []
    for (lg, date, home, away), g in b.groupby(["league", "date", "home", "away"], sort=False):
        g = g.set_index("outcome")
        out.append({"league": lg, "league_name": leagues.name(lg), "date": str(date.date()),
                    "time": g["time"].iloc[0], "home": home, "away": away,
                    "model": g["model_prob"].to_dict(), "market": g["market_prob"].to_dict(),
                    "best_odds": g["best_odds"].to_dict(), "avg_odds": g["avg_odds"].to_dict(),
                    "xg": {"home": g["xg_home"].iloc[0], "away": g["xg_away"].iloc[0]},
                    "over_2_5": g["over_2_5"].iloc[0], "btts": g["btts"].iloc[0],
                    "picks": [k for k in bets.OUTCOMES if bool(g.at[k, "pick"])]})
    out.sort(key=lambda f: (f["date"], f["time"] or "", leagues.order([f["league"]])[0]))
    return _clean({"rule": {"market_min": bets.MARKET_MIN, "model_min": bets.MODEL_MIN}, "fixtures": out})


@api.get("/metrics")
def metrics():
    path = ROOT / "models" / "metrics.json"
    if not path.exists():
        raise HTTPException(404, "Run python train.py first")
    return json.loads(path.read_text())


@api.get("/status")
def status():
    s = STATE["state"]
    m = s.matches
    g = m.groupby("Division")
    cov = [{"league": d, "league_name": leagues.name(d), "matches": int(len(x)),
            "last_match": str(x.MatchDate.max().date()), "days_since": int((s.data_end - x.MatchDate.max()).days),
            "shots_pct": float(x.HomeShots.notna().mean()), "odds_pct": float(x.OddHome.notna().mean())}
           for d, x in g]
    pipe = ROOT / "models" / "pipeline_status.json"
    return {"data_through": str(s.data_end.date()), "matches": int(len(m)), "leagues": int(m.Division.nunique()),
            "active_teams": int(len(active_teams(s))), "teams_ever": int(len(s.snapshot)),
            "refreshed_at": STATE["refreshed_at"], "model_trained_through": load_bundle().get("data_end"),
            "pipeline": json.loads(pipe.read_text()) if pipe.exists() else None,
            "coverage": [c for code in leagues.order([c["league"] for c in cov]) for c in cov if c["league"] == code]}


@api.post("/refresh")
def refresh():
    """Pull the latest results and fixtures now and rebuild ratings."""
    added = _refresh_state()
    STATE.pop("fixtures", None)
    return {"added": added, "data_through": str(STATE["state"].data_end.date())}


app.include_router(api)
if WEB_DIST.exists():  # built React app (cd web && npm run build)
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
