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


if __name__ == "__main__":
    # self-check: a home win moves points from away to home, zero-sum
    toy = pd.DataFrame({"HomeTeam": ["A", "B"], "AwayTeam": ["B", "A"],
                        "FTHome": [2, 0], "FTAway": [0, 0]})
    pre, final = replay(toy)
    assert pre.iloc[0].tolist() == [BASE, BASE]
    assert final["A"] > BASE > final["B"]
    assert math.isclose(final["A"] + final["B"], 2 * BASE)
    print("elo ok", final)
