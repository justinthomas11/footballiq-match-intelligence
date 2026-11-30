"""
src/features.py — leak-free pre-match features
===============================================
One definition of every model feature, shared by train.py and src/predict.py.

Every feature for a match uses only matches played *before* it. In-match stats
(shots, corners, ...) enter only as rolling averages of a team's previous games,
and Elo is the rating each side carried into the match (src/elo.py).
ClubElo is deliberately not a feature: the source stopped refreshing it (see
reports/data_audit.md), while our own Elo updates with every result.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import elo

WINDOW = 5
LEAGUE_WINDOW = 500  # matches; about 1.5 seasons of a 20-team league
LEAGUE_COLS = ["LeagueHomeRate", "LeagueDrawRate", "LeagueGoals"]
REST_CAP = 30  # days; anything longer (season break) looks the same to the model
STATS = ["GF", "GA", "Shots", "Target", "Corners"]  # per team, per match
# For and against, exponentially weighted: longer memory than the 5-game windows and the
# only defensive shot data in the model (chosen on the validation season, see README)
EW_STATS = ["GF", "GA", "Shots", "ShotsA", "Target", "TargetA"]
EW_HALFLIFE = 6  # matches
EW_COLS = [f"Ew{c}" for c in EW_STATS]
# Head-to-head: the last 5 meetings with this home side hosting, and the last 5 with the roles
# reversed (picked over any-venue and last-two-seasons windows in a walk-forward check, see README)
H2H_N = 5
H2H_COLS = ["H2HHereGD", "H2HHereRes", "H2HThereGD", "H2HThereRes"]
TEAM_COLS = ["Rating", "Mkt", "Ah", "PPG3", "PPG5", "VenuePPG5", *STATS, *EW_COLS, "LastMatch"]

FEATURES = [
    "EloDiff", "EloExpHome",
    "PPG3Diff", "PPG5Diff", "VenuePPG5Diff",
    "HomeGF", "HomeGA", "AwayGF", "AwayGA",
    "ShotsDiff", "TargetDiff", "CornersDiff",
    "RestDiff",
    *LEAGUE_COLS,
    *[f"{side}{c}" for side in ("Home", "Away") for c in EW_COLS],
    "EwTargetDiff", "EwGoalDiff",
    *H2H_COLS,
    "MktDiff", "MktExp", "MktGap", "AhSup",
]
RATING_COLS = ["HomeRating", "AwayRating", "MktHome", "MktAway", "AhHome", "AhAway"]
LABEL_MAP = {"H": 0, "D": 1, "A": 2}
OUTCOMES = ["home", "draw", "away"]


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Raw match rows -> played matches in date order, with pre-match Elo attached."""
    df = df.drop(columns=RATING_COLS, errors="ignore")  # re-preparing is allowed
    df = df.dropna(subset=["FTHome", "FTAway", "FTResult", "HomeTeam", "AwayTeam"])
    df = df.sort_values("MatchDate", kind="stable").reset_index(drop=True)
    return df.join([elo.replay(df)[0], elo.replay_market(df)[0], elo.replay_handicap(df)[0]])


def _league_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Per match: its league's home-win rate, draw rate and goals per game over earlier matches."""
    g = df.assign(h=(df.FTHome > df.FTAway).astype(float), d=(df.FTHome == df.FTAway).astype(float),
                  goals=df.FTHome + df.FTAway).groupby("Division", sort=False)
    prior = lambda col: g[col].transform(lambda s: s.shift(1).rolling(LEAGUE_WINDOW, min_periods=50).mean())
    return pd.DataFrame({"LeagueHomeRate": prior("h"), "LeagueDrawRate": prior("d"),
                         "LeagueGoals": prior("goals")}, index=df.index)


def league_snapshot(df: pd.DataFrame) -> pd.DataFrame:
    """Latest league stats per division: what its next match would see."""
    tail = df.groupby("Division", sort=False).tail(LEAGUE_WINDOW).groupby("Division")
    return pd.DataFrame({"LeagueHomeRate": tail.apply(lambda t: (t.FTHome > t.FTAway).mean()),
                         "LeagueDrawRate": tail.apply(lambda t: (t.FTHome == t.FTAway).mean()),
                         "LeagueGoals": tail.apply(lambda t: (t.FTHome + t.FTAway).mean())})


