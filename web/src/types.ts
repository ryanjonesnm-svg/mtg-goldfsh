// Shapes of the JSON the Python server sends and accepts (see src/goldfish/server/routes/).

export type MilestoneType = "cast" | "mana_available" | "all_on_battlefield" | "any_on_battlefield" | "some_on_battlefield" | "count_type" | "combo";

export interface Milestone {
  id: string;
  label: string;
  type: MilestoneType;
  cards?: string[];
  amount?: number;
  card_type?: string;
  /** count_type: how many permanents; some_on_battlefield: at least this many of the cards. */
  count?: number;
  /** The turn wanted by; with a range ("4-6") its last turn, which on track is judged at. */
  target_turn: number | null;
  /** With a range of target turns, its first turn. */
  target_from?: number | null;
  /** This is how the deck wins: its turn feeds the bracket speed estimate. Otherwise a step in the strategy. */
  win?: boolean;
  /** Added by the check (a two-card combo), not by the player. */
  auto?: boolean;
  url?: string;
}

/** What the player wants to find out: where the deck is at, how to lower its power level, how to make it more consistent, or how to raise its power level. */
export type Goal = "assess" | "lower" | "consistency" | "power";

export interface DeckIn {
  text: string;
  name: string;
  commanders: string[];
  role_overrides: Record<string, string>;
}

export interface SettingsIn {
  iterations: number;
  horizon: number;
  game: "multiplayer" | "two_player";
  on_the_play: boolean;
  seed: number | null;
  /** The player's Commander bracket 1 to 5; null means not sure (the bar then comes from the estimate). */
  bracket: number | null;
  /** A bar set by hand; null follows the bracket. */
  on_track_pct: number | null;
  /** The land count the player wants, [low, high]; the check suggests nothing outside it unless a milestone is off track. */
  land_range: [number, number] | null;
  goal: Goal;
  /** Lower to this bracket, or improve within it (power may go up to it); null lets the advice pick. */
  goal_bracket: number | null;
  milestones: Milestone[];
}

export interface WarningRow {
  kind: string;
  message: string;
}

export interface CardRow {
  name: string;
  qty: number;
  commander: boolean;
  tier: number;
  role: string;
  mana_value: number;
  behaviour: string;
  notes: string[];
  types: string[];
  overridable: boolean;
  permanent: boolean;
}

export interface StaticStats {
  total_cards: number;
  lands: number;
  mdfc_lands: number;
  nonland: number;
  average_mana_value: number;
  curve: Record<string, number>;
  pips: Record<string, number>;
  sources: Record<string, number>;
  roles: Record<string, number>;
  tiers: Record<string, number>;
  /** Non-basic cards, counting copies: all their text read, part of it, or none (Tier 1). */
  text_read: { cards: number; full: number; partial: number; none: number; partial_names: string[]; none_names: string[] };
}

export interface DeckSummary {
  name: string;
  commanders: string[];
  commander_candidates: string[];
  identity: string;
  total: number;
  library_size: number;
  warnings: WarningRow[];
  unmatched: { line: number; name: string; qty: number; reason: string; suggestions: string[] }[];
  excluded: string[];
  cards: CardRow[];
  static: StaticStats;
  default_milestones: Milestone[];
  card_types: string[];
  overridable_roles: string[];
  bracket_hints: BracketContent;
}

export interface BracketReason {
  bracket: number;
  area: "game_changers" | "mass_land_denial" | "extra_turns" | "combos" | "combo_land_denial" | "speed" | "early_combos";
  text: string;
  cards: string[];
}

