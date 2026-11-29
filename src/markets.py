"""
src/markets.py — scorelines, goal markets and value against bookmaker odds
===========================================================================
"""

from __future__ import annotations

import numpy as np
from scipy.stats import poisson

MAX_GOALS = 10


def score_matrix(lam_home: float, lam_away: float, max_goals: int = MAX_GOALS) -> np.ndarray:
    """P[i, j] = P(home scores i, away scores j), independent Poisson, renormalised."""
    g = np.arange(max_goals + 1)
    M = np.outer(poisson.pmf(g, lam_home), poisson.pmf(g, lam_away))
    return M / M.sum()


def goal_markets(M: np.ndarray) -> dict:
    i, j = np.indices(M.shape)
    total = i + j
    top = np.argsort(M, axis=None)[::-1][:5]
    return {
        "home_win": float(M[i > j].sum()), "draw": float(M[i == j].sum()),
        "away_win": float(M[i < j].sum()),
        "over_1_5": float(M[total > 1.5].sum()),
        "over_2_5": float(M[total > 2.5].sum()),
        "over_3_5": float(M[total > 3.5].sum()),
        "btts": float(M[(i > 0) & (j > 0)].sum()),
        "home_clean_sheet": float(M[:, 0].sum()),
        "away_clean_sheet": float(M[0, :].sum()),
        "top_scores": [{"score": f"{a}-{b}", "prob": float(M[a, b])}
                       for a, b in zip(*np.unravel_index(top, M.shape))],
    }


def implied_probs(odds: dict) -> tuple[dict, float]:
    """Decimal odds {'home','draw','away'} -> (margin-free probabilities, overround)."""
    inv = {k: 1.0 / v for k, v in odds.items()}
    s = sum(inv.values())
    return {k: v / s for k, v in inv.items()}, s - 1.0


def value_bets(probs: dict, odds: dict, kelly_fraction: float = 0.25) -> list[dict]:
    """
    Edge = model_prob * odds - 1 (expected return per unit staked).
    Stake is fractional Kelly as a share of bankroll, 0 when there is no edge.
    """
    out = []
    for k, o in odds.items():
        p = probs[k]
        edge = p * o - 1
        kelly = max(0.0, edge / (o - 1)) * kelly_fraction if o > 1 else 0.0
        out.append({"outcome": k, "odds": o, "model_prob": p, "edge": edge, "stake": kelly})
    return out
