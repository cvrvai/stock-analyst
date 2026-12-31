export type ThemePref = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";
export type NavPage = "home" | "screener" | "analyze" | "ai-research" | "automations" | "saved" | "alerts" | "track";

export interface MarketSessionInfo {
  session: string;
  tone: "positive" | "warning" | "neutral";
  et_time: string;
  local_time: string;
  timezone: string;
  is_after_10am_window?: boolean;
  is_opening_chop?: boolean;
  is_regular_hours?: boolean;
}

export interface FirstLookGate {
  id: string;
  short_label: string;
  rule: string;
  status: "pass" | "fail" | "standby" | "wait" | "na";
  passed: boolean;
  value: string;
  level?: number | null;
}

export interface FirstLookChecklistPayload {
  passed_count: number;
  price_gates_passed: number;
  total_gates: number;
  verdict: string;
  evaluation_mode: string;
  et_time: string;
  ict_time: string;
  scanner_a: {
    in_play: boolean;
    gap_pct: number | null;
    rvol: number | null;
    catalyst_count: number;
  };
  levels: {
    pdh: number | null;
    pdl: number | null;
    pmh: number | null;
    pml: number | null;
    hod: number | null;
    lod: number | null;
    prev_day_close: number | null;
    sma_200_daily: number | null;
  };
  gates: FirstLookGate[];
}

export interface SessionLevelsPayload {
  pdh: number | null;
  pdl: number | null;
  prev_day_close: number | null;
  today_open: number | null;
  sma_200_daily: number | null;
  gap_pct: number | null;
  rvol_daily: number | null;
  pmh: number | null;
  pml: number | null;
  hod: number | null;
  lod: number | null;
  prior_hod?: number | null;
  session_date?: string | null;
}

export interface StructureZone {
  kind: "supply" | "demand";
  start_date: string;
  bottom: number;
  top: number;
  strength: number;
  status: string;
}

export type StrategyPlaybookKey =
  | "squeeze"
  | "breakout"
  | "smc"
  | "trend_fib"
  | "divergence"
  | "reversal"
  | "heikin_trend";

export type StrategyAutomationMode = "off" | "auto" | StrategyPlaybookKey;

export interface StrategyPlaybook {
  key: StrategyPlaybookKey;
  name: string;
  short_name: string;
  evidence_tier?: 1 | 2 | 3;
  tier_label?: string;
  auto_eligible?: boolean;
  exit_style?: string;
  signal_count: number;
  match_score: number;
  active: boolean;
  bias: "Bullish" | "Bearish" | "Neutral";
  signals: string[];
  layers: string[];
  lower_panel: string;
}

export interface OrthogonalFactorsPayload {
  regime: {
    label: string;
    direction: "Bullish" | "Bearish" | "Neutral";
    confirmed: boolean;
    summary: string;
  };
  volatility: {
    label: string;
    state: "Squeeze" | "Normal" | "Expanded";
    bbw_pctile: number | null;
    atr_pct: number | null;
    confirmed: boolean;
    summary: string;
  };
  liquidity_flow: {
    label: string;
    direction: "Accumulation" | "Distribution" | "Neutral";
    mfi_14: number | null;
    vol_zscore_20: number | null;
    rvol_20: number | null;
    above_vwap: boolean | null;
    confirmed: boolean;
    summary: string;
  };
  independent_count: number;
  agreement: string;
  collinearity_note: string;
}

export interface StrategyAutomationPayload {
  recommended_key: StrategyPlaybookKey;
  recommended_name: string;
  reason: string;
  orthogonal_factors?: OrthogonalFactorsPayload | null;
  playbooks: StrategyPlaybook[];
}

export interface ExecutionReality {
  timeframe: string;
  rt_cost_per_share: number;
  c_r: number;
  friction_pct_of_1r: number;
  p_zero_tp1_pct: number | null;
  p_star_tp1_pct: number | null;
  p_star_tp2_pct: number | null;
  friction_drag_pp: number | null;
  friction_cliff_warning: boolean;
  friction_note: string;
  dynamic_trailing_exit: {
    ema_20: number | null;
    sma_20: number | null;
    rule: string;
  };
  risk_survival: {
    risk_pct_of_account: number;
    recommended_range_pct: string;
    max_recommended_risk_usd: number;
    risk_cap_exceeded: boolean;
    daily_loss_stop: string;
    note: string;
  };
}

