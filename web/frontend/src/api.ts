import type {
  AiScreenerResult,
  BacktestValidationPayload,
  CopilotResponse,
  FormattedReport,
  GeminiLatestPayload,
  GeminiPerformancePayload,
  GeminiResearchReport,
  JobRecord,
  PositionSizing,
  PredictionDetailPayload,
  PriceAlert,
  SavedSnapshot,
  SavedStock,
  ScreenerTemplate,
  SearchHit,
  StockPayload,
  StockV2Analysis,
  UniverseTicker,
} from "./types";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => fetchJson<Record<string, any>>("/api/health"),
  universe: () => fetchJson<UniverseTicker[]>("/api/universe"),
  search: (q: string) => fetchJson<SearchHit[]>(`/api/search?q=${encodeURIComponent(q)}`),
  overview: (refresh = false) =>
    fetchJson<Record<string, any>>(`/api/overview?refresh=${refresh ? "true" : "false"}`),
  stock: (ticker: string, timeframe = "1D", includeForecast = true, includeExtended = false) =>
    fetchJson<StockPayload>(
      `/api/stock/${encodeURIComponent(ticker)}?timeframe=${encodeURIComponent(timeframe)}&include_forecast=${includeForecast}&include_extended=${includeExtended}`
    ),
  stockMtf: (ticker: string) =>
    fetchJson<Record<string, any>>(`/api/stock/${encodeURIComponent(ticker)}/mtf`),
  analyzeStock: (ticker: string, opts: { persist: boolean; show_sma_in_png: boolean; full_forecast: boolean }) =>
    fetchJson<JobRecord>(`/api/stock/${encodeURIComponent(ticker)}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(opts),
    }),
  saved: () =>
    fetchJson<{ stocks: SavedStock[]; snapshots: SavedSnapshot[]; reports: FormattedReport[] }>("/api/saved"),
  saveStock: (body: { ticker: string; company_name?: string; sector?: string; note?: string }) =>
    fetchJson<SavedStock>("/api/saved/stocks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  removeSavedStock: (ticker: string) =>
    fetchJson<{ deleted: boolean; ticker: string }>(`/api/saved/stocks/${encodeURIComponent(ticker)}`, {
      method: "DELETE",
    }),
  saveSnapshot: (body: {
    ticker: string;
    company_name?: string;
    price?: number | null;
    overall_verdict?: string;
    tf_4h_verdict?: string;
    tf_1d_verdict?: string;
    tf_1w_verdict?: string;
    note?: string;
    payload?: Record<string, any>;
  }) =>
    fetchJson<SavedSnapshot>("/api/saved/snapshots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  removeSnapshot: (snapshotId: string) =>
    fetchJson<{ deleted: boolean; snapshot_id: string }>(
      `/api/saved/snapshots/${encodeURIComponent(snapshotId)}`,
      { method: "DELETE" }
    ),
  predictions: (params: Record<string, string>) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v && v !== "all") qs.set(k, v);
    }
    return fetchJson<Record<string, any>>(`/api/predictions?${qs.toString()}`);
  },
  predictionDetail: (id: string) =>
    fetchJson<PredictionDetailPayload>(`/api/predictions/${encodeURIComponent(id)}`),
  research: () => fetchJson<Record<string, any>>("/api/research"),
  automations: () => fetchJson<Record<string, any>>("/api/automations"),
  geminiResearch: (params?: { report_type?: string; ticker?: string; origin?: string; direction?: string }) => {
    const qs = new URLSearchParams();
    if (params) {
      for (const [k, v] of Object.entries(params)) {
        if (v && v !== "all") qs.set(k, v);
      }
    }
    return fetchJson<{
      reports: GeminiResearchReport[];
      counts_by_type: Record<string, number>;
      performance: GeminiPerformancePayload;
    }>(`/api/gemini-research?${qs.toString()}`);
  },
  geminiLatest: (ticker: string, horizon = "swing") =>
    fetchJson<GeminiLatestPayload>(
      `/api/gemini-research/latest/${encodeURIComponent(ticker)}?horizon=${encodeURIComponent(horizon)}`
    ),
  geminiPerformance: () => fetchJson<GeminiPerformancePayload>("/api/gemini-research/performance"),
  triggerGeminiEvaluate: () =>
    fetchJson<{ evaluation: Record<string, any>; performance: GeminiPerformancePayload }>(
      "/api/gemini-research/evaluate",
      { method: "POST" }
    ),
  screenerTemplates: () => fetchJson<ScreenerTemplate[]>("/api/screener/templates"),
  runAiScreener: (prompt: string, refresh = false) =>
    fetchJson<AiScreenerResult>("/api/screener/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, refresh }),
    }),
  analysisV2: (ticker: string, timeframe = "1D", horizon = "swing", riskBudget = 100, accountSize = 10000) =>
    fetchJson<StockV2Analysis>(
      `/api/stock/${encodeURIComponent(ticker)}/analysis-v2?timeframe=${encodeURIComponent(timeframe)}&horizon=${encodeURIComponent(horizon)}&risk_budget=${riskBudget}&account_size=${accountSize}`
    ),
  copilotChat: (body: { ticker: string; timeframe: string; message: string; risk_budget?: number; account_size?: number }) =>
    fetchJson<CopilotResponse>("/api/copilot/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  backtestValidate: (ticker: string, years = 5) =>
    fetchJson<BacktestValidationPayload>(
      `/api/backtest/${encodeURIComponent(ticker)}/validate?years=${encodeURIComponent(String(years))}`
    ),
  positionSize: (body: { entry_price: number; stop_price: number; risk_budget_usd: number; account_size_usd: number }) =>
    fetchJson<PositionSizing>("/api/position-size", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  alerts: (ticker?: string) =>
    fetchJson<PriceAlert[]>(ticker ? `/api/alerts?ticker=${encodeURIComponent(ticker)}` : "/api/alerts"),
  createAlert: (body: {
    ticker: string;
    condition: string;
    target_price: number;
    note?: string;
    timeframe?: string;
    confirmation_type?: string;
    min_rvol?: number | null;
  }) =>
    fetchJson<PriceAlert>("/api/alerts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  deleteAlert: (alertId: string) =>
    fetchJson<{ deleted: boolean; alert_id: string }>(`/api/alerts/${encodeURIComponent(alertId)}`, {
      method: "DELETE",
    }),
  triggerEvaluate: () => fetchJson<JobRecord>("/api/jobs/evaluate", { method: "POST" }),
  triggerScan: (universe = "core_multi_sector") =>
    fetchJson<JobRecord>("/api/jobs/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ universe }),
    }),
  jobs: () => fetchJson<JobRecord[]>("/api/jobs"),
};

export function fmtUsd(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `$${v.toFixed(2)}`;
}

export function fmtPct(v: number | null | undefined, signed = false): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const prefix = signed && v > 0 ? "+" : "";
  return `${prefix}${v.toFixed(2)}%`;
}

export function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toFixed(digits);
}
