# FootballIQ data audit — 2026-12-01

Merged data: **251,276 matches**, 2000-07-28 → 2026-11-29 (net +20,721 rows versus the shipped Matches.csv).

## Corrections applied

- 15 duplicate team spellings in Matches.csv were unified (e.g. "Nottm Forest" / "Nott'm Forest"), so each club keeps one Elo history.
- 19,381 of 54,477 shipped rows in the 16 non-European leagues did not match the source (mostly day and month swapped in the date); those leagues are now taken whole from football-data.co.uk.

## Freshness

- Own Elo (src/elo.py) is replayed from every result, last update **2026-11-29**.
- ClubElo values inside Matches.csv stop at **2025-06-01** and `EloRatings.csv` at **2025-06-01**; neither is refreshed by the source, so the model no longer uses ClubElo as a feature.
- 722 of 1,238 teams played in the last 365 days; the other 516 have left the covered leagues and are hidden in the app.
- Leagues with no match in 45+ days: RUS (last 2026-08-02).

## Coverage gaps

No European league has a gap longer than 120 days in the last three years.

## Integrity checks

| Check | Count |
|---|---|
| rows | 251,276 |
| duplicate keys | 0 |
| result mismatch | 0 |
| missing score | 0 |
| implausible score gt 12 | 1 |
| odds below 1 01 | 7 |
| overround outside 0 30pct | 27 |
| team twice same day | 0 |
| same fixture within 3 days | 10 |

## Team names

36 team names appear only in the update (promoted clubs or renames).
Reviewed and confirmed as different clubs: Celta B ≠ Celta, Ceuta ≠ Celta, Kalamata ≠ Kalamaria, Lommel SK ≠ Lommel.

## Coverage by league

