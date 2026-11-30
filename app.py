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

# Colours: validated categorical pair on the dark surface (dataviz validator, CVD dE 27.5)
HOME, AWAY, DRAW = "#338ced", "#e76624", "#9c9c9c"
SURFACE, TEXT, MUTED, GRID = "#191919", "#efefef", "#9c9c9c", "#2a2a2a"
SEQ = [[0, "#1757ac"], [1, "#cce3fd"]]  # sequential blue, darkest step allowed on dark

league_name = leagues.name

st.set_page_config(page_title="FootballIQ — Match Intelligence", page_icon="⚽", layout="wide")
st.markdown(f"""
<style>
.stApp {{ background: #111111; color: {TEXT}; }}
#MainMenu, footer {{ visibility: hidden; }}
.block-container {{ padding-top: 1.6rem; max-width: 1280px; }}
.hero h1 {{ font-size: 2.1rem; font-weight: 800; margin: 0; letter-spacing: -0.5px; }}
.hero p {{ color: {MUTED}; margin: 0.2rem 0 0; font-size: 0.92rem; }}
.card {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 12px; padding: 1rem 1.2rem; margin-bottom: 1rem; }}
.stat {{ min-height: 128px; }}
.form-row {{ display: flex; justify-content: space-between; align-items: center; gap: 0.6rem; padding: 0.35rem 0;
             border-bottom: 1px solid {GRID}; }}
.form-row:last-child {{ border-bottom: none; }}
.nowrap {{ white-space: nowrap; }}
.label {{ font-size: 0.7rem; letter-spacing: 1.1px; text-transform: uppercase; color: {MUTED}; margin-bottom: 0.35rem; }}
.big {{ font-size: 1.7rem; font-weight: 700; }}
.sub {{ font-size: 0.78rem; color: {MUTED}; }}
.badge {{ display:inline-block; width:26px; height:26px; line-height:26px; border-radius:6px; text-align:center;
          font-size:0.74rem; font-weight:700; margin-right:3px; }}
.W {{ background:#0f3d1a; color:#7ee08f; }} .D {{ background:#2e2e2e; color:#cfcfcf; }} .L {{ background:#4a1a1a; color:#ff9b9b; }}
.pill {{ display:inline-block; padding:0.2rem 0.75rem; border-radius:999px; font-size:0.8rem; font-weight:600;
         border:1px solid {GRID}; background:#222; }}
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
                      font=dict(color=TEXT, size=12), **kw)
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    return fig


def prob_bar(p: dict, home: str, away: str) -> go.Figure:
    """One stacked 100% bar: home | draw | away, each segment labelled."""
    fig = go.Figure()
    for key, name, colour in (("home", home, HOME), ("draw", "Draw", DRAW), ("away", away, AWAY)):
        fig.add_bar(x=[p[key] * 100], y=[""], orientation="h", name=name,
                    marker=dict(color=colour, line=dict(color=SURFACE, width=2)),
                    text=f"{name}  {p[key]:.0%}", textposition="inside", insidetextanchor="middle",
                    textfont=dict(color="#111111", size=13),
                    hovertemplate=f"{name}: %{{x:.1f}}%<extra></extra>")
    base_layout(fig, 110, barmode="stack", showlegend=False, margin=dict(l=0, r=0, t=0, b=0))
    fig.update_xaxes(visible=False, range=[0, 100])
    fig.update_yaxes(visible=False)
    return fig


def score_heatmap(M: list, home: str, away: str) -> go.Figure:
    M = np.array(M) * 100
    fig = go.Figure(go.Heatmap(
        z=M, x=[str(i) for i in range(M.shape[1])], y=[str(i) for i in range(M.shape[0])],
        colorscale=SEQ, showscale=False, xgap=2, ygap=2,
        hovertemplate=f"{home} %{{y}} – %{{x}} {away}: %{{z:.1f}}%<extra></extra>"))
    light = M.max() * 0.55  # cells above this are pale enough for dark text
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            fig.add_annotation(x=str(j), y=str(i), text=f"{M[i, j]:.1f}%", showarrow=False,
                               font=dict(size=11, color="#111111" if M[i, j] > light else "#ffffff"))
    base_layout(fig, 330)
    fig.update_xaxes(title=f"{away} goals", side="top")
    fig.update_yaxes(title=f"{home} goals", autorange="reversed")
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


def stat_card(label: str, value: str, sub: str = "", size: str = "1.7rem") -> str:
    return (f"<div class='card stat'><div class='label'>{label}</div><div class='big' style='font-size:{size}'>{value}</div>"
            f"<div class='sub'>{sub}</div></div>")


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
    return (f"<b>{rec['bets']:,}</b> picks · hit rate <b>{rec['hit_rate']:.1%}</b> · ROI at best price "
            f"<b>{bp['roi']:+.1%}</b> (95% CI {bp['roi_95ci'][0]:+.1%} to {bp['roi_95ci'][1]:+.1%}) · "
            f"at average price {ap['roi']:+.1%} (CI {ap['roi_95ci'][0]:+.1%} to {ap['roi_95ci'][1]:+.1%})")


def bets_tab(state):
    fixtures, err = get_fixtures(str(date.today()))
    if err:
        st.warning(f"Could not load fixtures from football-data.co.uk: {err}")
        return
    chosen = st.multiselect("Leagues", leagues.order(fixtures.Division.unique()), default=list(TOP4),
                            format_func=league_name)
    b = bets.board(fixtures, state, leagues=chosen)
    if b.empty:
        st.info("No upcoming fixtures with odds for these leagues yet. football-data.co.uk posts the next "
                "round a few days before kick-off.")
        return
    m = load_json(METRICS) or {}
    rec = m.get("picks_backtest_top4", {}).get("all_top4")

    picks = b[b.pick].sort_values("market_prob", ascending=False)
    n_fix = b[["home", "away"]].drop_duplicates().shape[0]
    st.markdown(f"<div class='label'>High-confidence picks · {len(picks)} across {n_fix} upcoming fixtures</div>",
                unsafe_allow_html=True)
    st.caption(f"A pick is an outcome that both the betting market (at least {bets.MARKET_MIN:.0%}, margin removed) "
               f"and FootballIQ (at least {bets.MODEL_MIN:.0%}) rate as a strong favourite.")
    if rec:
        st.markdown(f"<div class='card'><div class='label'>Backtest of this rule · top-4 leagues, "
                    f"{m['split']['test']['from']} to {m['split']['test']['to']}</div>{pick_record_html(rec)}</div>",
                    unsafe_allow_html=True)
    if picks.empty:
        st.info("No outcome meets the pick rule this round.")
    for r in picks.itertuples():
        win = "" if r.outcome == "draw" else " to win"
        st.markdown(f"""<div class='card' style='padding:0.8rem 1.1rem'>
        <div class='sub'>{league_name(r.league)} · {r.date:%a %d %b} {r.time or ''}</div>
        <div style='display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap'>
          <div><span style='font-size:1.15rem;font-weight:700'>{escape(r.selection)}{win}</span>
               <span class='sub'> · {escape(r.home)} v {escape(r.away)}</span></div>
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
    st.markdown(f"<div class='label'>Outcome probabilities · data through {r['data_through']}</div>", unsafe_allow_html=True)
    st.plotly_chart(prob_bar(p, home, away), width="stretch", config={"displayModeBar": False})

    k = st.columns(5)
    k[0].markdown(stat_card("Prediction", r["predicted_outcome"], f"<span class='pill'>{r['confidence']} confidence</span>"), unsafe_allow_html=True)
    k[1].markdown(stat_card("Expected goals", f"{xg['home']:.2f} – {xg['away']:.2f}", f"{escape(home)} – {escape(away)}"), unsafe_allow_html=True)
    k[2].markdown(stat_card("Over 2.5 goals", f"{gm['over_2_5']:.0%}", f"Over 1.5 {gm['over_1_5']:.0%} · Over 3.5 {gm['over_3_5']:.0%}"), unsafe_allow_html=True)
    k[3].markdown(stat_card("Both teams score", f"{gm['btts']:.0%}", f"Clean sheet: {escape(home)} {gm['home_clean_sheet']:.0%} · {escape(away)} {gm['away_clean_sheet']:.0%}"), unsafe_allow_html=True)
    fo = r["fair_odds"]
    k[4].markdown(stat_card("Fair odds · 1 / X / 2", f"{fo['home']:.2f} · {fo['draw']:.2f} · {fo['away']:.2f}",
                            "odds with no bookmaker margin", size="1.25rem"), unsafe_allow_html=True)

    if "market" in r:
        mk = r["market"]
        st.markdown(f"<div class='label'>Value vs bookmaker · overround {mk['overround']:.1%}</div>", unsafe_allow_html=True)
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
        st.caption("Most likely: " + " · ".join(f"{s['score']} ({s['prob']:.0%})" for s in gm["top_scores"][:4]))
    with right:
        st.markdown("<div class='label'>Elo, last 3 years</div>", unsafe_allow_html=True)
        st.plotly_chart(elo_chart(state, home, away), width="stretch", config={"displayModeBar": False})
        f, h2h = r["form"], r["head_to_head"]
        st.markdown(f"""<div class='card'><div class='label'>Form (oldest → newest, hover for scores)</div>
        <div class='form-row'><span class='sub'>{escape(home)} · all games</span>{form_html(f['home_overall'])}</div>
        <div class='form-row'><span class='sub'>{escape(home)} · at home</span>{form_html(f['home_at_home'])}</div>
        <div class='form-row'><span class='sub'>{escape(away)} · all games</span>{form_html(f['away_overall'])}</div>
        <div class='form-row'><span class='sub'>{escape(away)} · away</span>{form_html(f['away_away'])}</div>
        <div class='label' style='margin-top:0.8rem'>Head to head · {h2h['played']} meetings</div>
        <div class='sub'>{escape(home)} {h2h['home_team_wins']} · Draws {h2h['draws']} · {escape(away)} {h2h['away_team_wins']}<br>
        {'<br>'.join(escape(f"{m['date']}  {m['fixture']}") for m in reversed(h2h['recent']))}</div></div>""",
                    unsafe_allow_html=True)

    llm = r.get("llm_report")
    if llm:
        if "error" in llm:
            st.info(llm["error"])
        else:
            st.markdown(f"""<div class='card'><div class='label'>AI briefing · {escape(llm.get('model', ''))}</div>
            <div style='font-size:1.15rem;font-weight:700;margin-bottom:0.4rem'>{escape(llm['headline'])}</div>
            <p style='color:#cfcfcf'>{escape(llm['summary'])}</p>
            <div class='label'>Key factors</div><ul>{''.join(f'<li>{escape(x)}</li>' for x in llm['key_factors'])}</ul>
            <div class='label'>Risks</div><ul>{''.join(f'<li>{escape(x)}</li>' for x in llm['risk_flags'])}</ul>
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
    c = st.columns(4)
    c[0].markdown(stat_card("Results through", str(state.data_end.date()), f"loaded {info['loaded_at']}"), unsafe_allow_html=True)
    c[1].markdown(stat_card("Matches", f"{len(state.matches):,}", f"{state.matches.Division.nunique()} leagues"), unsafe_allow_html=True)
    c[2].markdown(stat_card("Active teams", f"{len(active_teams(state)):,}", f"of {len(s):,} ever covered"), unsafe_allow_html=True)
    status = {True: (f"+{info['added']:,} matches", "fetched from football-data.co.uk"),
              False: ("Offline", "football-data.co.uk unreachable, using local data"),
              None: ("Up to date", f"local data is under {STALE_AFTER_DAYS + 1} days old")}[info["online"]]
    c[3].markdown(stat_card("Live update", *status), unsafe_allow_html=True)
    if st.button("🔄 Refresh live data now"):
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
    st.markdown("<div class='hero'><h1>FootballIQ</h1><p>Premier League · Serie A · La Liga · Ligue 1, plus 34 more "
                "leagues: leak-free probabilities, goal markets and high-confidence picks from live results</p></div>",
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
