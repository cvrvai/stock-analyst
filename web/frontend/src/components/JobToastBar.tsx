import { CheckCircle2, Loader2, AlertTriangle, X } from "lucide-react";
import type { JobRecord } from "../types";

interface Props {
  jobs: JobRecord[];
  onDismiss: (jobId: string) => void;
}

export function JobToastBar({ jobs, onDismiss }: Props) {
  if (jobs.length === 0) return null;
  return (
    <aside className="job-bar" aria-label="Background jobs" aria-live="polite">
      {jobs.map((job) => (
        <div key={job.job_id} className="job-toast">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <strong style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              {job.status === "running" || job.status === "queued" ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : job.status === "completed" ? (
                <CheckCircle2 size={14} color="var(--positive)" aria-hidden="true" />
              ) : (
                <AlertTriangle size={14} color="var(--negative)" aria-hidden="true" />
              )}
              {job.label}
            </strong>
            {(job.status === "completed" || job.status === "failed") && (
              <button
                type="button"
                className="btn btn-sm"
                style={{ padding: "2px 4px", border: 0 }}
                onClick={() => onDismiss(job.job_id)}
                aria-label={`Dismiss ${job.label}`}
              >
                <X size={13} aria-hidden="true" />
              </button>
            )}
          </div>
          <span className="card-sub">{job.progress_msg}</span>
          {job.result?.report_md_url && (
            <a href={job.result.report_md_url} target="_blank" rel="noreferrer" style={{ color: "var(--accent)", fontSize: 12 }}>
              Open generated report
            </a>
          )}
          {job.result?.chart_html_url && (
            <a href={job.result.chart_html_url} target="_blank" rel="noreferrer" style={{ color: "var(--accent)", fontSize: 12 }}>
              Open exported HTML chart
            </a>
          )}
        </div>
      ))}
    </aside>
  );
}
