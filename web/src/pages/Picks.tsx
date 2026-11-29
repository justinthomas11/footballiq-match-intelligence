import { useState } from "react";
import { Fixture, Outcome, SHORT, TOP4, api, pct, signedPct } from "../api";
import { Tug, useAsync } from "../components";

const OUTCOME_NAME = (f: Fixture, o: Outcome) => (o === "home" ? f.home : o === "away" ? f.away : "Draw");
const dayLabel = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });

export default function Picks({ open }: { open: (home: string, away: string, league: string) => void }) {
  const [chosen, setChosen] = useState<string[]>(TOP4);
  const fx = useAsync(() => api.fixtures(chosen), [chosen.join()]);
  const metrics = useAsync(() => api.metrics(), []);
  const rec = metrics.data?.picks_backtest_top4?.all_top4;

  const toggle = (c: string) =>
    setChosen((cur) => (cur.includes(c) ? (cur.length > 1 ? cur.filter((x) => x !== c) : cur) : [...cur, c]));

  const fixtures = fx.data?.fixtures ?? [];
  const slips = fixtures.flatMap((f) => f.picks.map((o) => ({ f, o })))
    .sort((a, b) => b.f.market[b.o] - a.f.market[a.o]);
  const days = [...new Set(fixtures.map((f) => f.date))];

  return (
    <>
      <h2>This round's picks</h2>
      <p className="lede">
        A pick is a result that both the betting market and FootballIQ rate as a strong favourite
        {fx.data && <> (market at least {pct(fx.data.rule.market_min)}, model at least {pct(fx.data.rule.model_min)})</>}.
        Picks win often but pay little, so the price you get matters.
      </p>

      <div className="leagues" role="group" aria-label="Leagues">
        {TOP4.map((c) => (
          <button key={c} aria-pressed={chosen.includes(c)} onClick={() => toggle(c)}>{SHORT[c]}</button>
        ))}
      </div>

      {rec && (
        <p className="record small">
          <strong>Track record.</strong> Across {rec.bets.toLocaleString()} past picks in these four leagues
          ({metrics.data!.split.test.from.slice(0, 4)}–{metrics.data!.split.test.to.slice(0, 4)}, never seen in training),
          {" "}{pct(rec.hit_rate, 1)} won. Taking the best price on offer returned {signedPct(rec.best_price.roi)} per bet
          {" "}(95% range {signedPct(rec.best_price.roi_95ci[0])} to {signedPct(rec.best_price.roi_95ci[1])});
          at average prices it was {signedPct(rec.average_price.roi)}. That is close to break-even, not a proven edge.
        </p>
      )}

      {fx.loading && <p className="loading">Loading fixtures and odds…</p>}
      {fx.error && <p className="error">Fixtures are unavailable right now: {fx.error}</p>}

      {fx.data && (
        slips.length ? (
          <div className="slips">
            {slips.map(({ f, o }) => (
              <button key={`${f.home}-${f.away}-${o}`} className="slip" onClick={() => open(f.home, f.away, f.league)}>
                <div className="small muted">{SHORT[f.league] ?? f.league_name}, {dayLabel(f.date)}{f.time ? `, ${f.time}` : ""}</div>
                <div className="sel">{OUTCOME_NAME(f, o)}{o === "draw" ? "" : " to win"}</div>
                <div className="small">{f.home} v {f.away}</div>
                <dl>
                  <div><dt>FootballIQ</dt><dd>{pct(f.model[o])}</dd></div>
                  <div><dt>Market</dt><dd>{pct(f.market[o])}</dd></div>
                  <div><dt>Best odds</dt><dd>{f.best_odds[o]?.toFixed(2) ?? "–"}</dd></div>
                </dl>
              </button>
            ))}
          </div>
        ) : (
          <p className="record">No result meets the pick rule in the next round of fixtures. Check back when new odds are posted.</p>
        )
      )}

      {fx.data && <p className="small muted">Not betting advice. Losing runs happen even with favourites; only stake what you can afford to lose.</p>}

      {days.map((d) => (
        <section key={d}>
          <div className="day">{dayLabel(d)}</div>
          {fixtures.filter((f) => f.date === d).map((f) => (
            <button key={f.home + f.away} className={`fixture${f.picks.length ? " picked" : ""}`}
                    onClick={() => open(f.home, f.away, f.league)}
                    aria-label={`${f.home} v ${f.away}, open match analysis`}>
              <div className="when">{f.time ?? ""}<br />{SHORT[f.league] ?? f.league}</div>
              <div>
                <div className="teams"><span>{f.home}</span><span className="a">{f.away}</span></div>
                <Tug p={f.model} names={[f.home, f.away]} />
                <div className="small muted" style={{ marginTop: 6 }}>
                  Expected goals {f.xg.home.toFixed(1)}–{f.xg.away.toFixed(1)}, over 2.5 goals {pct(f.over_2_5)}
                </div>
              </div>
              <div className="odds-cols">
                {(["home", "draw", "away"] as Outcome[]).map((o) => (
                  <div key={o} className={f.picks.includes(o) ? "picked" : ""}>
                    <b>{pct(f.model[o])}</b>
                    <span className="muted">mkt {pct(f.market[o])}</span>
                  </div>
                ))}
              </div>
            </button>
          ))}
        </section>
      ))}
    </>
  );
}
