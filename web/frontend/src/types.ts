export type ThemePref = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";
export type NavPage = "home" | "screener" | "analyze" | "saved" | "track";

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
  type: "text" | "usd" | "pct" | "pct_signed" | "number" | "num1" | "num2" | "num3" | "vol" | "badge";
  align: "left" | "right";
}

export interface AiScreenerResult {
  mapped: boolean;
  prompt: string;
  error_message?: string;
  as_of?: string | null;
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
  data_as_of: string;
  data_source: string;
  data_freshness: string;
  limitations: string[];
  ohlcv: {
    dates: string[];
    timestamps?: number[];
    open: (number | null)[];
    high: (number | null)[];
    low: (number | null)[];
    close: (number | null)[];
    volume: (number | null)[];
    avg_vol_20: (number | null)[];
    rvol_20: (number | null)[];
    volume_spike: boolean[];
    ema_20: (number | null)[];
    ema_50: (number | null)[];
    ema_200: (number | null)[];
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
