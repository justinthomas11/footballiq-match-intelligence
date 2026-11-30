"""Fast tests on synthetic data: no network, no trained model needed."""

import math

import numpy as np
import pandas as pd
import pytest

from src import data_update as du
from src import elo, features as F, markets, metrics


def toy_matches(n_rounds: int = 30, seed: int = 0) -> pd.DataFrame:
    """A four-team round robin with random scores, in Matches.csv columns."""
    rng = np.random.default_rng(seed)
    teams = ["Alpha", "Beta", "Gamma", "Delta"]
    rows, day = [], pd.Timestamp("2024-08-01")
    for r in range(n_rounds):
        for i, h in enumerate(teams):
            a = teams[(i + 1 + r % 3) % 4]
            gh, ga = rng.poisson(1.5), rng.poisson(1.1)
            rows.append({"Division": "X1", "MatchDate": day, "HomeTeam": h, "AwayTeam": a,
                         "FTHome": float(gh), "FTAway": float(ga),
                         "FTResult": "H" if gh > ga else ("A" if ga > gh else "D"),
                         "HomeShots": rng.integers(5, 20), "AwayShots": rng.integers(5, 20),
                         "HomeTarget": rng.integers(1, 8), "AwayTarget": rng.integers(1, 8),
                         "HomeCorners": rng.integers(1, 10), "AwayCorners": rng.integers(1, 10),
                         "OddHome": rng.uniform(1.5, 4), "OddDraw": 3.4, "OddAway": rng.uniform(1.8, 6),
                         "HandiSize": rng.choice([-1.0, -0.5, 0.0, 0.25])})
            day += pd.Timedelta(days=1)
    return pd.DataFrame(rows)


# ── Elo ──────────────────────────────────────────────────────────────────────

def test_elo_is_zero_sum_and_pre_match():
    df = toy_matches()
    pre, final = elo.replay(df)
    assert pre.iloc[0].tolist() == [elo.BASE, elo.BASE]
    assert math.isclose(sum(final.values()), elo.BASE * len(final))


def test_elo_rewards_winner():
    df = pd.DataFrame({"HomeTeam": ["A"], "AwayTeam": ["B"], "FTHome": [3], "FTAway": [0]})
    _, final = elo.replay(df)
    assert final["A"] > elo.BASE > final["B"]


# ── Features: no leakage, train/serve consistency ────────────────────────────

def test_features_ignore_the_match_result():
    """Changing a match's score must not change that match's own features."""
    df = F.prepare(toy_matches())
    base = F.build_training_frame(df)
    flipped = df.copy()
    i = 60
    flipped.loc[i, ["FTHome", "FTAway"]] = [9.0, 0.0]
    flipped.loc[i, "FTResult"] = "H"
    flipped.loc[i, ["OddHome", "OddAway", "HandiSize"]] = [1.05, 30.0, -4.0]  # nor its own odds
    after = F.build_training_frame(F.prepare(flipped))
    pd.testing.assert_series_equal(base[F.FEATURES].iloc[i], after[F.FEATURES].iloc[i])
    assert not base[F.FEATURES].iloc[i + 4:].equals(after[F.FEATURES].iloc[i + 4:])  # later matches do see it


def test_snapshot_matches_training_features_of_next_match():
    """What the app computes for an upcoming fixture equals what training saw for that fixture."""
    raw = toy_matches()
    df = F.prepare(raw)
    last = df.iloc[-1]
    history = F.prepare(raw.iloc[:-1])
    snap, leagues = F.team_snapshot(history), F.league_snapshot(history)
    served = F.fixture_features(snap, leagues, last.HomeTeam, last.AwayTeam, last.MatchDate, history)
    trained = F.build_training_frame(df)[F.FEATURES].iloc[[-1]].reset_index(drop=True)
    pd.testing.assert_frame_equal(served, trained, check_exact=False, rtol=1e-9)


# ── Markets ──────────────────────────────────────────────────────────────────

def test_score_matrix_and_markets_are_consistent():
    M = markets.score_matrix(1.6, 1.1)
    assert math.isclose(M.sum(), 1.0)
    g = markets.goal_markets(M)
    assert math.isclose(g["home_win"] + g["draw"] + g["away_win"], 1.0)
    assert g["home_win"] > g["away_win"]
    assert g["over_1_5"] > g["over_2_5"] > g["over_3_5"]


def test_implied_probs_remove_margin():
    probs, over = markets.implied_probs({"home": 2.0, "draw": 3.5, "away": 3.5})
    assert math.isclose(sum(probs.values()), 1.0)
    assert over == pytest.approx(1 / 2 + 2 / 3.5 - 1)


