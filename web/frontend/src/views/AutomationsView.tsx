import { useEffect, useState } from "react";
import { Play, RefreshCw, CheckCircle2, Clock, ExternalLink } from "lucide-react";
import { api } from "../api";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
import type { JobRecord } from "../types";

interface Props {
  onJobStarted: (job: JobRecord) => void;
  refreshToken: number;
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
      const res = await api.automations();
      setData(res);
    } catch (e) {
      setError(String(e));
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

  if (loading) return <div className="card loading-box">Loading schedules, freshness SLAs, model registry &amp; run history…</div>;
  if (error) return <div className="banner banner-warning">{error}</div>;
  if (!data) return null;

  const freshness = Object.entries(data.freshness || {}) as [string, any][];

  const runCols: ColumnDef<any>[] = [
    { key: "job_type", label: "Job Type", type: "text", render: (r) => <strong>{r.job_type}</strong> },
    { key: "run_date", label: "Run Date", type: "text", render: (r) => <span className="mono">{r.run_date}</span> },
    {
      key: "status",
      label: "Status",
      type: "text",
      render: (r) => (
        <span className={`badge ${r.status === "completed" ? "badge-positive" : r.status === "failed" ? "badge-negative" : "badge-warning"}`}>
          {r.status}
        </span>
      ),
    },
    { key: "market_regime", label: "Regime", type: "text", render: (r) => r.market_regime },
    { key: "idempotency_key", label: "Idempotency Key", type: "text", render: (r) => <code style={{ fontSize: 11 }}>{r.idempotency_key}</code> },
  ];

  const mvCols: ColumnDef<any>[] = [
    { key: "version_tag", label: "Version Tag", type: "text", render: (r) => <code>{r.version_tag}</code> },
    { key: "model_family", label: "Family", type: "text", render: (r) => r.model_family },
    {
      key: "is_production",
      label: "Role",
      type: "text",
      render: (r) => (
        <span className={`badge ${r.is_production ? "badge-positive" : "badge-warning"}`}>
          {r.is_production ? "Production" : "Shadow / Candidate"}
        </span>
      ),
    },
    { key: "cpu_compatible", label: "CPU Ready", type: "text", render: (r) => (r.cpu_compatible ? "Yes" : "No") },
    { key: "notes", label: "Notes", type: "text", render: (r) => <span className="card-sub">{r.notes}</span> },
  ];

  return (
    <>
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">On-Demand CPU Actions &amp; Report Freshness SLAs</h2>
            <div className="card-sub">Actions execute safely on CPU in the background and respect immutable prediction triggers.</div>
          </div>
          <div className="toolbar">
            <button type="button" className="btn btn-sm" onClick={runEval} disabled={busy !== null}>
              <CheckCircle2 size={13} aria-hidden="true" /> {busy === "eval" ? "Queuing…" : "Evaluate Pending Predictions"}
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={runScan} disabled={busy !== null}>
              <Play size={13} aria-hidden="true" /> {busy === "scan" ? "Queuing…" : "Run Core-45 Daily Scan"}
            </button>
            <button type="button" className="btn btn-sm" onClick={load}>
              <RefreshCw size={13} aria-hidden="true" /> Refresh
            </button>
          </div>
        </div>
        <div className="grid-3">
          {freshness.map(([name, info]) => (
            <div key={name} className="kpi-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span className="kpi-label" style={{ textTransform: "capitalize", margin: 0 }}>{name} Report SLA</span>
                <span className={`badge ${info.fresh ? "badge-positive" : "badge-warning"}`}>{info.fresh ? "Fresh" : "Stale"}</span>
              </div>
              <div className="kpi-value" style={{ fontSize: 17 }}>
                {info.age_hours != null ? `${info.age_hours}h ago` : "Missing"}
              </div>
              <div className="kpi-meta" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span>Max SLA: {info.max_hours}h</span>
                {info.newest_url && (
                  <a href={info.newest_url} target="_blank" rel="noreferrer" style={{ color: "var(--accent)", display: "inline-flex", alignItems: "center", gap: 3 }}>
                    Open <ExternalLink size={11} aria-hidden="true" />
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Configured Scheduled Automations &amp; Next Gate Verdict</h2>
        </div>
        <div className="grid-2">
          {(data.schedules || []).map((s: any) => (
            <div key={s.key} className="kpi-card">
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                <strong style={{ fontSize: 13.5 }}>{s.display_name}</strong>
                <span className={`badge ${s.gate?.should_run ? "badge-positive" : "badge-neutral"}`}>
                  <Clock size={11} aria-hidden="true" /> {s.gate?.should_run ? "Gate Open" : "Gate Closed"}
                </span>
              </div>
              <div className="mono card-sub" style={{ marginTop: 4 }}>{s.cron}</div>
              <div className="card-sub" style={{ marginTop: 4 }}>{s.description}</div>
              <div style={{ marginTop: 6, fontSize: 12 }}>
                <strong>Today ({s.gate?.date}):</strong> {s.gate?.reason}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Model Version Governance Registry</h2>
          <span className="card-sub">Promoting a candidate model requires explicit user approval (read-only here).</span>
        </div>
        <SortableTable
          id="model-versions-tbl"
          caption="Registered production and shadow candidate model versions"
          rows={data.model_versions || []}
          columns={mvCols}
          rowKey={(r) => String(r.id)}
        />
      </section>

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Recent Automation Run History</h2>
        </div>
        <SortableTable
          id="automation-runs-tbl"
          caption="Idempotent execution history log"
          rows={data.recent_runs || []}
          columns={runCols}
          rowKey={(r) => r.run_id}
          defaultSortKey="run_date"
          defaultSortDir="descending"
        />
      </section>
    </>
  );
}