| Division | matches | first | last_shipped | last_now | days_since_last | shots_pct | odds_pct | clubelo_pct | status |
|---|---|---|---|---|---|---|---|---|---|
| ARG | 6483 | 2012-08-03 | 2024-12-08 | 2026-11-26 | 5 | 0.0 | 100.0 | 0.0 | ok |
| AUT | 2716 | 2012-07-21 | 2024-12-05 | 2026-11-22 | 9 | 0.0 | 100.0 | 0.0 | ok |
| B1 | 6987 | 2000-08-12 | 2025-05-25 | 2026-11-29 | 2 | 38.0 | 99.0 | 88.0 | ok |
| BRA | 5681 | 2012-05-19 | 2024-12-07 | 2026-11-26 | 5 | 0.0 | 100.0 | 0.0 | ok |
| CHN | 3048 | 2014-03-07 | 2024-12-07 | 2026-11-08 | 23 | 0.0 | 100.0 | 0.0 | ok |
| D1 | 7927 | 2000-08-11 | 2025-05-17 | 2026-11-29 | 2 | 96.0 | 99.0 | 95.0 | ok |
| D2 | 7584 | 2000-08-11 | 2025-05-18 | 2026-11-29 | 2 | 48.0 | 99.0 | 94.0 | ok |
| DEN | 3042 | 2012-07-13 | 2024-12-08 | 2026-11-23 | 8 | 0.0 | 100.0 | 0.0 | ok |
| E0 | 9910 | 2000-08-19 | 2025-05-25 | 2026-11-29 | 2 | 100.0 | 99.0 | 95.0 | ok |
| E1 | 14376 | 2000-08-12 | 2025-05-03 | 2026-11-29 | 2 | 100.0 | 99.0 | 94.0 | ok |
| E2 | 13966 | 2000-08-12 | 2025-05-03 | 2026-11-28 | 3 | 100.0 | 98.0 | 12.0 | ok |
| E3 | 13533 | 2001-04-16 | 2025-05-03 | 2026-11-28 | 3 | 100.0 | 99.0 | 0.0 | ok |
| EC | 8293 | 2011-08-12 | 2024-10-23 | 2026-11-28 | 3 | 36.0 | 99.0 | 0.0 | ok |
| F1 | 9171 | 2000-07-28 | 2025-05-17 | 2026-11-29 | 2 | 85.0 | 99.0 | 95.0 | ok |
| F2 | 9099 | 2000-07-28 | 2025-05-10 | 2026-11-23 | 8 | 36.0 | 96.0 | 94.0 | ok |
| FIN | 2723 | 2012-04-15 | 2024-12-08 | 2026-11-08 | 23 | 0.0 | 100.0 | 0.0 | ok |
| G1 | 4487 | 2005-08-27 | 2025-05-18 | 2026-11-29 | 2 | 38.0 | 98.0 | 88.0 | ok |
| I1 | 9520 | 2000-09-30 | 2025-05-25 | 2026-11-29 | 2 | 85.0 | 99.0 | 95.0 | ok |
| I2 | 10440 | 2000-09-01 | 2025-05-13 | 2026-11-29 | 2 | 34.0 | 97.0 | 95.0 | ok |
| IRL | 2744 | 2012-03-02 | 2024-12-07 | 2026-11-07 | 24 | 0.0 | 100.0 | 0.0 | ok |
| JAP | 4680 | 2012-03-10 | 2024-12-08 | 2026-11-25 | 6 | 0.0 | 100.0 | 0.0 | ok |
| MEX | 4812 | 2012-07-21 | 2024-12-05 | 2026-11-27 | 4 | 0.0 | 100.0 | 0.0 | ok |
| N1 | 7720 | 2000-08-18 | 2025-05-18 | 2026-11-29 | 2 | 36.0 | 99.0 | 91.0 | ok |
| NOR | 3598 | 2012-03-23 | 2024-12-07 | 2026-11-22 | 9 | 0.0 | 100.0 | 0.0 | ok |
| P1 | 7037 | 2000-08-18 | 2025-05-17 | 2026-11-29 | 2 | 41.0 | 99.0 | 94.0 | ok |
| POL | 4215 | 2012-08-17 | 2024-12-08 | 2026-11-23 | 8 | 0.0 | 100.0 | 0.0 | ok |
| ROM | 4310 | 2012-07-20 | 2024-12-08 | 2026-11-23 | 8 | 0.0 | 100.0 | 0.0 | ok |
| RUS | 3416 | 2012-07-20 | 2024-12-05 | 2026-08-02 | 121 | 0.0 | 98.0 | 0.0 | STALE |
| SC0 | 5469 | 2001-07-28 | 2025-05-18 | 2026-11-29 | 2 | 100.0 | 99.0 | 90.0 | ok |
| SC1 | 4372 | 2001-08-04 | 2025-05-02 | 2026-11-21 | 10 | 41.0 | 99.0 | 11.0 | ok |
| SC2 | 4367 | 2001-08-04 | 2025-05-03 | 2026-11-21 | 10 | 40.0 | 99.0 | 0.0 | ok |
| SC3 | 4275 | 2001-08-04 | 2025-05-03 | 2026-11-21 | 10 | 41.0 | 99.0 | 0.0 | ok |
| SP1 | 9526 | 2000-09-09 | 2025-05-25 | 2026-11-29 | 2 | 81.0 | 99.0 | 95.0 | ok |
| SP2 | 11131 | 2000-09-02 | 2025-06-01 | 2026-11-29 | 2 | 39.0 | 97.0 | 91.0 | ok |
| SUI | 2759 | 2012-07-13 | 2024-12-05 | 2026-11-22 | 9 | 0.0 | 100.0 | 0.0 | ok |
| SWE | 3616 | 2012-03-31 | 2024-12-08 | 2026-11-23 | 8 | 0.0 | 100.0 | 0.0 | ok |
| T1 | 7907 | 2000-08-11 | 2025-06-01 | 2026-11-29 | 2 | 40.0 | 97.0 | 88.0 | ok |
| USA | 6336 | 2012-03-10 | 2024-12-05 | 2026-11-25 | 6 | 0.0 | 100.0 | 0.0 | ok |