export interface ComboRow {
  id: string;
  cards: string[];
  zones: string[];
  states: string[];
  mana_needed: string;
  /** Commander Spellbook's own bracket tag, shown as information only. */
  tag: string;
  tag_name: string;
  tag_meaning: string;
  results: string[];
  /** An infinite loop, the kind Wizards' bracket rules talk about. */
  infinite: boolean;
  /** "all": wins against every opponent; "one": one opponent loses; null: not a win by itself. */
  win: "all" | "one" | null;
  mass_land_denial: string[];
  prerequisites: string;
  url: string;
  /** Set by the check: simulated as a milestone, and what the simulation made of it. */
  simulated?: boolean;
  held_in_hand?: string[];
  counts_as_win?: boolean;
  ready_pct?: number;
  ready_by_turn_6_pct?: number;
  median_ready_turn?: number | null;
  horizon_turns?: number;
  /** Conditions the simulation checks, ones true in any goldfish, and ones it assumes are met. */
  checked?: string[];
  assumed?: string[];
  unmodelled?: string[];
}

/** What the list alone says about its bracket (no simulation). */
export interface BracketContent {
  game_changers: string[];
  mass_land_denial: { card: string; why: string }[];
  extra_turns: string[];
  combos: ComboRow[];
  reasons: BracketReason[];
  floor: number;
  combos_checked: boolean;
}

export interface BracketEstimate {
  stated: number | null;
  estimate: number;
  name: string;
  relation: "unsure" | "higher" | "lower" | "same";
  headline: string;
  reasons: BracketReason[];
  game_changers: string[];
  mass_land_denial: { card: string; why: string }[];
  extra_turns: string[];
  combos: ComboRow[];
  combos_checked: boolean;
  speed: {
    measured: boolean;
    win_milestones: string[];
    /** The kill clock (every opponent out) counts as a win too. */
    kill_clock: boolean;
    rows: { bracket: number; turns: number; win_by_pct: number; too_fast: boolean }[];
    bracket: number | null;
    too_fast_pct: number;
    /** Games that reached any win within the horizon, and those where the kill clock came first. */
    won_pct?: number;
    first_by_kill_pct?: number;
  };
  /** Wizards: bracket 3 allows no two-card infinite combos early in the game. */
  early_combos: {
    measured: boolean;
    turn: number;
    pct: number;
    too_early: boolean;
    combos: { label: string; pct: number }[];
    too_fast_pct: number;
  };
  notes: string[];
  caveats: string[];
  names: Record<string, string>;
  min_turns: Record<string, number>;
}

export interface Imported {
  kind: "imported";
  site: string;
  url: string;
  name: string;
  text: string;
  commanders: string[];
  notes: string[];
}

export interface PasteNeeded {
  kind: "paste";
  site: string;
  url: string;
  reason: string;
  steps: string[];
}

export interface SiteRow {
  site: string;
  import: "link" | "paste";
  example: string;
  note: string;
}

export interface Status {
  version: string;
  cards: "loading" | "refreshing" | "ready" | "error";
  /** The last failure; set while "ready" too when an older copy is in use. */
  cards_error: string | null;
  /** When the data in use was loaded (seconds since 1970), and whether a retry is scheduled. */
  cards_loaded_at: number | null;
  cards_retrying: boolean;
  card_count: number;
  offline: boolean;
  credit: string;
  /** On-track bar (percent of games) by Commander bracket, keyed "1" to "5". */
  brackets: Record<string, number>;
  default_on_track_pct: number;
  bracket_names: Record<string, string>;
  /** Wizards' "play at least N turns" per bracket, keyed "1" to "4". */
  bracket_min_turns: Record<string, number>;
  combos: "loading" | "refreshing" | "ready" | "error" | "off";
  combo_count: number;
  combos_error: string | null;
  combos_loaded_at: number | null;
  combos_retrying: boolean;
  combos_credit: string;
}

export interface Job<T> {
  id: string;
  kind: string;
  state: "queued" | "running" | "done" | "error";
  phase: string;
  done: number;
  total: number;
  result?: T;
  error?: string;
}

export interface Metric {
  metric: string;
  a: number;
  b: number;
  diff: number;
  ci95: number;
  digits: number;
  unit: string;
  significant: boolean;
  meaningful?: boolean;
  key?: string;
}

