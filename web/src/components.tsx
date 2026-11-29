import { useEffect, useState } from "react";
import { FormRow, Triple, pct } from "./api";

/** Home / draw / away as one bar; widths are the probabilities. */
export function Tug({ p, big, names }: { p: Triple; big?: boolean; names?: [string, string] }) {
  const label = `${names?.[0] ?? "Home"} ${pct(p.home)}, draw ${pct(p.draw)}, ${names?.[1] ?? "away"} ${pct(p.away)}`;
  return (
    <div className={`tug${big ? " big" : ""}`} role="img" aria-label={label} title={label}>
      <span className="h" style={{ width: `${p.home * 100}%` }}>{big && `${names?.[0]} ${pct(p.home)}`}</span>
      <span className="d" style={{ width: `${p.draw * 100}%` }}>{big && `Draw ${pct(p.draw)}`}</span>
      <span className="a" style={{ width: `${p.away * 100}%` }}>{big && `${pct(p.away)} ${names?.[1]}`}</span>
    </div>
  );
}

export function Form({ rows }: { rows: FormRow[] }) {
  if (!rows.length) return <span className="muted small">No matches</span>;
  return (
    <span className="form">
      {rows.map((r) => (
        <span key={r.date + r.opponent} className={`chip ${r.result}`}
              title={`${r.score} v ${r.opponent} (${r.venue === "H" ? "home" : "away"}, ${r.date})`}>
          {r.result}
        </span>
      ))}
    </span>
  );
}

/** 6x6 scoreline probabilities, sequential blue; text flips to white on dark cells. */
export function ScoreGrid({ m, home, away }: { m: number[][]; home: string; away: string }) {
  const max = Math.max(...m.flat());
  return (
    <div>
      <div className="small muted" style={{ marginLeft: 30 }}>{away} goals →</div>
      <div className="grid6" role="table" aria-label={`Scoreline probabilities, ${home} goals by row`}>
        <div />
        {m[0].map((_, j) => <div key={j} className="axis">{j}</div>)}
        {m.map((row, i) => [
          <div key={`r${i}`} className="axis">{i}</div>,
          ...row.map((v, j) => {
            const t = v / max;
            const light = 92 - t * 52; // lightness 92% → 40% along one blue hue
            return (
              <div key={`${i}-${j}`} className="cell" role="cell"
                   title={`${home} ${i}–${j} ${away}: ${(v * 100).toFixed(1)}%`}
                   style={{ background: `hsl(212 70% ${light}%)`, color: light < 62 ? "#fff" : "var(--ink)" }}>
                {(v * 100).toFixed(1)}
              </div>
            );
          }),
        ])}
      </div>
      <div className="small muted" style={{ marginTop: 4 }}>Rows: {home} goals. Values in %.</div>
    </div>
  );
}

interface Series { name: string; color: string; points: { x: number; y: number; label: string }[] }

/** Minimal line chart with a hover crosshair. x and y are numbers; labels drive the tooltip. */
export function LineChart({ series, height = 260, yFormat = (v: number) => v.toFixed(0),
                            xTicks, yDomain, diagonal }: {
  series: Series[]; height?: number; yFormat?: (v: number) => string;
  xTicks?: { x: number; label: string }[]; yDomain?: [number, number]; diagonal?: boolean;
}) {
  const W = 640, H = height, L = 48, R = 12, T = 10, B = 26;
  const all = series.flatMap((s) => s.points);
  const [hover, setHover] = useState<number | null>(null);
  if (!all.length) return <p className="muted">No data</p>;
  const xs = all.map((p) => p.x), ys = all.map((p) => p.y);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const [y0, y1] = yDomain ?? [Math.min(...ys), Math.max(...ys)];
  const pad = yDomain ? 0 : (y1 - y0) * 0.08 || 1;
  const sx = (x: number) => L + ((x - x0) / (x1 - x0 || 1)) * (W - L - R);
  const sy = (y: number) => T + (1 - (y - (y0 - pad)) / (y1 - y0 + 2 * pad)) * (H - T - B);
  const yTicks = Array.from({ length: 5 }, (_, i) => y0 - pad + ((y1 - y0 + 2 * pad) * i) / 4);
  const hx = hover == null ? null : hover;
  const nearest = hx == null ? [] : series.map((s) => s.points.reduce((a, b) => (Math.abs(b.x - hx) < Math.abs(a.x - hx) ? b : a)));

  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img"
           aria-label={series.map((s) => s.name).join(" and ")}
           onMouseMove={(e) => {
             const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
             const px = ((e.clientX - r.left) / r.width) * W;
             setHover(x0 + ((px - L) / (W - L - R)) * (x1 - x0));
           }}
           onMouseLeave={() => setHover(null)}>
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={sy(t)} y2={sy(t)} stroke="var(--rule)" />
            <text x={L - 6} y={sy(t) + 4} textAnchor="end">{yFormat(t)}</text>
          </g>
        ))}
        {xTicks?.map((t) => <text key={t.label} x={sx(t.x)} y={H - 6} textAnchor="middle">{t.label}</text>)}
        {diagonal && <line x1={sx(y0)} y1={sy(y0)} x2={sx(y1)} y2={sy(y1)} stroke="var(--ink-3)" strokeDasharray="3 4" />}
        {series.map((s) => (
          <g key={s.name}>
            <polyline fill="none" stroke={s.color} strokeWidth={2}
                      points={s.points.map((p) => `${sx(p.x)},${sy(p.y)}`).join(" ")} />
            {s.points.length < 20 && s.points.map((p) => (
              <circle key={p.x} cx={sx(p.x)} cy={sy(p.y)} r={4} fill={s.color} stroke="#fff" strokeWidth={2} />
            ))}
          </g>
        ))}
        {hx != null && nearest.length > 0 && (
          <line x1={sx(nearest[0].x)} x2={sx(nearest[0].x)} y1={T} y2={H - B} stroke="var(--ink-3)" />
        )}
      </svg>
      {hx != null && nearest.length > 0 && (
        <div className="tip" style={{ left: `${(sx(nearest[0].x) / W) * 100}%`, top: `${(sy(nearest[0].y) / H) * 100}%` }}>
          {nearest.map((p, i) => <div key={i}>{series[i].name}: {p.label}</div>)}
        </div>
      )}
      <div className="legend">
        {series.map((s) => <span key={s.name}><i style={{ background: s.color }} />{s.name}</span>)}
      </div>
    </div>
  );
}

/** Run an async loader whenever deps change; ignores results from stale calls. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true });
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true, error: undefined }));
    fn().then((data) => live && setState({ data, loading: false }))
        .catch((e: Error) => live && setState({ error: e.message, loading: false }));
    return () => { live = false; };
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return state;
}