export interface ValidationGateRow {
  id: string;
  name: string;
  status: "PASS" | "WARN" | "FAIL";
  metric: string;
  detail: string;
}

export interface BacktestValidationPayload {
  ticker: string;
  years: number;
  strategy?: string;
  sample_period?: string;
  total_trades?: number;
  avg_hold_bars?: number;
  win_rate_pct?: number;
  profit_factor?: number;
  total_return_pct?: number;
  max_drawdown_pct?: number;
  final_equity?: number;
  execution_assumptions?: string;
  error?: string;
  validation_gates?: {
    overall_verdict: string;
    passed_count: number;
    total_gates: number;
    summary: string;
    gates: ValidationGateRow[];
    dsr: {
      n_obs: number;
      n_trials: number;
      sharpe_annualized: number;
      skewness: number;
      excess_kurtosis: number;
      expected_null_max_sr: number;
      dsr_probability: number;
      passes_dsr_95: boolean;
      sample_depth_ok: boolean;
    };
    parameter_stability: {
      neighbors: {
        ema_fast: number;
        ema_slow: number;
        is_base: boolean;
        n_trades: number;
        total_return_pct: number;
        win_rate_pct: number;
        profit_factor: number;
      }[];
      base_return_pct: number;
      min_return_pct: number;
      max_return_pct: number;
      sign_flip: boolean;
      all_positive: boolean;
      stable: boolean;
    };
    null_benchmark: {
      n_simulations: number;
      strategy_return_pct: number;
      random_median_return_pct: number;
      random_p95_return_pct: number;
      percentile_rank: number;
      p_value: number;
      buy_and_hold_return_pct: number;
      buy_and_hold_sharpe: number;
      beats_random_p95: boolean;
      beats_buy_and_hold: boolean;
    };
  };
}

export interface FairValueGap {
  kind: "bullish" | "bearish";
  idx: number;
  date: string;
  bottom: number;
  top: number;
  gap_pct: number;
  status: "unfilled" | "partially_filled" | "mitigated";
}

export interface DivergenceSignal {
  kind: "bullish" | "bearish";
  indicator: "rsi" | "macd";
  idx1: number;
  idx2: number;
  date1: string;
  date2: string;
  price1: number;
  price2: number;
  osc1: number;
  osc2: number;
  summary: string;
}

export interface CandlestickPatternSignal {
  name: string;
  bias: "bullish" | "bearish" | "neutral";
  idx: number;
  date: string;
  price: number;
  description: string;
}

export interface StructurePayload {
  structure_regime: string;
  swings: { idx: number; date: string; kind: "high" | "low"; label: string; price: number }[];
  bos_choch: { idx: number; date: string; type: "BOS" | "CHoCH"; direction: "bullish" | "bearish"; level: number }[];
  supply_zones: StructureZone[];
  demand_zones: StructureZone[];
  consolidation_zone: { start_date: string; end_date: string; top: number; bottom: number; range_pct: number } | null;
  volume_spikes: { date: string; rvol: number; price: number; direction: "up" | "down" }[];
  immediate_resistance: number | null;
  major_resistance: number | null;
  immediate_support: number | null;
  major_support: number | null;
  pdh: number | null;
  pdl: number | null;
  pmh?: number | null;
  pml?: number | null;
  hod?: number | null;
  lod?: number | null;
  sma_200_daily?: number | null;
  prev_day_close?: number | null;
  gap_pct?: number | null;
  fair_value_gaps?: FairValueGap[];
  divergences?: DivergenceSignal[];
  candlestick_patterns?: CandlestickPatternSignal[];
}

export interface VolumeProfileBin {
  price_low: number;
  price_high: number;
  price_mid: number;
  volume: number;
  pct_of_max: number;
  is_poc: boolean;
}