def test_value_bets_edge_and_kelly():
    v = {x["outcome"]: x for x in markets.value_bets({"home": 0.6, "draw": 0.2, "away": 0.2},
                                                      {"home": 2.0, "draw": 4.0, "away": 4.0})}
    assert v["home"]["edge"] == pytest.approx(0.2)
    assert v["home"]["stake"] == pytest.approx(0.25 * 0.2 / 1.0)
    assert v["draw"]["stake"] == 0.0


# ── Metrics ──────────────────────────────────────────────────────────────────

def test_metrics_perfect_and_uniform():
    y = np.array([0, 1, 2])
    perfect = np.eye(3)
    assert metrics.rps(perfect, y) == 0 and metrics.brier(perfect, y) == 0
    uniform = np.full((3, 3), 1 / 3)
    assert metrics.log_loss(uniform, y) == pytest.approx(math.log(3))


# ── Data update ──────────────────────────────────────────────────────────────

def test_fold_unifies_spellings():
    assert du._fold("Nott'm Forest") == du._fold("Nottm Forest")
    assert du._fold("Preußen Münster") == du._fold("Preussen Munster")
    assert du._fold("King\x92s Lynn") == du._fold("King's Lynn")


def test_canonicalise_uses_latest_spelling():
    df = pd.DataFrame({"MatchDate": pd.to_datetime(["2020-01-01", "2026-01-01"]),
                       "HomeTeam": ["Nottm Forest", "Nott'm Forest"], "AwayTeam": ["B", "B"]})
    assert set(du.canonicalise(df).HomeTeam) == {"Nott'm Forest"}


def test_merge_dedupes_shifted_dates_and_replaces_extra_leagues():
    existing = pd.DataFrame({"Division": ["E0", "ARG"], "MatchDate": pd.to_datetime(["2025-01-10", "2024-08-10"]),
                             "HomeTeam": ["A", "C"], "AwayTeam": ["B", "D"], "FTHome": [1, 0], "FTAway": [0, 1]})
    new = pd.DataFrame({"Division": ["E0", "E0", "ARG"],
                        "MatchDate": pd.to_datetime(["2025-01-11", "2025-02-01", "2024-10-08"]),
                        "HomeTeam": ["A", "B", "C"], "AwayTeam": ["B", "A", "D"],
                        "FTHome": [1, 2, 0], "FTAway": [0, 2, 1]})
    m = du.merge(existing, new)
    e0 = m[m.Division == "E0"]
    assert len(e0) == 2  # the 1-day shifted copy was recognised as the same match
    assert e0.MatchDate.min() == pd.Timestamp("2025-01-10")  # existing row wins
    arg = m[m.Division == "ARG"]
    assert arg.MatchDate.tolist() == [pd.Timestamp("2024-10-08")]  # source replaces swapped date


def test_normalise_coerces_bad_values_and_recomputes_result():
    raw = pd.DataFrame({"Div": ["E0", "E0"], "Date": ["23/11/2026", "24/11/2026"], "HomeTeam": [" A ", "C"],
                        "AwayTeam": ["B", "D"], "FTHG": [2, None], "FTAG": [1, None], "FTR": ["", ""],
                        "AvgH": ["x", "2.1"], "AvgD": [3.2, 3.3], "AvgA": [4.0, 3.9]})
    out = du.normalise(raw, du.MAIN_MAP)
    assert len(out) == 1  # unplayed fixture dropped
    row = out.iloc[0]
    assert row.HomeTeam == "A" and row.FTResult == "H" and pd.isna(row.OddHome)
    assert row.MatchDate == pd.Timestamp("2026-11-23")


def test_season_codes():
    from datetime import date
    assert du.season_codes(date(2025, 5, 1), date(2026, 11, 29)) == ["2425", "2526", "2627"]
    assert du.season_codes(date(2026, 10, 1), date(2026, 11, 29)) == ["2627"]


# ── Picks ────────────────────────────────────────────────────────────────────

def test_pick_rule_needs_market_and_model():
    from src import bets
    assert bets.is_pick(0.65, 0.60)
    assert not bets.is_pick(0.65, 0.50)  # model disagrees
    assert not bets.is_pick(0.55, 0.70)  # market not convinced


def test_parse_fixtures_and_best_price():
    from src import bets
    raw = pd.DataFrame({"Div": ["E0"], "Date": ["05/12/2026"], "Time": ["15:00"], "HomeTeam": [" Alpha "],
                        "AwayTeam": ["Beta"], "AvgH": ["1.5"], "AvgD": [4.2], "AvgA": [6.5],
                        "MaxH": [1.6], "MaxD": [None], "MaxA": [7.0]})
    f = bets.parse_fixtures(raw)
    assert f.loc[0, "HomeTeam"] == "Alpha" and f.loc[0, "MatchDate"] == pd.Timestamp("2026-12-05")
    price = bets.best_price(f.iloc[0].to_dict())
    assert price == {"home": 1.6, "draw": 4.2, "away": 7.0}  # falls back to average when Max is missing


