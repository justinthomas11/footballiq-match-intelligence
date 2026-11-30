# FootballIQ

Match forecasts and high-confidence picks for the **Premier League, Serie A, La Liga and
Ligue 1**, with 34 more leagues behind them. FootballIQ rebuilds every club's rating from
every result since 2000. It checks for new results every two hours and retrains after
each round of games, so this weekend's forecasts reflect last weekend.

- **Picks:** results that both the betting market and FootballIQ rate as strong
  favourites in the next round, with their real track record shown next to them.
- **Match analysis:** win/draw/loss chances, expected goals, a scoreline grid,
  over/under and both-teams-to-score, form, head-to-head and Elo history. Enter your
  bookmaker's odds to compare prices. An optional Claude-written briefing explains the
  numbers.
- **Power rankings, track record and data pages:** league tables by Elo, the full
  backtest, and data freshness for every league.

The main interface is a React app (`web/`) served by a FastAPI backend. A Streamlit
dashboard (`app.py`) shows the same data for quick exploration.

## Run it

```bash
pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
uvicorn api.main:app            # app at http://127.0.0.1:8000, API docs at /docs
```

For frontend development, run `uvicorn api.main:app` and `cd web && npm run dev` together;
Vite proxies `/api` to port 8000. For the Streamlit dashboard, run `streamlit run app.py`.

The trained model and current data are committed, so this works straight after cloning.
An `ANTHROPIC_API_KEY` in `.env` is only needed for the briefing.

## How good is it?

Everything below comes from `python train.py` (stored in `models/metrics.json`), scored
on matches from **1 Jul 2023 to 27 Nov 2026** that the model never saw. The split is by
date, and every input is computed from games played before kick-off. Lower is better
for log loss, Brier and RPS (ranked probability score).

**Premier League, Serie A, La Liga, Ligue 1** (4,796 matches)

| Forecast | Log loss | Brier | RPS | Accuracy |
|---|---|---|---|---|
| **FootballIQ** | **0.9706** | **0.5772** | **0.1952** | **53.7%** |
| Elo only | 0.9853 | 0.5875 | 0.1997 | 52.3% |
| Base rates | 1.0753 | 0.6507 | 0.2305 | 43.4% |
| Bookmaker, margin removed | 0.9647 | 0.5735 | 0.1936 | 54.2% |

**All 38 leagues** (41,515 matches): FootballIQ RPS 0.2068, Elo only 0.2106, base rates
0.2283, bookmaker 0.2044. Goals model: over-2.5 Brier 0.2435 against 0.2496 for the base rate. The probabilities are well calibrated: when FootballIQ says
60%, it happens close to 60% of the time.

FootballIQ beats every statistical baseline but not the betting market, which also
prices in team news and money flow. The gap is now small: 0.0016 RPS, down from 0.0044
before the market ratings below. What helped and what didn't, each judged on the
validation season or a walk-forward check before touching the test seasons:

- **Helped most: market ratings.** Two team ratings built from the odds of each club's
  *earlier* matches, never the match being predicted: an Elo that moves toward what the
  odds expected instead of toward the result, and a goal-supremacy rating fitted to the
  Asian handicap line. Odds react to injuries, suspensions, rotation and manager changes
  long before results do, so these ratings carry team news the model has no other way
  to see. Top-4 RPS went from 0.1980 to 0.1952 (95% range of the gain 0.0019 to 0.0037),
  closing about 64% of the remaining gap to the bookmaker, and it improved forecasts in
  all five seasons of a walk-forward check (2019/20 to 2025/26). The update speed was
  tuned on those checks: faster than the chosen setting got worse again.

- **Helped:** decaying averages (half-life 6 games) of goals, shots and shots on target
  both for *and against* each team. Top-4 RPS went from 0.1990 to 0.1984, closing about
  11% of the gap to the bookmaker.