export interface PositionSizing {
  entry_price: number;
  stop_price: number;
  risk_per_share: number;
  stop_distance_pct?: number;
  risk_budget_usd: number;
  account_size_usd: number;
  shares: number;
  position_value_usd: number;
  account_allocation_pct: number;
  max_planned_loss_usd: number;
  capped_by_account: boolean;
  direction: string;
  risk_pct_of_account?: number;
  max_recommended_risk_usd?: number;
  risk_cap_exceeded?: boolean;
  risk_survival_note?: string;
}

export interface TradePlan {
  ticker: string;
  has_valid_setup: boolean;
  setup_name: string;
  direction: string;
  status_label: string;
  status_tone: string;
  ai_action: string;
  current_price: number;
  entry_zone: { low: number; high: number; mid: number };
  entry_confirmation: string;
  stop_loss: number;
  take_profit_1: number;
  take_profit_2: number;
  take_profit_3: number | null;
  rr_ratios: { tp1: number; tp2: number; tp3: number };
  invalidation: string;
  holding_period: string;
  position_sizing: PositionSizing;
  execution_reality?: ExecutionReality;
  supporting_evidence: string[];
  opposing_evidence: string[];
  chart_zones: {
    entry: { low: number; high: number };
    risk: { low: number; high: number };
    reward: { low: number; high: number };
  };
  conditional_plan?: ConditionalPlan;
  scenarios: Record<
    "bullish" | "bearish" | "neutral",
    {
      title: string;
      confirmation_level?: string;
      expected_direction?: string;
      next_resistance?: string;
      trading_range?: string;
      reason_to_wait?: string;
      confirmation_required?: string;
      breakdown_level?: string;
      next_support?: string;
      what_must_happen: string;
      confirmation: string;
      invalidation: string;
      key_levels: string[];
      action_to_monitor: string;
    }
  >;
}

export type InvestmentHorizon = "day" | "swing" | "investing";

export interface PriceLevelRow {
  id: string;
  label: string;
  kind: "resistance" | "current" | "support";
  price: number;
  distance_pct: number | null;
}

export interface PriceLevelsPayload {
  current_price: number | null;
  second_resistance: number | null;
  major_resistance: number | null;
  immediate_resistance: number | null;
  immediate_support: number | null;
  major_support: number | null;
  second_support: number | null;
  near_resistance: boolean;
  near_support: boolean;
  price_position_state: string;
  ladder: PriceLevelRow[];
  note: string;
}

export interface EvidenceRow {
  factor: string;
  status: "Positive" | "Negative" | "Neutral" | "Missing data";
  explanation: string;
  tooltip: string;
}

export interface ConditionalPlan {
  is_hypothetical: boolean;
  bullish: {
    trigger_condition: string;
    required_close: string;
    required_rvol: string;
    potential_entry_zone: string;
    invalidation_level: string;
    potential_target: string;
    estimated_rr: string;
  };
  bearish: {
    breakdown_condition: string;
    confirmation_requirement: string;
    next_support: string;
    invalidation_condition: string;
  };
  neutral: {
    current_range: string;
    reason_for_waiting: string;
  };
}

export interface BottomSummary {
  final_verdict: string;
  tone: string;
  main_reason: string;
  biggest_risk: string;
  next_trigger: string;
  what_would_change: string;
}

export interface SmartAlertPreset {
  id: string;
  label: string;
  condition: string;
  target_price: number;
  timeframe: string;
  confirmation_type: string;
  min_rvol: number | null;
  note: string;
}

export interface HistoricalSimilarSetups {
  sample_count: number;
  success_rate_pct: number | null;
  avg_return_pct: number | null;
  max_drawdown_pct: number | null;
  horizon_bars: number;
  criteria: string;
  note: string;
}

