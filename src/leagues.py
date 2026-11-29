"""League codes (football-data.co.uk) and the priority leagues the app focuses on."""

TOP4 = ["E0", "I1", "SP1", "F1"]  # Premier League, Serie A, La Liga, Ligue 1

LEAGUES = {
    "E0": "England Premier League", "I1": "Italy Serie A", "SP1": "Spain La Liga", "F1": "France Ligue 1",
    "D1": "Germany Bundesliga", "N1": "Netherlands Eredivisie", "P1": "Portugal Primeira Liga",
    "E1": "England Championship", "E2": "England League One", "E3": "England League Two",
    "EC": "England National League", "SC0": "Scotland Premiership", "SC1": "Scotland Championship",
    "SC2": "Scotland League One", "SC3": "Scotland League Two", "D2": "Germany 2. Bundesliga",
    "I2": "Italy Serie B", "SP2": "Spain Segunda", "F2": "France Ligue 2", "B1": "Belgium Pro League",
    "T1": "Turkey Super Lig", "G1": "Greece Super League", "ARG": "Argentina Primera",
    "AUT": "Austria Bundesliga", "BRA": "Brazil Serie A", "CHN": "China Super League",
    "DEN": "Denmark Superliga", "FIN": "Finland Veikkausliiga", "IRL": "Ireland Premier Division",
    "JAP": "Japan J1 League", "MEX": "Mexico Liga MX", "NOR": "Norway Eliteserien",
    "POL": "Poland Ekstraklasa", "ROM": "Romania Liga 1", "RUS": "Russia Premier League",
    "SUI": "Switzerland Super League", "SWE": "Sweden Allsvenskan", "USA": "USA MLS",
}


def name(code: str) -> str:
    return LEAGUES.get(code, code)


def order(codes) -> list[str]:
    """Priority leagues first, then the rest in LEAGUES order."""
    rank = {c: i for i, c in enumerate(LEAGUES)}
    return sorted(codes, key=lambda c: rank.get(c, len(rank)))
