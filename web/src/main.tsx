import "@fontsource/barlow/400.css";
import "@fontsource/barlow/500.css";
import "@fontsource/barlow/600.css";
import "@fontsource/barlow-condensed/600.css";
import "@fontsource/barlow-condensed/700.css";
import "./styles.css";

import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api } from "./api";
import { useAsync } from "./components";
import Match, { MatchSel } from "./pages/Match";
import { Data, Record, Table } from "./pages/Other";
import Picks from "./pages/Picks";

const PAGES = [
  ["match", "Match analysis"], ["picks", "Picks"], ["table", "Power rankings"],
  ["record", "Track record"], ["data", "Data"],
] as const;
type Page = (typeof PAGES)[number][0];

const fromHash = (): Page => {
  const h = location.hash.replace("#/", "") as Page;
  return PAGES.some(([k]) => k === h) ? h : "match";
};

function App() {
  const [page, setPage] = useState<Page>(fromHash);
  const [sel, setSel] = useState<MatchSel>({ home: "Arsenal", away: "Chelsea", homeLeague: "E0", awayLeague: "E0" });
  const leagues = useAsync(() => api.leagues(), []);

  useEffect(() => {
    const on = () => setPage(fromHash());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  const go = (p: Page) => { location.hash = `#/${p}`; setPage(p); scrollTo(0, 0); };

  return (
    <>
      <header className="masthead">
        <div className="masthead-inner">
          <div className="brand">
            <h1>FootballIQ</h1>
            <p>Premier League, Serie A, La Liga and Ligue 1 forecasts from every result since 2000</p>
          </div>
          <nav className="nav" aria-label="Sections">
            {PAGES.map(([k, label]) => (
              <button key={k} aria-current={page === k ? "page" : undefined} onClick={() => go(k)}>{label}</button>
            ))}
          </nav>
        </div>
      </header>
      <main>
        {page === "picks" && (
          <Picks open={(home, away, league) => { setSel({ home, away, homeLeague: league, awayLeague: league }); go("match"); }} />
        )}
        {page === "match" && <Match sel={sel} setSel={setSel} leagues={leagues.data ?? []} />}
        {page === "table" && <Table leagues={leagues.data ?? []} />}
        {page === "record" && <Record leagues={leagues.data ?? []} />}
        {page === "data" && <Data />}
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