export interface FinalConclusion {
  label:
    | "STRONG BULLISH SETUP"
    | "BULLISH SETUP"
    | "WAIT FOR CONFIRMATION"
    | "NO VALID SETUP"
    | "BEARISH SETUP"
    | "STRONG BEARISH SETUP"
    | "INSUFFICIENT DATA";
  tone: "positive" | "negative" | "warning" | "neutral";
  market_direction: "Bullish" | "Neutral" | "Bearish";
  setup_quality: number;
  current_decision: "Confirmed setup" | "Wait" | "No valid setup";
  active_scenario: "bullish" | "neutral" | "bearish";
  next_trigger: string;
  explanation: string;
  price_position_state?: string;
  setup_quality_label?: string;
  short_term_outlook?: string;
  medium_term_outlook?: string;
  long_term_outlook?: string;
  upside_pct?: number | null;
  downside_pct?: number | null;
  horizon?: InvestmentHorizon;
  holding_period?: string;
  evidence_table?: EvidenceRow[];
  why: {
    bullish_evidence: string[];
    bearish_evidence: string[];
    missing_confirmation: string[];
    what_would_change: string[];
  };
}

export interface FibonacciSummary {
  swing_high: number;
  swing_low: number;
  direction: string;
  levels: { ratio: number; label: string; price: number }[];
}

export interface StockV2Analysis {
  ticker: string;
  resolved_from?: string | null;
  company_name: string;
  sector: string;
  timeframe: string;
  horizon?: InvestmentHorizon;
  horizon_label?: string;
  horizon_timeframes?: string[];
  current_price: number;
  chg_1d_pct: number;
  data_as_of: string;
  data_freshness: string;
  limitations: string[];
  market_session: MarketSessionInfo;
  session_levels?: SessionLevelsPayload;
  first_look_checklist?: FirstLookChecklistPayload;
  lead_table: { field: string; result: string; tone: string }[];
  final_conclusion: FinalConclusion;
  bottom_summary?: BottomSummary;
  price_levels?: PriceLevelsPayload;
  smart_alert_presets?: SmartAlertPreset[];
  historical_similar_setups?: HistoricalSimilarSetups;
  fibonacci_levels: FibonacciSummary | null;
  setup_scoring: {
    total_score: number;
    max_score: number;
    components: { name: string; points: number; max_points: number; reason: string }[];
    directional_bias: string;
    setup_status: string;
    setup_status_tone: string;
    data_quality: string;
    disclaimer: string;
  };
  trade_plan: TradePlan;
  mtf_alignment: Record<string, any> | null;
  structure: StructurePayload;
  strategy_automation?: StrategyAutomationPayload;
  modules: Record<string, any>;
  conflicting_evidence: string[];
  missing_data: string[];
}

export interface CopilotChartAction {
  type: "draw_level" | "enable_auto" | "toggle_trade_plan";
  price?: number;
  label?: string;
  color?: string;
  key?: string;
  value?: boolean;
}

export interface CopilotResponse {
  ticker: string;
  timeframe: string;
  reply: string;
  bullets: string[];
  tools_called: string[];
  chart_actions: CopilotChartAction[];
  created_alert: PriceAlert | null;
  backtest_summary: Record<string, any> | null;
  position_sizing: PositionSizing | null;
}

export interface PriceAlert {
  alert_id: string;
  ticker: string;
  condition: string;
  target_price: number;
  note: string;
  timeframe?: string;
  confirmation_type?: string;
  min_rvol?: number | null;
  status: string;
  triggered_at: string | null;
  created_at: string;
}

export interface ScreenerTemplate {
  id: string;
  title: string;
  prompt: string;
  category: string;
  description: string;
}

export interface ScreenerFilter {
  id: string;
  label: string;
  field: string;
  rule: string;
  reason: string;
}

export interface ScreenerColumn {
  key: string;
  label: string;
  type: "text" | "usd" | "pct" | "pct_signed" | "number" | "num1" | "num2" | "num3" | "vol" | "badge" | "gates";
  align: "left" | "right";
}

