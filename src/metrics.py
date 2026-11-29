"""
src/metrics.py — probabilistic scoring for 1X2 forecasts
=========================================================
P is an (n, 3) array of [home, draw, away] probabilities, y holds 0/1/2.
RPS (ranked probability score) is the standard football metric because it
respects the ordering home > draw > away.
"""

from __future__ import annotations

import numpy as np


def log_loss(P: np.ndarray, y: np.ndarray) -> float:
    return float(-np.mean(np.log(np.clip(P[np.arange(len(y)), y], 1e-15, 1))))


def brier(P: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean(np.sum((P - np.eye(3)[y]) ** 2, axis=1)))


def rps_rows(P: np.ndarray, y: np.ndarray) -> np.ndarray:
    cum_p, cum_o = np.cumsum(P, axis=1)[:, :2], np.cumsum(np.eye(3)[y], axis=1)[:, :2]
    return np.sum((cum_p - cum_o) ** 2, axis=1) / 2


def rps(P: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean(rps_rows(P, y)))


def accuracy(P: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean(P.argmax(axis=1) == y))


def evaluate(P: np.ndarray, y: np.ndarray) -> dict:
    return {"log_loss": log_loss(P, y), "brier": brier(P, y), "rps": rps(P, y),
            "accuracy": accuracy(P, y), "n": int(len(y))}


def reliability(P: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    """Per outcome, mean forecast vs observed frequency in equal-width bins."""
    rows = []
    edges = np.linspace(0, 1, bins + 1)
    for k, name in enumerate(("home", "draw", "away")):
        idx = np.clip(np.digitize(P[:, k], edges) - 1, 0, bins - 1)
        for b in range(bins):
            m = idx == b
            if m.sum() >= 50:
                rows.append({"outcome": name, "forecast": float(P[m, k].mean()),
                             "observed": float((y[m] == k).mean()), "n": int(m.sum())})
    return rows