def test_backtest_picks_settles_correctly():
    from src import bets
    df = pd.DataFrame({"y": [0, 2], "OddHome": [1.4, 1.4], "OddDraw": [5.0, 5.0], "OddAway": [8.0, 8.0],
                       "MaxHome": [1.5, 1.5], "MaxDraw": [5.0, 5.0], "MaxAway": [8.0, 8.0]})
    P = np.array([[0.7, 0.2, 0.1], [0.7, 0.2, 0.1]])
    r = bets.backtest_picks(P, df)
    assert r["bets"] == 2 and r["hit_rate"] == 0.5
    assert r["best_price"]["profit_units"] == pytest.approx(0.5 - 1)
    assert r["average_price"]["profit_units"] == pytest.approx(0.4 - 1)


def test_fetch_since_covers_the_stalest_main_league():
    """A main league whose data stopped early must not end up with a gap (regression test)."""
    from datetime import date
    existing = pd.DataFrame({"Division": ["E0", "EC", "ARG"],
                             "MatchDate": pd.to_datetime(["2025-06-01", "2024-10-23", "2024-12-08"])})
    assert du.fetch_since(existing) == date(2024, 9, 23)  # 30 days before EC's last match
    stale = pd.DataFrame({"Division": ["E0", "EC"], "MatchDate": pd.to_datetime(["2026-11-27", "2020-01-01"])})
    assert du.fetch_since(stale) == date(2025, 10, 23)  # capped at 400 days


def test_audit_flags_missing_months_in_a_european_league():
    from src.data_audit import coverage_gaps
    dates = list(pd.date_range("2024-08-01", "2024-10-20", freq="7D")) + list(pd.date_range("2025-04-01", "2025-05-20", freq="7D"))
    df = pd.DataFrame({"Division": "EC", "MatchDate": dates})
    gaps = coverage_gaps(df)
    assert len(gaps) == 1 and gaps[0]["division"] == "EC" and gaps[0]["gap_days"] > 120
    ok = pd.DataFrame({"Division": "E0", "MatchDate": pd.date_range("2024-08-01", "2025-05-20", freq="7D")})
    assert coverage_gaps(ok) == []


def test_schedule_maps_names_and_lists_upcoming_meetings():
    from datetime import date
    from src import schedule
    rows = [{"DateUtc": "2026-12-02 19:30:00Z", "HomeTeam": "Brentford", "AwayTeam": "Arsenal", "HomeTeamScore": None},
            {"DateUtc": "2027-02-10 20:00:00Z", "HomeTeam": "Brentford", "AwayTeam": "Arsenal", "HomeTeamScore": None},
            {"DateUtc": "2026-09-01 14:00:00Z", "HomeTeam": "Brentford", "AwayTeam": "Arsenal", "HomeTeamScore": 1},
            {"DateUtc": "2026-12-05 15:00:00Z", "HomeTeam": "Spurs", "AwayTeam": "Man Utd", "HomeTeamScore": None}]
    s = schedule.parse(rows, "E0")
    assert len(s) == 3  # played match dropped
    assert schedule.meetings(s, "Brentford", "Arsenal", date(2026, 11, 30)) == [date(2026, 12, 2), date(2027, 2, 10)]
    assert schedule.meetings(s, "Arsenal", "Brentford", date(2026, 11, 30)) == []
    assert schedule.meetings(s, "Tottenham", "Man United", date(2026, 11, 30)) == [date(2026, 12, 5)]
    assert schedule.season_year(date(2027, 3, 1)) == 2026 and schedule.season_year(date(2026, 8, 1)) == 2026


def test_head_to_head_uses_only_earlier_meetings_at_each_ground():
    rows = [("2020-01-01", "A", "B", 2, 0), ("2020-06-01", "B", "A", 1, 1), ("2021-01-01", "A", "B", 0, 1),
            ("2021-06-01", "B", "A", 3, 0), ("2022-01-01", "A", "B", 1, 0)]
    df = pd.DataFrame(rows, columns=["MatchDate", "HomeTeam", "AwayTeam", "FTHome", "FTAway"])
    df["MatchDate"] = pd.to_datetime(df.MatchDate)
    h = F._h2h(df)
    assert h.iloc[0].isna().all()  # first meeting: nothing to go on
    last = h.iloc[4]  # A hosts B; earlier at A: +2, -1; earlier at B (from A's view): 0, -3
    assert last.H2HHereGD == pytest.approx(0.5) and last.H2HHereRes == pytest.approx(0.0)
    assert last.H2HThereGD == pytest.approx(-1.5) and last.H2HThereRes == pytest.approx(-0.5)
    served = F.h2h_fixture(df.iloc[:4], "A", "B")
    assert served == pytest.approx(last.to_dict())
