import { useEffect, useState } from "react";
import { Outcome, Prediction, SHORT, Team, api, pct, signedPct } from "../api";
import { Form, LineChart, ScoreGrid, Tug, useAsync } from "../components";

export interface MatchSel { home: string; away: string; homeLeague: string; awayLeague: string }

function TeamPicker({ side, league, team, onLeague, onTeam, leagues }: {
  side: string; league: string; team: string; leagues: { code: string; name: string }[];
  onLeague: (c: string) => void; onTeam: (t: string) => void;
}) {
  const teams = useAsync<Team[]>(() => api.teams(league), [league]);
  useEffect(() => {  // keep a valid team selected when the league changes
    if (teams.data && !teams.data.some((t) => t.team === team) && teams.data.length) onTeam(teams.data[0].team);
  }, [teams.data]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div>
      <div className="picker">
        <div>
          <label className="f" htmlFor={`${side}-lg`}>{side} league</label>
          <select id={`${side}-lg`} value={league} onChange={(e) => onLeague(e.target.value)}>
            {leagues.map((l) => <option key={l.code} value={l.code}>{SHORT[l.code] ?? l.name}</option>)}
          </select>
        </div>
        <div>
          <label className="f" htmlFor={`${side}-team`}>{side} team</label>
          <select id={`${side}-team`} value={team} onChange={(e) => onTeam(e.target.value)}>
            {teams.data?.map((t) => <option key={t.team} value={t.team}>{t.team}</option>)}
          </select>
        </div>
      </div>
    </div>
  );
}

function EloChart({ home, away }: { home: string; away: string }) {
  const h = useAsync(() => api.eloHistory(home), [home]);
  const a = useAsync(() => api.eloHistory(away), [away]);
  if (!h.data || !a.data) return <p className="loading">Loading ratings…</p>;
  const toPts = (rows: { date: string; elo: number }[]) =>
    rows.map((r) => ({ x: Date.parse(r.date), y: r.elo, label: `${r.elo.toFixed(0)} on ${r.date}` }));
  const all = [...h.data, ...a.data].map((r) => Date.parse(r.date));
  const years = [...new Set(h.data.concat(a.data).map((r) => r.date.slice(0, 4)))];
  return (
    <LineChart
      series={[{ name: home, color: "var(--home)", points: toPts(h.data) },
               { name: away, color: "var(--away)", points: toPts(a.data) }]}
      xTicks={years.map((y) => ({ x: Date.parse(`${y}-01-01`), label: y })).filter((t) => t.x >= Math.min(...all))}
    />
  );
}

