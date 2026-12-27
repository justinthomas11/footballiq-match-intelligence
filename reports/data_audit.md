# FootballIQ data audit — 2026-12-27

Merged data: **252,159 matches**, 2000-07-28 → 2026-12-26 (net +21,604 rows versus the shipped Matches.csv).

## Corrections applied

- 15 duplicate team spellings in Matches.csv were unified (e.g. "Nottm Forest" / "Nott'm Forest"), so each club keeps one Elo history.
- 19,381 of 54,477 shipped rows in the 16 non-European leagues did not match the source (mostly day and month swapped in the date); those leagues are now taken whole from football-data.co.uk.

## Freshness

- Own Elo (src/elo.py) is replayed from every result, last update **2026-12-26**.
- ClubElo values inside Matches.csv stop at **2025-06-01** and `EloRatings.csv` at **2025-06-01**; neither is refreshed by the source, so the model no longer uses ClubElo as a feature.
- 715 of 1,238 teams played in the last 365 days; the other 523 have left the covered leagues and are hidden in the app.
- Leagues with no match in 45+ days: CHN (last 2026-11-08), FIN (last 2026-11-08), IRL (last 2026-11-07), RUS (last 2026-08-02).

## Coverage gaps

No European league has a gap longer than 120 days in the last three years.

## Integrity checks

| Check | Count |
|---|---|
| rows | 252,159 |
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
| ARG | 6490 | 2012-08-03 | 2024-12-08 | 2026-12-12 | 15 | 0.0 | 100.0 | 0.0 | ok |
| AUT | 2734 | 2012-07-21 | 2024-12-05 | 2026-12-13 | 14 | 0.0 | 100.0 | 0.0 | ok |
| B1 | 7005 | 2000-08-12 | 2025-05-25 | 2026-12-20 | 7 | 38.0 | 99.0 | 88.0 | ok |
| BRA | 5699 | 2012-05-19 | 2024-12-07 | 2026-12-03 | 24 | 0.0 | 100.0 | 0.0 | ok |
| CHN | 3048 | 2014-03-07 | 2024-12-07 | 2026-11-08 | 49 | 0.0 | 100.0 | 0.0 | STALE |
| D1 | 7954 | 2000-08-11 | 2025-05-17 | 2026-12-20 | 7 | 96.0 | 99.0 | 95.0 | ok |
| D2 | 7611 | 2000-08-11 | 2025-05-18 | 2026-12-20 | 7 | 48.0 | 99.0 | 94.0 | ok |
| DEN | 3054 | 2012-07-13 | 2024-12-08 | 2026-12-07 | 20 | 0.0 | 100.0 | 0.0 | ok |
| E0 | 9950 | 2000-08-19 | 2025-05-25 | 2026-12-21 | 6 | 100.0 | 99.0 | 95.0 | ok |
| E1 | 14424 | 2000-08-12 | 2025-05-03 | 2026-12-19 | 8 | 100.0 | 99.0 | 93.0 | ok |
| E2 | 14007 | 2000-08-12 | 2025-05-03 | 2026-12-22 | 5 | 100.0 | 98.0 | 12.0 | ok |
| E3 | 13571 | 2001-04-16 | 2025-05-03 | 2026-12-20 | 7 | 100.0 | 99.0 | 0.0 | ok |
| EC | 8336 | 2011-08-12 | 2024-10-23 | 2026-12-26 | 1 | 36.0 | 99.0 | 0.0 | ok |
| F1 | 9189 | 2000-07-28 | 2025-05-17 | 2026-12-13 | 14 | 85.0 | 99.0 | 95.0 | ok |
| F2 | 9117 | 2000-07-28 | 2025-05-10 | 2026-12-14 | 13 | 36.0 | 96.0 | 94.0 | ok |
| FIN | 2723 | 2012-04-15 | 2024-12-08 | 2026-11-08 | 49 | 0.0 | 100.0 | 0.0 | STALE |
| G1 | 4509 | 2005-08-27 | 2025-05-18 | 2026-12-23 | 4 | 39.0 | 98.0 | 87.0 | ok |
| I1 | 9552 | 2000-09-30 | 2025-05-25 | 2026-12-20 | 7 | 85.0 | 99.0 | 94.0 | ok |
| I2 | 10481 | 2000-09-01 | 2025-05-13 | 2026-12-20 | 7 | 35.0 | 97.0 | 94.0 | ok |
| IRL | 2744 | 2012-03-02 | 2024-12-07 | 2026-11-07 | 50 | 0.0 | 100.0 | 0.0 | STALE |
| JAP | 4722 | 2012-03-10 | 2024-12-08 | 2026-12-19 | 8 | 0.0 | 100.0 | 0.0 | ok |
| MEX | 4822 | 2012-07-21 | 2024-12-05 | 2026-12-14 | 13 | 0.0 | 100.0 | 0.0 | ok |
| N1 | 7745 | 2000-08-18 | 2025-05-18 | 2026-12-20 | 7 | 37.0 | 99.0 | 90.0 | ok |
| NOR | 3622 | 2012-03-23 | 2024-12-07 | 2026-12-13 | 14 | 0.0 | 100.0 | 0.0 | ok |
| P1 | 7066 | 2000-08-18 | 2025-05-17 | 2026-12-22 | 5 | 41.0 | 99.0 | 93.0 | ok |
| POL | 4244 | 2012-08-17 | 2024-12-08 | 2026-12-17 | 10 | 0.0 | 100.0 | 0.0 | ok |
| ROM | 4341 | 2012-07-20 | 2024-12-08 | 2026-12-21 | 6 | 0.0 | 100.0 | 0.0 | ok |
| RUS | 3416 | 2012-07-20 | 2024-12-05 | 2026-08-02 | 147 | 0.0 | 98.0 | 0.0 | STALE |
| SC0 | 5491 | 2001-07-28 | 2025-05-18 | 2026-12-20 | 7 | 100.0 | 99.0 | 89.0 | ok |
| SC1 | 4391 | 2001-08-04 | 2025-05-02 | 2026-12-23 | 4 | 41.0 | 99.0 | 11.0 | ok |
| SC2 | 4385 | 2001-08-04 | 2025-05-03 | 2026-12-23 | 4 | 41.0 | 99.0 | 0.0 | ok |
| SC3 | 4292 | 2001-08-04 | 2025-05-03 | 2026-12-23 | 4 | 41.0 | 99.0 | 0.0 | ok |
| SP1 | 9560 | 2000-09-09 | 2025-05-25 | 2026-12-21 | 6 | 81.0 | 99.0 | 94.0 | ok |
| SP2 | 11168 | 2000-09-02 | 2025-06-01 | 2026-12-21 | 6 | 39.0 | 97.0 | 91.0 | ok |
| SUI | 2782 | 2012-07-13 | 2024-12-05 | 2026-12-20 | 7 | 0.0 | 100.0 | 0.0 | ok |
| SWE | 3624 | 2012-03-31 | 2024-12-08 | 2026-11-29 | 28 | 0.0 | 100.0 | 0.0 | ok |
| T1 | 7936 | 2000-08-11 | 2025-06-01 | 2026-12-21 | 6 | 40.0 | 97.0 | 87.0 | ok |
| USA | 6354 | 2012-03-10 | 2024-12-05 | 2026-12-19 | 8 | 0.0 | 100.0 | 0.0 | ok |
