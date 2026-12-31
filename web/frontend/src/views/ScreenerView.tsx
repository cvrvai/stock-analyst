import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Info, RefreshCw, Search, Star } from "lucide-react";
import { api, fmtNum, fmtPct, fmtUsd } from "../api";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
import { EmptyState } from "../components/ui/EmptyState";
import { StatusIndicator } from "../components/ui/StatusIndicator";
import type { AiScreenerResult, ScreenerColumn, ScreenerTemplate } from "../types";

interface Props {
  savedTickers: Set<string>;
  onToggleSave: (item: { ticker: string; company_name?: string; sector?: string }) => void;
  onSelectTicker: (ticker: string) => void;
  focusToken?: number;
}

function fmtVolCompact(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (v >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
  return v.toFixed(0);
}

function trendTone(val: string): "positive" | "negative" | "warning" | "neutral" {
  const low = (val || "").toLowerCase();
  if (low.includes("bull")) return "positive";
  if (low.includes("bear")) return "negative";
  return "warning";
}

export function ScreenerView({ savedTickers, onToggleSave, onSelectTicker, focusToken = 0 }: Props) {
  const [templates, setTemplates] = useState<ScreenerTemplate[]>([]);
  const [funnelStage, setFunnelStage] = useState<"all" | "scanner_a" | "scanner_b">("all");
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [showExplain, setShowExplain] = useState(false);
  const [result, setResult] = useState<AiScreenerResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    api.screenerTemplates().then(setTemplates).catch(() => setTemplates([]));
  }, []);

  useEffect(() => {
    if (focusToken > 0) inputRef.current?.focus();
  }, [focusToken]);

  async function runScan(rawPrompt: string, refresh = false) {
    const clean = rawPrompt.trim();
    if (!clean) return;
    setPrompt(clean);
    setLoading(true);
    setError(null);
    setShowExplain(false);
    try {
      setResult(await api.runAiScreener(clean, refresh));
    } catch (e) {
      setError(String(e).replace(/^Error:\s*/i, ""));
    } finally {
      setLoading(false);
    }
  }

  const matchingTemplates = useMemo(() => {
    const q = prompt.trim().toLowerCase();
    if (!q) return templates;
    const hits = templates.filter(
      (t) =>
        t.title.toLowerCase().includes(q) ||
        t.prompt.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q) ||
        t.description.toLowerCase().includes(q)
    );
    return hits.length > 0 ? hits : templates.slice(0, 6);
  }, [templates, prompt]);

  const tableCols = useMemo<ColumnDef<Record<string, any>>[]>(() => {
    if (!result?.columns) return [];
    const cols: ColumnDef<Record<string, any>>[] = result.columns.map((c: ScreenerColumn) => {
      if (c.key === "ticker") {
        return {
          key: c.key,
          label: c.label,
          type: "text",
          render: (r) => (
            <button type="button" className="btn-link" onClick={() => onSelectTicker(r.ticker)}>
              {r.ticker}
            </button>
          ),
        };
      }
      if (c.type === "usd") {
        return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => fmtUsd(r[c.key]) };
      }
      if (c.type === "pct_signed") {
        return {
          key: c.key,
          label: c.label,
          type: "number",
          align: "right",
          render: (r) => {
            const v = r[c.key];
            return <span className={v > 0 ? "pos" : v < 0 ? "neg" : ""}>{fmtPct(v, true)}</span>;
          },
        };
      }
      if (c.type === "pct") return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => fmtPct(r[c.key]) };
      if (c.type === "num1") return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => fmtNum(r[c.key], 1) };
      if (c.type === "num2") return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => fmtNum(r[c.key], 2) };
      if (c.type === "num3") return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => fmtNum(r[c.key], 3) };
      if (c.type === "vol") return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => fmtVolCompact(r[c.key]) };
      if (c.type === "gates") {
        return {
          key: "gates_sort_score",
          label: c.label,
          type: "number",
          align: "left",
          render: (r) => {
            const det: { id: string; label: string; status: string; detail: string }[] = r.gates_detail || [];
            const tip = det.map((g) => `${g.status === "pass" ? "✓" : g.status === "fail" ? "✗" : "⏸"} ${g.label}: ${g.detail}`).join(" | ");
            return (
              <span
                className="tabular"
                title={tip}
                style={{ display: "inline-flex", alignItems: "center", gap: 6, whiteSpace: "nowrap" }}
              >
                <span style={{ display: "inline-flex", gap: 3 }} aria-hidden="true">
                  {det.map((g) => {
                    const col =
                      g.status === "pass"
                        ? "var(--positive)"
                        : g.status === "fail"
                        ? "var(--negative)"
                        : "var(--warning)";
                    const filled = g.status === "pass";
                    return (
                      <span
                        key={g.id}
                        style={{
                          width: 7,
                          height: 7,
                          borderRadius: "50%",
                          display: "inline-block",
                          background: filled ? col : "transparent",
                          border: `1.5px solid ${col}`,
                          opacity: g.status === "na" ? 0.45 : 1,
                        }}
                      />
                    );
                  })}
                </span>
                <span style={{ fontSize: 12, fontWeight: 500 }}>
                  {r.gates_passed ?? 0}/5
                </span>
              </span>
            );
          },
        };
      }
      if (c.type === "badge") {
        return {
          key: c.key,
          label: c.label,
          type: "text",
          render: (r) => {
            const val = String(r[c.key] ?? "—");
            return <StatusIndicator tone={trendTone(val)} label={val.replace(/_/g, " ")} />;
          },
        };
      }
      return { key: c.key, label: c.label, type: "text", render: (r) => <span className="secondary">{r[c.key] ?? "—"}</span> };
    });

    cols.push({
      key: "_save",
      label: "",
      type: "text",
      sortable: false,
      align: "right",
      render: (r) => {
        const isSaved = savedTickers.has(r.ticker);
        return (
          <button
            type="button"
            className="star-btn"
            aria-pressed={isSaved}
            aria-label={isSaved ? `Remove ${r.ticker}` : `Save ${r.ticker}`}
            onClick={() => onToggleSave({ ticker: r.ticker, company_name: r.company_name, sector: r.sector })}
          >
            <Star size={13} fill={isSaved ? "currentColor" : "none"} aria-hidden="true" />
          </button>
        );
      },
    });
    return cols;
  }, [result?.columns, savedTickers, onSelectTicker, onToggleSave]);

  return (
    <div className="page-stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">AI Screener</h1>
          <p className="page-desc">
            Describe a setup in plain English or step through the 2-stage funnel. Shortcut <kbd className="kbd-hint">Shift + A</kbd>
            {result?.as_of ? ` · ${result.universe_scanned} US stocks as of ${result.as_of}` : ""}
            {result?.market_session ? ` · ${result.market_session.et_time} (${result.market_session.session}) · ${result.market_session.local_time}` : ""}
          </p>
        </div>
        {result?.mapped && (
          <div className="toolbar">
            <button type="button" className="btn btn-sm" aria-pressed={showExplain} onClick={() => setShowExplain((v) => !v)}>
              {showExplain ? <ArrowLeft size={13} aria-hidden="true" /> : <Info size={13} aria-hidden="true" />}
              {showExplain ? "Results" : "Explanation"}
            </button>
            <button type="button" className="btn btn-sm" disabled={loading} onClick={() => runScan(result.prompt, true)}>
              <RefreshCw size={13} aria-hidden="true" /> Refresh
            </button>
          </div>
        )}
      </div>

      <section className="ws-section">
        <div
          style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10, marginBottom: 10 }}
        >
          <div className="mode-switch" role="group" aria-label="Screener funnel stage">
            <button
              type="button"
              aria-pressed={funnelStage === "all"}
              onClick={() => setFunnelStage("all")}
            >
              All Presets
            </button>
            <button
              type="button"
              aria-pressed={funnelStage === "scanner_a"}
              onClick={() => {
                setFunnelStage("scanner_a");
                runScan("scanner a stocks in play", false);
              }}
            >
              1 · Stocks in Play (Scanner A)
            </button>
            <button
              type="button"
              aria-pressed={funnelStage === "scanner_b"}
              onClick={() => {
                setFunnelStage("scanner_b");
                runScan("scanner b 5-gate trend join", false);
              }}
            >
              2 · 5-Gate Trend Join (Scanner B)
            </button>
          </div>
          {funnelStage === "scanner_b" && result?.market_session && !result.market_session.is_after_10am_window && (
            <span className="az-meta">
              Time gate on standby ({result.market_session.session}) · Active window 10:00–15:30 ET (22:00–03:30 ICT)
            </span>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            setFunnelStage("all");
            runScan(prompt, false);
          }}
          className="screener-input-bar"
        >
          <Search size={16} className="muted" aria-hidden="true" />
          <label htmlFor="ai-screener-input" className="sr-only">Describe the stock setup to screen</label>
          <input
            ref={inputRef}
            id="ai-screener-input"
            className="screener-prompt-input"
            value={prompt}
            maxLength={164}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder='Try "golden cross in semiconductors" or "oversold RSI under 40"…'
            autoComplete="off"
          />
          <span className="az-meta tabular">{prompt.length}/164</span>
          <button type="submit" className="btn btn-primary btn-sm" disabled={loading || prompt.trim().length < 3}>
            <span>{loading ? "Scanning…" : "Run"}</span>
            <ArrowRight size={13} aria-hidden="true" />
          </button>
        </form>

        {funnelStage === "all" && (
          <div className="screener-templates">
            {matchingTemplates.map((t) => (
              <button
                key={t.id}
                type="button"
                className="screener-tpl-btn"
                onClick={() => {
                  if (t.id === "scanner_a_in_play") setFunnelStage("scanner_a");
                  else if (t.id === "scanner_b_trend_join") setFunnelStage("scanner_b");
                  runScan(t.prompt, false);
                }}
              >
                <strong style={{ fontSize: 13 }}>{t.title}</strong>
                <span className="az-meta">{t.description}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      {error && <div className="banner banner-warning">{error}</div>}
      {result && !result.mapped && <div className="banner banner-warning">{result.error_message}</div>}

      {result?.mapped && showExplain && (
        <section className="ws-section" style={{ maxWidth: 740 }}>
          <h2 className="ws-section-title">Filter explanation — “{result.prompt}”</h2>
          {result.filters.length > 0 && (
            <div className="table-wrapper">
              <table className="data-table">
                <thead><tr><th>Filter</th><th>Reason</th><th>Rule</th></tr></thead>
                <tbody>
                  {result.filters.map((f) => (
                    <tr key={f.id}>
                      <td style={{ fontWeight: 500 }}>{f.label}</td>
                      <td className="secondary">{f.reason}</td>
                      <td className="mono muted" style={{ fontSize: 12 }}>{f.rule}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <ul className="rdoc-list" style={{ fontSize: 14 }}>
            {result.explanation.map((line, i) => <li key={i}>{line}</li>)}
          </ul>
        </section>
      )}

      {result?.mapped && !showExplain && (
        <section className="ws-section">
          <div className="ws-section-head">
            <h2 className="ws-section-title">{result.match_count} matches</h2>
            <span className="ws-section-meta">Sorted by {result.sort_by} ({result.sort_dir})</span>
          </div>
          {result.filters.length > 0 && (
            <div className="toolbar" style={{ gap: 6 }}>
              {result.filters.map((f) => <span key={f.id} className="badge badge-neutral">{f.label}</span>)}
            </div>
          )}
          {result.market_note && <div className="banner banner-info">{result.market_note}</div>}
          {result.rows.length === 0 ? (
            <EmptyState
              title="No matching stocks"
              description="Loosen a condition or try one of the preset scans above."
            />
          ) : (
            <SortableTable
              id="ai-screener-results"
              caption="Click any ticker to open its analysis page"
              rows={result.rows}
              columns={tableCols}
              rowKey={(r) => r.ticker}
              defaultSortKey={result.sort_by || "technical_rating"}
              defaultSortDir={result.sort_dir || "descending"}
            />
          )}
        </section>
      )}
    </div>
  );
}