- **Helped a little:** head-to-head, meaning goal difference and results over the last 5 meetings at
  this ground and the last 5 at the other ground. It improved forecasts in 4 of 5 seasons in a
  walk-forward check (2019/20 to 2025/26); top-4 RPS went from 0.1984 to 0.1980. Any-venue and
  last-two-seasons head-to-head windows were tested and helped less.
- **Helped a little:** league context (recent home-win rate, draw rate, goals per game).
- **Didn't help:** a model trained only on the four priority leagues, retuning Elo's
  K-factor (20 was already best), blending the model with market odds, and red cards in
  a team's previous match as a stand-in for suspensions.

### When the model and the market disagree

On the top-4 test matches, the bigger the gap between FootballIQ and the bookmaker, the
more often the bookmaker was right (`disagreement_top4` in `models/metrics.json`):

| Largest gap on any outcome | Matches | RPS FootballIQ | RPS bookmaker |
|---|---|---|---|
| under 5 points | 3,412 | 0.1944 | 0.1943 |
| 5 to 10 points | 1,172 | 0.1908 | 0.1887 |
| 10 to 15 points | 167 | 0.2212 | 0.1981 |
| over 15 points | 45 | 0.2719 | 0.2452 |

Below 5 points the two are level. Above 10, the market knows something the model
doesn't, usually team news. The match predictor fills in the market's odds when the
fixture is listed and shows a warning when the gap is over 10 points.

### Player availability: tested, not live yet

Using lineups from [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) (CC0,
2012/13 to 2025/26), each regular starter's importance was measured from earlier games only: how
often he starts, his market value, and his team's goal difference with and without him. Adding
"which regulars are missing" and squad value to the model improved top-4 forecasts in **every one
of five test seasons**. Counting only absences already known before kick-off (players who also
missed the previous game), top-4 RPS improved by 0.0010 (95% range 0.0004 to 0.0015) on 4,300
matches from 2023/24 to 2025/26. That is about a fifth of the remaining gap to the bookmaker.

It is not in the live model because no open source covers the current season: the dataset stopped
in July 2026. Switching it on needs a live feed of lineups and injuries, such as an API-Football
key.

### Picks, and what they are worth

A pick is a result the market rates at least 60% likely (margin removed) and
FootballIQ rates at least 55%. The rule was fixed before the test seasons were scored.

| | Picks | Won | Return at best price | Return at average price |
|---|---|---|---|---|
| Premier League | 355 | 71.8% | −0.1% | −2.5% |
| Serie A | 326 | 73.0% | +5.0% | +1.6% |
| La Liga | 277 | 79.4% | +9.2% | +6.5% |
| Ligue 1 | 233 | 70.8% | +0.2% | −2.6% |
| **All four** | **1,191** | **73.7%** | **+3.5%** | **+0.7%** |

The 95% range for the overall return at best price is −0.1% to +7.1%. It includes zero,
so the picks have not been shown to beat the market: they are favourites that usually
win and pay little. Betting every result where the model saw "value" against the
market lost 9.3% to 12.3% on the test seasons, depending on the minimum edge, so the
app does not recommend bets on model edges. None of this is betting advice.

## Always up to date

| What | When |
|---|---|
| Results, Elo, market ratings, form, league context | The API and the Streamlit app pull new results from football-data.co.uk every two hours and rebuild ratings in memory |
| Fixtures and odds for picks | Refetched hourly from football-data.co.uk/fixtures.csv |
| Match dates in the predictor | Season schedules for the four priority leagues from fixturedownload.com, refetched every 6 hours, fill in the date of the next meeting |
| Model retrain, backtest and data audit | `python -m src.pipeline` retrains only when new results exist. `.github/workflows/refresh.yml` runs it every 6 hours and commits the refreshed data and model |

The model file holds weights only; team state is rebuilt from results, and a running
server reloads the model automatically after a retrain.

## Data

