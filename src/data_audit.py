"""
src/data_audit.py — data quality and freshness audit
=====================================================
Checks the merged match data (Matches.csv + Matches_update.csv) and the ClubElo
snapshot file, then writes reports/data_audit.md and reports/data_audit.json.

    python -m src.data_audit
"""

from __future__ import annotations

import difflib
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from src import data_update as du
from src import features as F

BASE_DIR = Path(__file__).resolve().parent.parent
ELO_CSV = BASE_DIR / "Data" / "EloRatings.csv"
REPORT_DIR = BASE_DIR / "reports"
STALE_DAYS = 45  # a league with no match for this long is flagged (allows for winter/summer breaks)
# Close-looking names checked by hand and confirmed to be different clubs
DISTINCT_CLUBS = {("Celta B", "Celta"), ("Ceuta", "Celta"), ("Kalamata", "Kalamaria"), ("Lommel SK", "Lommel")}


def coverage(df: pd.DataFrame, base: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    g = df.groupby("Division")
    out = pd.DataFrame({
        "matches": g.size(),
        "first": g.MatchDate.min().dt.date,
        "last_shipped": base.groupby("Division").MatchDate.max().dt.date,
        "last_now": g.MatchDate.max().dt.date,
        "days_since_last": (today - g.MatchDate.max()).dt.days,
        "shots_pct": g.HomeShots.apply(lambda s: s.notna().mean() * 100).round(0),
        "odds_pct": g.OddHome.apply(lambda s: s.notna().mean() * 100).round(0),
        "clubelo_pct": g.HomeElo.apply(lambda s: s.notna().mean() * 100).round(0),
    })
    out["status"] = np.where(out.days_since_last > STALE_DAYS, "STALE", "ok")
    return out.reset_index()


def integrity(df: pd.DataFrame) -> dict:
    res = np.select([df.FTHome > df.FTAway, df.FTHome < df.FTAway], ["H", "A"], "D")
    odds = df[["OddHome", "OddDraw", "OddAway"]].apply(pd.to_numeric, errors="coerce")
    overround = (1 / odds.where(odds > 0)).sum(axis=1, min_count=3) - 1
    long = pd.concat([df[["MatchDate", "HomeTeam"]].rename(columns={"HomeTeam": "team"}),
                      df[["MatchDate", "AwayTeam"]].rename(columns={"AwayTeam": "team"})])
    pair = df.assign(pair=df.HomeTeam + "|" + df.AwayTeam).sort_values("MatchDate")
    gap = pair.groupby("pair").MatchDate.diff().dt.days
    return {
        "rows": int(len(df)),
        "duplicate_keys": int(df.duplicated(subset=du.KEY).sum()),
        "result_mismatch": int((df.FTResult != res).sum()),
        "missing_score": int(df[["FTHome", "FTAway"]].isna().any(axis=1).sum()),
        "implausible_score_gt_12": int(((df.FTHome > 12) | (df.FTAway > 12)).sum()),
        "odds_below_1_01": int((odds < 1.01).any(axis=1).sum()),
        "overround_outside_0_30pct": int(((overround < 0) | (overround > 0.30)).sum()),
        "team_twice_same_day": int(long.duplicated().sum()),
        "same_fixture_within_3_days": int((gap <= 3).sum()),
    }


def name_issues(df: pd.DataFrame, base: pd.DataFrame) -> dict:
    teams_base = set(base.HomeTeam) | set(base.AwayTeam)
    upd = df[~df.set_index(du.KEY).index.isin(base.set_index(du.KEY).index)]
    new_teams = sorted((set(upd.HomeTeam) | set(upd.AwayTeam)) - teams_base)
    # a new name that closely resembles an existing name in the same league is a likely rename
    by_div = pd.concat([df[["Division", "HomeTeam"]].rename(columns={"HomeTeam": "team"}),
                        df[["Division", "AwayTeam"]].rename(columns={"AwayTeam": "team"})]).drop_duplicates()
    suspects = []
    for t in new_teams:
        divs = by_div[by_div.team == t].Division.unique()
        pool = sorted(set(by_div[by_div.Division.isin(divs)].team) & teams_base)
        close = difflib.get_close_matches(t, pool, n=1, cutoff=0.75)
        if close and (t, close[0]) not in DISTINCT_CLUBS:
            suspects.append({"new": t, "existing": close[0], "division": ", ".join(divs)})
    return {"new_team_names": new_teams, "possible_renames": suspects}


def rating_freshness(df: pd.DataFrame, today: pd.Timestamp) -> dict:
    snap = F.team_snapshot(df)
    inactive = (today - snap.LastMatch).dt.days > 365
    elo_file = pd.read_csv(ELO_CSV, usecols=["date"], parse_dates=["date"]) if ELO_CSV.exists() else None
    last_clubelo_in_matches = df.loc[df.HomeElo.notna(), "MatchDate"].max()
    return {
        "teams": int(len(snap)),
        "teams_active_last_365d": int((~inactive).sum()),
        "teams_inactive_over_365d": int(inactive.sum()),
        "clubelo_file_last_date": str(elo_file.date.max().date()) if elo_file is not None else None,
        "clubelo_in_matches_last_date": str(last_clubelo_in_matches.date()),
        "own_elo_last_update": str(snap.LastMatch.max().date()),
    }


GAP_DAYS = 120  # longest normal European break: National League, late April to August (~112 days)


def coverage_gaps(df: pd.DataFrame, years: int = 3) -> list[dict]:
    """Main (European) leagues with a hole longer than GAP_DAYS in the last `years`: missing data."""
    recent = df[df.MatchDate >= df.MatchDate.max() - pd.Timedelta(days=365 * years)]
    out = []
    for div, g in recent[recent.Division.isin(du.MAIN_DIVS)].groupby("Division"):
        d = g.MatchDate.drop_duplicates().sort_values()
        gaps = d.diff().dt.days
        if len(gaps.dropna()) and gaps.max() > GAP_DAYS:
            i = gaps.idxmax()
            out.append({"division": div, "gap_days": int(gaps.max()),
                        "from": str(d[d.index < i].max().date()), "to": str(d.loc[i].date())})
    return out


def corrections(df: pd.DataFrame, base: pd.DataFrame) -> dict:
    """What the merge changed relative to the shipped Matches.csv."""
    raw_names = set(base.HomeTeam) | set(base.AwayTeam)
    canon = du.canonicalise(base)
    extra = canon[canon.Division.isin(du.REPLACED_DIVS)]
    keys = set(map(tuple, df[du.KEY].astype(str).to_numpy()))
    moved = sum(tuple(k) not in keys for k in extra[du.KEY].astype(str).to_numpy())
    return {
        "team_spellings_unified": int(len(raw_names) - len(set(canon.HomeTeam) | set(canon.AwayTeam))),
        "extra_league_rows_shipped": int(len(extra)),
        "extra_league_rows_with_wrong_date_or_dropped": int(moved),
    }


def to_markdown(report: dict, cov: pd.DataFrame) -> str:
    i, n, r, c = report["integrity"], report["names"], report["ratings"], report["corrections"]
    stale = cov[cov.status == "STALE"]
    lines = [
        f"# FootballIQ data audit — {report['audit_date']}", "",
        f"Merged data: **{i['rows']:,} matches**, {report['data_range'][0]} → {report['data_range'][1]} "
        f"(net {report['added_by_update']:+,} rows versus the shipped Matches.csv).", "",
        "## Corrections applied", "",
        f"- {c['team_spellings_unified']} duplicate team spellings in Matches.csv were unified "
        "(e.g. \"Nottm Forest\" / \"Nott'm Forest\"), so each club keeps one Elo history.",
        f"- {c['extra_league_rows_with_wrong_date_or_dropped']:,} of {c['extra_league_rows_shipped']:,} shipped rows in "
        "the 16 non-European leagues did not match the source (mostly day and month swapped in the date); those "
        "leagues are now taken whole from football-data.co.uk.", "",
        "## Freshness", "",
        f"- Own Elo (src/elo.py) is replayed from every result, last update **{r['own_elo_last_update']}**.",
        f"- ClubElo values inside Matches.csv stop at **{r['clubelo_in_matches_last_date']}** and "
        f"`EloRatings.csv` at **{r['clubelo_file_last_date']}**; neither is refreshed by the source, "
        "so the model no longer uses ClubElo as a feature.",
        f"- {r['teams_active_last_365d']:,} of {r['teams']:,} teams played in the last 365 days; the other "
        f"{r['teams_inactive_over_365d']:,} have left the covered leagues and are hidden in the app.",
        f"- Leagues with no match in {STALE_DAYS}+ days: "
        + (", ".join(f"{d} (last {l})" for d, l in zip(stale.Division, stale.last_now)) or "none") + ".", "",
        "## Coverage gaps", "",
        (f"No European league has a gap longer than {GAP_DAYS} days in the last three years."
         if not report["coverage_gaps"] else
         "European leagues with missing data: " + "; ".join(
             f"{g['division']} {g['from']} to {g['to']} ({g['gap_days']} days)" for g in report["coverage_gaps"]) + "."),
        "",
        "## Integrity checks", "",
        "| Check | Count |", "|---|---|",
        *[f"| {k.replace('_', ' ')} | {v:,} |" for k, v in i.items()], "",
        "## Team names", "",
        f"{len(n['new_team_names'])} team names appear only in the update (promoted clubs or renames).",
    ]
    lines += ["Reviewed and confirmed as different clubs: "
              + ", ".join(f"{x} ≠ {y}" for x, y in sorted(DISTINCT_CLUBS)) + "."]
    if n["possible_renames"]:
        lines += ["", "Possible renames to review:", "", "| New | Existing | League |", "|---|---|---|",
                  *[f"| {s['new']} | {s['existing']} | {s['division']} |" for s in n["possible_renames"]]]
    lines += ["", "## Coverage by league", "", "| " + " | ".join(cov.columns) + " |",
              "|" + "---|" * len(cov.columns),
              *["| " + " | ".join(str(v) for v in row) + " |" for row in cov.itertuples(index=False)], ""]
    return "\n".join(lines)


def run(df: pd.DataFrame | None = None, today: date | None = None) -> dict:
    today = pd.Timestamp(today or date.today())
    base = du._read(du.MATCHES_CSV)
    df = du.load_all() if df is None else df
    played = F.prepare(df)
    cov = coverage(played, base, today)
    report = {
        "audit_date": str(today.date()),
        "data_range": [str(played.MatchDate.min().date()), str(played.MatchDate.max().date())],
        "added_by_update": int(len(df) - len(base)),
        "integrity": integrity(played),
        "corrections": corrections(played, base),
        "coverage_gaps": coverage_gaps(played),
        "names": name_issues(played, base),
        "ratings": rating_freshness(played, today),
        "coverage": cov.astype({"first": str, "last_shipped": str, "last_now": str}).to_dict("records"),
    }
    REPORT_DIR.mkdir(exist_ok=True)
    (REPORT_DIR / "data_audit.json").write_text(json.dumps(report, indent=2, default=str))
    (REPORT_DIR / "data_audit.md").write_text(to_markdown(report, cov), encoding="utf-8")
    return report


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: r[k] for k in ("data_range", "added_by_update", "integrity", "ratings")}, indent=2))
    print("possible renames:", r["names"]["possible_renames"])
    print("Wrote reports/data_audit.md")
