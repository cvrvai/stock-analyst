import type {
  AiScreenerResult,
  FormattedReport,
  JobRecord,
  PredictionDetailPayload,
  SavedSnapshot,
  SavedStock,
  ScreenerTemplate,
  SearchHit,
  StockPayload,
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
  stock: (ticker: string, timeframe = "1D", includeForecast = true) =>
    fetchJson<StockPayload>(
      `/api/stock/${encodeURIComponent(ticker)}?timeframe=${encodeURIComponent(timeframe)}&include_forecast=${includeForecast}`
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
  screenerTemplates: () => fetchJson<ScreenerTemplate[]>("/api/screener/templates"),
  runAiScreener: (prompt: string, refresh = false) =>
    fetchJson<AiScreenerResult>("/api/screener/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, refresh }),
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