export interface AiScreenerResult {
  mapped: boolean;
  prompt: string;
  error_message?: string;
  as_of?: string | null;
  market_session?: MarketSessionInfo;
  universe_scanned?: number;
  match_count?: number;
  sort_by?: string;
  sort_dir?: "ascending" | "descending";
  market_note?: string | null;
  filters: ScreenerFilter[];
  columns: ScreenerColumn[];
  explanation: string[];
  rows: Record<string, any>[];
}

export interface SearchHit {
  ticker: string;
  company_name: string;
  sector: string;
}

export interface SavedStock {
  ticker: string;
  company_name: string;
  sector: string;
  note: string;
  created_at: string;
  updated_at: string;
  price: number | null;
  ema_alignment: string | null;
  overall_verdict: string | null;
  tf_4h: string | null;
  tf_1d: string | null;
  tf_1w: string | null;
}

export interface SavedSnapshot {
  snapshot_id: string;
  ticker: string;
  company_name: string;
  price: number | null;
  overall_verdict: string;
  tf_4h_verdict: string;
  tf_1d_verdict: string;
  tf_1w_verdict: string;
  note: string;
  created_at: string;
  payload: Record<string, any>;
}

export interface FormattedReport {
  type: string;
  title: string;
  updated_at: string;
  html_url: string | null;
  pdf_url: string | null;
}

export interface JobRecord {
  job_id: string;
  job_type: string;
  label: string;
  status: "queued" | "running" | "completed" | "failed";
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  progress_msg: string;
  result: Record<string, any> | null;
  error: string | null;
}

export interface UniverseTicker {
  ticker: string;
  sector: string;
}

export interface WatchlistItem {
  prediction_id: string;
  ticker: string;
  company_name: string;
  sector: string;
  current_price: number | null;
  predicted_price_10d: number | null;
  predicted_direction: string | null;
  selected_model: string | null;
  setup_category: string | null;
  breakout_score: number | null;
  entry_zone_low: number | null;
  entry_zone_high: number | null;
  target_zone_low: number | null;
  target_zone_high: number | null;
  invalidation_level: number | null;
  ema_20: number | null;
  ema_50: number | null;
  ema_200: number | null;
  sma_20: number | null;
  sma_50: number | null;
  sma_200: number | null;
  rsi_14: number | null;
  rvol_20: number | null;
  chart_html_url: string | null;
}

export interface StockPayload {
  ticker: string;
  resolved_from?: string | null;
  timeframe: string;
  include_extended?: boolean;
  data_as_of: string;
  data_source: string;
  data_freshness: string;
  limitations: string[];
  market_session?: MarketSessionInfo;
  session_levels?: SessionLevelsPayload;
  first_look_checklist?: FirstLookChecklistPayload;
  structure?: StructurePayload;
  strategy_automation?: StrategyAutomationPayload;
  volume_profile?: {
    bins: VolumeProfileBin[];
    poc_price: number | null;
    vah?: number | null;
    val?: number | null;
    session_anchor?: string;
    anchor_date?: string | null;
    poc_50?: number | null;
    poc_60?: number | null;
    poc_70?: number | null;
    poc_drift_pct?: number | null;
    poc_stable?: boolean | null;
    stability_note?: string;
    overnight_gap_pct?: number | null;
    large_gap_warning?: boolean;
    gap_note?: string | null;
  };
  ohlcv: {
    dates: string[];
    timestamps?: number[];
    is_extended?: boolean[];
    open: (number | null)[];
    high: (number | null)[];
    low: (number | null)[];
    close: (number | null)[];
    volume: (number | null)[];
    avg_vol_20: (number | null)[];
    rvol_20: (number | null)[];
    vol_zscore_20?: (number | null)[];
    mfi_14?: (number | null)[];
    bb_width?: (number | null)[];
    volume_spike: boolean[];
    ema_9?: (number | null)[];
    ema_20: (number | null)[];
    ema_50: (number | null)[];
    ema_100?: (number | null)[];
    ema_200: (number | null)[];
    anchored_vwap?: (number | null)[];
    sma_20: (number | null)[];
    sma_50: (number | null)[];
    sma_200: (number | null)[];
    rsi_14: (number | null)[];
    macd: (number | null)[];
    macd_signal: (number | null)[];
    macd_hist: (number | null)[];
    bb_upper?: (number | null)[];
    bb_mid?: (number | null)[];
    bb_lower?: (number | null)[];
    vwap_20?: (number | null)[];
    stoch_rsi_k?: (number | null)[];
    stoch_rsi_d?: (number | null)[];
    adx_14?: (number | null)[];
    plus_di_14?: (number | null)[];
    minus_di_14?: (number | null)[];
    atr_14?: (number | null)[];
    obv?: (number | null)[];
  };
  ema_info: Record<string, any>;
  sma_info: Record<string, any>;
  patterns: {
    structure: string;
    detected_pattern_names: string[];
    price_volume_divergence: any;
    nearest_support: number | null;
    nearest_resistance: number | null;
  };
  levels: {
    resistance: number | null;
    support: number | null;
    entry_low: number | null;
    entry_high: number | null;
    target_low: number | null;
    target_high: number | null;
    invalidation: number | null;
  };
  forecast: {
    selected_model: string;
    model_version_tag: string;
    confidence_label: string;
    limitations: string[];
    model_benchmarks: Record<string, any>;
    horizon_summaries: Record<string, any>;
    price_points: any[];
    neutral_indicators: any[];
  } | null;
  scored: Record<string, any> | null;
  fundamentals: Record<string, any> | null;
  news: { title: string; publisher: string; classification: string; link?: string }[];
}

