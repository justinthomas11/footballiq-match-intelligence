export type Outcome = "home" | "draw" | "away";
export type Triple = Record<Outcome, number>;

export interface Fixture {
  league: string;
  league_name: string;
  date: string;
  time: string | null;
  home: string;
  away: string;
  model: Triple;
  market: Triple;
  best_odds: Record<Outcome, number | null>;
  avg_odds: Triple;
  xg: { home: number; away: number };
  over_2_5: number;
  btts: number;
  picks: Outcome[];
}

export interface League { code: string; name: string; priority: boolean }
export interface Team { team: string; league: string; elo: number }
export interface Ranking {
  team: string; elo: number; change_5: number | null; ppg_5: number | null;
  gf: number | null; ga: number | null; last_match: string;
}
export interface FormRow { date: string; opponent: string; venue: "H" | "A"; score: string; result: "W" | "D" | "L" }

export interface Prediction {
  fixture: { home_team: string; away_team: string; match_date: string; home_league: string; away_league: string };
  probabilities: Triple;
  fair_odds: Triple;
  predicted_outcome: string;
  confidence: "High" | "Medium" | "Low";
  expected_goals: { home: number; away: number };
  goal_markets: {
    over_1_5: number; over_2_5: number; over_3_5: number; btts: number;
    home_clean_sheet: number; away_clean_sheet: number;
    top_scores: { score: string; prob: number }[];
  };
  score_matrix: number[][];
  elo: { home: number; away: number };
  form: { home_overall: FormRow[]; home_at_home: FormRow[]; away_overall: FormRow[]; away_away: FormRow[] };
  head_to_head: { played: number; home_team_wins: number; draws: number; away_team_wins: number;
                  recent: { date: string; fixture: string }[] };
  warnings: string[];
  data_through: string;
  market?: { odds: Triple; implied: Triple; overround: number;
             value: { outcome: Outcome; odds: number; model_prob: number; edge: number; stake: number }[] };
  llm_report?: { headline: string; summary: string; key_factors: string[]; risk_flags: string[];
                 market_angle: string; model?: string; error?: string };
}

export interface Scores { log_loss: number; brier: number; rps: number; accuracy: number; n: number }
export interface PickRecord {
  rule: string; bets: number; hit_rate: number;
  best_price: { roi: number; profit_units: number; roi_95ci: [number, number] };
  average_price: { roi: number; profit_units: number; roi_95ci: [number, number] };
}
export interface Metrics {
  trained_at: string;
  data_range: [string, string];
  split: { test: { from: string; to: string; n: number; n_with_odds: number } };
  test_1x2: Record<string, Scores>;
  test_1x2_top4?: Record<string, Scores>;
  picks_backtest_top4?: { all_top4: PickRecord; by_league: Record<string, PickRecord>; by_season: Record<string, PickRecord> };
  test_goals: { over_2_5_brier: number; over_2_5_base_rate_brier: number; home_goals_mae: number; away_goals_mae: number };
  reliability: { outcome: Outcome; forecast: number; observed: number; n: number }[];
  by_league: { division: string; n: number; rps_model: number; rps_bookmaker: number }[];
}
export interface Status {
  data_through: string; matches: number; leagues: number; active_teams: number; teams_ever: number;
  refreshed_at: number; model_trained_through: string;
  coverage: { league: string; league_name: string; matches: number; last_match: string; days_since: number;
              shots_pct: number; odds_pct: number }[];
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const api = {
  leagues: () => call<League[]>("/leagues"),
  teams: (league: string) => call<Team[]>(`/teams?league=${encodeURIComponent(league)}`),
  fixtures: (codes: string[]) =>
    call<{ rule: { market_min: number; model_min: number }; fixtures: Fixture[] }>(
      `/fixtures?leagues_csv=${codes.join(",")}`),
  rankings: (league: string) => call<Ranking[]>(`/rankings?league=${encodeURIComponent(league)}`),
  eloHistory: (team: string) => call<{ date: string; elo: number }[]>(`/elo-history?team=${encodeURIComponent(team)}`),
  metrics: () => call<Metrics>("/metrics"),
  status: () => call<Status>("/status"),
  refresh: () => call<{ added: number; data_through: string }>("/refresh", { method: "POST" }),
  predict: (body: { home_team: string; away_team: string; odds?: Triple; llm?: boolean }) =>
    call<Prediction>("/predict", { method: "POST", headers: { "Content-Type": "application/json" },
                                   body: JSON.stringify(body) }),
};

export const pct = (x: number | null | undefined, digits = 0) =>
  x == null ? "–" : `${(x * 100).toFixed(digits)}%`;
export const signedPct = (x: number, digits = 1) => `${x >= 0 ? "+" : "−"}${Math.abs(x * 100).toFixed(digits)}%`;
export const TOP4 = ["E0", "I1", "SP1", "F1"];
export const SHORT: Record<string, string> = { E0: "Premier League", I1: "Serie A", SP1: "La Liga", F1: "Ligue 1" };
