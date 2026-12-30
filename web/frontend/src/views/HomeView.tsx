import { useEffect, useMemo, useState } from "react";
import { FileText, RefreshCw, Star } from "lucide-react";
import { api, fmtNum, fmtPct, fmtUsd } from "../api";
import { PlotlyChart } from "../components/PlotlyChart";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
import { SkeletonLoader } from "../components/ui/SkeletonLoader";
import { StatusIndicator } from "../components/ui/StatusIndicator";
import type { NavPage, ResolvedTheme, WatchlistItem } from "../types";

interface Props {
  theme: ResolvedTheme;
  recentTickers: string[];
  alertCount: number;
  savedCount: number;
  savedTickers: Set<string>;
  onToggleSave: (item: { ticker: string; company_name?: string; sector?: string }) => void;
  onSelectTicker: (ticker: string) => void;
  onNavigate: (page: NavPage) => void;
}

export function HomeView({
  theme,
  recentTickers,
  alertCount,
  savedCount,
  savedTickers,
  onToggleSave,
  onSelectTicker,
  onNavigate,
}: Props) {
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
              (s.rel_strength_1m_pct ?? 0) >= 0
                ? isDark
                  ? "#55BD91"
                  : "#16805A"
                : isDark
                ? "#F07878"
                : "#C64040"
            ),
          },
          hovertemplate: "%{y}<br>1M vs S&P: %{x:+.2f}%<extra></extra>",
        },
      ],
      layout: {
        paper_bgcolor: isDark ? "#191919" : "#FFFFFF",
        plot_bgcolor: isDark ? "#191919" : "#FFFFFF",
        font: { color: isDark ? "#EDEDED" : "#252525", family: "Inter, system-ui, sans-serif", size: 12 },
        margin: { l: 155, r: 20, t: 8, b: 36 },
        xaxis: {
          title: "1M Strength vs S&P 500 (%)",
          gridcolor: isDark ? "#2C2C2C" : "#E9E9E7",
          zerolinecolor: isDark ? "#454545" : "#D4D4D0",
        },
        yaxis: { automargin: true },
      },
    };
  }, [sectorRows, isDark]);

  const watchItems: WatchlistItem[] = data?.watchlist?.items || [];

  const pickCols: ColumnDef<WatchlistItem>[] = [
    {
      key: "ticker",
      label: "Ticker",
      type: "text",
      render: (w) => (
        <button type="button" className="btn-link" onClick={() => onSelectTicker(w.ticker)}>
          {w.ticker}
        </button>
      ),
    },
    { key: "company_name", label: "Company", type: "text", render: (w) => <span className="secondary">{w.company_name}</span> },
    { key: "sector", label: "Sector", type: "text", render: (w) => <span className="muted">{w.sector}</span> },
    { key: "current_price", label: "Price", type: "number", align: "right", render: (w) => fmtUsd(w.current_price) },
    { key: "breakout_score", label: "Score", type: "number", align: "right", render: (w) => `${fmtNum(w.breakout_score, 0)} / 100` },
    { key: "rsi_14", label: "RSI", type: "number", align: "right", render: (w) => fmtNum(w.rsi_14, 1) },
    { key: "invalidation_level", label: "Invalidation", type: "number", align: "right", render: (w) => fmtUsd(w.invalidation_level) },
    {
      key: "_save",
      label: "",
      type: "text",
      sortable: false,
      align: "right",
      render: (w) => {
        const isSaved = savedTickers.has(w.ticker);
        return (
          <button
            type="button"
            className="star-btn"
            aria-pressed={isSaved}
            aria-label={isSaved ? `Remove ${w.ticker}` : `Save ${w.ticker}`}
            onClick={() => onToggleSave({ ticker: w.ticker, company_name: w.company_name, sector: w.sector })}
          >
            <Star size={13} fill={isSaved ? "currentColor" : "none"} aria-hidden="true" />
          </button>
        );
      },
    },
  ];

  const sectorCols: ColumnDef<any>[] = [
    { key: "sector", label: "Sector", type: "text", render: (r) => r.sector },
    { key: "etf", label: "ETF", type: "text", render: (r) => <span className="muted">{r.etf}</span> },
    { key: "chg_1m_pct", label: "1M %", type: "number", align: "right", render: (r) => <span className={r.chg_1m_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.chg_1m_pct, true)}</span> },
    { key: "rel_strength_1m_pct", label: "vs S&P", type: "number", align: "right", render: (r) => <span className={r.rel_strength_1m_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.rel_strength_1m_pct, true)}</span> },
    { key: "sector_score", label: "Score", type: "number", align: "right", render: (r) => fmtNum(r.sector_score, 1) },
  ];

  if (loading) return <SkeletonLoader variant="table" />;
  if (error) return <div className="banner banner-warning">{error}</div>;
  if (!data) return null;

  const intel = data.market_intel || {};
  const benchmarks = Object.values(intel.benchmarks || {}).filter((b: any) => b?.last !== undefined) as any[];
  const macros = Object.values(intel.macro || {}).filter((m: any) => m?.latest !== undefined) as any[];
  const regime = String(intel.regime_label || "Unknown");
  const regimeTone = regime.toLowerCase().includes("bull")
    ? "positive"
    : regime.toLowerCase().includes("bear")
    ? "negative"
    : "neutral";

  return (
    <div className="page-stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Home</h1>
          <div style={{ marginTop: 8 }}>
            <StatusIndicator tone={regimeTone} label={regime} />
          </div>
        </div>
        <div className="toolbar">
          {data.latest_daily_report_url && (
            <a className="btn btn-sm" href={data.latest_daily_report_url} target="_blank" rel="noreferrer">
              <FileText size={13} aria-hidden="true" /> Daily report
            </a>
          )}
          <button type="button" className="btn btn-sm" onClick={() => load(true)} disabled={refreshing}>
            <RefreshCw size={13} aria-hidden="true" /> {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>

      {/* Quiet Workspace Summary Strip */}
      <div className="metric-strip">
        <div className="metric-item">
          <span className="metric-label">Qualifying setups</span>
          <span className="metric-value">{watchItems.length}</span>
          <span className="metric-meta">As of {data.watchlist?.as_of || "—"}</span>
        </div>
        <div className="metric-item">
          <span className="metric-label">Watchlist</span>
          <span className="metric-value">{savedCount}</span>
          <button type="button" className="btn-link" style={{ textAlign: "left", fontSize: 12, color: "var(--text-muted)" }} onClick={() => onNavigate("saved")}>
            Open watchlist →
          </button>
        </div>
        <div className="metric-item">
          <span className="metric-label">Active alerts</span>
          <span className="metric-value">{alertCount}</span>
          <button type="button" className="btn-link" style={{ textAlign: "left", fontSize: 12, color: "var(--text-muted)" }} onClick={() => onNavigate("alerts")}>
            Manage alerts →
          </button>
        </div>
        <div className="metric-item">
          <span className="metric-label">Recently viewed</span>
          <div className="toolbar" style={{ gap: 10, marginTop: 4 }}>
            {recentTickers.slice(0, 4).map((t) => (
              <button key={t} type="button" className="btn-link tabular" style={{ fontSize: 14 }} onClick={() => onSelectTicker(t)}>
                {t}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Qualifying Setups — Clean Financial Table */}
      <section className="ws-section">
        <div className="ws-section-head">
          <h2 className="ws-section-title">Top setups</h2>
          <span className="ws-section-meta">Click any ticker to open its research document</span>
        </div>
        <SortableTable
          id="home-picks-tbl"
          caption="Highest-scoring quantitative watchlist setups"
          rows={watchItems}
          columns={pickCols}
          rowKey={(r) => r.ticker}
          defaultSortKey="breakout_score"
          defaultSortDir="descending"
          emptyText="No qualifying setups right now."
        />
      </section>

      <hr className="ws-divider" />

      {/* Sector Strength Chart */}
      <section className="ws-section">
        <div className="ws-section-head">
          <h2 className="ws-section-title">Sector strength (1 month)</h2>
          <span className="ws-section-meta">
            Leading: {(intel.top_sectors || []).slice(0, 2).join(", ") || "—"}
          </span>
        </div>
        <PlotlyChart data={sectorChart.data} layout={sectorChart.layout} height={360} ariaLabel="15-sector 1-month relative strength chart" />
      </section>

      {/* Collapsible Secondary Market Data */}
      <details className="disclosure">
        <summary>Benchmarks, macro snapshot &amp; sector table</summary>
        <div className="disclosure-body">
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Benchmark</th>
                  <th>Symbol</th>
                  <th className="num">Last</th>
                  <th className="num">1D %</th>
                </tr>
              </thead>
              <tbody>
                {benchmarks.map((b) => (
                  <tr key={b.symbol}>
                    <td>{b.name}</td>
                    <td className="muted">{b.symbol}</td>
                    <td className="num">{fmtNum(b.last, 2)}</td>
                    <td className={`num ${b.chg_1d_pct >= 0 ? "pos" : "neg"}`}>{fmtPct(b.chg_1d_pct, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {macros.length > 0 && (
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Macro indicator</th>
                    <th>Series</th>
                    <th className="num">Latest</th>
                  </tr>
                </thead>
                <tbody>
                  {macros.map((m) => (
                    <tr key={m.series_id}>
                      <td>{m.name}</td>
                      <td className="muted mono" style={{ fontSize: 12 }}>{m.series_id}</td>
                      <td className="num">{fmtNum(m.latest, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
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
    </div>
  );
}
