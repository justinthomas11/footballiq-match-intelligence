"""
Full-season league schedules, so the match predictor can fill in the match date.

football-data.co.uk only lists the next round of fixtures, so the season schedule for the
four priority leagues comes from fixturedownload.com. Its club names are mapped to the
football-data names the model uses.
"""

from __future__ import annotations

import logging
from datetime import date

import pandas as pd
import requests

log = logging.getLogger(__name__)

URL = "https://fixturedownload.com/feed/json/{slug}-{year}"
SLUGS = {"E0": "epl", "I1": "serie-a", "SP1": "la-liga", "F1": "ligue-1"}
NAMES = {
    "Man Utd": "Man United", "Spurs": "Tottenham", "Internazionale": "Inter",
    "Athletic Club": "Ath Bilbao", "Atlético de Madrid": "Ath Madrid", "CA Osasuna": "Osasuna",
    "Deportivo Alavés": "Alaves", "Elche CF": "Elche", "FC Barcelona": "Barcelona", "Getafe CF": "Getafe",
    "Levante UD": "Levante", "Málaga CF": "Malaga", "R. Racing Club": "Santander", "RC Deportivo": "La Coruna",
    "RCD Espanyol de Barcelona": "Espanol", "Rayo Vallecano": "Vallecano", "Real Betis": "Betis",
    "Real Sociedad": "Sociedad", "Sevilla FC": "Sevilla", "Valencia CF": "Valencia", "Villarreal CF": "Villarreal",
    "Girona FC": "Girona", "RCD Mallorca": "Mallorca", "Real Oviedo": "Oviedo", "UD Las Palmas": "Las Palmas",
    "CD Leganés": "Leganes", "Real Valladolid CF": "Valladolid",
    "AJ Auxerre": "Auxerre", "AS Monaco": "Monaco", "Angers SCO": "Angers", "Estac Troyes": "Troyes",
    "FC Lorient": "Lorient", "Havre Athletic Club": "Le Havre", "LOSC Lille": "Lille", "Le Mans FC": "Le Mans",
    "OGC Nice": "Nice", "Olympique Lyonnais": "Lyon", "Olympique de Marseille": "Marseille",
    "Paris Saint-Germain": "Paris SG", "RC Lens": "Lens", "RC Strasbourg Alsace": "Strasbourg",
    "Stade Brestois 29": "Brest", "Stade Rennais FC": "Rennes", "Toulouse FC": "Toulouse", "FC Nantes": "Nantes",
    "AS Saint-Étienne": "St Etienne", "Montpellier Hérault SC": "Montpellier", "Stade de Reims": "Reims",
    "FC Metz": "Metz",
}


def season_year(today: date) -> int:
    return today.year if today.month >= 7 else today.year - 1


def parse(rows: list[dict], division: str) -> pd.DataFrame:
    """Unplayed matches only, with football-data team names."""
    df = pd.DataFrame([r for r in rows if r.get("HomeTeamScore") is None],
                      columns=["DateUtc", "HomeTeam", "AwayTeam", "HomeTeamScore"])
    kick = pd.to_datetime(df["DateUtc"], utc=True, errors="coerce")
    return pd.DataFrame({"Division": division, "MatchDate": kick.dt.tz_localize(None).dt.normalize(),
                         "MatchTime": kick.dt.strftime("%H:%M UTC"),
                         "HomeTeam": df["HomeTeam"].replace(NAMES), "AwayTeam": df["AwayTeam"].replace(NAMES)}
                        ).dropna(subset=["MatchDate"])


def fetch(today: date | None = None) -> pd.DataFrame:
    """Remaining fixtures this season for the four priority leagues; a league that fails is skipped."""
    year, out = season_year(today or date.today()), []
    for div, slug in SLUGS.items():
        try:
            r = requests.get(URL.format(slug=slug, year=year), timeout=20)
            r.raise_for_status()
            r.encoding = "utf-8"
            out.append(parse(r.json(), div))
        except (requests.RequestException, ValueError) as e:
            log.warning("schedule %s unavailable: %s", div, e)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(
        columns=["Division", "MatchDate", "MatchTime", "HomeTeam", "AwayTeam"])


def meetings(schedule: pd.DataFrame, home: str, away: str, today: date | None = None) -> list[date]:
    """Dates from today on when `home` hosts `away`, earliest first, without duplicates."""
    if schedule.empty:
        return []
    s = schedule[(schedule.HomeTeam == home) & (schedule.AwayTeam == away)
                 & (schedule.MatchDate >= pd.Timestamp(today or date.today()))]
    return sorted({d.date() for d in s.MatchDate})
