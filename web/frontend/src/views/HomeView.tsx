import { useEffect, useMemo, useState } from "react";
import { RefreshCw, FileText, Star, TrendingUp } from "lucide-react";
import { api, fmtNum, fmtPct, fmtUsd } from "../api";
import { PlotlyChart } from "../components/PlotlyChart";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
import type { ResolvedTheme, WatchlistItem } from "../types";

interface Props {
  theme: ResolvedTheme;
  savedTickers: Set<string>;
  onToggleSave: (item: { ticker: string; company_name?: string; sector?: string }) => void;
  onSelectTicker: (ticker: string) => void;
}

export function HomeView({ theme, savedTickers, onToggleSave, onSelectTicker }: Props) {
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(refresh = false) {
    if (refresh) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      setData(await api.overview(refresh));
    } catch (e) {
      setError(String(e).replace(/^Error:\s*/i, ""));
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
          y: sorted.map((s) => s.sector),
          marker: {
            color: sorted.map((s) =>
              (s.rel_strength_1m_pct ?? 0) >= 0 ? (isDark ? "#4ADE80" : "#15803D") : isDark ? "#F87171" : "#DC2626"
            ),
          },
          hovertemplate: "%{y}<br>1M vs S&P: %{x:+.2f}%<extra></extra>",
        },
      ],
      layout: {
        paper_bgcolor: isDark ? "#111827" : "#FFFFFF",
        plot_bgcolor: isDark ? "#111827" : "#FFFFFF",
        font: { color: isDark ? "#E2E8F0" : "#0F172A", family: "Inter, sans-serif", size: 11.5 },
        margin: { l: 155, r: 20, t: 8, b: 32 },
        xaxis: { title: "1M Strength vs S&P 500 (%)", gridcolor: isDark ? "#1F2937" : "#E2E8F0", zerolinecolor: "#94A3B8" },
        yaxis: { automargin: true },
      },
    };
  }, [sectorRows, isDark]);

  const sectorCols: ColumnDef<any>[] = [
    { key: "sector", label: "Sector", type: "text", render: (r) => <strong>{r.sector}</strong> },
    { key: "etf", label: "ETF", type: "text", render: (r) => <span className="mono">{r.etf}</span> },
    { key: "chg_1m_pct", label: "1M %", type: "number", align: "right", render: (r) => <span className={r.chg_1m_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.chg_1m_pct, true)}</span> },
    { key: "rel_strength_1m_pct", label: "vs S&P", type: "number", align: "right", render: (r) => <strong className={r.rel_strength_1m_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.rel_strength_1m_pct, true)}</strong> },
    { key: "sector_score", label: "Score", type: "number", align: "right", render: (r) => fmtNum(r.sector_score, 1) },
  ];

  if (loading) return <div className="card loading-box">Loading today's market snapshot…</div>;
  if (error) return <div className="banner banner-warning">{error}</div>;
  if (!data) return null;

  const intel = data.market_intel || {};
  const benchmarks = Object.values(intel.benchmarks || {}).filter((b: any) => b?.last !== undefined) as any[];
  const macros = Object.values(intel.macro || {}).filter((m: any) => m?.latest !== undefined) as any[];
  const watchItems: WatchlistItem[] = data.watchlist?.items || [];

  return (
    <>
      <div className="page-head">
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <h1 className="page-title">Home</h1>
          <span className="badge badge-accent">
            <TrendingUp size={12} aria-hidden="true" /> {intel.regime_label || "Unknown"}
          </span>
        </div>
        <div className="toolbar">
          {data.latest_daily_report_url && (
            <a className="btn btn-sm" href={data.latest_daily_report_url} target="_blank" rel="noreferrer">
              <FileText size={13} aria-hidden="true" /> Daily Report
            </a>
          )}
          <button type="button" className="btn btn-sm" onClick={() => load(true)} disabled={refreshing}>
            <RefreshCw size={13} aria-hidden="true" /> {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>

      {/* Top Picks — Clean & Minimal */}
      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Top Picks ({watchItems.length})</h2>
          <span className="card-sub">Updated {data.watchlist?.as_of || "—"} · Click to analyze</span>
        </div>
        {watchItems.length === 0 ? (
          <div className="empty-state">No qualifying picks right now.</div>
        ) : (
          <div className="watchlist-grid">
            {watchItems.map((w) => {
              const isSaved = savedTickers.has(w.ticker);
              return (
                <div
                  key={w.ticker}
                  className="watch-card"
                  style={{ display: "flex", flexDirection: "column", gap: 8, cursor: "pointer" }}
                  onClick={() => onSelectTicker(w.ticker)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelectTicker(w.ticker);
                    }
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                    <div style={{ minWidth: 0 }}>
                      <strong style={{ fontSize: 16 }}>{w.ticker}</strong>
                      <div className="card-sub" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {w.company_name}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="star-btn"
                      aria-pressed={isSaved}
                      aria-label={isSaved ? `Remove ${w.ticker} from Saved` : `Save ${w.ticker}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onToggleSave({ ticker: w.ticker, company_name: w.company_name, sector: w.sector });
                      }}
                    >
                      <Star size={12} fill={isSaved ? "currentColor" : "none"} aria-hidden="true" />
                      <span>{isSaved ? "Saved" : "Save"}</span>
                    </button>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                    <span className="mono" style={{ fontWeight: 700, fontSize: 16 }}>{fmtUsd(w.current_price)}</span>
                    <span className="badge badge-accent mono">{fmtNum(w.breakout_score, 0)}/100</span>
                  </div>
                  <div className="card-sub" style={{ display: "flex", justifyContent: "space-between" }}>
                    <span>RSI {fmtNum(w.rsi_14, 0)}</span>
                    <span>Stop {fmtUsd(w.invalidation_level)}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Visual Sector Strength */}
      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Sector Strength (1 Month)</h2>
          <span className="card-sub">
            Top: <strong>{(intel.top_sectors || []).slice(0, 2).join(", ") || "—"}</strong>
          </span>
        </div>
        <PlotlyChart data={sectorChart.data} layout={sectorChart.layout} height={360} ariaLabel="15-sector 1-month relative strength chart" />
      </section>

      {/* Progressive Disclosure for Secondary Details */}
      <details className="disclosure">
        <summary>More Market Details (Benchmarks, Macro &amp; Sector Table)</summary>
        <div className="disclosure-body">
          <div className="grid-3">
            {benchmarks.map((b) => (
              <div key={b.symbol} className="kpi-card">
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span className="kpi-label" style={{ margin: 0 }}>{b.name}</span>
                  <span className="mono card-sub">{b.symbol}</span>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 4 }}>
                  <strong className="mono" style={{ fontSize: 15 }}>{fmtNum(b.last, 2)}</strong>
                  <span className={`badge ${b.chg_1d_pct >= 0 ? "badge-positive" : "badge-negative"} mono`}>
                    {fmtPct(b.chg_1d_pct, true)}
                  </span>
                </div>
              </div>
            ))}
          </div>

          {macros.length > 0 && (
            <div className="grid-5">
              {macros.map((m) => (
                <div key={m.series_id} className="kpi-card">
                  <div className="kpi-label">{m.name}</div>
                  <strong className="mono" style={{ fontSize: 15 }}>{fmtNum(m.latest, 2)}</strong>
                  <div className="kpi-meta mono">{m.series_id}</div>
                </div>
              ))}
            </div>
          )}

          <SortableTable
            id="home-sector-tbl"
            caption="All 15 US market sectors"
            rows={sectorRows}
            columns={sectorCols}
            rowKey={(r) => r.etf}
            defaultSortKey="sector_score"
            defaultSortDir="descending"
          />
        </div>
      </details>
    </>
  );
}
