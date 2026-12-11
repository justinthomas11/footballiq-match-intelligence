# FootballIQ data audit — 2026-12-11

Merged data: **251,690 matches**, 2000-07-28 → 2026-12-11 (net +21,135 rows versus the shipped Matches.csv).

## Corrections applied

- 15 duplicate team spellings in Matches.csv were unified (e.g. "Nottm Forest" / "Nott'm Forest"), so each club keeps one Elo history.
- 19,381 of 54,477 shipped rows in the 16 non-European leagues did not match the source (mostly day and month swapped in the date); those leagues are now taken whole from football-data.co.uk.

## Freshness

- Own Elo (src/elo.py) is replayed from every result, last update **2026-12-11**.
- ClubElo values inside Matches.csv stop at **2025-06-01** and `EloRatings.csv` at **2025-06-01**; neither is refreshed by the source, so the model no longer uses ClubElo as a feature.
- 715 of 1,238 teams played in the last 365 days; the other 523 have left the covered leagues and are hidden in the app.
- Leagues with no match in 45+ days: RUS (last 2026-08-02).

## Coverage gaps

No European league has a gap longer than 120 days in the last three years.

## Integrity checks

| Check | Count |
|---|---|
| rows | 251,690 |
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
| ARG | 6489 | 2012-08-03 | 2024-12-08 | 2026-12-07 | 4 | 0.0 | 100.0 | 0.0 | ok |
| AUT | 2728 | 2012-07-21 | 2024-12-05 | 2026-12-06 | 5 | 0.0 | 100.0 | 0.0 | ok |
| B1 | 6987 | 2000-08-12 | 2025-05-25 | 2026-11-29 | 12 | 38.0 | 99.0 | 88.0 | ok |
| BRA | 5699 | 2012-05-19 | 2024-12-07 | 2026-12-03 | 8 | 0.0 | 100.0 | 0.0 | ok |
| CHN | 3048 | 2014-03-07 | 2024-12-07 | 2026-11-08 | 33 | 0.0 | 100.0 | 0.0 | ok |
| D1 | 7936 | 2000-08-11 | 2025-05-17 | 2026-12-06 | 5 | 96.0 | 99.0 | 95.0 | ok |
| D2 | 7593 | 2000-08-11 | 2025-05-18 | 2026-12-06 | 5 | 48.0 | 99.0 | 94.0 | ok |
| DEN | 3054 | 2012-07-13 | 2024-12-08 | 2026-12-07 | 4 | 0.0 | 100.0 | 0.0 | ok |
| E0 | 9930 | 2000-08-19 | 2025-05-25 | 2026-12-06 | 5 | 100.0 | 99.0 | 95.0 | ok |
| E1 | 14400 | 2000-08-12 | 2025-05-03 | 2026-12-09 | 2 | 100.0 | 99.0 | 94.0 | ok |
| E2 | 13979 | 2000-08-12 | 2025-05-03 | 2026-12-05 | 6 | 100.0 | 98.0 | 12.0 | ok |
| E3 | 13546 | 2001-04-16 | 2025-05-03 | 2026-12-05 | 6 | 100.0 | 99.0 | 0.0 | ok |
| EC | 8313 | 2011-08-12 | 2024-10-23 | 2026-12-09 | 2 | 36.0 | 99.0 | 0.0 | ok |
| F1 | 9180 | 2000-07-28 | 2025-05-17 | 2026-12-06 | 5 | 85.0 | 99.0 | 95.0 | ok |
| F2 | 9108 | 2000-07-28 | 2025-05-10 | 2026-12-07 | 4 | 36.0 | 96.0 | 94.0 | ok |
| FIN | 2723 | 2012-04-15 | 2024-12-08 | 2026-11-08 | 33 | 0.0 | 100.0 | 0.0 | ok |
| G1 | 4493 | 2005-08-27 | 2025-05-18 | 2026-12-07 | 4 | 38.0 | 98.0 | 88.0 | ok |
| I1 | 9532 | 2000-09-30 | 2025-05-25 | 2026-12-07 | 4 | 85.0 | 99.0 | 95.0 | ok |
| I2 | 10461 | 2000-09-01 | 2025-05-13 | 2026-12-09 | 2 | 35.0 | 97.0 | 95.0 | ok |
| IRL | 2744 | 2012-03-02 | 2024-12-07 | 2026-11-07 | 34 | 0.0 | 100.0 | 0.0 | ok |
| JAP | 4700 | 2012-03-10 | 2024-12-08 | 2026-12-06 | 5 | 0.0 | 100.0 | 0.0 | ok |
| MEX | 4821 | 2012-07-21 | 2024-12-05 | 2026-12-11 | 0 | 0.0 | 100.0 | 0.0 | ok |
| N1 | 7728 | 2000-08-18 | 2025-05-18 | 2026-12-06 | 5 | 36.0 | 99.0 | 91.0 | ok |
| NOR | 3614 | 2012-03-23 | 2024-12-07 | 2026-12-06 | 5 | 0.0 | 100.0 | 0.0 | ok |
| P1 | 7048 | 2000-08-18 | 2025-05-17 | 2026-12-07 | 4 | 41.0 | 99.0 | 94.0 | ok |
| POL | 4233 | 2012-08-17 | 2024-12-08 | 2026-12-07 | 4 | 0.0 | 100.0 | 0.0 | ok |
| ROM | 4326 | 2012-07-20 | 2024-12-08 | 2026-12-07 | 4 | 0.0 | 100.0 | 0.0 | ok |
| RUS | 3416 | 2012-07-20 | 2024-12-05 | 2026-08-02 | 131 | 0.0 | 98.0 | 0.0 | STALE |
| SC0 | 5481 | 2001-07-28 | 2025-05-18 | 2026-12-07 | 4 | 100.0 | 99.0 | 89.0 | ok |
| SC1 | 4378 | 2001-08-04 | 2025-05-02 | 2026-12-05 | 6 | 41.0 | 99.0 | 11.0 | ok |
| SC2 | 4372 | 2001-08-04 | 2025-05-03 | 2026-12-05 | 6 | 41.0 | 99.0 | 0.0 | ok |
| SC3 | 4280 | 2001-08-04 | 2025-05-03 | 2026-12-05 | 6 | 41.0 | 99.0 | 0.0 | ok |
| SP1 | 9540 | 2000-09-09 | 2025-05-25 | 2026-12-07 | 4 | 81.0 | 99.0 | 94.0 | ok |
| SP2 | 11146 | 2000-09-02 | 2025-06-01 | 2026-12-09 | 2 | 39.0 | 97.0 | 91.0 | ok |
| SUI | 2771 | 2012-07-13 | 2024-12-05 | 2026-12-06 | 5 | 0.0 | 100.0 | 0.0 | ok |
| SWE | 3624 | 2012-03-31 | 2024-12-08 | 2026-11-29 | 12 | 0.0 | 100.0 | 0.0 | ok |
| T1 | 7918 | 2000-08-11 | 2025-06-01 | 2026-12-07 | 4 | 40.0 | 97.0 | 87.0 | ok |
| USA | 6351 | 2012-03-10 | 2024-12-05 | 2026-12-06 | 5 | 0.0 | 100.0 | 0.0 | ok |
