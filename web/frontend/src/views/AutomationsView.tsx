import { useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, Play, RefreshCw } from "lucide-react";
import { api } from "../api";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
import { PropertyList } from "../components/ui/PropertyList";
import { SkeletonLoader } from "../components/ui/SkeletonLoader";
import { StatusIndicator } from "../components/ui/StatusIndicator";
import type { JobRecord } from "../types";

interface Props {
  onJobStarted: (job: JobRecord) => void;
  refreshToken: number;
}

function fmtDuration(secs: number | null | undefined): string {
  if (secs === null || secs === undefined || Number.isNaN(secs)) return "—";
  if (secs < 60) return `${Math.round(secs)}s`;
  return `${Math.floor(secs / 60)}m ${Math.round(secs % 60)}s`;
}

export function AutomationsView({ onJobStarted, refreshToken }: Props) {
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      setData(await api.automations());
    } catch (e) {
      setError(String(e).replace(/^Error:\s*/i, ""));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [refreshToken]);

  async function runEval() {
    setBusy("eval");
    try {
      onJobStarted(await api.triggerEvaluate());
    } finally {
      setBusy(null);
    }
  }

  async function runScan() {
    setBusy("scan");
    try {
      onJobStarted(await api.triggerScan("core_multi_sector"));
    } finally {
      setBusy(null);
    }
  }

  if (loading) return <SkeletonLoader variant="table" />;
  if (error) return <div className="banner banner-warning">{error}</div>;
  if (!data) return null;

  const freshness = Object.entries(data.freshness || {}) as [string, any][];
  const env = data.environment_status || {};

  const runCols: ColumnDef<any>[] = [
    { key: "job_type", label: "Job", type: "text", render: (r) => <span style={{ fontWeight: 500 }}>{r.job_type}</span> },
    { key: "started_at_cambodia", label: "Executed (ICT)", type: "text", render: (r) => <span className="tabular secondary">{r.started_at_cambodia || r.run_date}</span> },
    {
      key: "status",
      label: "Status",
      type: "text",
      render: (r) => (
        <StatusIndicator
          tone={r.status === "completed" ? "positive" : r.status === "failed" ? "negative" : "warning"}
          label={r.status}
        />
      ),
    },
    { key: "duration_seconds", label: "Duration", type: "number", align: "right", render: (r) => fmtDuration(r.duration_seconds) },
    { key: "stocks_analyzed", label: "Stocks", type: "number", align: "right", render: (r) => r.stocks_analyzed ?? "—" },
    { key: "reports_generated", label: "Reports", type: "number", align: "right", render: (r) => r.reports_generated ?? 0 },
    { key: "error_message", label: "Error", type: "text", render: (r) => (r.error_message ? <span className="neg">{r.error_message}</span> : <span className="muted">—</span>) },
    {
      key: "result_url",
      label: "Report",
      type: "text",
      sortable: false,
      align: "right",
      render: (r) =>
        r.result_url ? (
          <a href={r.result_url} target="_blank" rel="noreferrer" className="btn-link" style={{ fontSize: 12.5 }}>
            View
          </a>
        ) : (
          <span className="muted">—</span>
        ),
    },
  ];

  const mvCols: ColumnDef<any>[] = [
    { key: "version_tag", label: "Version", type: "text", render: (r) => <span className="mono" style={{ fontSize: 12.5 }}>{r.version_tag}</span> },
    { key: "model_family", label: "Family", type: "text", render: (r) => r.model_family },
    {
      key: "is_production",
      label: "Role",
      type: "text",
      render: (r) => <StatusIndicator tone={r.is_production ? "positive" : "warning"} label={r.is_production ? "Production" : "Shadow"} />,
    },
    { key: "cpu_compatible", label: "CPU", type: "text", render: (r) => (r.cpu_compatible ? "Yes" : "No") },
    { key: "notes", label: "Notes", type: "text", render: (r) => <span className="secondary">{r.notes}</span> },
  ];

  return (
    <div className="page-stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Automations</h1>
          <p className="page-desc">
            Market schedules in America/New_York shown alongside Cambodia local time (Asia/Phnom_Penh).
          </p>
        </div>
        <div className="toolbar">
          <button type="button" className="btn btn-sm" onClick={runEval} disabled={busy !== null}>
            <CheckCircle2 size={13} aria-hidden="true" /> {busy === "eval" ? "Queuing…" : "Evaluate pending"}
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={runScan} disabled={busy !== null}>
            <Play size={13} aria-hidden="true" /> {busy === "scan" ? "Queuing…" : "Run scan"}
          </button>
          <button type="button" className="btn btn-sm" onClick={load}>
            <RefreshCw size={13} aria-hidden="true" /> Refresh
          </button>
        </div>
      </div>

      {/* Scheduled Workflows Table */}
      <section className="ws-section">
        <div className="ws-section-head">
          <h2 className="ws-section-title">Scheduled workflows</h2>
          {env.audit_report_url && (
            <a href={env.audit_report_url} target="_blank" rel="noreferrer" className="btn-link" style={{ fontSize: 13 }}>
              Architecture audit <ExternalLink size={11} aria-hidden="true" style={{ verticalAlign: "middle" }} />
            </a>
          )}
        </div>
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Workflow</th>
                <th>Schedule (ET / ICT)</th>
                <th>Live status</th>
                <th>Last run</th>
                <th>Next run (ICT)</th>
                <th className="num">Duration</th>
                <th className="num">Stocks</th>
                <th>Status</th>
                <th className="num">Report</th>
              </tr>
            </thead>
            <tbody>
              {(data.schedules || []).map((s: any) => (
                <tr key={s.key}>
                  <td>
                    <div style={{ fontWeight: 500 }}>{s.display_name}</div>
                    <div className="muted mono" style={{ fontSize: 11 }}>{s.sidecar_id || s.key}</div>
                  </td>
                  <td style={{ minWidth: 190 }}>
                    <div className="secondary" style={{ fontSize: 12.5 }}>{s.schedule_market_et}</div>
                    <div className="muted" style={{ fontSize: 12 }}>{s.schedule_cambodia}</div>
                  </td>
                  <td>
                    {s.live_metadata_available ? (
                      <StatusIndicator tone={s.live_enabled ? "positive" : "neutral"} label={s.live_enabled ? "Enabled" : "Disabled"} />
                    ) : (
                      <span className="muted" title={s.live_status}>Unavailable</span>
                    )}
                  </td>
                  <td className="tabular secondary" style={{ fontSize: 12.5 }}>{s.last_execution || "Never"}</td>
                  <td className="tabular" style={{ fontSize: 12.5 }}>
                    <div>{s.next_execution_cambodia || "—"}</div>
                    <div className="muted" style={{ fontSize: 11 }}>
                      {s.next_execution_source === "sidecar_log" ? "Sidecar log" : "XNYS calendar"}
                    </div>
                  </td>
                  <td className="num">{fmtDuration(s.last_duration_seconds)}</td>
                  <td className="num">{s.last_stocks_analyzed ?? "—"}</td>
                  <td>
                    <StatusIndicator
                      tone={s.last_status === "completed" ? "positive" : s.last_status === "failed" ? "negative" : "neutral"}
                      label={s.last_status === "never_run" ? "No run yet" : s.last_status}
                    />
                  </td>
                  <td className="num">
                    {s.last_result_url ? (
                      <a href={s.last_result_url} target="_blank" rel="noreferrer" className="btn-link" style={{ fontSize: 12.5 }}>
                        Open
                      </a>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid-2">
        <section className="ws-section">
          <h2 className="ws-section-title">Environment</h2>
          <PropertyList
            rows={[
              { label: "Backend", value: env.backend_url || "http://127.0.0.1:8000" },
              { label: "Storage", value: env.database_type || "Local SQLite (WAL)" },
              { label: "Runs when PC is off", value: env.runs_when_pc_off ? "Yes" : "No (local desktop)", tone: env.runs_when_pc_off ? "positive" : "negative" },
              { label: "Requires Antigravity open", value: env.requires_antigravity_open ? "Yes" : "No", tone: env.requires_antigravity_open ? "warning" : "positive" },
              { label: "Live sidecar probe", value: env.live_sidecar_probe_available ? "Connected" : "Unavailable from backend" },
            ]}
          />
        </section>

        <section className="ws-section">
          <h2 className="ws-section-title">Report freshness</h2>
          <PropertyList
            rows={freshness.map(([name, info]) => ({
              label: `${name.charAt(0).toUpperCase() + name.slice(1)} report`,
              value: (
                <span>
                  {info.age_hours != null ? `${info.age_hours}h ago` : "Missing"}{" "}
                  <span className="muted" style={{ fontWeight: 400 }}>(SLA {info.max_hours}h)</span>
                </span>
              ),
              tone: info.fresh ? "positive" : "warning",
            }))}
          />
        </section>
      </div>

      <hr className="ws-divider" />

      <section className="ws-section">
        <h2 className="ws-section-title">Execution history</h2>
        <SortableTable
          id="automation-runs-tbl"
          caption="Idempotent run history"
          rows={data.recent_runs || []}
          columns={runCols}
          rowKey={(r) => r.run_id}
          defaultSortKey="started_at_cambodia"
          defaultSortDir="descending"
        />
      </section>

      <details className="disclosure">
        <summary>Model version governance registry (read-only)</summary>
        <div className="disclosure-body">
          <SortableTable
            id="model-versions-tbl"
            caption="Registered production and shadow candidate model versions"
            rows={data.model_versions || []}
            columns={mvCols}
            rowKey={(r) => String(r.id)}
          />
        </div>
      </details>
    </div>
  );
}