[football-data.co.uk](https://www.football-data.co.uk): 251,113 matches across 38
leagues, 2000 to 27 Nov 2026. `python -m src.data_audit` writes
[`reports/data_audit.md`](reports/data_audit.md). The audit found and fixed these
problems in the original dataset:

- **Stale coverage.** It stopped in June 2025, and its 16 non-European leagues stopped
  in December 2024. Every league is now current; Russia's source file stops in August
  2026.
- **Swapped dates.** 19,381 of 54,477 rows in the non-European leagues had day and
  month swapped or otherwise did not match the source. That scrambles match order and
  with it every rating, so those leagues are now loaded whole from the source.
- **Clubs split in two.** 15 clubs appeared under two spellings ("Nottm Forest" and
  "Nott'm Forest", "MGladbach" and "M'gladbach"). Names are now unified, with an alias
  table for real renames such as "U.N.A.M.- Pumas" → "UNAM Pumas".
- **A gap check.** The audit flags any European league with more than 120 days
  between matches. It caught a bug in an earlier version of the updater that had
  dropped six months of National League results.
- **Stale third-party ratings.** The ClubElo columns stop in June 2025 and the ClubElo
  API was unreachable, so the model uses its own Elo, replayed from every result.

## How it works

```
football-data.co.uk ─► src/data_update.py   fetch, unify team names, fix dates, merge
                              │
                              ▼
                       src/elo.py           Elo replayed from every result, plus market
                                            ratings replayed from earlier matches' odds
                       src/features.py      pre-match features: Elo, form, home/away form,
                                            decaying goals/shots/shots-on-target for and
                                            against, rest days, league rates, head-to-head
                              │
            ┌─────────────────┴──────────────────┐
            ▼                                    ▼
        train.py                           src/predict.py ─► src/bets.py (fixtures, picks)
   time split, XGBoost win/draw/loss          │
   + two Poisson goal models,                 ▼
   calibration, baselines, backtests     api/main.py (FastAPI) ─► web/ (React)
                                         app.py (Streamlit)
                                         src/llm_analyst.py (Claude briefing)
```

- **No leakage.** A test changes a match's score and checks that the match's own
  features stay the same. Another checks that the features served for an upcoming
  fixture equal the ones training would compute for it.
- **The Claude briefing explains the numbers and doesn't produce them.** Claude
  (`claude-opus-5-5` by default, override with `FOOTBALLIQ_LLM_MODEL`) receives only the
  model's output, form and head-to-head, and returns a schema-validated briefing.

## API

| Endpoint | |
|---|---|
| `GET /api/fixtures?leagues_csv=E0,I1,SP1,F1` | upcoming fixtures with model and market probabilities and picks |
| `POST /api/predict` | full analysis for any two clubs; add `odds` to compare prices, `"llm": true` for the briefing |
| `GET /api/rankings?league=E0` | Elo table |
| `GET /api/elo-history?team=Arsenal` | rating history |
| `GET /api/metrics` | backtest results |
| `GET /api/status` | data freshness per league |
| `POST /api/refresh` | fetch new results now |

## Commands

```bash
python -m src.pipeline        # update results; retrain and re-audit if there are new games
python -m src.data_update     # update results only
python -m src.data_audit      # data quality report
python train.py               # retrain and backtest (~5 min)
python -m pytest tests -q     # tests
```

## Layout

```
api/            FastAPI app (serves web/dist when built)
web/            React + TypeScript frontend (Vite)
app.py          Streamlit dashboard
train.py        training, calibration, baselines, backtests
src/            data_update, data_audit, elo, features, predict, bets, markets,
                metrics, leagues, pipeline, rag_context, llm_analyst, tracking
tests/          leakage, train/serve parity, markets, picks, data merge, API
reports/        data audit
.github/        scheduled refresh and retrain
FootballAnalytics.ipynb, Football_analytics_dashboard.twb   original EDA and Tableau work
```

Python, pandas, XGBoost, scikit-learn, SciPy, FastAPI, React, TypeScript, Vite,
Streamlit, Plotly, Anthropic Claude API, MLflow (optional), pytest.
