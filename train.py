"""
train.py — FootballIQ training + honest backtest
=================================================
Time-ordered split (no shuffling, no future data in features):
    train  : matches before VALID_START
    valid  : VALID_START .. TEST_START   (early stopping, temperature calibration)
    test   : TEST_START onwards          (touched once, for the reported metrics)

Models
    outcome : XGBoost multiclass classifier -> P(home, draw, away)
    goals   : two XGBoost Poisson regressors -> expected goals -> scoreline grid

Baselines on the same test matches: training base rates, Elo-only logistic
regression, and bookmaker odds with the margin removed.

After evaluation the models are refit on all data (same tree counts) and saved to
models/footballiq.joblib (weights only: team state is rebuilt from live data at
prediction time, see src/predict.py) and the report to models/metrics.json.

    python train.py
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier, XGBRegressor

from src import features as F
from src import markets, metrics
from src.bets import backtest_picks
from src.leagues import TOP4
from src.data_update import load_all
from src.tracking import log_training

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
BUNDLE = MODELS_DIR / "footballiq.joblib"
METRICS_JSON = MODELS_DIR / "metrics.json"

VALID_START = "2022-07-01"
TEST_START = "2023-07-01"
SEED = 42
ODDS = ["OddHome", "OddDraw", "OddAway"]

XGB_PARAMS = dict(max_depth=4, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8,
                  min_child_weight=20, tree_method="hist", random_state=SEED, n_jobs=-1)


def softmax_t(P: np.ndarray, t: float) -> np.ndarray:
    """Temperature-scale probabilities (t > 1 softens, t < 1 sharpens)."""
    z = np.log(np.clip(P, 1e-15, 1)) / t
    z = np.exp(z - z.max(axis=1, keepdims=True))
    return z / z.sum(axis=1, keepdims=True)


def fit_outcome(Xtr, ytr, Xva, yva):
    clf = XGBClassifier(objective="multi:softprob", n_estimators=3000,
                        early_stopping_rounds=100, eval_metric="mlogloss", **XGB_PARAMS)
    clf.fit(Xtr, ytr, eval_set=[(Xva, yva)], verbose=False)
    P_va = clf.predict_proba(Xva)
    t = minimize_scalar(lambda t: metrics.log_loss(softmax_t(P_va, t), yva.to_numpy()),
                        bounds=(0.5, 2.0), method="bounded").x
    return clf, float(t)


def fit_goals(Xtr, gtr, Xva, gva):
    reg = XGBRegressor(objective="count:poisson", n_estimators=3000,
                       early_stopping_rounds=100, eval_metric="poisson-nloglik", **XGB_PARAMS)
    reg.fit(Xtr, gtr, eval_set=[(Xva, gva)], verbose=False)
    return reg


def poisson_1x2_over(lam_h: np.ndarray, lam_a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    out = [markets.goal_markets(markets.score_matrix(h, a)) for h, a in zip(lam_h, lam_a)]
    return (np.array([[m["home_win"], m["draw"], m["away_win"]] for m in out]),
            np.array([m["over_2_5"] for m in out]))


def bookmaker_probs(df: pd.DataFrame) -> np.ndarray:
    inv = 1.0 / df[ODDS].to_numpy(float)
    return inv / inv.sum(axis=1, keepdims=True)


def value_backtest(P: np.ndarray, df: pd.DataFrame, threshold: float) -> dict:
    """Flat 1-unit bets on every outcome where model_prob * odds - 1 >= threshold."""
    odds = df[ODDS].to_numpy(float)
    bet = (P * odds - 1) >= threshold
    won = np.eye(3, dtype=bool)[df["y"].to_numpy()]
    profit = np.where(bet & won, odds - 1, 0) - np.where(bet & ~won, 1, 0)
    n = int(bet.sum())
    return {"threshold": threshold, "bets": n, "profit_units": float(profit.sum()),
            "roi": float(profit.sum() / n) if n else 0.0,
            "hit_rate": float((bet & won).sum() / n) if n else 0.0}


def main():
    print("Loading matches and replaying Elo ...")
    df = F.prepare(load_all())
    data = F.build_training_frame(df)
    tr = data[data.MatchDate < VALID_START]
    va = data[(data.MatchDate >= VALID_START) & (data.MatchDate < TEST_START)]
    te = data[data.MatchDate >= TEST_START]
    print(f"  train {len(tr):,}  valid {len(va):,}  test {len(te):,}")

    X = lambda d: d[F.FEATURES]
    clf, temp = fit_outcome(X(tr), tr.y, X(va), va.y)
    g_home = fit_goals(X(tr), tr.FTHome, X(va), va.FTHome)
    g_away = fit_goals(X(tr), tr.FTAway, X(va), va.FTAway)
    print(f"  trees: outcome {clf.best_iteration + 1}, home goals {g_home.best_iteration + 1}, "
          f"away goals {g_away.best_iteration + 1}; temperature {temp:.3f}")

    # ── Test-set evaluation (models trained on train only) ──────────────────
    y = te.y.to_numpy()
    P_model = softmax_t(clf.predict_proba(X(te)), temp)
    lam_h, lam_a = g_home.predict(X(te)), g_away.predict(X(te))
    P_pois, p_over = poisson_1x2_over(lam_h, lam_a)
    elo_lr = LogisticRegression(max_iter=1000).fit(tr[["EloDiff"]], tr.y)
    base = np.bincount(tr.y, minlength=3) / len(tr)

    odds_ok = (te[ODDS].notna() & (te[ODDS] > 1)).all(axis=1).to_numpy()
    sub, ys, Pm = te[odds_ok], y[odds_ok], P_model[odds_ok]
    P_book = bookmaker_probs(sub)
    results = {
        "FootballIQ outcome model": metrics.evaluate(Pm, ys),
        "FootballIQ Poisson goals model": metrics.evaluate(P_pois[odds_ok], ys),
        "Elo-only logistic": metrics.evaluate(elo_lr.predict_proba(sub[["EloDiff"]]), ys),
        "Base rates": metrics.evaluate(np.tile(base, (len(ys), 1)), ys),
        "Bookmaker (margin removed)": metrics.evaluate(P_book, ys),
    }

    over = (te.FTHome + te.FTAway).to_numpy() > 2.5
    goals = {
        "home_goals_mae": float(np.mean(np.abs(lam_h - te.FTHome))),
        "away_goals_mae": float(np.mean(np.abs(lam_a - te.FTAway))),
        "over_2_5_brier": float(np.mean((p_over - over) ** 2)),
        "over_2_5_base_rate_brier": float(np.mean((over.mean() - over) ** 2)),
    }

    by_league = (pd.DataFrame({"division": sub.Division.to_numpy(),
                               "rps_model": metrics.rps_rows(Pm, ys),
                               "rps_bookmaker": metrics.rps_rows(P_book, ys)})
                 .groupby("division").agg(n=("rps_model", "size"), rps_model=("rps_model", "mean"),
                                          rps_bookmaker=("rps_bookmaker", "mean"))
                 .query("n >= 300").sort_values("rps_model").reset_index().to_dict("records"))

    # ── Priority leagues: metrics and the high-confidence pick rule ─────────
    top4 = sub.Division.isin(TOP4).to_numpy()
    sub4, ys4, Pm4 = sub[top4], ys[top4], Pm[top4]
    results_top4 = {
        "FootballIQ outcome model": metrics.evaluate(Pm4, ys4),
        "Elo-only logistic": metrics.evaluate(elo_lr.predict_proba(sub4[["EloDiff"]]), ys4),
        "Base rates": metrics.evaluate(np.tile(base, (len(ys4), 1)), ys4),
        "Bookmaker (margin removed)": metrics.evaluate(P_book[top4], ys4),
    }
    season = np.where(sub4.MatchDate.dt.month >= 7, sub4.MatchDate.dt.year, sub4.MatchDate.dt.year - 1)
    picks = {"all_top4": backtest_picks(Pm4, sub4),
             "by_league": {lg: backtest_picks(Pm4[(sub4.Division == lg).to_numpy()], sub4[sub4.Division == lg])
                           for lg in TOP4},
             "by_season": {f"{s}/{(s + 1) % 100:02d}": backtest_picks(Pm4[season == s], sub4[season == s])
                           for s in sorted(set(season))}}

    # Who is right when the model and the market disagree? (drives the warning in src/predict.py)
    gap = np.abs(Pm4 - P_book[top4]).max(axis=1)
    disagreement = []
    for lo, hi in ((0, .05), (.05, .10), (.10, .15), (.15, 1.0)):
        m = (gap >= lo) & (gap < hi)
        disagreement.append({"gap_from": lo, "gap_to": hi, "n": int(m.sum()),
                             "rps_model": metrics.rps(Pm4[m], ys4[m]),
                             "rps_bookmaker": metrics.rps(P_book[top4][m], ys4[m])})

    importance = sorted(zip(F.FEATURES, clf.feature_importances_.astype(float)), key=lambda kv: -kv[1])

    report = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_range": [str(df.MatchDate.min().date()), str(df.MatchDate.max().date())],
        "split": {"train": {"from": str(tr.MatchDate.min().date()), "to": VALID_START, "n": len(tr)},
                  "valid": {"from": VALID_START, "to": TEST_START, "n": len(va)},
                  "test": {"from": TEST_START, "to": str(te.MatchDate.max().date()), "n": len(te),
                           "n_with_odds": int(odds_ok.sum())}},
        "trees": {"outcome": clf.best_iteration + 1, "goals_home": g_home.best_iteration + 1,
                  "goals_away": g_away.best_iteration + 1},
        "temperature": temp,
        "test_1x2": results,
        "test_goals": goals,
        "test_1x2_top4": results_top4,
        "picks_backtest_top4": picks,
        "disagreement_top4": disagreement,
        "value_backtest": [value_backtest(Pm, sub, t) for t in (0.0, 0.05, 0.10)],
        "by_league": by_league,
        "reliability": metrics.reliability(P_model, y),
        "feature_importance": [{"feature": f, "gain": g} for f, g in importance],
    }

    print("\nTest set (matches with bookmaker odds):")
    print(pd.DataFrame(results).T.round(4).to_string())
    print("\nGoals:", {k: round(v, 4) for k, v in goals.items()})
    print("Value backtest:", report["value_backtest"])
    print("\nTop-4 leagues:")
    print(pd.DataFrame(results_top4).T.round(4).to_string())
    print("Model vs market disagreement (top 4):", pd.DataFrame(disagreement).round(4).to_string())
    print("High-confidence picks (top 4):", json.dumps(picks["all_top4"], indent=1))

    # ── Refit on everything for deployment, same tree counts ────────────────
    print("\nRefitting on all matches for deployment ...")
    final_clf = XGBClassifier(objective="multi:softprob", n_estimators=clf.best_iteration + 1, **XGB_PARAMS)
    final_clf.fit(X(data), data.y)
    final_goals = {}
    for side, reg in (("Home", g_home), ("Away", g_away)):
        m = XGBRegressor(objective="count:poisson", n_estimators=reg.best_iteration + 1, **XGB_PARAMS)
        final_goals[side] = m.fit(X(data), data[f"FT{side}"])

    MODELS_DIR.mkdir(exist_ok=True)
    joblib.dump({
        "outcome": final_clf, "temperature": temp,
        "goals_home": final_goals["Home"], "goals_away": final_goals["Away"],
        "features": F.FEATURES,
        "data_end": report["data_range"][1],
    }, BUNDLE, compress=3)
    METRICS_JSON.write_text(json.dumps(report, indent=2))
    print(f"Saved {BUNDLE.name} ({BUNDLE.stat().st_size / 1e6:.1f} MB) and {METRICS_JSON.name}")
    run_id = log_training(report, {**XGB_PARAMS, "valid_start": VALID_START, "test_start": TEST_START,
                                   **report["trees"], "temperature": temp}, [METRICS_JSON])
    if run_id:
        print(f"MLflow run {run_id}")


if __name__ == "__main__":
    main()
