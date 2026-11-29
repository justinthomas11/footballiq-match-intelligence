"""
src/data_update.py — pull new results from football-data.co.uk
================================================================
Matches.csv was built from football-data.co.uk. This module downloads the recent
season files, maps them to the Matches.csv schema and merges them in:
  - team spellings are unified (canonicalise) so one club keeps one Elo history
  - the 16 non-European leagues are replaced wholesale from the source, because
    Matches.csv swapped day and month for about a third of their dates

    python -m src.data_update     # write Data/Matches_update.csv

The shipped Data/Matches.csv is left untouched; corrections and new results live
in Data/Matches_update.csv, and load_all() returns both merged. The app also calls
refresh() in memory (cached), so it stays current between CLI runs.
"""

from __future__ import annotations

import io
import logging
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pandas as pd
import requests

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
MATCHES_CSV = BASE_DIR / "Data" / "Matches.csv"
UPDATE_CSV = BASE_DIR / "Data" / "Matches_update.csv"
URL = "https://www.football-data.co.uk"
KEY = ["Division", "MatchDate", "HomeTeam", "AwayTeam"]

# One file per league per season: mmz4281/<season>/<div>.csv
MAIN_DIVS = ["E0", "E1", "E2", "E3", "EC", "SC0", "SC1", "SC2", "SC3", "D1", "D2", "I1", "I2",
             "SP1", "SP2", "F1", "F2", "N1", "B1", "P1", "T1", "G1"]
# One file per league with every season: new/<code>.csv
EXTRA_DIVS = ["ARG", "AUT", "BRA", "CHN", "DEN", "FIN", "IRL", "JAP", "MEX", "NOR", "POL",
              "ROM", "RUS", "SUI", "SWE", "USA"]
FILE_CODE = {"DEN": "DNK", "JAP": "JPN", "SUI": "SWZ"}  # Matches.csv code -> source file name

# Renames the spelling fold below cannot catch: source spelling -> spelling in Matches.csv.
# Found by matching the overlap window of both sources (python -m src.data_audit lists suspects).
ALIASES = {
    "UNAM Pumas": "U.N.A.M.- Pumas",
    "Tigres UANL": "U.A.N.L.- Tigres",
    "Dinamo Bucuresti": "Din. Bucuresti",
    "Preu" + chr(0xFFFD) + "en M" + chr(0xFFFD) + "nster": "Preussen Munster",  # mis-encoded in Matches.csv
}
REPLACED_DIVS = set(EXTRA_DIVS)
DATE_TOLERANCE = pd.Timedelta(days=3)  # the two sources disagree on some kick-off dates

MAIN_MAP = {
    "Div": "Division", "Date": "MatchDate", "Time": "MatchTime",
    "HomeTeam": "HomeTeam", "AwayTeam": "AwayTeam",
    "FTHG": "FTHome", "FTAG": "FTAway", "FTR": "FTResult",
    "HTHG": "HTHome", "HTAG": "HTAway", "HTR": "HTResult",
    "HS": "HomeShots", "AS": "AwayShots", "HST": "HomeTarget", "AST": "AwayTarget",
    "HF": "HomeFouls", "AF": "AwayFouls", "HC": "HomeCorners", "AC": "AwayCorners",
    "HY": "HomeYellow", "AY": "AwayYellow", "HR": "HomeRed", "AR": "AwayRed",
    # Matches.csv odds are market averages (verified against E0 2024/25)
    "AvgH": "OddHome", "AvgD": "OddDraw", "AvgA": "OddAway",
    "MaxH": "MaxHome", "MaxD": "MaxDraw", "MaxA": "MaxAway",
    "Avg>2.5": "Over25", "Avg<2.5": "Under25", "Max>2.5": "MaxOver25", "Max<2.5": "MaxUnder25",
    "AHh": "HandiSize", "AvgAHH": "HandiHome", "AvgAHA": "HandiAway",
}
EXTRA_MAP = {
    "Date": "MatchDate", "Time": "MatchTime", "Home": "HomeTeam", "Away": "AwayTeam",
    "HG": "FTHome", "AG": "FTAway", "Res": "FTResult",
    "AvgCH": "OddHome", "AvgCD": "OddDraw", "AvgCA": "OddAway",
    "MaxCH": "MaxHome", "MaxCD": "MaxDraw", "MaxCA": "MaxAway",
}


