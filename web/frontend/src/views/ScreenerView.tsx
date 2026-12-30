import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Info, RefreshCw, Sparkles, Star } from "lucide-react";
import { api, fmtNum, fmtPct, fmtUsd } from "../api";
import { SortableTable, type ColumnDef } from "../components/SortableTable";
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

function trendBadgeClass(val: string): string {
  const low = (val || "").toLowerCase();
  if (low.includes("bull")) return "badge-positive";
  if (low.includes("bear")) return "badge-negative";
  return "badge-warning";
}

export function ScreenerView({ savedTickers, onToggleSave, onSelectTicker, focusToken = 0 }: Props) {
  const [templates, setTemplates] = useState<ScreenerTemplate[]>([]);
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [showExplain, setShowExplain] = useState(false);
  const [result, setResult] = useState<AiScreenerResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    api
      .screenerTemplates()
      .then((res) => setTemplates(res))
      .catch(() => setTemplates([]));
  }, []);

  useEffect(() => {
    if (focusToken > 0) {
      inputRef.current?.focus();
    }
  }, [focusToken]);

  async function runScan(rawPrompt: string, refresh = false) {
    const clean = rawPrompt.trim();
    if (!clean) return;
    setPrompt(clean);
    setLoading(true);
    setError(null);
    setShowExplain(false);
    try {
      const res = await api.runAiScreener(clean, refresh);
      setResult(res);
    } catch (e) {
      setError(String(e).replace(/^Error:\s*/i, ""));
    } finally {
      setLoading(false);
    }
  }

  // Live-filter popular pre-made templates as user types keywords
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
    return hits.length > 0 ? hits : templates.slice(0, 5);
  }, [templates, prompt]);

  // Convert dynamic backend column schema to SortableTable ColumnDefs
  const tableCols = useMemo<ColumnDef<Record<string, any>>[]>(() => {
    if (!result?.columns) return [];
    const cols: ColumnDef<Record<string, any>>[] = result.columns.map((c: ScreenerColumn) => {
      if (c.key === "ticker") {
        return {
          key: c.key,
          label: c.label,
          type: "text",
          render: (r) => (
            <button
              type="button"
              className="btn-link mono"
              onClick={() => onSelectTicker(r.ticker)}
              title={`Open ${r.ticker} in Analyze chart`}
            >
              <strong>{r.ticker}</strong>
            </button>
          ),
        };
      }
      if (c.type === "usd") {
        return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => <span className="mono">{fmtUsd(r[c.key])}</span> };
      }
      if (c.type === "pct_signed") {
        return {
          key: c.key,
          label: c.label,
          type: "number",
          align: "right",
          render: (r) => {
            const v = r[c.key];
            return <span className={`mono ${v > 0 ? "pos" : v < 0 ? "neg" : ""}`}>{fmtPct(v, true)}</span>;
          },
        };
      }
      if (c.type === "pct") {
        return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => <span className="mono">{fmtPct(r[c.key])}</span> };
      }
      if (c.type === "num1") {
        return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => <span className="mono">{fmtNum(r[c.key], 1)}</span> };
      }
      if (c.type === "num2") {
        return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => <span className="mono">{fmtNum(r[c.key], 2)}</span> };
      }
      if (c.type === "num3") {
        return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => <span className="mono">{fmtNum(r[c.key], 3)}</span> };
      }
      if (c.type === "vol") {
        return { key: c.key, label: c.label, type: "number", align: "right", render: (r) => <span className="mono">{fmtVolCompact(r[c.key])}</span> };
      }
      if (c.type === "badge") {
        return {
          key: c.key,
          label: c.label,
          type: "text",
          render: (r) => {
            const val = String(r[c.key] ?? "—");
            return <span className={`badge ${trendBadgeClass(val)}`}>{val.replace(/_/g, " ")}</span>;
          },
        };
      }
      return { key: c.key, label: c.label, type: "text", render: (r) => <span>{r[c.key] ?? "—"}</span> };
    });

    cols.push({
      key: "_save",
      label: "",
      type: "text",
      sortable: false,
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
            <Star size={12} fill={isSaved ? "currentColor" : "none"} aria-hidden="true" />
          </button>
        );
      },
    });
    return cols;
  }, [result?.columns, savedTickers, onSelectTicker, onToggleSave]);

  return (
    <>
      <div className="page-head">
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <h1 className="page-title" style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <Sparkles size={20} style={{ color: "var(--accent)" }} aria-hidden="true" />
            AI Screener
          </h1>
          <kbd className="kbd-hint">Shift + A</kbd>
          {result?.as_of && (
            <span className="card-sub">
              {result.universe_scanned} US stocks · as of {result.as_of}
            </span>
          )}
        </div>
        {result?.mapped && (
          <div className="toolbar">
            <button
              type="button"
              className="btn btn-sm"
              aria-pressed={showExplain}
              onClick={() => setShowExplain((v) => !v)}
            >
              {showExplain ? <ArrowLeft size={13} aria-hidden="true" /> : <Info size={13} aria-hidden="true" />}
              {showExplain ? "Back to Results" : "Explanation"}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={loading}
              onClick={() => runScan(result.prompt, true)}
            >
              <RefreshCw size={13} aria-hidden="true" /> Refresh Data
            </button>
          </div>
        )}
      </div>

      {/* TradingView-style Prompt Box */}
      <section className="card ai-screener-box">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runScan(prompt, false);
          }}
          className="ai-prompt-bar"
        >
          <Sparkles size={16} style={{ color: "var(--accent)", flexShrink: 0 }} aria-hidden="true" />
          <label htmlFor="ai-screener-input" className="sr-only">
            Describe the stock setup you want to screen
          </label>
          <input
            ref={inputRef}
            id="ai-screener-input"
            className="ai-prompt-input"
            value={prompt}
            maxLength={164}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder='Describe what you want (e.g. "golden cross in semiconductors", "oversold RSI under 40")…'
            autoComplete="off"
          />
          <span className="ai-char-count mono">{prompt.length}/164</span>
          <button
            type="submit"
            className="btn btn-primary btn-sm"
            disabled={loading || prompt.trim().length < 3}
            aria-label="Run AI Screener"
          >
            <ArrowRight size={14} aria-hidden="true" /> {loading ? "Scanning…" : "Scan"}
          </button>
        </form>

        <div className="card-sub" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 6 }}>
          <span>Deterministic natural-language filter engine — free, unlimited local scans on verified US equities.</span>
          <span>Click any popular template below to run immediately.</span>
        </div>

        {/* Popular Pre-Made Scans (live-filtered as you type) */}
        <div className="ai-template-grid">
          {matchingTemplates.map((t) => (
            <button
              key={t.id}
              type="button"
              className="ai-template-card"
              onClick={() => runScan(t.prompt, false)}
            >
              <div style={{ display: "flex", justifyContent: "space-between", gap: 6, width: "100%" }}>
                <strong style={{ fontSize: 12.5 }}>{t.title}</strong>
                <span className="badge badge-neutral">{t.category}</span>
              </div>
              <span className="card-sub" style={{ fontSize: 11.5 }}>{t.description}</span>
            </button>
          ))}
        </div>
      </section>

      {error && <div className="banner banner-warning">{error}</div>}

      {result && !result.mapped && (
        <div className="banner banner-warning">
          <span>{result.error_message}</span>
        </div>
      )}

      {/* Explanation View */}
      {result?.mapped && showExplain && (
        <section className="card ai-explain-panel">
          <div className="card-header">
            <h2 className="card-title">Explanation — “{result.prompt}”</h2>
            <span className="badge badge-accent">{result.match_count} matches</span>
          </div>
          {result.filters.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <strong style={{ fontSize: 12.5 }}>Applied Filters</strong>
              {result.filters.map((f) => (
                <div key={f.id} className="kv-item" style={{ borderBottom: "1px solid var(--border)" }}>
                  <span>
                    <strong className="mono">{f.label}</strong> — <span className="card-sub">{f.reason}</span>
                  </span>
                  <code style={{ fontSize: 11 }}>{f.rule}</code>
                </div>
              ))}
            </div>
          )}
          <div style={{ display: "flex", flexDirection: "column", gap: 5, marginTop: 10 }}>
            <strong style={{ fontSize: 12.5 }}>Layout &amp; Sorting Decisions</strong>
            <ul style={{ margin: "0 0 0 18px", padding: 0, fontSize: 12.5, color: "var(--ink-secondary)" }}>
              {result.explanation.map((line, i) => (
                <li key={i}>{line}</li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {/* Active Filter Chips + Dynamic Results Table */}
      {result?.mapped && !showExplain && (
        <section className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="card-header" style={{ marginBottom: 0 }}>
            <div className="toolbar">
              <strong style={{ fontSize: 14 }}>{result.match_count} Matching Stocks</strong>
              {result.filters.map((f) => (
                <span key={f.id} className="badge badge-accent">
                  {f.label}
                </span>
              ))}
            </div>
            <span className="card-sub">
              Sorted by <strong className="mono">{result.sort_by}</strong> ({result.sort_dir})
            </span>
          </div>

          {result.market_note && <div className="banner banner-info">{result.market_note}</div>}

          {result.rows.length === 0 ? (
            <div className="empty-state">
              No stocks currently match all requested filters. Try loosening one condition or picking a template above.
            </div>
          ) : (
            <SortableTable
              id="ai-screener-results"
              caption={`Click any ticker to open its TradingView chart with EMAs, SMAs, Fib & drawing tools`}
              rows={result.rows}
              columns={tableCols}
              rowKey={(r) => r.ticker}
              defaultSortKey={result.sort_by || "technical_rating"}
              defaultSortDir={result.sort_dir || "descending"}
            />
          )}
        </section>
      )}
    </>
  );
}
