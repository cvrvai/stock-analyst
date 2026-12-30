import { useEffect, useMemo, useState } from "react";
import { ExternalLink, FlaskConical } from "lucide-react";
import { api, fmtNum, fmtPct, fmtUsd } from "../api";
import { PlotlyChart } from "../components/PlotlyChart";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
import type { ResolvedTheme } from "../types";

interface Props {
  theme: ResolvedTheme;
  onSelectTicker: (ticker: string) => void;
}

export function ResearchView({ theme, onSelectTicker }: Props) {
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [ablationTarget, setAblationTarget] = useState("20D_+10pct_realized");

  useEffect(() => {
    api
      .research()
      .then(setData)
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, []);

  const isDark = theme === "dark";
  const shapRows: any[] = data?.shap_features || [];

  const shapChart = useMemo(() => {
    const rev = [...shapRows].slice(0, 16).reverse();
    return {
      data: [
        {
          type: "bar",
          orientation: "h",
          x: rev.map((r) => r.mean_abs_shap),
          y: rev.map((r) => r.feature),
          marker: {
            color: rev.map((r) => (r.mean_shap >= 0 ? (isDark ? "#55BD91" : "#16805A") : isDark ? "#F07878" : "#C64040")),
          },
          hovertemplate: "%{y}<br>Mean |SHAP|: %{x:.5f}<extra></extra>",
        },
      ],
      layout: {
        paper_bgcolor: isDark ? "#191919" : "#FFFFFF",
        plot_bgcolor: isDark ? "#191919" : "#FFFFFF",
        font: { color: isDark ? "#EDEDED" : "#252525", family: "Inter, system-ui, sans-serif", size: 11.5 },
        margin: { l: 195, r: 24, t: 12, b: 36 },
        xaxis: { title: "Mean |SHAP| Impact (Log-Odds)", gridcolor: isDark ? "#2C2C2C" : "#E9E9E7" },
        yaxis: { automargin: true },
      },
    };
  }, [shapRows, isDark]);

  if (loading) return <div className="card loading-box">Loading Engine B pre-breakout research &amp; ablation results…</div>;
  if (error) return <div className="banner banner-warning">{error}</div>;
  if (!data) return null;

  const cand = data.candidate || {};
  const ablationFiltered = (data.macro_ablation || []).filter((r: any) => r.target === ablationTarget);

  const eventCols: ColumnDef<any>[] = [
    {
      key: "ticker",
      label: "Ticker",
      type: "text",
      render: (r) => (
        <button type="button" className="btn btn-sm mono" onClick={() => onSelectTicker(r.ticker)}>
          {r.ticker}
        </button>
      ),
    },
    { key: "sector", label: "Sector", type: "text", render: (r) => r.sector },
    { key: "model_version", label: "Shadow Version", type: "text", render: (r) => <code style={{ fontSize: 11 }}>{r.model_version}</code> },
    { key: "data_as_of", label: "As Of", type: "text", render: (r) => <span className="mono">{r.data_as_of}</span> },
    { key: "current_price", label: "Price", type: "number", align: "right", render: (r) => <span className="mono">{fmtUsd(r.current_price)}</span> },
    { key: "calibrated_probability", label: "P(+10% / 20D)", type: "number", align: "right", render: (r) => <strong className="mono">{r.calibrated_probability != null ? `${(r.calibrated_probability * 100).toFixed(1)}%` : "—"}</strong> },
    { key: "lifecycle_stage", label: "Stage", type: "text", render: (r) => <span className="badge badge-neutral">{r.lifecycle_stage}</span> },
    { key: "cluster_label", label: "Cluster", type: "text", render: (r) => r.cluster_label },
    { key: "status", label: "Status", type: "text", render: (r) => <span className="badge badge-warning">{r.status}</span> },
  ];

  const modelCols: ColumnDef<any>[] = [
    { key: "model", label: "Model", type: "text", render: (r) => <code>{r.model}</code> },
    { key: "calibrator", label: "Calibrator", type: "text", render: (r) => r.calibrator },
    { key: "pr_auc", label: "PR-AUC", type: "number", align: "right", render: (r) => fmtNum(r.pr_auc, 4) },
    { key: "roc_auc", label: "ROC-AUC", type: "number", align: "right", render: (r) => fmtNum(r.roc_auc, 4) },
    { key: "brier_skill_vs_base", label: "Brier Skill", type: "number", align: "right", render: (r) => <span className={r.brier_skill_vs_base > 0 ? "pos" : "neg"}>{fmtNum(r.brier_skill_vs_base, 4)}</span> },
    { key: "ece_10bin", label: "ECE", type: "number", align: "right", render: (r) => fmtNum(r.ece_10bin, 4) },
    { key: "top_5_precision_pct", label: "Top-5 Prec", type: "number", align: "right", render: (r) => fmtPct(r.top_5_precision_pct) },
    { key: "top_5_avg_net_ret_pct", label: "Top-5 Net", type: "number", align: "right", render: (r) => <span className={r.top_5_avg_net_ret_pct >= 0 ? "pos" : "neg"}>{fmtPct(r.top_5_avg_net_ret_pct, true)}</span> },
  ];

  const ablationCols: ColumnDef<any>[] = [
    { key: "feature_subset", label: "Feature Subset", type: "text", render: (r) => <code style={{ fontSize: 11 }}>{r.feature_subset}</code> },
    { key: "model", label: "Model", type: "text", render: (r) => <code style={{ fontSize: 11 }}>{r.model}</code> },
    { key: "pooled_pr_auc", label: "PR-AUC", type: "number", align: "right", render: (r) => fmtNum(r.pooled_pr_auc, 4) },
    { key: "brier_skill_vs_base", label: "BSS", type: "number", align: "right", render: (r) => <span className={r.brier_skill_vs_base > 0 ? "pos" : "neg"}>{fmtNum(r.brier_skill_vs_base, 4)}</span> },
    { key: "ece_10bin", label: "ECE", type: "number", align: "right", render: (r) => fmtNum(r.ece_10bin, 4) },
    { key: "within_date_mean_rank_ic", label: "XS Rank IC", type: "number", align: "right", render: (r) => (r.within_date_mean_rank_ic != null ? fmtNum(r.within_date_mean_rank_ic, 4) : "const") },
    { key: "within_date_mean_roc_auc", label: "XS AUC", type: "number", align: "right", render: (r) => (r.within_date_mean_roc_auc != null ? fmtNum(r.within_date_mean_roc_auc, 4) : "const") },
    { key: "top_5_excess_gross_pct", label: "Top-5 Excess", type: "number", align: "right", render: (r) => fmtPct(r.top_5_excess_gross_pct, true) },
  ];

  return (
    <div className="page-stack">
      <div className="banner banner-warning">
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <FlaskConical size={16} aria-hidden="true" />
          <strong>Shadow / Research Mode Only (is_production = false)</strong> — Engine B candidate{" "}
          <code>{cand.version_tag || "N/A"}</code> ({cand.feature_profile || "—"}, {cand.n_features ?? "—"} features,{" "}
          <code>include_macro={String(cand.include_macro)}</code>). Production v1.0.0 weights remain untouched.
        </div>
        <div className="toolbar">
          {data.report_md_url && (
            <a className="btn btn-sm" href={data.report_md_url} target="_blank" rel="noreferrer">
              <ExternalLink size={12} aria-hidden="true" /> Research Report
            </a>
          )}
          {data.ablation_md_url && (
            <a className="btn btn-sm" href={data.ablation_md_url} target="_blank" rel="noreferrer">
              <ExternalLink size={12} aria-hidden="true" /> Ablation Report
            </a>
          )}
        </div>
      </div>

      {/* Shadow Event Predictions */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Engine B Live Forward Shadow Event Predictions ({(data.event_predictions || []).length})</h2>
            <div className="card-sub">{data.note}</div>
          </div>
        </div>
        <SortableTable
          id="engine-b-events-tbl"
          caption="Engine B breakout event predictions stored separately from Engine A"
          rows={data.event_predictions || []}
          columns={eventCols}
          rowKey={(r) => r.event_pred_id}
          defaultSortKey="calibrated_probability"
          defaultSortDir="descending"
        />
      </section>

      {/* SHAP + Model Comparison */}
      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Exact TreeSHAP Feature Importance (No-Macro F3)</h2>
              <div className="card-sub">Green pushes P(breakout) UP · Red pushes DOWN · Zero macro features</div>
            </div>
          </div>
          <PlotlyChart data={shapChart.data} layout={shapChart.layout} height={420} ariaLabel="TreeSHAP feature importance chart" />
        </section>

        <section className="card">
          <div className="card-header">
            <h2 className="card-title">Untouched Test Benchmark (20D / +10% Realized)</h2>
          </div>
          <SortableTable
            id="engine-b-models-tbl"
            caption="Supervised classifiers vs v1.0, Article-12, and climatology baselines"
            rows={data.model_comparison || []}
            columns={modelCols}
            rowKey={(r) => r.model}
            defaultSortKey="pr_auc"
            defaultSortDir="descending"
          />
        </section>
      </div>

      {/* Macro Ablation */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Macro-Feature Ablation (F1–F5 &amp; Within-Date Cross-Sectional IC)</h2>
            <div className="card-sub">F3 (No-Macro) outperformed F4 (+Macro) on calibration &amp; cross-sectional ranking for 20D/+10%.</div>
          </div>
          <div className="toolbar" role="group" aria-label="Ablation target">
            {["20D_+10pct_realized", "10D_+5pct_realized"].map((t) => (
              <button key={t} type="button" className="btn-chip mono" aria-pressed={ablationTarget === t} onClick={() => setAblationTarget(t)}>
                {t}
              </button>
            ))}
          </div>
        </div>
        <SortableTable
          id="ablation-tbl"
          caption={`Macro-feature ablation matrix for ${ablationTarget}`}
          rows={ablationFiltered}
          columns={ablationCols}
          rowKey={(r, i) => `${r.feature_subset}-${r.model}-${i}`}
          defaultSortKey="within_date_mean_rank_ic"
          defaultSortDir="descending"
        />
      </section>

      {/* Static Research Visuals */}
      <div className="grid-2">
        {data.charts?.sector_heatmap_png && (
          <section className="card">
            <div className="card-header">
              <h2 className="card-title">Normalized Sector Rotation Heatmap</h2>
              {data.charts.sector_heatmap_html && (
                <a className="btn btn-sm" href={data.charts.sector_heatmap_html} target="_blank" rel="noreferrer">
                  <ExternalLink size={12} aria-hidden="true" /> Interactive
                </a>
              )}
            </div>
            <img className="research-img" src={data.charts.sector_heatmap_png} alt="Normalized sector rotation pre-breakout participation heatmap" />
          </section>
        )}
        {data.charts?.cluster_png && (
          <section className="card">
            <div className="card-header">
              <h2 className="card-title">PCA &amp; Cluster Discovery</h2>
              {data.charts.cluster_html && (
                <a className="btn btn-sm" href={data.charts.cluster_html} target="_blank" rel="noreferrer">
                  <ExternalLink size={12} aria-hidden="true" /> Interactive
                </a>
              )}
            </div>
            <img className="research-img" src={data.charts.cluster_png} alt="Unsupervised cluster discovery scatter plot" />
          </section>
        )}
      </div>
    </div>
  );
}
