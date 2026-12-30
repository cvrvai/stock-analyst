import { useEffect, useRef, useState } from "react";
import { BookmarkPlus, Check, Play, Search, Star, ShieldCheck, AlertTriangle } from "lucide-react";
import { api, fmtNum, fmtPct, fmtUsd } from "../api";
import { StockTerminalChart } from "../components/StockTerminalChart";
import type { JobRecord, ResolvedTheme, SearchHit, StockPayload } from "../types";

interface Props {
  ticker: string;
  theme: ResolvedTheme;
  savedTickers: Set<string>;
  onToggleSave: (item: { ticker: string; company_name?: string; sector?: string }) => void;
  onTickerChange: (ticker: string) => void;
  onJobStarted: (job: JobRecord) => void;
}

const TIMEFRAMES = ["4H", "1D", "1W", "1H"] as const;
const QUICK_PICKS = ["INTC", "AAPL", "NVDA", "MSFT", "EQIX", "MCD", "PG", "XOM", "JPM", "LLY"];

function verdictBadgeClass(label: string): string {
  const low = (label || "").toLowerCase();
  if (low.includes("bullish bias")) return "badge-positive";
  if (low.includes("bearish bias")) return "badge-negative";
  if (low.includes("bullish") && !low.includes("neutral")) return "badge-positive";
  if (low.includes("bearish") && !low.includes("neutral")) return "badge-negative";
  return "badge-warning";
}

function cleanErr(err: unknown): string {
  return String(err).replace(/^(Error:\s*)+/i, "");
}

