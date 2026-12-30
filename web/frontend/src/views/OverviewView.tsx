import { useEffect, useMemo, useState } from "react";
import { RefreshCw, ExternalLink, TrendingUp } from "lucide-react";
import { api, fmtNum, fmtPct, fmtUsd } from "../api";
import { PlotlyChart } from "../components/PlotlyChart";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
import type { ResolvedTheme, WatchlistItem } from "../types";

interface Props {
  theme: ResolvedTheme;
  onSelectTicker: (ticker: string) => void;
}

export function OverviewView({ theme, onSelectTicker }: Props) {
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(refresh = false) {
    if (refresh) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const res = await api.overview(refresh);
      setData(res);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }

  useEffect(() => {
    load(false);
  }, []);

  const isDark = theme === "dark";
  const sectorRows: any[] = data?.market_intel?.sector_rotation || [];

  const sectorChart = useMemo(() => {
    const sorted = [...sectorRows].sort(
      (a, b) => (a.rel_strength_1m_pct ?? -999) - (b.rel_strength_1m_pct ?? -999)
    );
    return {
      data: [
        {
          type: "bar",
          orientation: "h",
          x: sorted.map((s) => s.rel_strength_1m_pct ?? 0),
          y: sorted.map((s) => `${s.sector} (${s.etf})`),
          marker: {
            color: sorted.map((s) =>
              (s.rel_strength_1m_pct ?? 0) >= 0 ? (isDark ? "#4ADE80" : "#15803D") : isDark ? "#F87171" : "#DC2626"
            ),
          },
          hovertemplate: "%{y}<br>1M RS vs S&P 500: %{x:+.2f}%<extra></extra>",
        },
      ],
      layout: {
        paper_bgcolor: isDark ? "#111827" : "#FFFFFF",
        plot_bgcolor: isDark ? "#111827" : "#FFFFFF",
        font: { color: isDark ? "#E2E8F0" : "#0F172A", family: "Inter, sans-serif", size: 11.5 },
        margin: { l: 175, r: 24, t: 10, b: 36 },
        xaxis: { title: "1M Relative Strength vs SPY (%)", gridcolor: isDark ? "#1F2937" : "#E2E8F0", zerolinecolor: "#94A3B8" },
        yaxis: { automargin: true },
      },
    };
  }, [sectorRows, isDark]);

  const sectorCols: ColumnDef<any>[] = [
    { key: "sector", label: "Sector", type: "text", render: (r) => <strong>{r.sector}</strong> },
    { key: "etf", label: "ETF", type: "text", render: (r) => <span className="mono">{r.etf}</span> },
    { key: "chg_1w_pct", label: "1W %", type: "number", align: "right", render: (r) => <span className={r.chg_1w_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.chg_1w_pct, true)}</span> },
    { key: "chg_1m_pct", label: "1M %", type: "number", align: "right", render: (r) => <span className={r.chg_1m_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.chg_1m_pct, true)}</span> },
    { key: "chg_3m_pct", label: "3M %", type: "number", align: "right", render: (r) => <span className={r.chg_3m_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.chg_3m_pct, true)}</span> },
    { key: "rel_strength_1m_pct", label: "RS vs S&P", type: "number", align: "right", render: (r) => <strong className={r.rel_strength_1m_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.rel_strength_1m_pct, true)}</strong> },
    { key: "sector_score", label: "Score", type: "number", align: "right", render: (r) => fmtNum(r.sector_score, 1) },
  ];

  if (loading) return <div className="card loading-box">Loading market intelligence, 15-sector rotation &amp; watchlist…</div>;
  if (error) return <div className="banner banner-warning">Failed to load overview: {error}</div>;
  if (!data) return null;

  const intel = data.market_intel || {};
  const benchmarks = Object.values(intel.benchmarks || {}).filter((b: any) => b?.last !== undefined) as any[];
  const macros = Object.values(intel.macro || {}).filter((m: any) => m?.latest !== undefined) as any[];
  const watchItems: WatchlistItem[] = data.watchlist?.items || [];
  const seg = data.segregated_performance || {};

  return (
    <>
      <div className="banner banner-info">
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <span className="badge badge-accent">
            <TrendingUp size={12} aria-hidden="true" /> {intel.regime_label || "Unknown Regime"}
          </span>
          <span>
            <strong>Strongest 1M:</strong> {(intel.top_sectors || []).join(", ") || "—"}
          </span>
          <span>
            <strong>Weakest 1M:</strong> {(intel.weakest_sectors || []).join(", ") || "—"}
          </span>
        </div>
        <div className="toolbar">
          {data.latest_daily_report_url && (
            <a className="btn btn-sm" href={data.latest_daily_report_url} target="_blank" rel="noreferrer">
              <ExternalLink size={12} aria-hidden="true" /> Latest Daily Report
            </a>
          )}
          <button type="button" className="btn btn-sm" onClick={() => load(true)} disabled={refreshing}>
            <RefreshCw size={12} aria-hidden="true" /> {refreshing ? "Refreshing…" : "Refresh Intel"}
          </button>
        </div>
      </div>

      {/* Key Ledger KPIs */}
      <div className="grid-4">
        <div className="kpi-card">
          <div className="kpi-label">Live Forward Ledger</div>
          <div className="kpi-value">{seg.live_forward?.total_predictions ?? 0}</div>
          <div className="kpi-meta">
            {seg.live_forward?.pending_predictions ?? 0} pending · {seg.live_forward?.overall?.n_evaluated ?? 0} evaluated
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Historical Replay Audit</div>
          <div className="kpi-value">
            {seg.historical_replay?.overall?.evaluated_only_dir_acc_pct != null
              ? `${seg.historical_replay.overall.evaluated_only_dir_acc_pct}%`
              : "—"}
          </div>
          <div className="kpi-meta">
            Eval-only dir acc (n={seg.historical_replay?.overall?.n_evaluated ?? 0}) · kept separate from live
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Latest Watchlist Cohort</div>
          <div className="kpi-value">{watchItems.length}</div>
          <div className="kpi-meta">As of {data.watchlist?.as_of || "No scans yet"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Data Freshness</div>
          <div className="kpi-value" style={{ fontSize: 15 }}>EOD / Delayed</div>
          <div className="kpi-meta">yfinance · SEC EDGAR · FRED (zero-key)</div>
        </div>
      </div>

      {/* Top Qualifying Watchlist */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Latest Qualifying Watchlist ({watchItems.length} Setups)</h2>
            <div className="card-sub">
              Click any stock card to open the interactive multi-timeframe chart, EMA/SMA overlays, and forecast scenarios.
              Breakout Score (0–100) is a heuristic, not a probability.
            </div>
          </div>
        </div>
        {watchItems.length === 0 ? (
          <div className="empty-state">No qualifying setups recorded yet. Run a scan from the Automations tab.</div>
        ) : (
          <div className="watchlist-grid">
            {watchItems.map((w) => (
              <button
                key={w.ticker}
                type="button"
                className="watch-card"
                onClick={() => onSelectTicker(w.ticker)}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                  <div>
                    <strong style={{ fontSize: 15 }}>{w.ticker}</strong>
                    <div className="card-sub" style={{ maxWidth: 165, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {w.company_name}
                    </div>
                  </div>
                  <span className="badge badge-accent mono">{fmtNum(w.breakout_score, 1)}</span>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", marginTop: 10, alignItems: "baseline" }}>
                  <span className="mono" style={{ fontWeight: 700, fontSize: 15 }}>{fmtUsd(w.current_price)}</span>
                  <span className="badge badge-neutral" style={{ fontSize: 10.5 }}>{(w.setup_category || "").replace(/_/g, " ")}</span>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4, marginTop: 8, fontSize: 11.5, color: "var(--ink-secondary)" }}>
                  <span>Sector: {w.sector}</span>
                  <span style={{ textAlign: "right" }}>RSI: {fmtNum(w.rsi_14, 1)}</span>
                  <span>10D: {fmtUsd(w.predicted_price_10d)}</span>
                  <span style={{ textAlign: "right" }}>Stop: {fmtUsd(w.invalidation_level)}</span>
                </div>
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Benchmarks */}
      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Major Market Benchmarks (9 Tracked)</h2>
          <span className="card-sub">Trend relative to EMA 200</span>
        </div>
        <div className="grid-3">
          {benchmarks.map((b) => (
            <div key={b.symbol} className="kpi-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span className="kpi-label" style={{ margin: 0 }}>{b.name}</span>
                <span className="mono card-sub">{b.symbol}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 4 }}>
                <span className="kpi-value" style={{ fontSize: 17 }}>{fmtNum(b.last, 2)}</span>
                <span className={`badge ${b.chg_1d_pct >= 0 ? "badge-positive" : "badge-negative"} mono`}>
                  1D {fmtPct(b.chg_1d_pct, true)}
                </span>
              </div>
              <div className="kpi-meta" style={{ display: "flex", justifyContent: "space-between" }}>
                <span>1M {fmtPct(b.chg_1m_pct, true)} · 3M {fmtPct(b.chg_3m_pct, true)}</span>
                <span>{b.above_ema200 ? "▲ EMA200" : "▼ EMA200"}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Sector Rotation Chart + Table */}
      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <h2 className="card-title">15-Sector 1M Relative Strength vs. S&amp;P 500</h2>
          </div>
          <PlotlyChart data={sectorChart.data} layout={sectorChart.layout} height={420} ariaLabel="15-sector relative strength bar chart" />
        </section>

        <section className="card">
          <div className="card-header">
            <h2 className="card-title">Sector Rotation Table</h2>
          </div>
          <SortableTable
            id="sector-rotation-tbl"
            caption="All 15 US market sectors ranked by relative strength"
            rows={sectorRows}
            columns={sectorCols}
            rowKey={(r) => r.etf}
            defaultSortKey="sector_score"
            defaultSortDir="descending"
          />
        </section>
      </div>

      {/* FRED Macro */}
      {macros.length > 0 && (
        <section className="card">
          <div className="card-header">
            <h2 className="card-title">Macro Snapshot (FRED Public CSV)</h2>
            <span className="card-sub">Context for Market Intelligence (Engine C) — excluded from Engine B shadow model</span>
          </div>
          <div className="grid-5">
            {macros.map((m) => (
              <div key={m.series_id} className="kpi-card">
                <div className="kpi-label">{m.name}</div>
                <div className="kpi-value" style={{ fontSize: 17 }}>{fmtNum(m.latest, 2)}</div>
                <div className="kpi-meta mono">
                  {m.series_id} · Δ {m.delta >= 0 ? "+" : ""}{fmtNum(m.delta, 2)} ({m.as_of})
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
