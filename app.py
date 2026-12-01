"""
app.py — FootballIQ Streamlit dashboard
Run with:  streamlit run app.py
"""

import json
import logging
from datetime import date, datetime
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import bets, data_update, leagues, llm_analyst, schedule
from src.leagues import TOP4
from src.predict import active_teams, build_state, elo_history, load_bundle, run_prediction

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "models" / "metrics.json"
AUDIT = ROOT / "reports" / "data_audit.json"
STALE_AFTER_DAYS = 1  # football-data.co.uk posts results the day after a match
logging.basicConfig(level=logging.INFO)

# Floodlit night: a deep green-slate stadium around a lit, striped pitch. Condensed programme type and
# referee-yellow (picks only) as in the React app. Home/away/draw are the pair validated for a dark surface.
HOME, AWAY, DRAW = "#338ced", "#e76624", "#9c9c9c"
SURFACE, TEXT, MUTED, GRID = "#14201b", "#eef3ef", "#b4c1ba", "#2a3b33"
SEQ = [[0, "#1b2a24"], [1, "#4fd08c"]]  # scoreline grid: one hue, dark to floodlit green

league_name = leagues.name

st.set_page_config(page_title="FootballIQ: match forecasts", page_icon="⚽", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600&family=Barlow+Condensed:wght@600;700&display=swap');
:root { --pitch:#3fbf7f; --paper:#14201b; --surface:#1b2a24; --rule:#2c3d35; --ink:#eef3ef; --ink-2:#b4c1ba;
        --ink-3:#8c9a93; --card:#f2c230; --home:#338ced; --away:#e76624; --draw:#9c9c9c; --win:#1f7a3d;
        --loss:#b8322a; --display:"Barlow Condensed","Arial Narrow",sans-serif; --body:"Barlow",system-ui,sans-serif; }
.stApp { background: var(--paper); color: var(--ink); font-variant-numeric: tabular-nums; }
.stApp p, .stApp li, .stApp label, .stApp input, .stMarkdown, .stCaption { font-family: var(--body); }
#MainMenu, footer { visibility: hidden; }
.block-container { padding-top: 3.2rem; max-width: 1180px; }

/* masthead: wordmark and a referee's card; the pitch is kept for the match itself */
.masthead { display: flex; align-items: baseline; gap: 18px; flex-wrap: wrap; padding: 4px 0 14px;
            border-bottom: 4px solid var(--pitch); margin-bottom: 4px; }
.masthead h1 { font: 700 52px/1 var(--display); margin: 0; padding: 0; color: var(--ink); letter-spacing: -.5px;
               display: flex; align-items: center; gap: 12px; }
.masthead h1::before { content: ""; width: 20px; height: 28px; background: var(--card); border-radius: 2px;
                       transform: rotate(-8deg); box-shadow: 1px 2px 0 rgba(0,0,0,.45); }
.masthead p { margin: 0; color: var(--ink-2); font-size: 16px; max-width: 60ch; }

/* tabs read like the programme's contents */
.stTabs [data-baseweb="tab"] p { font: 600 21px/1 var(--display); }
.stTabs [aria-selected="true"] p { color: var(--pitch); }
.stTabs [data-baseweb="tab-highlight"] { background: var(--pitch); height: 3px; }

.label { font: 700 22px/1.2 var(--display); color: var(--ink); margin: 1.4rem 0 .45rem; }
.sub { font-size: 14px; color: var(--ink-2); }
.nowrap { white-space: nowrap; }
.card { background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: 14px 18px; margin-bottom: 12px; }
.card.pick { border-left: 6px solid var(--card); background: linear-gradient(90deg, rgba(242,194,48,.13), var(--surface) 45%); }
.pill { display: inline-block; padding: 2px 10px; border-radius: 3px; font-size: 14px; font-weight: 500;
        background: var(--surface); color: var(--ink); }

/* the match: the forecast on a mown pitch, in the largest type on the page */
.match { position: relative; overflow: hidden; color: #fff; border-radius: 8px; padding: 22px 30px 20px; margin: 12px 0 6px;
  background: repeating-linear-gradient(90deg, #17603d 0 9.09%, #1b6c45 9.09% 18.18%);
  box-shadow: 0 0 0 1px rgba(255,255,255,.06), 0 18px 60px -20px rgba(79,208,140,.35); }
.chalk i { position: absolute; border: 2px solid rgba(255,255,255,.2); pointer-events: none; }
.chalk .half { left: 50%; top: -2px; bottom: -2px; width: 0; border-width: 0 0 0 2px; }
.chalk .circle { left: 50%; top: 50%; width: 150px; height: 150px; margin: -75px 0 0 -75px; border-radius: 50%; }
.chalk .box { top: 22%; bottom: 22%; width: 11%; }
.chalk .l { left: -2px; border-left: 0; } .chalk .r { right: -2px; border-right: 0; }
.match > div:not(.chalk) { position: relative; }
.match .meta { font-size: 15px; color: rgba(255,255,255,.75); text-align: center; }
.match .teams { display: grid; grid-template-columns: 1fr auto 1fr; align-items: baseline; gap: 18px; margin: 4px 0 16px; }
.match .t { font: 700 clamp(34px, 5.2vw, 60px)/1 var(--display); letter-spacing: -.5px; }
.match .t.away { text-align: right; } .match .vs { font: 600 22px/1 var(--display); color: rgba(255,255,255,.6); }
.match .nums { display: grid; grid-template-columns: 1fr 1fr 1fr; align-items: end; }
.match .nums > div:nth-child(2) { text-align: center; } .match .nums > div:nth-child(3) { text-align: right; }
.match .k { font-size: 14px; color: rgba(255,255,255,.78); display: inline-flex; align-items: center; gap: 7px; }
.match .pct { font: 700 clamp(44px, 6vw, 76px)/1 var(--display); }
.sw { width: 11px; height: 11px; border-radius: 2px; display: inline-block; }
.tug { display: flex; height: 12px; gap: 3px; border-radius: 2px; overflow: hidden; margin: 10px 0 12px; }
.tug span { display: block; }
.verdict { font-size: 15px; color: rgba(255,255,255,.85); }
.verdict b { color: #fff; }

/* figures strip: ruled columns instead of a row of cards */
.strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); border-top: 1px solid var(--rule);
         border-bottom: 1px solid var(--rule); margin: 14px 0 4px; }
.strip > div { padding: 12px 16px 12px 0; }
.strip > div + div { border-left: 1px solid var(--rule); padding-left: 16px; }
.strip .k { font-size: 14px; color: var(--ink-2); }
.strip .v { font: 700 30px/1.15 var(--display); color: var(--ink); }
.strip .s { font-size: 13px; color: var(--ink-3); }

.form-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 6px 0;
            border-bottom: 1px solid var(--rule); }
.form-row:last-child { border-bottom: none; }
.badge { display: inline-block; width: 24px; height: 24px; border-radius: 3px; text-align: center;
         font: 700 14px/24px var(--display); margin-left: 3px; }
.W { background: var(--win); color: #fff; } .D { background: #3a4c44; color: var(--ink); } .L { background: var(--loss); color: #fff; }
@media (max-width: 640px) { .masthead h1 { font-size: 40px; } .match { padding: 18px 16px; } .chalk .box { display: none; } }
</style>""", unsafe_allow_html=True)


# ── Data ──────────────────────────────────────────────────────────────────────

@st.cache_resource(ttl=2 * 3600, show_spinner="Loading match data and replaying Elo for 250k matches …")
def get_state():
    """Local data, topped up from football-data.co.uk when it is more than STALE_AFTER_DAYS old."""
    raw = data_update.load_all()
    info = {"loaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "added": 0, "online": None}
    if (pd.Timestamp(date.today()) - raw.MatchDate.max()).days > STALE_AFTER_DAYS:
        try:
            raw, info["added"] = data_update.refresh(raw)
            info["online"] = True
        except Exception as exc:  # offline or source down: keep local data
            logging.warning(f"live refresh failed: {exc}")
            info["online"] = False
    return build_state(raw), info


@st.cache_data(show_spinner=False)
def read_json(path: Path, mtime: float):
    return json.loads(path.read_text())


def load_json(path: Path):
    return read_json(path, path.stat().st_mtime) if path.exists() else None


# ── Chart helpers ─────────────────────────────────────────────────────────────

def base_layout(fig: go.Figure, height: int, **kw) -> go.Figure:
    kw.setdefault("margin", dict(l=10, r=10, t=30, b=10))
    fig.update_layout(height=height, paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
                      font=dict(color=TEXT, size=13, family="Barlow, system-ui, sans-serif"), **kw)
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    return fig


# brighter steps of the home/away/draw hues for the dark pitch panel
ON_PITCH = {"home": "#8cc4ff", "draw": "#d5dcd8", "away": "#ffad75"}


def scoreboard(p: dict, home: str, away: str, meta: str, verdict: str) -> str:
    """The fixture on a mown pitch: teams, 1X2 chances and a home | draw | away bar."""
    nums = "".join(f"<div><div class='k'><span class='sw' style='background:{ON_PITCH[k]}'></span>{escape(n)}</div>"
                   f"<div class='pct'>{p[k]:.0%}</div></div>"
                   for k, n in (("home", f"{home} win"), ("draw", "Draw"), ("away", f"{away} win")))
    bar = "".join(f"<span style='flex:{p[k]:.4f};background:{ON_PITCH[k]}'></span>" for k in ("home", "draw", "away"))
    label = f"{home} {p['home']:.0%}, draw {p['draw']:.0%}, {away} {p['away']:.0%}"
    return (f"<div class='match'><div class='chalk'><i class='half'></i><i class='circle'></i><i class='box l'></i>"
            f"<i class='box r'></i></div><div class='meta'>{escape(meta)}</div>"
            f"<div class='teams'><div class='t'>{escape(home)}</div><div class='vs'>v</div><div class='t away'>{escape(away)}</div></div>"
            f"<div class='nums'>{nums}</div><div class='tug' role='img' aria-label='{escape(label)}'>{bar}</div>"
            f"<div class='verdict'>{verdict}</div></div>")


def score_heatmap(M: list, home: str, away: str) -> go.Figure:
    M = np.array(M) * 100
    fig = go.Figure(go.Heatmap(
        z=M, x=[str(i) for i in range(M.shape[1])], y=[str(i) for i in range(M.shape[0])],
        colorscale=SEQ, showscale=False, xgap=2, ygap=2,
        hovertemplate=f"{home} %{{y}} – %{{x}} {away}: %{{z:.1f}}%<extra></extra>"))
    bright = M.max() * 0.5  # cells above this are bright enough for dark text
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            fig.add_annotation(x=str(j), y=str(i), text=f"{M[i, j]:.1f}%", showarrow=False,
                               font=dict(size=11, color="#0d1a14" if M[i, j] > bright else TEXT))
    base_layout(fig, 330)
    fig.update_xaxes(title=f"{away} goals", side="top", dtick=1)
    fig.update_yaxes(title=f"{home} goals", autorange="reversed", dtick=1)
    return fig


def elo_chart(state, home: str, away: str) -> go.Figure:
    fig = go.Figure()
    since = state.data_end - pd.Timedelta(days=3 * 365)
    for team, colour in ((home, HOME), (away, AWAY)):
        h = elo_history(state, team)
        h = h[h.index >= since]
        fig.add_scatter(x=h.index, y=h.values, mode="lines", name=team, line=dict(color=colour, width=2),
                        hovertemplate=f"{team}<br>%{{x|%d %b %Y}}: %{{y:.0f}}<extra></extra>")
    base_layout(fig, 300, hovermode="x unified", legend=dict(orientation="h", y=1.12, x=0))
    fig.update_yaxes(title="Elo")
    return fig


def form_html(rows: list) -> str:
    if not rows:
        return "<span class='sub'>no matches</span>"
    return "<span class='nowrap'>" + "".join(f"<span class='badge {r['result']}' title='{escape(r['score'])} v {escape(r['opponent'])} "
                   f"({r['venue']}, {r['date']})'>{r['result']}</span>" for r in rows) + "</span>"


def strip(items: list[tuple[str, str, str]]) -> str:
    """Key figures in ruled columns: (label, value, note)."""
    return "<div class='strip'>" + "".join(f"<div><div class='k'>{k}</div><div class='v'>{v}</div><div class='s'>{n}</div></div>"
                                           for k, v, n in items) + "</div>"


# ── Tabs ──────────────────────────────────────────────────────────────────────

def team_picker(teams: pd.DataFrame, side: str, default_league: str, default_team: str | None, key: str):
    codes = leagues.order(teams.Division.unique())
    lg = st.selectbox(f"{side} league", codes, index=codes.index(default_league) if default_league in codes else 0,
                      format_func=league_name, key=f"{key}_lg")
    names = teams[teams.Division == lg].sort_values("Rating", ascending=False).index.tolist()
    idx = names.index(default_team) if default_team in names else (0 if side == "Home" else min(1, len(names) - 1))
    return st.selectbox(f"{side} team", names, index=idx, key=f"{key}_team")


@st.cache_data(ttl=3600, show_spinner=False)
def get_fixtures(day: str):
    """Upcoming fixtures with current odds; refetched hourly (day keeps the cache honest across midnight)."""
    try:
        return bets.fetch_fixtures(), None
    except Exception as exc:
        return pd.DataFrame(), str(exc)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def get_schedule(day: str) -> pd.DataFrame:
    """Season schedule for the top-4 leagues plus next-round fixtures for every league."""
    sched = schedule.fetch(date.fromisoformat(day))
    fx, _ = get_fixtures(day)
    if not fx.empty:
        sched = pd.concat([sched, fx[["Division", "MatchDate", "HomeTeam", "AwayTeam"]]], ignore_index=True)
    return sched


def match_date_picker(home: str, away: str) -> date:
    """Fills in the date of the next scheduled meeting; any other date is one click away."""
    other = "Another date"
    dates = schedule.meetings(get_schedule(str(date.today())), home, away)
    if not dates:
        d = st.date_input("Match date", date.today())
        st.caption(f"No scheduled league match {home} v {away} found, so pick the date.")
        return d
    choice = st.selectbox("Match date", [*dates, other], key=f"md_{home}_{away}",
                          format_func=lambda d: d if d == other else d.strftime("%a %d %b %Y"))
    return st.date_input("Pick a date", date.today()) if choice == other else choice

def pick_record_html(rec: dict) -> str:
    bp, ap = rec["best_price"], rec["average_price"]
    return strip([
        ("Picks", f"{rec['bets']:,}", "outcomes that met the rule"),
        ("Won", f"{rec['hit_rate']:.1%}", "of those picks"),
        ("Return at best price", f"{bp['roi']:+.1%}", f"95% range {bp['roi_95ci'][0]:+.1%} to {bp['roi_95ci'][1]:+.1%}"),
        ("Return at average price", f"{ap['roi']:+.1%}", f"95% range {ap['roi_95ci'][0]:+.1%} to {ap['roi_95ci'][1]:+.1%}"),
    ])


def bets_tab(state):
    fixtures, err = get_fixtures(str(date.today()))
    if err:
        st.warning(f"Could not load fixtures from football-data.co.uk: {err}")
        return
    options = leagues.order(fixtures.Division.unique())
    chosen = st.multiselect("Leagues", options, default=[lg for lg in TOP4 if lg in options],
                            format_func=league_name)  # a top-4 league can be missing between rounds
    b = bets.board(fixtures, state, leagues=chosen)
    if b.empty:
        st.info("No upcoming fixtures with odds for these leagues yet. football-data.co.uk posts the next "
                "round a few days before kick-off.")
        return
    m = load_json(METRICS) or {}
    rec = m.get("picks_backtest_top4", {}).get("all_top4")

    picks = b[b.pick].sort_values("market_prob", ascending=False)
    n_fix = b[["home", "away"]].drop_duplicates().shape[0]
    st.markdown(f"<div class='label'>{len(picks)} high-confidence picks from {n_fix} upcoming fixtures</div>",
                unsafe_allow_html=True)
    st.caption(f"A pick is an outcome that both the betting market (at least {bets.MARKET_MIN:.0%}, margin removed) "
               f"and FootballIQ (at least {bets.MODEL_MIN:.0%}) rate as a strong favourite.")
    if rec:
        st.markdown(f"<div class='card'><div class='sub'>How this rule did in the top-4 leagues, "
                    f"{m['split']['test']['from']} to {m['split']['test']['to']}</div>{pick_record_html(rec)}</div>",
                    unsafe_allow_html=True)
    if picks.empty:
        st.info("No outcome meets the pick rule this round.")
    for r in picks.itertuples():
        win = "" if r.outcome == "draw" else " to win"
        st.markdown(f"""<div class='card pick'>
        <div class='sub'>{league_name(r.league)}, {r.date:%a %d %b} {r.time or ''}</div>
        <div style='display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap'>
          <div><span style='font:700 24px/1.1 var(--display)'>{escape(r.selection)}{win}</span>
               <span class='sub'>&nbsp; {escape(r.home)} v {escape(r.away)}</span></div>
          <div class='nowrap'><span class='pill'>Model {r.model_prob:.0%}</span> <span class='pill'>Market {r.market_prob:.0%}</span>
               <span class='pill'>Best odds {r.best_odds:.2f}</span> <span class='pill'>Fair {1 / r.model_prob:.2f}</span></div>
        </div></div>""", unsafe_allow_html=True)
    st.caption("Picks are favourites: returns per bet are small and losing runs happen. In the backtest the rule "
               "only made money at the best available price, and even then the result was not statistically "
               "significant. Analysis, not financial advice; bet only what you can afford to lose.")

    st.markdown("<div class='label' style='margin-top:1rem'>All upcoming fixtures</div>", unsafe_allow_html=True)
    g = b.pivot_table(index=["league", "date", "home", "away", "xg_home", "xg_away", "over_2_5", "btts"],
                      columns="outcome", values=["model_prob", "market_prob"]).reset_index()
    g.columns = [" ".join(c).strip() for c in g.columns]
    table = pd.DataFrame({
        "League": g["league"].map(league_name), "Date": g["date"].dt.date, "Fixture": g["home"] + " v " + g["away"],
        "Home (model)": g["model_prob home"], "Draw (model)": g["model_prob draw"], "Away (model)": g["model_prob away"],
        "Home (market)": g["market_prob home"], "Draw (market)": g["market_prob draw"],
        "Away (market)": g["market_prob away"],
        "xG": g["xg_home"].map("{:.1f}".format) + " – " + g["xg_away"].map("{:.1f}".format),
        "Over 2.5": g["over_2_5"], "BTTS": g["btts"]}).sort_values(["Date", "League"])
    pct = st.column_config.NumberColumn(format="percent")
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={c: pct for c in table.columns if "(" in c or c in ("Over 2.5", "BTTS")})


def fixture_odds(home, away, match_date) -> dict:
    """Average market odds for this fixture from football-data's upcoming fixtures, if listed."""
    fx, _ = get_fixtures(str(date.today()))
    if fx.empty:
        return {}
    m = fx[(fx.HomeTeam == home) & (fx.AwayTeam == away) & (fx.MatchDate.dt.date == pd.Timestamp(match_date).date())]
    if m.empty:
        return {}
    return {k: float(m.iloc[0][f"avg_{k}"]) for k in ("home", "draw", "away") if pd.notna(m.iloc[0].get(f"avg_{k}"))}


def predictor_tab(state):
    teams = active_teams(state)
    c1, c2, c3 = st.columns([1, 1, 0.7])
    with c1:
        home = team_picker(teams, "Home", "E0", "Arsenal", "h")
    with c2:
        away = team_picker(teams, "Away", st.session_state.get("h_lg", "E0"), "Chelsea", "a")
    with c3:
        match_date = match_date_picker(home, away)
    known = fixture_odds(home, away, match_date)
    label = ("Bookmaker odds: market average filled in from football-data.co.uk" if len(known) == 3
             else "Bookmaker odds (optional): unlocks value analysis and the market check")
    with st.expander(label):
        o1, o2, o3 = st.columns(3)
        key = f"{home}_{away}_{match_date}"  # new fixture, fresh defaults
        odds = {"home": o1.number_input(f"{home} win", 0.0, 100.0, known.get("home", 0.0), 0.01, key=f"oh_{key}"),
                "draw": o2.number_input("Draw", 0.0, 100.0, known.get("draw", 0.0), 0.01, key=f"od_{key}"),
                "away": o3.number_input(f"{away} win", 0.0, 100.0, known.get("away", 0.0), 0.01, key=f"oa_{key}")}
    use_llm = st.toggle("AI briefing (Claude)", value=llm_analyst.available(), disabled=not llm_analyst.available(),
                        help=None if llm_analyst.available() else "Add ANTHROPIC_API_KEY to .env to enable")
    if home == away:
        st.warning("Pick two different teams.")
        return

    with st.spinner("Predicting …"):
        r = run_prediction(home, away, state, use_llm=use_llm, match_date=match_date,
                           odds=odds if all(v > 1 for v in odds.values()) else None)

    for w in r["warnings"]:
        st.warning(w, icon="⚠️")

    p, xg, gm = r["probabilities"], r["expected_goals"], r["goal_markets"]
    fx = r["fixture"]
    meta = f"{league_name(fx['home_league'])}, {pd.Timestamp(fx['match_date']):%A %d %B %Y}"
    verdict = (f"Most likely: <b>{r['predicted_outcome'].lower()}</b>, {r['confidence'].lower()} confidence. "
               f"Based on results through {r['data_through']}.")
    st.markdown(scoreboard(p, home, away, meta, verdict), unsafe_allow_html=True)
    fo = r["fair_odds"]
    st.markdown(strip([
        ("Expected goals", f"{xg['home']:.1f} – {xg['away']:.1f}", f"{escape(home)} v {escape(away)}"),
        ("Over 2.5 goals", f"{gm['over_2_5']:.0%}", f"over 1.5 {gm['over_1_5']:.0%}, over 3.5 {gm['over_3_5']:.0%}"),
        ("Both teams score", f"{gm['btts']:.0%}", f"clean sheet {escape(home)} {gm['home_clean_sheet']:.0%}, "
                                                  f"{escape(away)} {gm['away_clean_sheet']:.0%}"),
        ("Fair odds", f"{fo['home']:.2f} / {fo['draw']:.2f} / {fo['away']:.2f}", "home / draw / away, no margin"),
    ]), unsafe_allow_html=True)

    if "market" in r:
        mk = r["market"]
        st.markdown(f"<div class='label'>Against the bookmaker</div><div class='sub'>Bookmaker margin {mk['overround']:.1%}</div>", unsafe_allow_html=True)
        names = {"home": home, "draw": "Draw", "away": away}
        st.dataframe(pd.DataFrame([{
            "Outcome": names[v["outcome"]], "Odds": v["odds"], "Market prob": mk["implied"][v["outcome"]],
            "Model prob": v["model_prob"], "Edge": v["edge"], "¼-Kelly stake": v["stake"]} for v in mk["value"]]),
            hide_index=True, width="stretch",
            column_config={c: st.column_config.NumberColumn(format="percent") for c in ("Market prob", "Model prob", "Edge", "¼-Kelly stake")})
        st.caption("Edge = model probability × odds − 1. In the 2023–26 backtest, betting every positive edge "
                   "lost money (see Model Performance): treat edges as a second opinion, not a signal.")

    left, right = st.columns([1, 1.15], gap="large")
    with left:
        st.markdown("<div class='label'>Scoreline probabilities</div>", unsafe_allow_html=True)
        st.plotly_chart(score_heatmap(r["score_matrix"], home, away), width="stretch", config={"displayModeBar": False})
        st.caption("Most likely: " + ", ".join(f"{s['score']} ({s['prob']:.0%})" for s in gm["top_scores"][:4]))
    with right:
        st.markdown("<div class='label'>Elo over the last three years</div>", unsafe_allow_html=True)
        st.plotly_chart(elo_chart(state, home, away), width="stretch", config={"displayModeBar": False})
        f, h2h = r["form"], r["head_to_head"]
        st.markdown(f"""<div class='label'>Form</div><div class='sub'>Oldest to newest. Hover a result for the score.</div><div class='card'>
        <div class='form-row'><span class='sub'>{escape(home)}, all games</span>{form_html(f['home_overall'])}</div>
        <div class='form-row'><span class='sub'>{escape(home)} at home</span>{form_html(f['home_at_home'])}</div>
        <div class='form-row'><span class='sub'>{escape(away)}, all games</span>{form_html(f['away_overall'])}</div>
        <div class='form-row'><span class='sub'>{escape(away)} away</span>{form_html(f['away_away'])}</div>
        </div><div class='label'>Head to head</div><div class='card'>
        <div><b>{escape(home)} {h2h['home_team_wins']}</b>, draws {h2h['draws']}, <b>{escape(away)} {h2h['away_team_wins']}</b>
        <span class='sub'>over {h2h['played']} meetings</span></div><div class='sub' style='margin-top:6px'>
        {'<br>'.join(escape(f"{m['date']}  {m['fixture']}") for m in reversed(h2h['recent']))}</div></div>""",
                    unsafe_allow_html=True)

    llm = r.get("llm_report")
    if llm:
        if "error" in llm:
            st.info(llm["error"])
        else:
            st.markdown(f"""<div class='label'>AI briefing</div><div class='card'><div class='sub'>Written by {escape(llm.get('model', ''))} from the numbers above</div>
            <div style='font-size:1.15rem;font-weight:700;margin-bottom:0.4rem'>{escape(llm['headline'])}</div>
            <p style='color:var(--ink-2)'>{escape(llm['summary'])}</p>
            <b>Key factors</b><ul>{''.join(f'<li>{escape(x)}</li>' for x in llm['key_factors'])}</ul>
            <b>Risks</b><ul>{''.join(f'<li>{escape(x)}</li>' for x in llm['risk_flags'])}</ul>
            <div class='sub'>{escape(llm['market_angle'])}</div></div>""", unsafe_allow_html=True)

    with st.expander("Model inputs and raw output"):
        st.json({k: v for k, v in r.items() if k not in ("score_matrix", "rag_context")})
        if "rag_context" in r:
            st.code(r["rag_context"], language="text")


def rankings_tab(state):
    teams = active_teams(state)
    codes = leagues.order(teams.Division.unique())
    lg = st.selectbox("League", codes, format_func=league_name, key="rank_lg")
    t = teams[teams.Division == lg].sort_values("Rating", ascending=False)
    last_change = {team: (lambda h: h.iloc[-1] - h.iloc[-6] if len(h) > 5 else np.nan)(elo_history(state, team))
                   for team in t.index}
    table = pd.DataFrame({
        "Team": t.index, "Elo": t.Rating.round(0), "Δ last 5 games": [last_change[x] for x in t.index],
        "PPG (last 5)": t.PPG5, "Goals for/game": t.GF, "Goals against/game": t.GA,
        "Last match": t.LastMatch.dt.date})
    table.insert(0, "#", range(1, len(table) + 1))
    st.dataframe(table, hide_index=True, width="stretch", height=35 * len(table) + 38,
                 column_config={"Elo": st.column_config.ProgressColumn(
                     format="%d", min_value=float(t.Rating.min()) - 20, max_value=float(t.Rating.max())),
                     "Δ last 5 games": st.column_config.NumberColumn(format="%+.0f"),
                     "PPG (last 5)": st.column_config.NumberColumn(format="%.2f"),
                     "Goals for/game": st.column_config.NumberColumn(format="%.1f"),
                     "Goals against/game": st.column_config.NumberColumn(format="%.1f")})
    st.caption("Elo is replayed from every result in the data (K=20, home advantage 65, goal-margin weighting). "
               "Ratings are comparable within a league, not across leagues.")


def performance_tab():
    m = load_json(METRICS)
    if not m:
        st.info("Run `python train.py` to produce models/metrics.json.")
        return
    sp = m["split"]["test"]
    st.markdown(f"Held-out test: **{sp['n_with_odds']:,} matches** from {sp['from']} to {sp['to']}, never seen in "
                f"training or tuning (time-ordered split; features use only earlier matches). Lower is better for "
                f"log loss, Brier and RPS.")
    fmt = {"Log loss": "{:.4f}", "Brier": "{:.4f}", "RPS": "{:.4f}", "Accuracy": "{:.1%}", "Matches": "{:,.0f}"}
    names = {"log_loss": "Log loss", "brier": "Brier", "rps": "RPS", "accuracy": "Accuracy", "n": "Matches"}
    if "test_1x2_top4" in m:
        st.markdown("<div class='label'>Premier League, Serie A, La Liga, Ligue 1</div>", unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(m["test_1x2_top4"]).T.rename(columns=names).style.format(fmt), width="stretch")
        pk = m["picks_backtest_top4"]
        st.markdown("<div class='label'>High-confidence pick rule</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='card'>{pick_record_html(pk['all_top4'])}</div>", unsafe_allow_html=True)
        rows = [{"Group": league_name(k), "Picks": v["bets"], "Hit rate": v["hit_rate"],
                 "ROI best price": v["best_price"]["roi"], "ROI average price": v["average_price"]["roi"]}
                for k, v in pk["by_league"].items()]
        rows += [{"Group": f"Season {k}", "Picks": v["bets"], "Hit rate": v["hit_rate"],
                  "ROI best price": v["best_price"]["roi"], "ROI average price": v["average_price"]["roi"]}
                 for k, v in pk["by_season"].items()]
        pct = st.column_config.NumberColumn(format="percent")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={c: pct for c in ("Hit rate", "ROI best price", "ROI average price")})
    st.markdown("<div class='label'>All 38 leagues</div>", unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(m["test_1x2"]).T.rename(columns=names).style.format(fmt), width="stretch")
    st.caption("Bookmaker odds carry information the model does not have (team news, money flow), so the "
               "market is the benchmark to approach, not a baseline to beat.")

    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown("<div class='label'>Calibration: forecast vs observed</div>", unsafe_allow_html=True)
        rel = pd.DataFrame(m["reliability"])
        fig = go.Figure()
        fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color=MUTED, width=1, dash="dot"),
                        name="Perfect", hoverinfo="skip")
        for name, colour in (("home", HOME), ("draw", DRAW), ("away", AWAY)):
            d = rel[rel.outcome == name]
            fig.add_scatter(x=d.forecast, y=d.observed, mode="lines+markers", name=name.title(),
                            line=dict(color=colour, width=2), marker=dict(size=8, line=dict(color=SURFACE, width=2)),
                            customdata=d.n, hovertemplate=f"{name.title()}<br>forecast %{{x:.0%}}<br>observed %{{y:.0%}}<br>n=%{{customdata:,}}<extra></extra>")
        base_layout(fig, 360, legend=dict(orientation="h", y=1.1, x=0))
        fig.update_xaxes(title="Forecast probability", tickformat=".0%", range=[0, 1])
        fig.update_yaxes(title="Observed frequency", tickformat=".0%", range=[0, 1])
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with c2:
        st.markdown("<div class='label'>Gap to the bookmaker by league (RPS, closer to 0 is better)</div>",
                    unsafe_allow_html=True)
        bl = pd.DataFrame(m["by_league"])
        bl["name"] = bl.division.map(league_name)
        bl["gap"] = bl.rps_model - bl.rps_bookmaker
        bl = bl.sort_values("gap")
        fig = go.Figure(go.Bar(
            y=bl.name, x=bl.gap, orientation="h", marker_color=HOME,
            customdata=np.stack([bl.rps_model, bl.rps_bookmaker, bl.n], axis=1),
            hovertemplate="%{y}<br>FootballIQ %{customdata[0]:.4f} vs bookmaker %{customdata[1]:.4f}"
                          "<br>gap %{x:+.4f} over %{customdata[2]:,} matches<extra></extra>"))
        base_layout(fig, 140 + 17 * len(bl))
        fig.update_xaxes(title="FootballIQ RPS − bookmaker RPS")
        fig.update_yaxes(autorange="reversed", tickfont=dict(size=11))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    c3, c4 = st.columns(2, gap="large")
    with c3:
        st.markdown("<div class='label'>Value-bet backtest (flat 1-unit stakes, test period)</div>", unsafe_allow_html=True)
        vb = pd.DataFrame(m["value_backtest"])
        st.dataframe(vb.rename(columns={"threshold": "Min edge", "bets": "Bets", "profit_units": "Profit (units)",
                                        "roi": "ROI", "hit_rate": "Hit rate"}),
                     hide_index=True, width="stretch",
                     column_config={"Min edge": st.column_config.NumberColumn(format="percent"),
                                    "ROI": st.column_config.NumberColumn(format="percent"),
                                    "Hit rate": st.column_config.NumberColumn(format="percent"),
                                    "Profit (units)": st.column_config.NumberColumn(format="%.0f")})
        g = m["test_goals"]
        st.markdown(f"Goals model: over 2.5 Brier **{g['over_2_5_brier']:.4f}** vs base rate "
                    f"{g['over_2_5_base_rate_brier']:.4f}; goals MAE home {g['home_goals_mae']:.2f}, away {g['away_goals_mae']:.2f}.")
    with c4:
        st.markdown("<div class='label'>Feature importance (gain)</div>", unsafe_allow_html=True)
        fi = pd.DataFrame(m["feature_importance"]).sort_values("gain")
        fig = go.Figure(go.Bar(x=fi.gain, y=fi.feature, orientation="h", marker_color=HOME,
                               hovertemplate="%{y}: %{x:.3f}<extra></extra>"))
        base_layout(fig, 380)
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption(f"Model trained {m['trained_at'][:10]} on data {m['data_range'][0]} → {m['data_range'][1]}.")