export interface MilestoneStatus {
  id: string;
  label: string;
  description: string;
  target_turn: number | null;
  target_from: number | null;
  /** "T5" or "T4 to T6"; "" with no target. */
  target_text: string;
  by_turn_pct: number[];
  turn_at_bar: number | null;
  never_pct: number;
  by_target_pct: number | null;
  /** With a range, the share of games there by its first turn. */
  by_from_pct: number | null;
  on_track: boolean | null;
  gap_pp: number | null;
  win: boolean;
  auto: boolean;
  url: string;
}

export type Severity = "problem" | "warning" | "info" | "ok";

export interface Finding {
  area: string;
  severity: Severity;
  title: string;
  detail: string;
  evidence: string[];
  experiments: string[];
  threshold: string | null;
}

export interface ExperimentRow {
  id: string;
  area: string;
  title: string;
  description: string;
  cards_out: string[];
  cards_in: string[];
  games: number;
  milestones: { id: string; label: string; target_turn: number | null; on_track?: Metric; turn: Metric }[];
  deck: Metric[];
}

export interface StuckCard {
  name: string;
  role: string;
  tier: number;
  mana_value: number;
  held: boolean;
  drawn_pct: number;
  stuck_pct: number;
  cast_when_drawn_pct: number;
  avg_turns_waiting: number | null;
}

export interface RoleRow {
  role: string;
  label: string;
  count: number;
  held: boolean;
  avg_in_hand: number;
  two_plus_in_hand_pct: number;
}

export interface CheckSection {
  on_track_pct: number;
  bracket: BracketEstimate;
  on_track_basis: string;
  focus_turn: number;
  focus_reason: string;
  verdict: { status: "on_track" | "off_track" | "no_targets"; headline: string; on_track: number; targeted: number };
  milestones: MilestoneStatus[];
  findings: Finding[];
  turns: {
    by_turn_pct: Record<string, number[]>;
    mana_by_turn: number[];
    spent_by_turn: number[];
    lands_by_turn: number[];
    land_drop_pct_by_turn: number[];
    colour_screw_pct_by_turn: number[];
    colour_screw_plan_pct_by_turn: number[];
  };
  stuck_cards: StuckCard[];
  roles: RoleRow[];
  experiments: ExperimentRow[];
  experiment_games: number;
  skipped_experiments: string[];
  caveats: string[];
  heuristics: Record<string, number>;
}

/** How fast the deck kills a table that never blocks or interacts. */
export interface KillClock {
  opponents: number;
  starting_life: number;
  all_out_by_turn_pct: number[];
  first_out_by_turn_pct: number[];
  /** Average life the opponents have lost by each turn, all together (an opponent who is out counts as losing all of it). */
  life_lost_by_turn: number[];
  median: number | null;
  p25: number | null;
  p75: number | null;
  never_pct: number;
  /** How the last opponent went out, as a share of games that killed the table. */
  how: Record<string, number>;
  definition: string;
}

export interface Report {
  credit: string;
  deck: { name: string; commanders: string[]; identity: string; library_size: number };
  warnings: WarningRow[];
  static: StaticStats;
  cards: CardRow[];
  sim?: { kill_clock?: KillClock; board_limit?: { limit: number; games: number; examples: number[] } };
  settings: {
    seed: number;
    iterations: number;
    horizon_turns: number;
    game: string;
    opponents?: number;
    mulligan_policy: string;
    land_policy: string;
    cast_policy: string;
    combat_policy?: string;
    commander_tax: string;
    elapsed_seconds?: number;
    milestones_are_default: boolean;
    land_count_wanted?: string | null;
  };
  check: CheckSection;
  advice?: Advice;
  milestone_settings: Milestone[];
}

/** A paired measure from the advice: effect is +1 when the changed list is faster or more reliable, -1 slower, 0 inside its interval. */
export interface AdviceMetric extends Metric {
  effect: number;
  id?: string;
  targeted?: boolean;
}

export interface AdviceMeasures {
  win_turn?: AdviceMetric;
  win_by?: AdviceMetric;
  early_combo?: AdviceMetric;
  milestones: AdviceMetric[];
}