export interface PredictionDetailPayload {
  prediction: Record<string, any>;
  chart_integrity: { valid: boolean; html_ok?: boolean; png_ok?: boolean };
  evaluation: Record<string, any>;
  historical: {
    dates: string[];
    open: (number | null)[];
    high: (number | null)[];
    low: (number | null)[];
    close: (number | null)[];
    ema_20: (number | null)[];
    ema_50: (number | null)[];
    ema_200: (number | null)[];
    sma_20: (number | null)[];
    sma_50: (number | null)[];
    sma_200: (number | null)[];
    rsi_14: (number | null)[];
  };
  price_points: any[];
  neutral_indicators: any[];
  actual_outcomes: any[];
}

export type GeminiReportType =
  | "morning_briefing"
  | "stock_research"
  | "post_market_review"
  | "weekly_outlook"
  | "monthly_evaluation";

export interface GeminiResearchSource {
  name: string;
  url: string;
  published: string;
  detail: string;
}

export interface GeminiResearchEvalRow {
  id: number;
  research_id: string;
  ticker: string;
  horizon_days: number;
  expiration_date: string;
  status: "pending" | "evaluated" | "invalidated" | "data_unavailable";
  reference_price: number | null;
  actual_price: number | null;
  return_pct: number | null;
  direction_correct: number | null;
  target_hit: number | null;
  invalidated: number | null;
  max_adverse_excursion_pct: number | null;
  benchmark_spy_return_pct: number | null;
  market_regime: string | null;
  evaluated_at_utc: string | null;
}

export interface GeminiResearchReport {
  id: number;
  research_id: string;
  report_type: GeminiReportType;
  ticker: string | null;
  company_name: string;
  sector: string;
  horizon: string;
  generated_at_utc: string;
  market_data_as_of: string;
  reference_price: number | null;
  market_direction: "Bullish" | "Neutral" | "Bearish";
  final_conclusion: string;
  summary: string;
  technical_outlook: string;
  fundamental_outlook: string;
  news_catalysts: string;
  main_opportunity: string;
  biggest_risk: string;
  what_would_change: string;
  supporting_evidence: string[];
  opposing_evidence: string[];
  key_support: number | null;
  key_resistance: number | null;
  target_price: number | null;
  invalidation_price: number | null;
  next_confirmation: string;
  main_risks: string[];
  data_sources: GeminiResearchSource[];
  research_origin: "gemini_manual" | "gemini_scheduled_automation";
  strategy_version: string;
  model_name: string;
  market_regime: string;
  quant_direction_at_time: string | null;
  quant_conclusion_at_time: string | null;
  agreement_status: "Aligned" | "Mixed" | "Conflicting" | "N/A";
  disagreement_reason: string;
  content_hash: string;
  evaluations?: GeminiResearchEvalRow[];
}