def season_codes(since: date, today: date | None = None) -> list[str]:
    """Season codes ('2526' = 2025/26) from the season containing `since` to today's."""
    today = today or date.today()
    start = lambda d: d.year if d.month >= 7 else d.year - 1
    return [f"{y % 100:02d}{(y + 1) % 100:02d}" for y in range(start(since), start(today) + 1)]


def _get_csv(path: str) -> pd.DataFrame | None:
    try:
        r = requests.get(f"{URL}/{path}", timeout=30)
        if r.status_code != 200 or not r.content.strip():
            return None
        return pd.read_csv(io.BytesIO(r.content), encoding="utf-8-sig", on_bad_lines="skip")
    except (requests.RequestException, pd.errors.ParserError, UnicodeDecodeError) as exc:
        logger.warning(f"skip {path}: {exc}")
        return None


def normalise(raw: pd.DataFrame, mapping: dict, division: str | None = None) -> pd.DataFrame:
    """football-data columns -> Matches.csv columns; drops unplayed fixtures."""
    df = raw[[c for c in mapping if c in raw.columns]].rename(columns=mapping)
    if division:
        df["Division"] = division
    df["MatchDate"] = pd.to_datetime(df["MatchDate"], dayfirst=True, errors="coerce")
    text = {"Division", "MatchDate", "MatchTime", "HomeTeam", "AwayTeam", "FTResult", "HTResult"}
    for col in df.columns.difference(list(text)):
        df[col] = pd.to_numeric(df[col], errors="coerce")  # source has stray values like 'x'
    for col in ("HomeTeam", "AwayTeam", "Division"):
        df[col] = df[col].astype(str).str.strip()
    df = df.dropna(subset=["MatchDate", "FTHome", "FTAway"])
    df = df[df.HomeTeam.ne("nan") & df.AwayTeam.ne("nan")]
    # recompute the result from goals: the source column is occasionally blank
    df["FTResult"] = [("H" if h > a else "A" if a > h else "D") for h, a in zip(df.FTHome, df.FTAway)]
    return df


def fetch_new_matches(since: date, workers: int = 8) -> pd.DataFrame:
    """
    Main leagues: every played match on or after `since`.
    Extra leagues: their full history (the source keeps every season in one file, and
    it replaces the Matches.csv rows for those leagues, see REPLACED_DIVS).
    """
    jobs = [(f"mmz4281/{s}/{d}.csv", MAIN_MAP, None) for s in season_codes(since) for d in MAIN_DIVS]
    jobs += [(f"new/{FILE_CODE.get(d, d)}.csv", EXTRA_MAP, d) for d in EXTRA_DIVS]
    with ThreadPoolExecutor(workers) as pool:
        raws = list(pool.map(lambda j: _get_csv(j[0]), jobs))
    frames = [normalise(raw, mapping, div) for raw, (_, mapping, div) in zip(raws, jobs) if raw is not None]
    logger.info(f"football-data: {len(frames)}/{len(jobs)} files fetched")
    if not frames:
        return pd.DataFrame(columns=KEY)
    new = pd.concat(frames, ignore_index=True)
    return new[(new.MatchDate >= pd.Timestamp(since)) | new.Division.isin(EXTRA_DIVS)]


def _fold(name: str) -> str:
    """Spelling-insensitive key: "Nott'm Forest", "Nottm Forest" and "NOTTM FOREST" agree."""
    s = name.replace(chr(0xDF), "ss")  # German sharp s has no NFKD decomposition
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(s.replace("'", "").lower().split())


