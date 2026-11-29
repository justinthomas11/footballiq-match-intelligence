import { useState } from "react";
import { League, Metrics, SHORT, Scores, TOP4, api, pct, signedPct } from "../api";
import { LineChart, useAsync } from "../components";

export function Table({ leagues }: { leagues: League[] }) {
  const [league, setLeague] = useState("E0");
  const rows = useAsync(() => api.rankings(league), [league]);
  const max = Math.max(...(rows.data ?? []).map((r) => r.elo)), min = Math.min(...(rows.data ?? []).map((r) => r.elo));
  return (
    <>
      <h2>Power rankings</h2>
      <p className="lede">Every club rated by Elo, replayed from each result. Ratings compare teams within a league, not across leagues.</p>
      <div className="leagues" role="group" aria-label="League">
        {TOP4.map((c) => <button key={c} aria-pressed={league === c} onClick={() => setLeague(c)}>{SHORT[c]}</button>)}
        <select aria-label="Other leagues" value={TOP4.includes(league) ? "" : league} style={{ width: "auto" }}
                onChange={(e) => e.target.value && setLeague(e.target.value)}>
          <option value="">More leagues</option>
          {leagues.filter((l) => !l.priority).map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
        </select>
      </div>
      {rows.loading && <p className="loading">Loading…</p>}
      {rows.data && (
        <div className="scroll">
          <table>
            <thead><tr><th className="num">#</th><th>Club</th><th style={{ width: "28%" }}>Elo</th><th className="num">Last 5 games</th>
              <th className="num">Points per game</th><th className="num">Scored</th><th className="num">Conceded</th><th>Last played</th></tr></thead>
            <tbody>
              {rows.data.map((r, i) => (
                <tr key={r.team}>
                  <td className="num muted">{i + 1}</td>
                  <td><strong>{r.team}</strong></td>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <div className="bar" style={{ width: `${8 + ((r.elo - min) / (max - min || 1)) * 80}%` }} />
                      <span>{r.elo.toFixed(0)}</span>
                    </div>
                  </td>
                  <td className={`num ${(r.change_5 ?? 0) >= 0 ? "pos" : "neg"}`}>
                    {r.change_5 == null ? "–" : `${r.change_5 >= 0 ? "+" : "−"}${Math.abs(r.change_5).toFixed(0)}`}
                  </td>
                  <td className="num">{r.ppg_5?.toFixed(2) ?? "–"}</td>
                  <td className="num">{r.gf?.toFixed(1) ?? "–"}</td>
                  <td className="num">{r.ga?.toFixed(1) ?? "–"}</td>
                  <td className="muted">{r.last_match}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function ScoreTable({ rows }: { rows: Record<string, Scores> }) {
  return (
    <div className="scroll">
      <table>
        <thead><tr><th>Forecast</th><th className="num">Log loss</th><th className="num">Brier</th>
          <th className="num">RPS</th><th className="num">Accuracy</th><th className="num">Matches</th></tr></thead>
        <tbody>
          {Object.entries(rows).map(([name, s]) => (
            <tr key={name} className={name.startsWith("FootballIQ outcome") ? "hl" : ""}>
              <td>{name}</td><td className="num">{s.log_loss.toFixed(4)}</td><td className="num">{s.brier.toFixed(4)}</td>
              <td className="num">{s.rps.toFixed(4)}</td><td className="num">{pct(s.accuracy, 1)}</td>
              <td className="num">{s.n.toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Record({ leagues }: { leagues: League[] }) {
  const m = useAsync<Metrics>(() => api.metrics(), []);
  const nameOf = (code: string) => SHORT[code] ?? leagues.find((l) => l.code === code)?.name ?? code;
  if (m.loading) return <p className="loading">Loading…</p>;
  if (m.error || !m.data) return <p className="error">{m.error}</p>;
  const d = m.data, pk = d.picks_backtest_top4;
  const cal = (["home", "draw", "away"] as const).map((o) => ({
    name: o === "home" ? "Home win" : o === "away" ? "Away win" : "Draw",
    color: `var(--${o})`,
    points: d.reliability.filter((r) => r.outcome === o)
      .map((r) => ({ x: r.forecast, y: r.observed, label: `forecast ${pct(r.forecast)}, happened ${pct(r.observed)} (${r.n.toLocaleString()} matches)` })),
  }));
  return (
    <>
      <h2>Track record</h2>
      <p className="lede">
        Every number here comes from {d.split.test.n_with_odds.toLocaleString()} matches played between {d.split.test.from} and {d.split.test.to}.
        The model never saw them while training, and every input only uses games played before kick-off. Lower is better for
        log loss, Brier and RPS (ranked probability score).
      </p>
      {d.test_1x2_top4 && (<><h3>Premier League, Serie A, La Liga and Ligue 1</h3><ScoreTable rows={d.test_1x2_top4} /></>)}
      <p className="small muted">The bookmaker prices in team news and money the model never sees, so it is the bar to approach rather than a baseline to beat.</p>

      {pk && (
        <>
          <h3>Picks</h3>
          <p className="small" style={{ maxWidth: "76ch" }}>{pk.all_top4.rule}. {pk.all_top4.bets.toLocaleString()} picks, {pct(pk.all_top4.hit_rate, 1)} won.</p>
          <div className="scroll">
            <table>
              <thead><tr><th>Group</th><th className="num">Picks</th><th className="num">Won</th>
                <th className="num">Return, best price</th><th className="num">Return, average price</th></tr></thead>
              <tbody>
                {[...Object.entries(pk.by_league).map(([k, v]) => [SHORT[k] ?? k, v] as const),
                  ...Object.entries(pk.by_season).map(([k, v]) => [`Season ${k}`, v] as const),
                  ["All four leagues", pk.all_top4] as const].map(([name, v]) => (
                  <tr key={name} className={name === "All four leagues" ? "hl" : ""}>
                    <td>{name}</td><td className="num">{v.bets.toLocaleString()}</td><td className="num">{pct(v.hit_rate, 1)}</td>
                    <td className={`num ${v.best_price.roi >= 0 ? "pos" : "neg"}`}>{signedPct(v.best_price.roi)}</td>
                    <td className={`num ${v.average_price.roi >= 0 ? "pos" : "neg"}`}>{signedPct(v.average_price.roi)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">
            95% range for the overall return at best price: {signedPct(pk.all_top4.best_price.roi_95ci[0])} to {signedPct(pk.all_top4.best_price.roi_95ci[1])}.
            It includes zero, so the rule has not been shown to beat the market.
          </p>
        </>
      )}

      <div className="two">
        <div>
          <h3>Are the probabilities honest?</h3>
          <p className="small muted" style={{ marginTop: 0 }}>When the model says 60%, it should happen about 60% of the time. Points on the dashed line are perfectly calibrated.</p>
          <LineChart series={cal} diagonal yDomain={[0, 1]} yFormat={(v) => pct(v)}
                     xTicks={[0, 0.2, 0.4, 0.6, 0.8].map((x) => ({ x, label: pct(x) }))} />
        </div>
        <div>
          <h3>Gap to the bookmaker by league</h3>
          <p className="small muted" style={{ marginTop: 0 }}>Ranked probability score, FootballIQ minus bookmaker. Shorter is closer to the market.</p>
          {(() => {
            const rows = [...d.by_league].map((r) => ({ ...r, gap: r.rps_model - r.rps_bookmaker })).sort((a, b) => a.gap - b.gap);
            const maxGap = Math.max(...rows.map((r) => Math.abs(r.gap)));
            return rows.map((r) => (
              <div key={r.division} style={{ display: "grid", gridTemplateColumns: "170px 1fr 60px", gap: 8, alignItems: "center", fontSize: 14 }}
                   title={`FootballIQ ${r.rps_model.toFixed(4)} v bookmaker ${r.rps_bookmaker.toFixed(4)}, ${r.n.toLocaleString()} matches`}>
                <span style={{ fontWeight: TOP4.includes(r.division) ? 600 : 400 }}>{nameOf(r.division)}</span>
                <div className="bar" style={{ width: `${(Math.abs(r.gap) / maxGap) * 100}%`,
                                              background: TOP4.includes(r.division) ? "var(--home)" : "var(--draw)" }} />
                <span className="num muted">{r.gap >= 0 ? "+" : "−"}{Math.abs(r.gap).toFixed(4)}</span>
              </div>
            ));
          })()}
        </div>
      </div>

      <h3>All 38 leagues</h3>
      <ScoreTable rows={d.test_1x2} />
      <p className="small muted">
        Goals model: over 2.5 Brier {d.test_goals.over_2_5_brier.toFixed(4)} against {d.test_goals.over_2_5_base_rate_brier.toFixed(4)} for
        the base rate. Model trained {d.trained_at.slice(0, 10)} on results {d.data_range[0]} to {d.data_range[1]}.
      </p>
    </>
  );
}

export function Data() {
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const s = useAsync(() => api.status(), [tick]);
  const refresh = async () => {
    setBusy("Fetching new results…");
    try {
      const r = await api.refresh();
      setBusy(`Added ${r.added.toLocaleString()} matches. Results now run to ${r.data_through}.`);
      setTick((t) => t + 1);
    } catch (e) {
      setBusy(`Refresh failed: ${(e as Error).message}`);
    }
  };
  if (s.loading && !s.data) return <p className="loading">Loading…</p>;
  if (!s.data) return <p className="error">{s.error}</p>;
  const d = s.data;
  return (
    <>
      <h2>Data</h2>
      <p className="lede">
        Results come from football-data.co.uk and are checked every two hours. Ratings and form update as soon as a result
        arrives; the model itself is retrained after each round of games.
      </p>
      <div className="facts">
        <div><b>{d.data_through}</b><span>Latest result</span></div>
        <div><b>{d.model_trained_through}</b><span>Model trained through</span></div>
        <div><b>{d.matches.toLocaleString()}</b><span>Matches since 2000</span></div>
        <div><b>{d.active_teams}</b><span>Active clubs in {d.leagues} leagues</span></div>
      </div>
      <p><button className="btn" onClick={refresh} disabled={busy === "Fetching new results…"}>Check for new results</button>
        {busy && <span className="small muted" style={{ marginLeft: 12 }}>{busy}</span>}</p>
      <div className="scroll">
        <table>
          <thead><tr><th>League</th><th className="num">Matches</th><th>Latest result</th><th className="num">Days ago</th>
            <th className="num">Shot data</th><th className="num">Odds data</th></tr></thead>
          <tbody>
            {d.coverage.map((c) => (
              <tr key={c.league} className={TOP4.includes(c.league) ? "hl" : ""}>
                <td>{c.league_name}</td><td className="num">{c.matches.toLocaleString()}</td><td>{c.last_match}</td>
                <td className="num">{c.days_since}</td><td className="num">{pct(c.shots_pct)}</td><td className="num">{pct(c.odds_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
