import { useEffect, useMemo, useRef, useState } from "react";
import { ShieldCheck, ShieldAlert, X, ExternalLink } from "lucide-react";
import { api, fmtPct, fmtUsd } from "../api";
import { PlotlyChart } from "./PlotlyChart";
import type { PredictionDetailPayload, ResolvedTheme } from "../types";

interface Props {
  predictionId: string | null;
  theme: ResolvedTheme;
  onClose: () => void;
}

const EMA_COLORS = { ema_20: "#F0B90B", ema_50: "#E83EAB", ema_200: "#B084F5" };
const SMA_COLORS = { sma_20: "#06B6D4", sma_50: "#3B82F6", sma_200: "#475569" };

export function PredictionCompareModal({ predictionId, theme, onClose }: Props) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [detail, setDetail] = useState<PredictionDetailPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [showSma, setShowSma] = useState(false);

  // Open/close native <dialog> declaratively with showModal()
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (predictionId) {
      if (!dlg.open) dlg.showModal();
    } else if (dlg.open) {
      dlg.close();
    }
  }, [predictionId]);

  // Light-dismiss fallback for browsers without closedBy support (Safari)
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if ("closedBy" in HTMLDialogElement.prototype) return;
    const isOutside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOut = false;
    const onDown = (e: PointerEvent) => {
      pressedOut = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOut && isOutside(e)) dlg.close();
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, []);

  useEffect(() => {
    if (!predictionId) {
      setDetail(null);
      setError(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .predictionDetail(predictionId)
      .then((d) => {
        if (!cancelled) setDetail(d);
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
  }, [predictionId]);

  const isDark = theme === "dark";
  const bg = isDark ? "#111827" : "#FFFFFF";
  const grid = isDark ? "#1F2937" : "#E2E8F0";
  const ink = isDark ? "#E2E8F0" : "#0F172A";
  const muted = isDark ? "#94A3B8" : "#64748B";

  const chart = useMemo(() => {
    if (!detail) return null;
    const h = detail.historical;
    const p = detail.prediction;
    const anchorDt = h.dates[h.dates.length - 1] || p.data_as_of;
    const anchorClose = h.close[h.close.length - 1] ?? p.current_price;

    const pDates = [anchorDt, ...detail.price_points.map((x: any) => x.target_date)];
    const pNeut = [anchorClose, ...detail.price_points.map((x: any) => x.neutral_price)];
    const pLo80 = [anchorClose, ...detail.price_points.map((x: any) => x.ci_lower_80)];
    const pHi80 = [anchorClose, ...detail.price_points.map((x: any) => x.ci_upper_80)];
    const pLo95 = [anchorClose, ...detail.price_points.map((x: any) => x.ci_lower_95)];
    const pHi95 = [anchorClose, ...detail.price_points.map((x: any) => x.ci_upper_95)];

    const aDates = [anchorDt, ...detail.actual_outcomes.map((x: any) => x.trading_date)];
    const aClose = [anchorClose, ...detail.actual_outcomes.map((x: any) => x.close_price)];
    const piDates = [anchorDt, ...detail.neutral_indicators.map((x: any) => x.target_date)];
    const endDt = pDates[pDates.length - 1];

    const traces: any[] = [];
    if (h.dates.length > 0) {
      traces.push({
        type: "candlestick",
        x: h.dates,
        open: h.open,
        high: h.high,
        low: h.low,
        close: h.close,
        increasing: { line: { color: "#64748B" }, fillcolor: "#94A3B8" },
        decreasing: { line: { color: "#334155" }, fillcolor: "#475569" },
        name: "Historical OHLC",
        xaxis: "x",
        yaxis: "y",
      });
    }

    // Confidence bands
    traces.push({
      type: "scatter",
      x: [...pDates, ...[...pDates].reverse()],
      y: [...pHi95, ...[...pLo95].reverse()],
      fill: "toself",
      fillcolor: "rgba(59, 130, 246, 0.08)",
      line: { color: "transparent" },
      hoverinfo: "skip",
      name: "Original 95% CI",
      xaxis: "x",
      yaxis: "y",
    });
    traces.push({
      type: "scatter",
      x: [...pDates, ...[...pDates].reverse()],
      y: [...pHi80, ...[...pLo80].reverse()],
      fill: "toself",
      fillcolor: "rgba(59, 130, 246, 0.16)",
      line: { color: "transparent" },
      hoverinfo: "skip",
      name: "Original 80% CI",
      xaxis: "x",
      yaxis: "y",
    });

    // EMAs (Predicted dashed vs Actual solid)
    for (const [k, label] of [
      ["ema_20", "EMA 20"],
      ["ema_50", "EMA 50"],
      ["ema_200", "EMA 200"],
    ] as const) {
      const anchorE = h[k][h[k].length - 1];
      if (h.dates.length) {
        traces.push({
          type: "scatter",
          mode: "lines",
          x: h.dates,
          y: h[k],
          line: { color: EMA_COLORS[k], width: 1.5 },
          showlegend: false,
          xaxis: "x",
          yaxis: "y",
        });
      }
      if (anchorE !== null && detail.neutral_indicators.length) {
        traces.push({
          type: "scatter",
          mode: "lines",
          x: piDates,
          y: [anchorE, ...detail.neutral_indicators.map((x: any) => x[k])],
          line: { color: EMA_COLORS[k], width: 2.0, dash: "dash" },
          name: `Pred ${label}`,
          xaxis: "x",
          yaxis: "y",
        });
      }
      if (anchorE !== null && detail.actual_outcomes.length) {
        traces.push({
          type: "scatter",
          mode: "lines",
          x: aDates,
          y: [anchorE, ...detail.actual_outcomes.map((x: any) => x[`actual_${k}`])],
          line: { color: EMA_COLORS[k], width: 2.1 },
          name: `Actual ${label}`,
          xaxis: "x",
          yaxis: "y",
        });
      }
    }

    // Optional SMAs
    if (showSma) {
      for (const [k, label] of [
        ["sma_20", "SMA 20"],
        ["sma_50", "SMA 50"],
        ["sma_200", "SMA 200"],
      ] as const) {
        const sArr = h[k] || [];
        const anchorS = sArr[sArr.length - 1];
        if (sArr.some((v) => v !== null)) {
          traces.push({
            type: "scatter",
            mode: "lines",
            x: h.dates,
            y: sArr,
            line: { color: SMA_COLORS[k], width: 1.5 },
            name: `Hist ${label}`,
            xaxis: "x",
            yaxis: "y",
          });
          if (anchorS !== null && detail.neutral_indicators.every((x: any) => x[k] !== null && x[k] !== undefined)) {
            traces.push({
              type: "scatter",
              mode: "lines",
              x: piDates,
              y: [anchorS, ...detail.neutral_indicators.map((x: any) => x[k])],
              line: { color: SMA_COLORS[k], width: 1.5, dash: "dash" },
              name: `Pred ${label}`,
              xaxis: "x",
              yaxis: "y",
            });
          }
          if (
            anchorS !== null &&
            detail.actual_outcomes.length &&
            detail.actual_outcomes.every((x: any) => x[`actual_${k}`] !== null && x[`actual_${k}`] !== undefined)
          ) {
            traces.push({
              type: "scatter",
              mode: "lines",
              x: aDates,
              y: [anchorS, ...detail.actual_outcomes.map((x: any) => x[`actual_${k}`])],
              line: { color: SMA_COLORS[k], width: 1.5 },
              name: `Actual ${label}`,
              xaxis: "x",
              yaxis: "y",
            });
          }
        }
      }
    }

    // Predicted vs Actual Price
    traces.push({
      type: "scatter",
      mode: "lines+markers",
      x: pDates,
      y: pNeut,
      line: { color: "#2563EB", width: 2.5, dash: "dash" },
      marker: { size: 5 },
      name: "Predicted Price (dashed)",
      xaxis: "x",
      yaxis: "y",
    });
    if (detail.actual_outcomes.length > 0) {
      traces.push({
        type: "scatter",
        mode: "lines+markers",
        x: aDates,
        y: aClose,
        line: { color: "#15803D", width: 2.8 },
        marker: { size: 6 },
        name: "Actual Price (solid)",
        xaxis: "x",
        yaxis: "y",
      });
    }

    // RSI panel
    if (h.rsi_14.length) {
      traces.push({
        type: "scatter",
        mode: "lines",
        x: h.dates,
        y: h.rsi_14,
        line: { color: "#A78BFA", width: 1.4 },
        name: "Hist RSI",
        xaxis: "x",
        yaxis: "y2",
      });
    }
    const anchorRsi = h.rsi_14[h.rsi_14.length - 1];
    if (anchorRsi !== null && anchorRsi !== undefined && detail.neutral_indicators.length) {
      traces.push({
        type: "scatter",
        mode: "lines+markers",
        x: piDates,
        y: [anchorRsi, ...detail.neutral_indicators.map((x: any) => x.rsi_14)],
        line: { color: "#2563EB", width: 2.0, dash: "dash" },
        marker: { size: 4 },
        name: "Pred RSI",
        xaxis: "x",
        yaxis: "y2",
      });
    }
    if (anchorRsi !== null && anchorRsi !== undefined && detail.actual_outcomes.length) {
      traces.push({
        type: "scatter",
        mode: "lines+markers",
        x: aDates,
        y: [anchorRsi, ...detail.actual_outcomes.map((x: any) => x.actual_rsi_14)],
        line: { color: "#15803D", width: 2.2 },
        marker: { size: 4 },
        name: "Actual RSI",
        xaxis: "x",
        yaxis: "y2",
      });
    }

    const shapes: any[] = [
      { type: "line", xref: "x", yref: "paper", x0: anchorDt, x1: anchorDt, y0: 0, y1: 1, line: { color: muted, width: 1.2, dash: "dash" } },
      { type: "line", xref: "x", yref: "paper", x0: endDt, x1: endDt, y0: 0, y1: 1, line: { color: muted, width: 1.0, dash: "dot" } },
      { type: "line", xref: "paper", yref: "y2", x0: 0, x1: 1, y0: 70, y1: 70, line: { color: muted, width: 0.8, dash: "dash" } },
      { type: "line", xref: "paper", yref: "y2", x0: 0, x1: 1, y0: 30, y1: 30, line: { color: muted, width: 0.8, dash: "dash" } },
    ];
    if (p.breakout_level) {
      shapes.push({
        type: "line",
        xref: "paper",
        yref: "y",
        x0: 0,
        x1: 1,
        y0: p.breakout_level,
        y1: p.breakout_level,
        line: { color: "#CA8A04", width: 1.3, dash: "dot" },
      });
    }

    return {
      data: traces,
      layout: {
        paper_bgcolor: bg,
        plot_bgcolor: bg,
        font: { color: ink, family: "Inter, sans-serif", size: 11.5 },
        hovermode: "x unified",
        margin: { l: 16, r: 58, t: 18, b: 36 },
        legend: { orientation: "h", x: 0, y: 1.1, font: { size: 10 } },
        xaxis: { gridcolor: grid, rangeslider: { visible: false }, rangebreaks: [{ bounds: ["sat", "mon"] }] },
        yaxis: { domain: [0.30, 1.0], side: "right", gridcolor: grid, tickprefix: "$" },
        yaxis2: { domain: [0.0, 0.24], side: "right", gridcolor: grid, range: [10, 90], title: { text: "RSI", font: { size: 11, color: muted } } },
        shapes,
      },
    };
  }, [detail, showSma, bg, grid, ink, muted]);

  return (
    <dialog
      ref={dialogRef}
      className="compare-dialog"
      aria-labelledby="cmp-dialog-title"
      onClose={onClose}
      {...({ closedby: "any" } as Record<string, string>)}
    >
      <div className="dialog-head">
        <div>
          <h1 id="cmp-dialog-title" style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>
            {detail
              ? `${detail.prediction.ticker} — Immutable Prediction vs. Actual (${detail.prediction.horizon_days}D)`
              : "Prediction Comparison"}
          </h1>
          {detail && (
            <div className="card-sub mono">
              ID: {detail.prediction.prediction_id.slice(0, 12)} · Model: {detail.prediction.selected_model} ·{" "}
              {detail.prediction.data_as_of} → {detail.prediction.expiration_date} · Origin:{" "}
              {detail.prediction.prediction_origin}
            </div>
          )}
        </div>
        <button type="button" className="btn btn-sm" onClick={() => dialogRef.current?.close()} aria-label="Close comparison dialog">
          <X size={15} aria-hidden="true" />
          Close
        </button>
      </div>

      <div className="dialog-body">
        {loading && <div className="loading-box">Loading immutable prediction snapshot &amp; realized outcomes…</div>}
        {error && <div className="banner banner-warning">Failed to load prediction: {error}</div>}
        {detail && (
          <>
            <div className="grid-5">
              <div className="kpi-card">
                <div className="kpi-label">Original / Predicted</div>
                <div className="kpi-value" style={{ fontSize: 15 }}>
                  {fmtUsd(detail.prediction.current_price)} → {fmtUsd(detail.prediction.predicted_price)}
                </div>
                <div className="kpi-meta">{detail.prediction.predicted_direction}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Actual Outcome</div>
                <div className="kpi-value" style={{ fontSize: 15 }}>
                  {detail.evaluation.actual_price != null ? fmtUsd(detail.evaluation.actual_price) : "Pending"}
                </div>
                <div className="kpi-meta">{detail.evaluation.actual_direction || detail.evaluation.status}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Error (%)</div>
                <div className="kpi-value" style={{ fontSize: 15 }}>
                  {detail.evaluation.pct_error != null ? fmtPct(detail.evaluation.pct_error, true) : "—"}
                </div>
                <div className="kpi-meta">
                  {detail.evaluation.direction_correct === true
                    ? "Direction Correct"
                    : detail.evaluation.direction_correct === false
                    ? "Direction Incorrect"
                    : "Awaiting horizon"}
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">80% CI Coverage</div>
                <div className="kpi-value" style={{ fontSize: 15 }}>
                  {detail.evaluation.in_ci_80 === true ? "Hit" : detail.evaluation.in_ci_80 === false ? "Miss" : "—"}
                </div>
                <div className="kpi-meta">Status: {detail.evaluation.status}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Chart SHA-256</div>
                <div className="kpi-value" style={{ fontSize: 14, display: "flex", alignItems: "center", gap: 5 }}>
                  {detail.chart_integrity.valid ? (
                    <span className="badge badge-positive">
                      <ShieldCheck size={13} aria-hidden="true" /> Valid
                    </span>
                  ) : (
                    <span className="badge badge-negative">
                      <ShieldAlert size={13} aria-hidden="true" /> Check Failed
                    </span>
                  )}
                </div>
                <div className="kpi-meta">Immutable artifact hash</div>
              </div>
            </div>

            <div className="toolbar">
              <button type="button" className="btn-chip" aria-pressed={showSma} onClick={() => setShowSma((v) => !v)}>
                <span className="swatch" style={{ background: SMA_COLORS.sma_20 }} />
                <span className="swatch" style={{ background: SMA_COLORS.sma_50 }} />
                <span className="swatch" style={{ background: SMA_COLORS.sma_200 }} />
                SMA 20 / 50 / 200
              </button>
              <span className="card-sub">Dashed = Original Forecast · Solid = Actual Observed</span>
              <span className="toolbar-spacer" />
              {detail.prediction.original_chart_html_url && (
                <a className="btn btn-sm" href={detail.prediction.original_chart_html_url} target="_blank" rel="noreferrer">
                  <ExternalLink size={12} aria-hidden="true" /> Original HTML
                </a>
              )}
              {detail.evaluation.comparison_chart_html_url && (
                <a className="btn btn-sm" href={detail.evaluation.comparison_chart_html_url} target="_blank" rel="noreferrer">
                  <ExternalLink size={12} aria-hidden="true" /> Static Comparison HTML
                </a>
              )}
            </div>

            {chart && (
              <PlotlyChart
                data={chart.data}
                layout={chart.layout}
                height={500}
                ariaLabel={`${detail.prediction.ticker} prediction versus actual chart`}
              />
            )}
          </>
        )}
      </div>
    </dialog>
  );
}