export interface GeminiLatestPayload {
  has_research: boolean;
  status_message: string;
  ticker: string;
  report: GeminiResearchReport | null;
  comparison: {
    quant_direction: string;
    quant_conclusion: string;
    gemini_direction: string;
    gemini_conclusion: string;
    agreement_status: "Aligned" | "Mixed" | "Conflicting" | "N/A";
    disagreement_reason: string;
  } | null;
  evaluations: GeminiResearchEvalRow[];
}

export interface GeminiPerfBucket {
  total: number;
  pending: number;
  evaluated: number;
  data_unavailable: number;
  directional_accuracy_pct: number | null;
  directional_sample_n: number;
  target_hit_rate_pct: number | null;
  invalidation_rate_pct: number | null;
  avg_return_pct: number | null;
  avg_mae_pct: number | null;
  spy_avg_return_pct: number | null;
}

export interface GeminiPerformancePayload {
  total_gemini_reports: number;
  gemini_overall: GeminiPerfBucket;
  combined_aligned: GeminiPerfBucket;
  by_horizon: Record<string, GeminiPerfBucket>;
  by_regime: Record<string, GeminiPerfBucket>;
  quantitative_engine: {
    live_forward: { total?: number; pending?: number; evaluated: number; directional_accuracy_pct: number | null; avg_mape_pct: number | null };
    historical_replay: { total?: number; pending?: number; evaluated: number; directional_accuracy_pct: number | null; avg_mape_pct: number | null };
  };
  recommendations: string[];
}

export type EvidenceSource = "quantitative" | "gemini" | "market_data";

export type EvidenceCategory =
  | "checklist"
  | "support"
  | "resistance"
  | "consolidation"
  | "trend"
  | "moving_average"
  | "volume"
  | "rsi"
  | "macd"
  | "candlestick"
  | "fvg"
  | "divergence"
  | "strategy"
  | "breakout"
  | "breakdown";

export type EvidenceStatus = "observed" | "interpreted" | "conditional" | "unverified";

export type ScenarioKey = "bullish" | "bearish" | "neutral";

export type ResearchViewMode = "standard" | "research" | "fullscreen";

export interface ChartEvidenceRef {
  startIdx?: number;
  endIdx?: number;
  startTime?: number;
  endTime?: number;
  price?: number;
  upperPrice?: number;
  lowerPrice?: number;
  objectivePrice?: number;
  invalidationPrice?: number;
  indicator?: "ema" | "sma" | "rsi" | "macd" | "volume";
  candleIndices?: number[];
  candleTimes?: number[];
  swingPoints?: { idx: number; price: number; label: string; kind: "high" | "low" }[];
  trendline?: { p1: { idx: number; price: number }; p2: { idx: number; price: number } };
  divergenceLine?: { idx1: number; price1: number; idx2: number; price2: number; indicator: "rsi" | "macd"; kind: "bullish" | "bearish" };
  sessionLevels?: { key: string; label: string; price: number; passed?: boolean; color?: string }[];
  label?: string;
}

export interface AnalysisEvidence {
  id: string;
  orderLabel: string;
  title: string;
  symbol: string;
  timeframe: string;
  asOf: string;
  source: EvidenceSource;
  category: EvidenceCategory;
  observation: string;
  evidence: string;
  interpretation: string;
  invalidation?: string;
  calculation?: string;
  actionLabel?: string;
  status: EvidenceStatus;
  chartAvailable: boolean;
  chartReferences: ChartEvidenceRef;
  checklistGates?: FirstLookGate[];
  strategyPlaybooks?: StrategyPlaybook[];
  recommendedStrategyKey?: StrategyPlaybookKey;
  orthogonal_factors?: OrthogonalFactorsPayload | null;
  sourceReferences?: { name: string; url?: string; detail?: string }[];
}