def _to_long(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (match, team), in chronological order."""
    sides = []
    for side, other, is_home in (("Home", "Away", True), ("Away", "Home", False)):
        gf, ga = df[f"FT{side}"], df[f"FT{other}"]
        sides.append(pd.DataFrame({
            "match": df.index,
            "MatchDate": df["MatchDate"],
            "team": df[f"{side}Team"],
            "is_home": is_home,
            "Rating": df[f"{side}Rating"],
            "Mkt": df[f"Mkt{side}"], "Ah": df[f"Ah{side}"],
            "GF": gf, "GA": ga,
            "Pts": np.select([gf > ga, gf == ga], [3, 1], 0).astype(float),
            "Shots": df[f"{side}Shots"], "ShotsA": df[f"{other}Shots"],
            "Target": df[f"{side}Target"], "TargetA": df[f"{other}Target"],
            "Corners": df[f"{side}Corners"],
        }))
    return (pd.concat(sides, ignore_index=True)
              .sort_values(["MatchDate", "match"], kind="stable")
              .reset_index(drop=True))


def _prior_mean(group, col: str, n: int) -> pd.Series:
    # shift(1): a match never sees its own result
    return group[col].transform(lambda s: s.shift(1).rolling(n, min_periods=1).mean())


def _team_rows_pre_match(long: pd.DataFrame) -> pd.DataFrame:
    """Per (match, team) state computed from that team's earlier matches only."""
    g = long.groupby("team", sort=False)
    out = long[["match", "team", "is_home", "Rating", "Mkt", "Ah"]].copy()
    out["PPG3"] = _prior_mean(g, "Pts", 3)
    out["PPG5"] = _prior_mean(g, "Pts", WINDOW)
    for col in STATS:
        out[col] = _prior_mean(g, col, WINDOW)
    out["VenuePPG5"] = _prior_mean(long.groupby(["team", "is_home"], sort=False), "Pts", WINDOW)
    for col in EW_STATS:
        out[f"Ew{col}"] = g[col].transform(
            lambda s: s.shift(1).ewm(halflife=EW_HALFLIFE, min_periods=1, ignore_na=True).mean())
    out["LastMatch"] = g["MatchDate"].shift(1)
    return out


def diff_features(home: pd.DataFrame, away: pd.DataFrame, match_date, league: pd.DataFrame) -> pd.DataFrame:
    """
    Aligned home/away team-state frames (columns TEAM_COLS; VenuePPG5 must be the
    home side's home form and the away side's away form) -> the model's FEATURES.
    match_date is one date or an array aligned with the rows; league holds LEAGUE_COLS.
    """
    h, a = home.reset_index(drop=True), away.reset_index(drop=True)
    date = pd.Series(pd.to_datetime(np.broadcast_to(np.asarray(match_date, dtype="datetime64[ns]"), len(h))))
    rest_h = (date - pd.to_datetime(h["LastMatch"])).dt.days.clip(upper=REST_CAP)
    rest_a = (date - pd.to_datetime(a["LastMatch"])).dt.days.clip(upper=REST_CAP)
    X = pd.DataFrame({
        "EloDiff": h["Rating"] - a["Rating"],
        "EloExpHome": elo.expected_home(h["Rating"], a["Rating"]),
        "PPG3Diff": h["PPG3"] - a["PPG3"],
        "PPG5Diff": h["PPG5"] - a["PPG5"],
        "VenuePPG5Diff": h["VenuePPG5"] - a["VenuePPG5"],
        "HomeGF": h["GF"], "HomeGA": h["GA"], "AwayGF": a["GF"], "AwayGA": a["GA"],
        "ShotsDiff": h["Shots"] - a["Shots"],
        "TargetDiff": h["Target"] - a["Target"],
        "CornersDiff": h["Corners"] - a["Corners"],
        "RestDiff": rest_h.fillna(REST_CAP) - rest_a.fillna(REST_CAP),
    })
    for col in LEAGUE_COLS:
        X[col] = league[col].to_numpy()
    for c in EW_COLS:
        X[f"Home{c}"], X[f"Away{c}"] = h[c].to_numpy(), a[c].to_numpy()
    X["EwTargetDiff"] = (h["EwTarget"] - h["EwTargetA"]) - (a["EwTarget"] - a["EwTargetA"])
    X["EwGoalDiff"] = (h["EwGF"] - h["EwGA"]) - (a["EwGF"] - a["EwGA"])
    X["MktDiff"] = h["Mkt"] - a["Mkt"]
    X["MktExp"] = elo.expected_home(h["Mkt"], a["Mkt"])
    X["MktGap"] = X["MktDiff"] - X["EloDiff"]  # how much more the market rates the home side than results do
    X["AhSup"] = h["Ah"] - a["Ah"]
    return X.astype(float)


def _h2h(df: pd.DataFrame) -> pd.DataFrame:
    """Per match, from the home side's view: mean goal difference and result (+1/0/-1) over the
    last H2H_N earlier meetings at this ground and at the other ground. NaN when there are none."""
    gd = (df["FTHome"] - df["FTAway"]).astype(float)
    t = pd.DataFrame({"date": df["MatchDate"], "home": df["HomeTeam"], "away": df["AwayTeam"],
                      "gd": gd, "res": np.sign(gd)})
    g = t.groupby(["home", "away"], sort=False)
    out = pd.DataFrame(index=df.index)
    for c, name in (("gd", "GD"), ("res", "Res")):
        out[f"H2HHere{name}"] = g[c].transform(lambda s: s.shift(1).rolling(H2H_N, min_periods=1).mean())
        t[c] = g[c].transform(lambda s: s.rolling(H2H_N, min_periods=1).mean())  # state after each meeting
    # reverse fixture: swap its teams so it lines up with the current row, take the latest one before today
    rev = t.rename(columns={"home": "away", "away": "home"})[["date", "home", "away", "gd", "res"]]
    m = pd.merge_asof(t[["date", "home", "away"]].reset_index(), rev, on="date", by=["home", "away"],
                      allow_exact_matches=False).set_index("index").reindex(df.index)
    out["H2HThereGD"], out["H2HThereRes"] = -m["gd"], -m["res"]  # their goal difference is the away side's
    return out[H2H_COLS]


def h2h_fixture(matches: pd.DataFrame, home_team: str, away_team: str) -> dict:
    """_h2h for one upcoming fixture, from date-ordered played matches."""
    here = matches[(matches.HomeTeam == home_team) & (matches.AwayTeam == away_team)].tail(H2H_N)
    there = matches[(matches.HomeTeam == away_team) & (matches.AwayTeam == home_team)].tail(H2H_N)
    gd_here, gd_there = (here.FTHome - here.FTAway).astype(float), (there.FTAway - there.FTHome).astype(float)
    return {"H2HHereGD": gd_here.mean(), "H2HHereRes": np.sign(gd_here).mean(),
            "H2HThereGD": gd_there.mean(), "H2HThereRes": np.sign(gd_there).mean()}


def build_training_frame(df: pd.DataFrame) -> pd.DataFrame:
    """prepare() output -> FEATURES + labels + metadata, one row per match."""
    rows = _team_rows_pre_match(_to_long(df))
    home = rows[rows.is_home].set_index("match").sort_index()
    away = rows[~rows.is_home].set_index("match").sort_index()
    X = diff_features(home, away, df["MatchDate"].to_numpy(), _league_stats(df))
    X[H2H_COLS] = _h2h(df).to_numpy()
    X = X[FEATURES]
    X["y"] = df["FTResult"].map(LABEL_MAP).to_numpy()
    for col in ("MatchDate", "Division", "HomeTeam", "AwayTeam", "FTHome", "FTAway",
                "OddHome", "OddDraw", "OddAway", "MaxHome", "MaxDraw", "MaxAway"):
        X[col] = df[col].to_numpy() if col in df else np.nan  # odds columns are optional
    return X.dropna(subset=["y"]).astype({"y": int})


def team_snapshot(df: pd.DataFrame) -> pd.DataFrame:
    """State per team after its latest match: exactly what its next match would see."""
    long = _to_long(df)
    long["Division"] = df["Division"].to_numpy()[long["match"].to_numpy()]
    _, ratings = elo.replay(df)
    _, mkt = elo.replay_market(df)
    _, ah = elo.replay_handicap(df)
    g = long.groupby("team", sort=False)

    def last_n(col, n=WINDOW):
        return g[col].apply(lambda s: s.tail(n).mean())

    snap = pd.DataFrame({
        "Rating": pd.Series(ratings),
        "Mkt": pd.Series(mkt),
        "Ah": pd.Series(ah),
        "PPG3": last_n("Pts", 3),
        "PPG5": last_n("Pts"),
        "LastMatch": g["MatchDate"].max(),
        "Division": g["Division"].last(),
        "Matches": g.size(),
    })
    for col in STATS:
        snap[col] = last_n(col)
    for col in EW_STATS:  # the last value of the EWM over all games = what the next game sees
        snap[f"Ew{col}"] = g[col].apply(
            lambda s: s.ewm(halflife=EW_HALFLIFE, min_periods=1, ignore_na=True).mean().iloc[-1])
    venue = long.groupby(["team", "is_home"])["Pts"].apply(lambda s: s.tail(WINDOW).mean()).unstack()
    snap["HomeVenuePPG5"] = venue.get(True)
    snap["AwayVenuePPG5"] = venue.get(False)
    snap["Mkt"] = snap["Mkt"].fillna(elo.BASE)  # never had odds: training saw the starting rating too
    snap["Ah"] = snap["Ah"].fillna(0.0)
    snap.index.name = "team"
    return snap


def fixture_features(snap: pd.DataFrame, leagues: pd.DataFrame, home_team: str, away_team: str,
                     match_date, matches: pd.DataFrame) -> pd.DataFrame:
    """One-row FEATURES frame for an upcoming fixture; league context is the home side's league.
    matches: the prepare()d history, for head-to-head."""
    h = snap.loc[[home_team]].rename(columns={"HomeVenuePPG5": "VenuePPG5"})
    a = snap.loc[[away_team]].rename(columns={"AwayVenuePPG5": "VenuePPG5"})
    league = leagues.reindex([snap.at[home_team, "Division"]])
    X = diff_features(h[TEAM_COLS], a[TEAM_COLS], match_date, league)
    for k, v in h2h_fixture(matches, home_team, away_team).items():
        X[k] = float(v)
    return X[FEATURES]