export interface Recommendation {
  kind: "cut" | "swap" | "add" | "result" | "warning" | "info" | "keep";
  title: string;
  detail: string;
  cards: string[];
  /** rule, measured, check or not simulated */
  basis: string;
  basis_text: string;
}

export interface AdviceSwap {
  card: string;
  replaced_by: string;
  measures: AdviceMeasures;
  /** lower: why the card was picked to measure */
  why_measured?: string;
  milestone_card?: boolean;
  /** lower: false when the card's text is only partly read, so only what the simulator models of it is measured */
  fully_read?: boolean;
  /** consistency and power: share of games it sat in hand uncast by the focus turn, and whether nothing got worse without it */
  stuck_pct?: number;
  dead_weight?: boolean;
}

export interface SpeedState {
  turn: number | null;
  win_by_pct: number | null;
  early_pct: number | null;
  over: string[];
  limit_pct: number;
}

export interface Scorecard {
  bracket: { estimate: number; name: string; stated: number | null; headline: string; reasons: string[] };
  speed: {
    measured: boolean;
    won_pct?: number;
    horizon?: number;
    median_win_turn?: number | null;
    fast_quarter_turn?: number | null;
    speed_bracket?: number | null;
    too_fast_pct?: number;
    at_estimate?: { bracket: number; turn: number; pct: number; limit: number; too_fast: boolean; top_end: boolean } | null;
  };
  consistency: {
    bar: number;
    targeted: number;
    on_track: number;
    mulligan_pct: number;
    screw_pct: number;
    flood_pct: number;
    screw_rule: string;
    flood_rule: string;
    colour_screw_pct: number;
    stall_pct: number;
    focus_turn: number;
  };
  lines: string[];
}

export interface Advice {
  goal: Goal;
  label: string;
  question: string;
  aim_bracket: number | null;
  seed: number;
  scorecard: Scorecard;
  target_bracket: number;
  target_name: string;
  target_reason: string;
  recommendations: Recommendation[];
  method: string[];
  measured?: boolean;
  swaps?: AdviceSwap[];
  swap_games?: number;
  /** lower */
  speed_turn?: number | null;
  before?: SpeedState;
  plan?: {
    cuts: { card: string; why: string; rule: boolean; replaced_by: string; milestone_card: boolean }[];
    games: number;
    rounds: number;
    after: SpeedState;
    estimate: number;
    estimate_name: string;
    estimate_reasons: string[];
    meets_target: boolean;
    measures: AdviceMeasures;
  } | null;
  /** consistency and power: the cards that do nothing, swapped together (rocks, and for consistency also draw twos) */
  packages?: { style: "rock" | "draw"; cards: string[]; replaced_by: string; replaced_by_words: string; games: number; measures: AdviceMeasures }[];
  partly_read?: string[];
  /** power: the deck check's experiments that bring the average win sooner */
  faster?: { id: string; title: string; description: string; games: number; win_turn: AdviceMetric; trade_off: boolean }[];
  game_changers?: { limit: number | null; have: number; room: number | null; options: string[] };
  one_card_away?: { add: string; with: string; results: string[]; infinite: boolean; wins: boolean; game_changer: boolean; url: string }[];
}

export interface CompareResult {
  name_a: string;
  name_b: string;
  comparison: {
    paired: boolean;
    milestones: { id: string; label: string; reached: Metric; turn: Metric; per_game?: { b_earlier_pct: number; same_pct: number; b_later_pct: number } }[];
    deck: Metric[];
  };
  diff: { only_in_a: [string, number][]; only_in_b: [string, number][]; commanders_a: string[]; commanders_b: string[] };
  status_a: MilestoneStatus[];
  status_b: MilestoneStatus[];
  warnings_a: WarningRow[];
  warnings_b: WarningRow[];
  settings: { seed: number; iterations: number; horizon_turns: number; game: string; on_track_pct: number; bracket: number | null; on_track_basis: string };
  credit: string;
}