def canonicalise(df: pd.DataFrame) -> pd.DataFrame:
    """
    One name per club: aliases first, then every spelling that folds to the same key
    is shown as the most recently used one (the current source spelling).
    """
    df = df.copy()
    for col in ("HomeTeam", "AwayTeam"):
        df[col] = df[col].replace(ALIASES)
    long = pd.concat([df[["MatchDate", "HomeTeam"]].set_axis(["d", "t"], axis=1),
                      df[["MatchDate", "AwayTeam"]].set_axis(["d", "t"], axis=1)])
    latest = long.sort_values("d", kind="stable").drop_duplicates("t", keep="last")
    latest["k"] = latest.t.map(_fold)
    display = latest.drop_duplicates("k", keep="last").set_index("k").t
    rename = {t: display[k] for t, k in zip(latest.t, latest.k) if display[k] != t}
    for col in ("HomeTeam", "AwayTeam"):
        df[col] = df[col].replace(rename)
    return df


def _dedupe(existing: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Rows of `new` not in `existing`: same division and teams within DATE_TOLERANCE is the same match."""
    pair = ["Division", "HomeTeam", "AwayTeam"]
    new = new.drop_duplicates(subset=KEY).reset_index(drop=True)
    if new.empty or existing.empty:
        return new
    probe = pd.merge_asof(
        new[pair + ["MatchDate"]].reset_index().sort_values("MatchDate"),
        existing[pair + ["MatchDate"]].assign(seen=True).sort_values("MatchDate"),
        on="MatchDate", by=pair, tolerance=DATE_TOLERANCE, direction="nearest")
    return new.loc[probe.loc[probe.seen.isna(), "index"].sort_values()]


def merge(existing: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """
    Union of both, one name per club, existing rows win on duplicates. When `new`
    carries an extra league, it replaces that league's existing rows (their dates
    are day/month-swapped in Matches.csv, see reports/data_audit.md).
    """
    both = canonicalise(pd.concat([existing.assign(_new=False), new.assign(_new=True)], ignore_index=True))
    existing, new = both[~both._new], both[both._new]
    existing = existing[~existing.Division.isin(set(new.Division) & REPLACED_DIVS)]
    merged = pd.concat([existing, _dedupe(existing, new)], ignore_index=True).drop(columns="_new")
    return merged.sort_values("MatchDate", kind="stable").reset_index(drop=True)


def fetch_since(existing: pd.DataFrame, lookback_days: int = 30, cap_days: int = 400) -> date:
    """
    Start of the fetch window: a little before the stalest main league's last match, so
    no league is left with a gap. Extra leagues don't count: their files hold every
    season and are always fetched whole. The cap stops a league the source abandons
    from dragging every refresh back years.
    """
    last = existing[existing.Division.isin(MAIN_DIVS)].groupby("Division")["MatchDate"].max()
    if last.empty:
        return (existing.MatchDate.max() - pd.Timedelta(days=cap_days)).date()
    since = max(last.min() - pd.Timedelta(days=lookback_days), last.max() - pd.Timedelta(days=cap_days))
    return since.date()


def refresh(existing: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Fetch everything since fetch_since(existing) and merge it in."""
    merged = merge(existing, fetch_new_matches(fetch_since(existing)))
    return merged, len(merged) - len(existing)


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, parse_dates=["MatchDate"], low_memory=False)


def load_all() -> pd.DataFrame:
    """Shipped Matches.csv merged with Matches_update.csv when present."""
    base = _read(MATCHES_CSV)
    return merge(base, _read(UPDATE_CSV)) if UPDATE_CSV.exists() else canonicalise(base)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    base = _read(MATCHES_CSV)
    merged, _ = refresh(canonicalise(base))
    # everything not taken verbatim from Matches.csv goes to the update file
    kept = merged.merge(canonicalise(base)[KEY], on=KEY, how="left", indicator=True)["_merge"].eq("both").to_numpy()
    delta = merged[~kept | merged.Division.isin(REPLACED_DIVS).to_numpy()]
    delta.to_csv(UPDATE_CSV, index=False, date_format="%Y-%m-%d")
    print(f"{len(delta):,} rows saved to {UPDATE_CSV.name}; data now runs to "
          f"{merged.MatchDate.max().date()} ({len(merged):,} matches)")


if __name__ == "__main__":
    main()