export default function Match({ sel, setSel, leagues }: {
  sel: MatchSel; setSel: (s: MatchSel) => void; leagues: { code: string; name: string }[];
}) {
  const [oddsText, setOddsText] = useState({ home: "", draw: "", away: "" });
  const [llm, setLlm] = useState(false);
  const odds = Object.values(oddsText).every((v) => Number(v) > 1)
    ? { home: Number(oddsText.home), draw: Number(oddsText.draw), away: Number(oddsText.away) } : undefined;
  const ready = sel.home && sel.away && sel.home !== sel.away;
  const pred = useAsync<Prediction | null>(
    () => (ready ? api.predict({ home_team: sel.home, away_team: sel.away, odds, llm }) : Promise.resolve(null)),
    [sel.home, sel.away, JSON.stringify(odds), llm]);
  const r = pred.data;

  return (
    <>
      <h2>Match analysis</h2>
      <div className="pickers">
        <TeamPicker side="Home" league={sel.homeLeague} team={sel.home} leagues={leagues}
                    onLeague={(c) => setSel({ ...sel, homeLeague: c })} onTeam={(t) => setSel({ ...sel, home: t })} />
        <TeamPicker side="Away" league={sel.awayLeague} team={sel.away} leagues={leagues}
                    onLeague={(c) => setSel({ ...sel, awayLeague: c })} onTeam={(t) => setSel({ ...sel, away: t })} />
      </div>
      {sel.home === sel.away && <p className="warn">Choose two different teams.</p>}
      {pred.error && <p className="error">{pred.error}</p>}
      {pred.loading && !r && <p className="loading">Running the model…</p>}

      {r && (
        <div style={{ opacity: pred.loading ? 0.5 : 1 }}>
          {r.warnings.map((w) => <p key={w} className="warn">{w}</p>)}
          <div className="scoreline" aria-label="Expected goals">
            <span className="side">{r.fixture.home_team}</span>
            <span className="xg">{r.expected_goals.home.toFixed(1)}–{r.expected_goals.away.toFixed(1)}</span>
            <span className="side">{r.fixture.away_team}</span>
          </div>
          <Tug big p={r.probabilities} names={[r.fixture.home_team, r.fixture.away_team]} />
          <p className="small muted">Expected goals in the middle; bar shows win, draw and loss chances. Results through {r.data_through}.</p>

          <div className="facts">
            <div><b>{r.predicted_outcome}</b><span>{r.confidence} confidence</span></div>
            <div><b>{pct(r.goal_markets.over_2_5)}</b><span>Over 2.5 goals</span></div>
            <div><b>{pct(r.goal_markets.btts)}</b><span>Both teams score</span></div>
            <div><b>{r.fair_odds.home.toFixed(2)} / {r.fair_odds.draw.toFixed(2)} / {r.fair_odds.away.toFixed(2)}</b><span>Fair odds, no margin</span></div>
            <div><b>{r.elo.home.toFixed(0)} v {r.elo.away.toFixed(0)}</b><span>Elo rating</span></div>
          </div>

          <div className="two">
            <div>
              <h3>Likely scores</h3>
              <ScoreGrid m={r.score_matrix} home={r.fixture.home_team} away={r.fixture.away_team} />
              <p className="small">Most likely: {r.goal_markets.top_scores.slice(0, 4).map((s) => `${s.score} (${pct(s.prob)})`).join(", ")}</p>
            </div>
            <div>
              <h3>Form</h3>
              {([["home_overall", `${r.fixture.home_team}, all games`], ["home_at_home", `${r.fixture.home_team}, at home`],
                 ["away_overall", `${r.fixture.away_team}, all games`], ["away_away", `${r.fixture.away_team}, away`]] as const)
                .map(([k, label]) => (
                  <div key={k} className="form-row"><span className="small">{label}</span><Form rows={r.form[k]} /></div>
                ))}
              <h3>Head to head</h3>
              <p className="small" style={{ margin: "0 0 6px" }}>
                {r.head_to_head.played} meetings: {r.fixture.home_team} {r.head_to_head.home_team_wins}, draws {r.head_to_head.draws},
                {" "}{r.fixture.away_team} {r.head_to_head.away_team_wins}
              </p>
              {[...r.head_to_head.recent].reverse().map((m) => (
                <div key={m.date + m.fixture} className="small muted">{m.date} &nbsp;{m.fixture}</div>
              ))}
            </div>
          </div>

          <h3>Elo over the last three years</h3>
          <div style={{ maxWidth: 760 }}><EloChart home={r.fixture.home_team} away={r.fixture.away_team} /></div>

          <h3>Check a price</h3>
          <p className="small muted" style={{ marginTop: 0 }}>Enter decimal odds from your bookmaker to see how they compare with the model.</p>
          <div className="pickers" style={{ gridTemplateColumns: "repeat(3, minmax(0, 160px))" }}>
            {(["home", "draw", "away"] as Outcome[]).map((o) => (
              <div key={o}>
                <label className="f" htmlFor={`odds-${o}`}>{o === "home" ? r.fixture.home_team : o === "away" ? r.fixture.away_team : "Draw"}</label>
                <input id={`odds-${o}`} type="number" min="1.01" step="0.01" inputMode="decimal" value={oddsText[o]}
                       onChange={(e) => setOddsText({ ...oddsText, [o]: e.target.value })} />
              </div>
            ))}
          </div>
          {r.market && (
            <div className="scroll">
              <table>
                <thead><tr><th>Result</th><th className="num">Odds</th><th className="num">Market</th>
                  <th className="num">FootballIQ</th><th className="num">Edge</th><th className="num">¼-Kelly stake</th></tr></thead>
                <tbody>
                  {r.market.value.map((v) => (
                    <tr key={v.outcome}>
                      <td>{v.outcome === "home" ? r.fixture.home_team : v.outcome === "away" ? r.fixture.away_team : "Draw"}</td>
                      <td className="num">{v.odds.toFixed(2)}</td><td className="num">{pct(r.market!.implied[v.outcome], 1)}</td>
                      <td className="num">{pct(v.model_prob, 1)}</td>
                      <td className={`num ${v.edge >= 0 ? "pos" : "neg"}`}>{signedPct(v.edge)}</td>
                      <td className="num">{pct(v.stake, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="small muted">Edge is the model's expected return at these odds. Betting every positive edge lost money in the backtest, so treat it as a second opinion.</p>
            </div>
          )}

          <h3>Analyst briefing</h3>
          {!r.llm_report && (
            <button className="btn ghost" onClick={() => setLlm(true)} disabled={llm}>Write a briefing with Claude</button>
          )}
          {r.llm_report?.error && <p className="muted">{r.llm_report.error}</p>}
          {r.llm_report && !r.llm_report.error && (
            <div style={{ maxWidth: "72ch" }}>
              <p style={{ font: "700 24px/1.2 var(--display)", margin: "0 0 8px" }}>{r.llm_report.headline}</p>
              <p>{r.llm_report.summary}</p>
              <p className="small"><strong>Why:</strong> {r.llm_report.key_factors.join(" ")}</p>
              <p className="small"><strong>Risks:</strong> {r.llm_report.risk_flags.join(" ")}</p>
              <p className="small muted">{r.llm_report.market_angle} Written by {r.llm_report.model} from the numbers above only.</p>
            </div>
          )}
        </div>
      )}
    </>
  );
}
