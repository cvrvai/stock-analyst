import { useEffect, useState } from "react";
import { ShieldCheck, ShieldAlert, Eye } from "lucide-react";
import { api, fmtPct, fmtUsd } from "../api";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
import { PredictionCompareModal } from "../components/PredictionCompareModal";
import type { ResolvedTheme } from "../types";

interface Props {
  theme: ResolvedTheme;
}

const ORIGIN_TABS = [
  { key: "all", label: "All Origins" },
  { key: "live_forward", label: "Live Forward" },
  { key: "historical_replay", label: "Historical Replay" },
  { key: "historical_backtest", label: "Historical Backtest" },
] as const;

export function PredictionsView({ theme }: Props) {
  const [origin, setOrigin] = useState("all");
  const [tickerFilter, setTickerFilter] = useState("");
  const [sectorFilter, setSectorFilter] = useState("all");
  const [horizonFilter, setHorizonFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [modelFilter, setModelFilter] = useState("all");
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activePredId, setActivePredId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .predictions({
        origin,
        ticker: tickerFilter,
        sector: sectorFilter,
        horizon: horizonFilter,
        status: statusFilter,
        model: modelFilter,
      })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((e) => {
        if (!cancelled) setError(String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [origin, tickerFilter, sectorFilter, horizonFilter, statusFilter, modelFilter]);

  const rows: any[] = data?.rows || [];
  const seg = data?.segregated || {};
  const opts = data?.filter_options || {};
  const activeStats = origin === "all" ? null : seg[origin]?.overall;

  const columns: ColumnDef<any>[] = [
    { key: "ticker", label: "Ticker", type: "text", render: (r) => <strong>{r.ticker}</strong> },
    {
      key: "prediction_origin",
      label: "Origin",
      type: "text",
      render: (r) => (
        <span className={`badge ${r.prediction_origin === "live_forward" ? "badge-accent" : "badge-neutral"}`}>
          {r.prediction_origin}
        </span>
      ),
    },
    { key: "prediction_date", label: "Pred Date", type: "text", render: (r) => <span className="mono">{r.prediction_date}</span> },
    { key: "horizon_days", label: "Horizon", type: "number", align: "right", render: (r) => <span className="mono">{r.horizon_days}D</span> },
    { key: "original_price", label: "Orig $", type: "number", align: "right", render: (r) => <span className="mono">{fmtUsd(r.original_price)}</span> },
    { key: "predicted_price", label: "Pred $", type: "number", align: "right", render: (r) => <span className="mono">{fmtUsd(r.predicted_price)}</span> },
    { key: "actual_price", label: "Actual $", type: "number", align: "right", render: (r) => <span className="mono">{r.actual_price != null ? fmtUsd(r.actual_price) : "—"}</span> },
    {
      key: "pct_error",
      label: "Err %",
      type: "number",
      align: "right",
      render: (r) => (r.pct_error != null ? <span className="mono">{fmtPct(r.pct_error, true)}</span> : "—"),
    },
    { key: "predicted_direction", label: "Pred Dir", type: "text", render: (r) => r.predicted_direction },
    {
      key: "status",
      label: "Status",
      type: "text",
      render: (r) => {
        const st = String(r.status || "").toLowerCase();
        const cls =
          st === "evaluated"
            ? "badge-positive"
            : st === "invalidated"
            ? "badge-negative"
            : "badge-warning";
        return <span className={`badge ${cls}`}>{r.status}</span>;
      },
    },
    { key: "selected_model", label: "Model", type: "text", render: (r) => <code style={{ fontSize: 11 }}>{r.selected_model}</code> },
    {
      key: "sha",
      label: "SHA-256",
      type: "text",
      sortable: false,
      render: (r) =>
        r.chart_sha_valid ? (
          <span className="badge badge-positive" title="Original chart hash verified">
            <ShieldCheck size={11} aria-hidden="true" /> OK
          </span>
        ) : (
          <span className="badge badge-negative" title="Chart hash mismatch">
            <ShieldAlert size={11} aria-hidden="true" /> Err
          </span>
        ),
    },
    {
      key: "action",
      label: "Compare",
      type: "text",
      sortable: false,
      render: (r) => (
        <button type="button" className="btn btn-sm" onClick={() => setActivePredId(r.prediction_id)}>
          <Eye size={12} aria-hidden="true" /> Chart
        </button>
      ),
    },
  ];

  return (
    <>
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title" style={{ fontSize: 16 }}>Immutable Prediction Registry &amp; Evaluation</h2>
            <div className="card-sub">
              Every prediction origin is strictly segregated. Historical predictions and chart hashes are protected by database triggers.
            </div>
          </div>
          <div className="toolbar" role="group" aria-label="Prediction origin filter">
            {ORIGIN_TABS.map((t) => (
              <button key={t.key} type="button" className="btn-chip" aria-pressed={origin === t.key} onClick={() => setOrigin(t.key)}>
                {t.label}
              </button>
            ))}
          </div>
        </div>

        {/* Origin-segregated KPI cards */}
        <div className="grid-4" style={{ marginBottom: 14 }}>
          {origin === "all" ? (
            <>
              <div className="kpi-card">
                <div className="kpi-label">Live Forward (Pending / Total)</div>
                <div className="kpi-value">{seg.live_forward?.pending_predictions ?? 0} / {seg.live_forward?.total_predictions ?? 0}</div>
                <div className="kpi-meta">Real forward tracking</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Replay Eval-Only Dir Acc</div>
                <div className="kpi-value">
                  {seg.historical_replay?.overall?.evaluated_only_dir_acc_pct != null
                    ? `${seg.historical_replay.overall.evaluated_only_dir_acc_pct}%`
                    : "—"}
                </div>
                <div className="kpi-meta">n={seg.historical_replay?.overall?.n_evaluated ?? 0} evaluated</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Replay Incl. Invalidated</div>
                <div className="kpi-value">
                  {seg.historical_replay?.overall?.including_invalidated_dir_acc_pct != null
                    ? `${seg.historical_replay.overall.including_invalidated_dir_acc_pct}%`
                    : "—"}
                </div>
                <div className="kpi-meta">n={seg.historical_replay?.overall?.count ?? 0} (incl. {seg.historical_replay?.overall?.n_invalidated ?? 0} invalidated)</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Replay Avg MAPE</div>
                <div className="kpi-value">
                  {seg.historical_replay?.overall?.mape_pct != null ? `${seg.historical_replay.overall.mape_pct}%` : "—"}
                </div>
                <div className="kpi-meta">Directional calls n={seg.historical_replay?.overall?.n_directional_calls ?? 0}</div>
              </div>
            </>
          ) : (
            <>
              <div className="kpi-card">
                <div className="kpi-label">Total / Pending ({origin})</div>
                <div className="kpi-value">{seg[origin]?.total_predictions ?? 0} / {seg[origin]?.pending_predictions ?? 0}</div>
                <div className="kpi-meta">{activeStats?.n_evaluated ?? 0} evaluated · {activeStats?.n_invalidated ?? 0} invalidated</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Dir Acc (Evaluated Only)</div>
                <div className="kpi-value">{activeStats?.evaluated_only_dir_acc_pct != null ? `${activeStats.evaluated_only_dir_acc_pct}%` : "—"}</div>
                <div className="kpi-meta">Denominator n={activeStats?.n_evaluated ?? 0}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Dir Acc (Incl. Invalidated)</div>
                <div className="kpi-value">{activeStats?.including_invalidated_dir_acc_pct != null ? `${activeStats.including_invalidated_dir_acc_pct}%` : "—"}</div>
                <div className="kpi-meta">Denominator n={activeStats?.count ?? 0}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Dir Calls Only / MAPE</div>
                <div className="kpi-value" style={{ fontSize: 16 }}>
                  {activeStats?.directional_calls_only_acc_pct != null ? `${activeStats.directional_calls_only_acc_pct}%` : "—"} ·{" "}
                  {activeStats?.mape_pct != null ? `${activeStats.mape_pct}%` : "—"}
                </div>
                <div className="kpi-meta">Dir calls n={activeStats?.n_directional_calls ?? 0}</div>
              </div>
            </>
          )}
        </div>

        {/* Filters */}
        <div className="toolbar" style={{ marginBottom: 12 }}>
          <input
            className="input mono"
            placeholder="Filter ticker…"
            value={tickerFilter}
            onChange={(e) => setTickerFilter(e.target.value)}
            style={{ width: 130 }}
            aria-label="Filter predictions by ticker"
          />
          <select className="select" value={sectorFilter} onChange={(e) => setSectorFilter(e.target.value)} aria-label="Filter by sector">
            <option value="all">All Sectors</option>
            {(opts.sectors || []).map((s: string) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select className="select" value={horizonFilter} onChange={(e) => setHorizonFilter(e.target.value)} aria-label="Filter by horizon">
            <option value="all">All Horizons</option>
            {(opts.horizons || []).map((h: number) => <option key={h} value={String(h)}>{h}D</option>)}
          </select>
          <select className="select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by status">
            <option value="all">All Statuses</option>
            {(opts.statuses || []).map((s: string) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select className="select" value={modelFilter} onChange={(e) => setModelFilter(e.target.value)} aria-label="Filter by model">
            <option value="all">All Models</option>
            {(opts.models || []).map((m: string) => <option key={m} value={m}>{m}</option>)}
          </select>
          <span className="toolbar-spacer" />
          <span className="card-sub">{rows.length} rows</span>
        </div>

        {error && <div className="banner banner-warning">{error}</div>}
        {loading ? (
          <div className="loading-box">Loading prediction history…</div>
        ) : (
          <SortableTable
            id="predictions-tbl"
            caption="Immutable prediction records with SHA-256 chart verification"
            rows={rows}
            columns={columns}
            rowKey={(r) => r.prediction_id}
            defaultSortKey="prediction_date"
            defaultSortDir="descending"
          />
        )}
      </section>

      <PredictionCompareModal predictionId={activePredId} theme={theme} onClose={() => setActivePredId(null)} />
    </>
  );
}