def health_tab(state, info):
    s = state.snapshot
    status = {True: (f"+{info['added']:,} matches", "fetched from football-data.co.uk"),
              False: ("Offline", "football-data.co.uk unreachable, using local data"),
              None: ("Up to date", f"local data is under {STALE_AFTER_DAYS + 1} days old")}[info["online"]]
    st.markdown(strip([
        ("Results through", str(state.data_end.date()), f"loaded {info['loaded_at']}"),
        ("Matches", f"{len(state.matches):,}", f"{state.matches.Division.nunique()} leagues"),
        ("Active teams", f"{len(active_teams(state)):,}", f"of {len(s):,} ever covered"),
        ("Live update", *status)]), unsafe_allow_html=True)
    if st.button("Refresh live data now"):
        get_state.clear()
        st.rerun()

    m = state.matches
    g = m.groupby("Division")
    cov = pd.DataFrame({"League": [league_name(d) for d in g.groups], "Matches": g.size().to_numpy(),
                        "Last match": g.MatchDate.max().dt.date.to_numpy(),
                        "Days since": (state.data_end - g.MatchDate.max()).dt.days.to_numpy(),
                        "Shots data": g.HomeShots.apply(lambda x: x.notna().mean() * 100).to_numpy(),
                        "Odds data": g.OddHome.apply(lambda x: x.notna().mean() * 100).to_numpy()})
    st.dataframe(cov.sort_values("Days since"), hide_index=True, width="stretch",
                 column_config={c: st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100)
                                for c in ("Shots data", "Odds data")})
    a = load_json(AUDIT)
    if a:
        with st.expander(f"Last full data audit ({a['audit_date']}): run `python -m src.data_audit` to refresh"):
            st.markdown((ROOT / "reports" / "data_audit.md").read_text(encoding="utf-8"))


def main():
    st.markdown("<div class='masthead'><h1>FootballIQ</h1><p>Match forecasts for the Premier League, Serie A, "
                "La Liga and Ligue 1, plus 34 more leagues, rebuilt from every result.</p></div>",
                unsafe_allow_html=True)
    try:
        load_bundle()
    except FileNotFoundError as exc:
        st.error(str(exc))
        st.stop()
    state, info = get_state()
    if info["online"] is False:
        st.warning(f"Could not reach football-data.co.uk; showing results through {state.data_end.date()}.")
    tabs = st.tabs(["Match predictor", "Best bets", "Power rankings", "Model performance", "Data health"])
    with tabs[0]:
        predictor_tab(state)
    with tabs[1]:
        bets_tab(state)
    with tabs[2]:
        rankings_tab(state)
    with tabs[3]:
        performance_tab()
    with tabs[4]:
        health_tab(state, info)


if __name__ == "__main__":
    main()
