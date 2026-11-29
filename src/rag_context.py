"""
src/rag_context.py — grounding block for the LLM briefing
==========================================================
Turns a predict() result into plain text. The LLM sees only these facts, so the
briefing cannot drift from the numbers the app shows.
"""

from __future__ import annotations


def _form(rows: list[dict]) -> str:
    if not rows:
        return "no data"
    return ", ".join(f"{r['result']} {r['score']} v {r['opponent']} ({r['venue']}, {r['date']})" for r in rows)


def build_rag_context(result: dict) -> str:
    fx, p, xg, gm = result["fixture"], result["probabilities"], result["expected_goals"], result["goal_markets"]
    home, away = fx["home_team"], fx["away_team"]
    h2h, form, elo = result["head_to_head"], result["form"], result["elo"]
    lines = [
        f"FIXTURE: {home} (home, league {fx['home_league']}) vs {away} (away, league {fx['away_league']}), {fx['match_date']}",
        f"Data includes results up to {result['data_through']}.",
        "",
        "MODEL PROBABILITIES (calibrated, leak-free XGBoost):",
        f"  {home} win {p['home']:.1%} | Draw {p['draw']:.1%} | {away} win {p['away']:.1%}",
        f"  Expected goals: {home} {xg['home']:.2f}, {away} {xg['away']:.2f}",
        f"  Over 2.5 goals {gm['over_2_5']:.1%} | Both teams score {gm['btts']:.1%}",
        "  Most likely scores: " + ", ".join(f"{s['score']} ({s['prob']:.1%})" for s in gm["top_scores"][:3]),
        "",
        f"ELO: {home} {elo['home']:.0f}, {away} {elo['away']:.0f} (difference {elo['home'] - elo['away']:+.0f})",
        "",
        f"{home} last 5: {_form(form['home_overall'])}",
        f"{home} last 5 at home: {_form(form['home_at_home'])}",
        f"{away} last 5: {_form(form['away_overall'])}",
        f"{away} last 5 away: {_form(form['away_away'])}",
        "",
        f"HEAD TO HEAD ({h2h['played']} meetings in data): {home} {h2h['home_team_wins']} wins, "
        f"{h2h['draws']} draws, {away} {h2h['away_team_wins']} wins.",
        "  Recent: " + ("; ".join(f"{m['date']} {m['fixture']}" for m in h2h["recent"]) or "none"),
    ]
    if "market" in result:
        mk = result["market"]
        lines += ["", f"BOOKMAKER ODDS (overround {mk['overround']:.1%}):"]
        lines += [f"  {v['outcome']}: odds {v['odds']:.2f}, market {mk['implied'][v['outcome']]:.1%}, "
                  f"model {v['model_prob']:.1%}, edge {v['edge']:+.1%}" for v in mk["value"]]
    if result["warnings"]:
        lines += ["", "DATA WARNINGS:"] + [f"  - {w}" for w in result["warnings"]]
    return "\n".join(lines)
