"""
src/elo.py — leak-free Elo engine
==================================
Replays every match in date order. The rating stored for a match is the one each
team carried *into* it, so it can be used as a model feature without leakage.

Goal-margin multiplier and home-field advantage follow the World Football Elo
convention (eloratings.net).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

BASE = 1500.0
K = 20.0
HFA = 65.0  # rating points the home side gets in the expected-score formula


def expected_home(home: float, away: float, hfa: float = HFA) -> float:
    return 1.0 / (1.0 + 10 ** (-(home + hfa - away) / 400.0))


def _margin(gd: int) -> float:
    gd = abs(gd)
    return 1.0 if gd <= 1 else (1.5 if gd == 2 else (11 + gd) / 8)


def replay(df: pd.DataFrame, k: float = K, hfa: float = HFA) -> tuple[pd.DataFrame, dict]:
    """
    df must be sorted by date and contain HomeTeam, AwayTeam, FTHome, FTAway.
    Returns (pre-match ratings aligned to df.index as columns HomeRating/AwayRating,
             final ratings dict).
    """
    ratings: dict[str, float] = {}
    home_pre = np.empty(len(df))
    away_pre = np.empty(len(df))
    cols = zip(df["HomeTeam"].to_numpy(), df["AwayTeam"].to_numpy(),
               df["FTHome"].to_numpy(), df["FTAway"].to_numpy())
    for i, (h, a, gh, ga) in enumerate(cols):
        rh, ra = ratings.get(h, BASE), ratings.get(a, BASE)
        home_pre[i], away_pre[i] = rh, ra
        score = 1.0 if gh > ga else (0.5 if gh == ga else 0.0)
        delta = k * _margin(int(gh - ga)) * (score - expected_home(rh, ra, hfa))
        ratings[h], ratings[a] = rh + delta, ra - delta
    pre = pd.DataFrame({"HomeRating": home_pre, "AwayRating": away_pre}, index=df.index)
    return pre, ratings


# -- Market ratings -------------------------------------------------------------
# Same idea as Elo, but each match moves the ratings toward what the betting market expected
# (its odds) rather than toward the result. Odds price in team news, injuries and rotation that
# results show only later. A match's rating uses only earlier matches' odds, never its own.
# Fast updates won a walk-forward check over 2019/20-2025/26 (see README).
MKT_K = 160.0     # market Elo step, on the expected-score scale
AH_K = 0.4        # handicap rating step, in goals
AH_HFA_K = 0.01   # step for each league's home advantage in the handicap rating
AH_HFA0 = 0.3     # starting home advantage, goals


def _col(df: pd.DataFrame, col: str) -> np.ndarray:
    return df[col].to_numpy(float) if col in df else np.full(len(df), np.nan)


def replay_market(df: pd.DataFrame, k: float = MKT_K) -> tuple[pd.DataFrame, dict]:
    """Elo pulled toward the market's expected home score (P(home) + P(draw)/2, margin removed).
    Returns pre-match ratings (MktHome/MktAway) and final ratings; matches without odds change nothing."""
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 1.0 / np.stack([_col(df, c) for c in ("OddHome", "OddDraw", "OddAway")], axis=1)
        p = inv / inv.sum(axis=1, keepdims=True)
    target = p[:, 0] + 0.5 * p[:, 1]
    ratings: dict[str, float] = {}
    hp, ap = np.empty(len(df)), np.empty(len(df))
    for i, (h, a, t) in enumerate(zip(df["HomeTeam"].to_numpy(), df["AwayTeam"].to_numpy(), target)):
        rh, ra = ratings.get(h, BASE), ratings.get(a, BASE)
        hp[i], ap[i] = rh, ra
        if np.isfinite(t):
            d = k * (t - expected_home(rh, ra))
            ratings[h], ratings[a] = rh + d, ra - d
    return pd.DataFrame({"MktHome": hp, "MktAway": ap}, index=df.index), ratings


def replay_handicap(df: pd.DataFrame, k: float = AH_K) -> tuple[pd.DataFrame, dict]:
    """Goal-supremacy rating fitted to the Asian handicap line: -line is the market's expected home
    goal difference, modelled as home rating - away rating + the league's home advantage."""
    ratings: dict[str, float] = {}
    hfa: dict[str, float] = {}
    hp, ap = np.empty(len(df)), np.empty(len(df))
    div = df["Division"].to_numpy() if "Division" in df else np.full(len(df), "")
    for i, (dv, h, a, line) in enumerate(zip(div, df["HomeTeam"].to_numpy(), df["AwayTeam"].to_numpy(),
                                              _col(df, "HandiSize"))):
        rh, ra, hf = ratings.get(h, 0.0), ratings.get(a, 0.0), hfa.get(dv, AH_HFA0)
        hp[i], ap[i] = rh, ra
        if np.isfinite(line):
            err = -line - (rh - ra + hf)
            ratings[h], ratings[a], hfa[dv] = rh + k * err, ra - k * err, hf + AH_HFA_K * err
    return pd.DataFrame({"AhHome": hp, "AhAway": ap}, index=df.index), ratings


if __name__ == "__main__":
    # self-check: a home win moves points from away to home, zero-sum
    toy = pd.DataFrame({"HomeTeam": ["A", "B"], "AwayTeam": ["B", "A"],
                        "FTHome": [2, 0], "FTAway": [0, 0]})
    pre, final = replay(toy)
    assert pre.iloc[0].tolist() == [BASE, BASE]
    assert final["A"] > BASE > final["B"]
    assert math.isclose(final["A"] + final["B"], 2 * BASE)
    print("elo ok", final)