export function StockExplorerView({
  ticker,
  theme,
  savedTickers,
  onToggleSave,
  onTickerChange,
  onJobStarted,
}: Props) {
  const [inputVal, setInputVal] = useState(ticker);
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const searchWrapRef = useRef<HTMLDivElement | null>(null);

  const [timeframe, setTimeframe] = useState<(typeof TIMEFRAMES)[number]>("1D");
  const [stock, setStock] = useState<StockPayload | null>(null);
  const [mtf, setMtf] = useState<Record<string, any> | null>(null);
  const [mtfLoading, setMtfLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showSmaChart, setShowSmaChart] = useState(false);
  const [persistOpt, setPersistOpt] = useState(false);
  const [showSmaPng, setShowSmaPng] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [snapMsg, setSnapMsg] = useState<string | null>(null);

  // Sync input and clear previous ticker state immediately (prevents stale-chart bug!)
  useEffect(() => {
    setInputVal(ticker);
    setStock(null);
    setMtf(null);
    setError(null);
    setSnapMsg(null);
    let cancelled = false;
    setMtfLoading(true);
    api
      .stockMtf(ticker)
      .then((res) => {
        if (!cancelled) {
          setMtf(res);
          if (res.ticker && res.ticker !== ticker) {
            onTickerChange(res.ticker);
          }
        }
      })
      .catch(() => {
        if (!cancelled) setMtf(null);
      })
      .finally(() => {
        if (!cancelled) setMtfLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  // Fetch chart data for active ticker + timeframe
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setStock(null); // Never display a different ticker's stale chart!
    api
      .stock(ticker, timeframe, timeframe === "1D")
      .then((res) => {
        if (!cancelled) {
          setStock(res);
          if (res.ticker && res.ticker !== ticker) {
            setInputVal(res.ticker);
          }
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setStock(null);
          setError(cleanErr(e));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ticker, timeframe]);

  // Live smart autocomplete (company name or ticker)
  useEffect(() => {
    const q = inputVal.trim();
    if (!q || q.toUpperCase() === ticker.toUpperCase()) {
      setHits([]);
      return;
    }
    const timer = window.setTimeout(() => {
      api
        .search(q)
        .then((res) => setHits(res))
        .catch(() => setHits([]));
    }, 150);
    return () => window.clearTimeout(timer);
  }, [inputVal, ticker]);

  // Close dropdown on outside click
  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (searchWrapRef.current && !searchWrapRef.current.contains(e.target as Node)) {
        setShowDropdown(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  async function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    const raw = inputVal.trim();
    if (!raw) return;
    setShowDropdown(false);
    try {
      const matches = await api.search(raw);
      const chosen = matches[0]?.ticker || raw.toUpperCase();
      onTickerChange(chosen);
    } catch {
      onTickerChange(raw.toUpperCase());
    }
  }

  function pickSuggestion(tkr: string) {
    setShowDropdown(false);
    setInputVal(tkr);
    onTickerChange(tkr);
  }

  async function handleSaveSnapshot() {
    if (!stock && !mtf) return;
    const tfs = (mtf?.timeframes || []) as any[];
    const getVerdict = (k: string) => tfs.find((x) => x.timeframe === k)?.bias_label || "";
    const curPrice = stock?.ohlcv.close[stock.ohlcv.close.length - 1] ?? tfs.find((x) => x.timeframe === "1D")?.close ?? null;
    try {
      await api.saveSnapshot({
        ticker: stock?.ticker || mtf?.ticker || ticker,
        company_name: stock?.scored?.company_name || "",
        price: curPrice,
        overall_verdict: mtf?.overall_verdict || "",
        tf_4h_verdict: getVerdict("4H"),
        tf_1d_verdict: getVerdict("1D"),
        tf_1w_verdict: getVerdict("1W"),
        payload: {
          ema_alignment: stock?.ema_info?.alignment,
          sma_alignment: stock?.sma_info?.sma_alignment,
          breakout_score: stock?.scored?.breakout_score,
        },
      });
      setSnapMsg("Snapshot saved");
      window.setTimeout(() => setSnapMsg(null), 3000);
    } catch (e) {
      setError(cleanErr(e));
    }
  }

  async function handleRunAnalyze() {
    const activeTkr = stock?.ticker || ticker;
    setSubmitting(true);
    try {
      const job = await api.analyzeStock(activeTkr, {
        persist: persistOpt,
        show_sma_in_png: showSmaPng,
        full_forecast: false,
      });
      onJobStarted(job);
    } catch (e) {
      setError(cleanErr(e));
    } finally {
      setSubmitting(false);
    }
  }

  const displayTicker = stock?.ticker || mtf?.ticker || ticker;
  const displayCompany = stock?.scored?.company_name || "";
  const isSaved = savedTickers.has(displayTicker);
  const lastPrice = stock ? stock.ohlcv.close[stock.ohlcv.close.length - 1] : null;
  const horizons = stock?.forecast
    ? ["1", "5", "10", "20"].map((k) => stock.forecast!.horizon_summaries[k]).filter(Boolean)
    : [];
  const scored = stock?.scored;
  const fund = stock?.fundamentals;

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">Analyze</h1>
        <div className="toolbar">
          <div ref={searchWrapRef} className="search-wrap">
            <form onSubmit={handleSearchSubmit} style={{ display: "flex", gap: 6 }}>
              <label htmlFor="smart-stock-search" className="sr-only">
                Search ticker or company name
              </label>
              <input
                id="smart-stock-search"
                className="input"
                value={inputVal}
                onFocus={() => setShowDropdown(true)}
                onChange={(e) => {
                  setInputVal(e.target.value);
                  setShowDropdown(true);
                }}
                placeholder="Ticker or company (e.g. Intel, AAPL)"
                style={{ width: 235 }}
                autoComplete="off"
              />
              <button type="submit" className="btn btn-primary btn-sm">
                <Search size={13} aria-hidden="true" /> Check
              </button>
            </form>
            {showDropdown && hits.length > 0 && (
              <div className="search-popover" role="listbox" aria-label="Symbol suggestions">
                {hits.map((h) => (
                  <button
                    key={h.ticker}
                    type="button"
                    className="search-option"
                    role="option"
                    onClick={() => pickSuggestion(h.ticker)}
                  >
                    <span>
                      <strong className="mono">{h.ticker}</strong> — {h.company_name}
                    </span>
                    <span className="card-sub">{h.sector}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Quick Picks */}
      <div className="toolbar" style={{ gap: 5 }}>
        {QUICK_PICKS.map((qp) => (
          <button
            key={qp}
            type="button"
            className="btn-chip mono"
            aria-pressed={displayTicker === qp}
            onClick={() => onTickerChange(qp)}
          >
            {qp}
          </button>
        ))}
      </div>

      {error && (
        <div className="banner banner-warning">
          <span>Could not load <strong>{inputVal || ticker}</strong>: {error}. Try typing a company name or picking from suggestions.</span>
        </div>
      )}

      {/* Simple 4H · 1D · 1W Trend Verdict Strip */}
      {(mtfLoading || mtf) && (
        <section className="card" aria-label="Quick trend verdict">
          <div className="card-header" style={{ marginBottom: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <h2 className="card-title" style={{ fontSize: 16 }}>
                {displayTicker} {displayCompany ? `— ${displayCompany}` : ""}
              </h2>
              {mtf && (
                <span className={`badge ${verdictBadgeClass(mtf.overall_verdict)}`}>
                  {mtf.overall_verdict}
                </span>
              )}
              {lastPrice !== null && (
                <strong className="mono" style={{ fontSize: 16 }}>{fmtUsd(lastPrice)}</strong>
              )}
            </div>
            <div className="toolbar">
              <button
                type="button"
                className="star-btn"
                aria-pressed={isSaved}
                onClick={() =>
                  onToggleSave({
                    ticker: displayTicker,
                    company_name: displayCompany,
                    sector: stock?.scored?.sector || "",
                  })
                }
              >
                <Star size={13} fill={isSaved ? "currentColor" : "none"} aria-hidden="true" />
                {isSaved ? "Saved" : "Save"}
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={handleSaveSnapshot}
                disabled={!stock && !mtf}
              >
                {snapMsg ? <Check size={13} aria-hidden="true" /> : <BookmarkPlus size={13} aria-hidden="true" />}
                {snapMsg || "Save Snapshot"}
              </button>
            </div>
          </div>

          {mtfLoading && !mtf ? (
            <div className="card-sub">Checking 4H, 1D, and 1W trend…</div>
          ) : (
            <div className="grid-3">
              {(mtf?.timeframes || []).map((tf: any) => {
                const isActive = timeframe === tf.timeframe;
                return (
                  <button
                    key={tf.timeframe}
                    type="button"
                    className="watch-card"
                    disabled={!tf.available}
                    onClick={() => tf.available && setTimeframe(tf.timeframe)}
                    style={{
                      borderColor: isActive ? "var(--accent)" : undefined,
                      boxShadow: isActive ? "0 0 0 1px var(--accent)" : undefined,
                      padding: "11px 13px",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                      <strong className="mono" style={{ fontSize: 15 }}>{tf.timeframe}</strong>
                      <span className={`badge ${verdictBadgeClass(tf.bias_label)}`}>
                        {tf.bias_label}
                      </span>
                    </div>
                    {tf.available && (
                      <div className="card-sub" style={{ display: "flex", justifyContent: "space-between", marginTop: 8 }}>
                        <span className="mono">{fmtUsd(tf.close)}</span>
                        <span>RSI <strong className="mono">{fmtNum(tf.rsi_14, 0)}</strong></span>
                        <span>S/R <span className="mono">{fmtUsd(tf.support)} / {fmtUsd(tf.resistance)}</span></span>
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* Main Full-Width TradingView / Binance-Style Chart */}
      {loading && <div className="card loading-box">Loading {ticker} ({timeframe}) chart…</div>}

      {!loading && stock && (
        <section className="card tv-chart-card">
          <StockTerminalChart
            stock={stock}
            theme={theme}
            timeframe={timeframe}
            onTimeframeChange={setTimeframe}
            showSma={showSmaChart}
            onShowSmaChange={setShowSmaChart}
          />

          {/* Compact Levels & Moving Averages Strip */}
          <div className="levels-strip tv-levels-footer">
            <div className="level-cell">
              <span><span className="swatch" style={{ background: "var(--ema-20)" }} />EMA 20</span>
              <strong>{fmtUsd(stock.ema_info?.ema_20)}</strong>
            </div>
            <div className="level-cell">
              <span><span className="swatch" style={{ background: "var(--ema-50)" }} />EMA 50</span>
              <strong>{fmtUsd(stock.ema_info?.ema_50)}</strong>
            </div>
            <div className="level-cell">
              <span><span className="swatch" style={{ background: "var(--ema-200)" }} />EMA 200</span>
              <strong>{fmtUsd(stock.ema_info?.ema_200)}</strong>
            </div>
            <div className="level-cell">
              <span><span className="swatch" style={{ background: "var(--sma-20)" }} />SMA 20</span>
              <strong>{fmtUsd(stock.sma_info?.sma_20)}</strong>
            </div>
            <div className="level-cell">
              <span><span className="swatch" style={{ background: "var(--sma-50)" }} />SMA 50</span>
              <strong>{fmtUsd(stock.sma_info?.sma_50)}</strong>
            </div>
            <div className="level-cell">
              <span><span className="swatch" style={{ background: "var(--sma-200)" }} />SMA 200</span>
              <strong>{fmtUsd(stock.sma_info?.sma_200)}</strong>
            </div>
            {scored && (
              <>
                <div className="level-cell">
                  <span>Score</span>
                  <strong>{fmtNum(scored.breakout_score, 0)} / 100</strong>
                </div>
                <div className="level-cell">
                  <span>Stop Loss</span>
                  <strong className="neg">{fmtUsd(scored.invalidation_level)}</strong>
                </div>
              </>
            )}
          </div>
        </section>
      )}

      {/* Calm Progressive Disclosure Sections */}
      {!loading && stock && (
        <>
          {horizons.length > 0 && (
            <details className="disclosure">
              <summary>Forecast Scenarios (1D · 5D · 10D · 20D)</summary>
              <div className="disclosure-body">
                <div tabIndex={0} role="region" aria-label="Forecast table" className="table-wrapper">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Horizon</th>
                        <th>Date</th>
                        <th className="num">Target</th>
                        <th className="num">80% Range</th>
                        <th className="num">Direction</th>
                        <th className="num">Proj RSI</th>
                        <th className="num">Model</th>
                      </tr>
                    </thead>
                    <tbody>
                      {horizons.map((fh: any) => (
                        <tr key={fh.horizon_days}>
                          <td className="mono"><strong>{fh.horizon_days}D</strong></td>
                          <td className="mono">{fh.expiration_date}</td>
                          <td className="num mono">{fmtUsd(fh.predicted_price)}</td>
                          <td className="num mono">{fmtUsd(fh.predicted_low)}–{fmtUsd(fh.predicted_high)}</td>
                          <td className="num">{fh.predicted_direction}</td>
                          <td className="num mono">{fmtNum(fh.predicted_rsi, 1)}</td>
                          <td className="num"><code style={{ fontSize: 11 }}>{fh.selected_model}</code></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {horizons[2]?.rsi_note && <span className="card-sub">{horizons[2].rsi_note}</span>}
              </div>
            </details>
          )}

          {fund && (
            <details className="disclosure">
              <summary>Fundamentals &amp; Valuation ({fund.fundamental_score}/100)</summary>
              <div className="disclosure-body">
                <div className="grid-4">
                  <div className="kpi-card"><div className="kpi-label">Market Cap</div><strong className="mono">{fund.market_cap ? `$${(fund.market_cap / 1e9).toFixed(1)}B` : "N/A"}</strong></div>
                  <div className="kpi-card"><div className="kpi-label">P/E · Fwd P/E</div><strong className="mono">{fund.pe_ratio ?? "—"} · {fund.forward_pe ?? "—"}</strong></div>
                  <div className="kpi-card"><div className="kpi-label">Rev / EPS Growth</div><strong className="mono">{fund.revenue_growth_pct ?? "—"}% / {fund.earnings_growth_pct ?? "—"}%</strong></div>
                  <div className="kpi-card"><div className="kpi-label">Op / Net Margin</div><strong className="mono">{fund.operating_margin_pct ?? "—"}% / {fund.net_margin_pct ?? "—"}%</strong></div>
                </div>
                {scored && (
                  <div className="card-sub">
                    Entry: <span className="mono">{fmtUsd(scored.entry_zone_low)}–{fmtUsd(scored.entry_zone_high)}</span> ·
                    Target: <span className="mono">{fmtUsd(scored.target_zone_low)}–{fmtUsd(scored.target_zone_high)}</span> ·
                    Stop: <span className="mono">{fmtUsd(scored.invalidation_level)} ({fmtPct(scored.stop_distance_pct)})</span> ·
                    R:R: <span className="mono">{fmtNum(scored.risk_to_reward, 2)}x</span>
                  </div>
                )}
              </div>
            </details>
          )}

          {scored && (
            <details className="disclosure">
              <summary>Checklist &amp; Risks</summary>
              <div className="disclosure-body">
                <div className="grid-2">
                  <div>
                    <strong style={{ display: "inline-flex", alignItems: "center", gap: 5, color: "var(--positive)" }}>
                      <ShieldCheck size={14} aria-hidden="true" /> Supporting
                    </strong>
                    <ul style={{ margin: "6px 0 0 18px", padding: 0, fontSize: 12.5 }}>
                      {(scored.supporting_conditions || []).map((s: string, i: number) => <li key={i}>{s}</li>)}
                    </ul>
                  </div>
                  <div>
                    <strong style={{ display: "inline-flex", alignItems: "center", gap: 5, color: "var(--warning)" }}>
                      <AlertTriangle size={14} aria-hidden="true" /> Risks &amp; Warnings
                    </strong>
                    <ul style={{ margin: "6px 0 0 18px", padding: 0, fontSize: 12.5 }}>
                      {(scored.contradicting_conditions || []).map((s: string, i: number) => <li key={i}>{s}</li>)}
                    </ul>
                  </div>
                </div>
              </div>
            </details>
          )}

          <details className="disclosure">
            <summary>Headlines &amp; Export Report / Chart</summary>
            <div className="disclosure-body">
              <div className="toolbar">
                <label style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12.5, cursor: "pointer" }}>
                  <input type="checkbox" checked={showSmaPng} onChange={(e) => setShowSmaPng(e.target.checked)} />
                  Include SMA in exported PNG
                </label>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12.5, cursor: "pointer" }}>
                  <input type="checkbox" checked={persistOpt} onChange={(e) => setPersistOpt(e.target.checked)} />
                  Save to Prediction History
                </label>
                <button type="button" className="btn btn-primary btn-sm" onClick={handleRunAnalyze} disabled={submitting}>
                  <Play size={12} aria-hidden="true" /> {submitting ? "Queuing…" : "Generate Full Report"}
                </button>
              </div>
              {stock.news.length > 0 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {stock.news.slice(0, 5).map((n, i) => (
                    <div key={i} className="card-sub">
                      <span className="badge badge-neutral" style={{ marginRight: 6 }}>{n.classification}</span>
                      <span style={{ color: "var(--ink)" }}>{n.title}</span> — {n.publisher}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </details>
        </>
      )}
    </>
  );
}
