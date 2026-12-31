import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, fmtNum, fmtPct, fmtUsd } from "../api";
import { StockTerminalChart, type ChartMode, type ChartTimeframe } from "../components/StockTerminalChart";
import { AnalysisComparison } from "../components/analyze/AnalysisComparison";
import { type AlertDraft } from "../components/analyze/AnalysisSummary";
import { InteractiveAnalysis } from "../components/analyze/InteractiveAnalysis";
import { PriceLevelsTable } from "../components/analyze/PriceLevelsTable";
import { ResearchDocument } from "../components/analyze/ResearchDocument";
import { ResearchLayout } from "../components/analyze/ResearchLayout";
import { ScenarioExplorer } from "../components/analyze/ScenarioExplorer";
import { StockHeader } from "../components/analyze/StockHeader";
import { ValidationGatesPanel } from "../components/ValidationGatesPanel";
import { EmptyState } from "../components/ui/EmptyState";
import { PropertyList } from "../components/ui/PropertyList";
import { SkeletonLoader } from "../components/ui/SkeletonLoader";
import type { DropdownMenuItem } from "../components/ui/DropdownMenu";
import { buildAnalysisEvidence } from "../lib/evidenceAdapter";
import type {
  GeminiLatestPayload,
  InvestmentHorizon,
  JobRecord,
  PositionSizing,
  ResearchViewMode,
  ResolvedTheme,
  ScenarioKey,
  SmartAlertPreset,
  StockPayload,
  StockV2Analysis,
  StrategyAutomationMode,
} from "../types";

export type AnalyzeTab = "overview" | "chart" | "technical" | "fundamentals" | "gemini" | "history";
type DetailTab = "levels" | "technical" | "fundamentals" | "gemini" | "history";

interface HeaderMetaUpdate {
  company_name: string;
  sector: string;
  snapshotLabel: string | null;
  onSnapshot?: () => void;
  onRefresh?: () => void;
  onRunQuant?: (persist: boolean, showSma: boolean) => void;
}

interface Props {
  ticker: string;
  initialTab?: AnalyzeTab;
  theme: ResolvedTheme;
  isSaved?: boolean;
  onToggleSave?: (item: { ticker: string; company_name?: string; sector?: string }) => void;
  onTickerChange: (ticker: string) => void;
  onJobStarted: (job: JobRecord) => void;
  onAlertChanged?: () => void;
  onHeaderMetaChange?: (meta: HeaderMetaUpdate) => void;
}

const HORIZON_DEFAULT_TF: Record<InvestmentHorizon, ChartTimeframe> = {
  day: "15M",
  swing: "1D",
  investing: "1W",
};

const DETAIL_TABS: { key: DetailTab; label: string }[] = [
  { key: "levels", label: "Price Levels & Comparison" },
  { key: "technical", label: "Technical Evidence" },
  { key: "fundamentals", label: "Fundamentals & Sizing" },
  { key: "gemini", label: "Full Gemini Research" },
  { key: "history", label: "Historical Stats & Forecasts" },
];

function cleanErr(err: unknown): string {
  return String(err).replace(/^(Error:\s*)+/i, "");
}

function mapInitialDetail(tab: AnalyzeTab): DetailTab {
  if (tab === "technical" || tab === "fundamentals" || tab === "gemini" || tab === "history") return tab;
  return "levels";
}

function computeDefaultChartHeight(viewMode: ResearchViewMode): number {
  if (typeof window === "undefined") return 480;
  if (viewMode === "research") {
    return Math.max(320, Math.min(440, Math.round(window.innerHeight * 0.45)));
  }
  return Math.max(430, Math.min(560, Math.round(window.innerHeight * 0.58)));
}

export function StockExplorerView({
  ticker,
  initialTab = "overview",
  theme,
  isSaved = false,
  onToggleSave,
  onTickerChange,
  onJobStarted,
  onAlertChanged,
}: Props) {
  const onTickerChangeRef = useRef(onTickerChange);
  onTickerChangeRef.current = onTickerChange;
  const [detailTab, setDetailTab] = useState<DetailTab>(() => mapInitialDetail(initialTab));
  const [horizon, setHorizon] = useState<InvestmentHorizon>("swing");
  const [timeframe, setTimeframe] = useState<ChartTimeframe>("1D");
  const [viewMode, setViewMode] = useState<ResearchViewMode>(() => {
    try {
      return window.localStorage.getItem("stock-analyst-view-mode-v1") === "research" ? "research" : "standard";
    } catch {
      return "standard";
    }
  });
  const [researchHeight, setResearchHeight] = useState<number>(() => computeDefaultChartHeight("research"));
  const [stdHeight, setStdHeight] = useState<number>(() => computeDefaultChartHeight("standard"));
  const [chartMode, setChartMode] = useState<ChartMode>(() => {
    try {
      return window.localStorage.getItem("stock-analyst-chart-mode-v1") === "advanced" ? "advanced" : "simple";
    } catch {
      return "simple";
    }
  });
  const [refreshSeq, setRefreshSeq] = useState(0);
  const [includeExtended, setIncludeExtended] = useState(false);

  const [stock, setStock] = useState<StockPayload | null>(null);
  const [v2, setV2] = useState<StockV2Analysis | null>(null);
  const [geminiLatest, setGeminiLatest] = useState<GeminiLatestPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Interactive Chart <-> Explanation state
  const [hoveredEvidenceId, setHoveredEvidenceId] = useState<string | null>(null);
  const [lockedEvidenceId, setLockedEvidenceId] = useState<string | null>(null);
  const [activeScenario, setActiveScenario] = useState<ScenarioKey | null>(null);
  const [scrollTargetId, setScrollTargetId] = useState<string | null>(null);
  const [strategyMode, setStrategyMode] = useState<StrategyAutomationMode>(() => {
    try {
      const raw = window.localStorage.getItem("stock-analyst-strategy-mode-v2");
      if (
        raw === "off" ||
        raw === "auto" ||
        raw === "squeeze" ||
        raw === "breakout" ||
        raw === "smc" ||
        raw === "trend_fib" ||
        raw === "divergence" ||
        raw === "reversal" ||
        raw === "heikin_trend"
      ) {
        return raw;
      }
    } catch {
      /* ignore */
    }
    return "auto";
  });

  const handleSelectStrategyMode = useCallback((next: StrategyAutomationMode) => {
    setLockedEvidenceId(null);
    setActiveScenario(null);
    setStrategyMode(next);
    try {
      window.localStorage.setItem("stock-analyst-strategy-mode-v2", next);
    } catch {
      /* ignore */
    }
  }, []);

  const [showTradePlanZones, setShowTradePlanZones] = useState(false);
  const [alertDraft, setAlertDraft] = useState<AlertDraft | null>(null);
  const [alertSaving, setAlertSaving] = useState(false);
  const [alertSavedMsg, setAlertSavedMsg] = useState<string | null>(null);
  const [snapMsg, setSnapMsg] = useState<string | null>(null);

  const [accountSize, setAccountSize] = useState("10000");
  const [riskBudget, setRiskBudget] = useState("100");
  const [customSizing, setCustomSizing] = useState<PositionSizing | null>(null);

  useEffect(() => {
    const next = mapInitialDetail(initialTab);
    setDetailTab(next);
    if (initialTab !== "overview" && initialTab !== "chart") {
      window.setTimeout(() => {
        document.getElementById("cf-details-anchor")?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 60);
    }
  }, [initialTab, ticker]);

  // Responsive default standard chart height on window resize
  useEffect(() => {
    const onResize = () => setStdHeight(computeDefaultChartHeight("standard"));
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // Immediately clear stale overlays on symbol / timeframe / horizon change
  useEffect(() => {
    setHoveredEvidenceId(null);
    setLockedEvidenceId(null);
    setActiveScenario(null);
    setScrollTargetId(null);
  }, [ticker, timeframe, horizon]);

  // Global Escape clears locked evidence / scenario overlay cleanly
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toUpperCase();
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (lockedEvidenceId || hoveredEvidenceId || activeScenario) {
        setLockedEvidenceId(null);
        setHoveredEvidenceId(null);
        setActiveScenario(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lockedEvidenceId, hoveredEvidenceId, activeScenario]);

  useEffect(() => {
    setStock(null);
    setV2(null);
    setGeminiLatest(null);
    setError(null);
    setShowTradePlanZones(false);
    setAlertDraft(null);
    setAlertSavedMsg(null);
    setCustomSizing(null);
    setSnapMsg(null);
  }, [ticker]);

  function handleHorizonChange(next: InvestmentHorizon) {
    setHorizon(next);
    setTimeframe(HORIZON_DEFAULT_TF[next]);
  }

  function handleViewModeChange(next: ResearchViewMode) {
    setViewMode(next);
    try {
      window.localStorage.setItem("stock-analyst-view-mode-v1", next);
    } catch {
      /* ignore */
    }
  }

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    const isIntra = ["1M", "5M", "15M", "30M", "1H"].includes(timeframe);
    api
      .stock(ticker, timeframe, timeframe === "1D", isIntra && includeExtended)
      .then((res) => {
        if (!cancelled) {
          setStock(res);
          if (res.ticker && res.ticker !== ticker) {
            onTickerChangeRef.current(res.ticker);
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
  }, [ticker, timeframe, includeExtended, refreshSeq]);

  useEffect(() => {
    let cancelled = false;
    api
      .analysisV2(ticker, timeframe, horizon)
      .then((res) => {
        if (!cancelled) setV2(res);
      })
      .catch(() => {
        if (!cancelled) setV2(null);
      });
    return () => {
      cancelled = true;
    };
  }, [ticker, timeframe, horizon, refreshSeq]);

  const loadGemini = useCallback(() => {
    let cancelled = false;
    api
      .geminiLatest(ticker, horizon)
      .then((res) => {
        if (!cancelled) setGeminiLatest(res);
      })
      .catch(() => {
        if (!cancelled) setGeminiLatest(null);
      });
    return () => {
      cancelled = true;
    };
  }, [ticker, horizon]);

  useEffect(() => {
    return loadGemini();
  }, [loadGemini, refreshSeq]);

  const handleSaveSnapshot = useCallback(async () => {
    if (!stock && !v2) return;
    const tfs = (v2?.mtf_alignment?.timeframes || []) as any[];
    const getV = (k: string) => tfs.find((x) => x.timeframe === k)?.bias_label || "";
    const curPrice = v2?.current_price ?? (stock ? stock.ohlcv.close[stock.ohlcv.close.length - 1] : null);
    try {
      await api.saveSnapshot({
        ticker: stock?.ticker || v2?.ticker || ticker,
        company_name: v2?.company_name || "",
        price: curPrice,
        overall_verdict: v2?.final_conclusion?.label || "",
        tf_4h_verdict: getV("4H") || getV("15M") || "",
        tf_1d_verdict: getV("1D") || getV("1W") || "",
        tf_1w_verdict: getV("1W") || getV("1MO") || "",
        payload: { horizon, setup_quality: v2?.setup_scoring?.total_score },
      });
      setSnapMsg("Saved");
      window.setTimeout(() => setSnapMsg(null), 2400);
    } catch (err) {
      setError(cleanErr(err));
    }
  }, [stock, v2, ticker, horizon]);

  const handleRunQuant = useCallback(
    async (persist: boolean, showSma: boolean) => {
      try {
        const job = await api.analyzeStock(stock?.ticker || ticker, {
          persist,
          show_sma_in_png: showSma,
          full_forecast: false,
        });
        onJobStarted(job);
      } catch (err) {
        setError(cleanErr(err));
      }
    },
    [stock, ticker, onJobStarted]
  );

  const evidences = useMemo(
    () => buildAnalysisEvidence(stock, v2, geminiLatest, timeframe),
    [stock, v2, geminiLatest, timeframe]
  );

  const handleToggleLock = useCallback((id: string) => {
    setLockedEvidenceId((prev) => {
      if (prev === id) return null;
      setActiveScenario(null);
      return id;
    });
  }, []);

  const handleAnnotationClick = useCallback((id: string) => {
    setLockedEvidenceId((prev) => (prev === id ? null : id));
    setActiveScenario(null);
    setScrollTargetId(id);
  }, []);

  const handleDismissEvidence = useCallback(() => {
    setLockedEvidenceId(null);
    setHoveredEvidenceId(null);
    setActiveScenario(null);
  }, []);

  const handleJumpToChart = useCallback((id: string) => {
    setLockedEvidenceId(id);
    setActiveScenario(null);
    document.getElementById("cf-chart-anchor")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, []);

  function openAlertPreset(preset: SmartAlertPreset) {
    setAlertSavedMsg(null);
    setAlertDraft({
      condition: preset.condition,
      target_price: preset.target_price.toFixed(2),
      timeframe: preset.timeframe || timeframe,
      confirmation_type: preset.confirmation_type || "candle_close",
      min_rvol: preset.min_rvol ? String(preset.min_rvol) : "",
      note: preset.note,
    });
  }

  async function saveDraftAlert(e: React.FormEvent) {
    e.preventDefault();
    if (!alertDraft) return;
    const price = Number(alertDraft.target_price);
    if (!Number.isFinite(price) || price <= 0) return;
    setAlertSaving(true);
    try {
      await api.createAlert({
        ticker: stock?.ticker || v2?.ticker || ticker,
        condition: alertDraft.condition,
        target_price: price,
        timeframe: alertDraft.timeframe,
        confirmation_type: alertDraft.confirmation_type,
        min_rvol: alertDraft.min_rvol ? Number(alertDraft.min_rvol) : null,
        note: alertDraft.note,
      });
      onAlertChanged?.();
      setAlertSavedMsg(`Alert saved at ${fmtUsd(price)}`);
      setAlertDraft(null);
      window.setTimeout(() => setAlertSavedMsg(null), 3500);
    } catch (err) {
      setError(cleanErr(err));
    } finally {
      setAlertSaving(false);
    }
  }

  async function recalcSizing() {
    if (!v2?.trade_plan) return;
    const s = await api.positionSize({
      entry_price: v2.trade_plan.entry_zone.mid,
      stop_price: v2.trade_plan.stop_loss,
      risk_budget_usd: Number(riskBudget) || 100,
      account_size_usd: Number(accountSize) || 10000,
    });
    setCustomSizing(s);
  }

  const displayTicker = stock?.ticker || v2?.ticker || ticker;
  const displayCompany = v2?.company_name || "";
  const lastPrice = v2?.current_price ?? (stock ? stock.ohlcv.close[stock.ohlcv.close.length - 1] : null);
  const fc = v2?.final_conclusion;
  const tp = v2?.trade_plan;
  const sc = v2?.setup_scoring;
  const levels = v2?.price_levels || null;
  const mtfRows = (v2?.mtf_alignment?.timeframes || []) as any[];
  const fib = v2?.fibonacci_levels;
  const fund = stock?.fundamentals;
  const quant = v2?.modules?.quantitative;
  const sim = v2?.historical_similar_setups;
  const activeSizing = customSizing || tp?.position_sizing || null;
  const horizons = stock?.forecast
    ? ["1", "5", "10", "20"].map((k) => stock.forecast!.horizon_summaries[k]).filter(Boolean)
    : [];

  const moreItems = useMemo<DropdownMenuItem[]>(
    () => [
      {
        id: "refresh",
        label: "Refresh market data",
        description: "Reload latest quote & analysis",
        onSelect: () => setRefreshSeq((n) => n + 1),
      },
      {
        id: "gemini",
        label: "Jump to Full Gemini Research",
        description: `Read ${displayTicker} research document`,
        onSelect: () => {
          setDetailTab("gemini");
          document.getElementById("cf-details-anchor")?.scrollIntoView({ behavior: "smooth", block: "start" });
        },
      },
      {
        id: "quant",
        label: "Run quantitative report",
        description: "Generate HTML/PNG preview report",
        onSelect: () => handleRunQuant(false, false),
      },
      {
        id: "quant-persist",
        label: "Log prediction to Track Record",
        description: "Save immutable forecast snapshot",
        onSelect: () => handleRunQuant(true, false),
      },
    ],
    [displayTicker, handleRunQuant]
  );

  const effectiveChartHeight = viewMode === "research" ? researchHeight : stdHeight;

  const chartNode = (
    <div id="cf-chart-anchor" className="tv-chart-card" style={{ position: "relative" }}>
      {loading && !stock && <SkeletonLoader variant="chart" />}
      {!loading && error && !stock && (
        <EmptyState
          title={`Unable to load ${displayTicker} (${timeframe})`}
          description={error}
        />
      )}
      {stock && (
        <>
          {loading && (
            <div
              role="status"
              aria-live="polite"
              style={{
                position: "absolute",
                top: 46,
                right: 12,
                zIndex: 8,
                padding: "3px 8px",
                fontSize: 11.5,
                borderRadius: 4,
                background: "var(--bg-elevated)",
                border: "1px solid var(--divider)",
                color: "var(--text-secondary)",
                pointerEvents: "none",
              }}
            >
              Updating {timeframe}…
            </div>
          )}
          <StockTerminalChart
          stock={stock}
          theme={theme}
          timeframe={timeframe}
          onTimeframeChange={setTimeframe}
          mode={chartMode}
          onModeChange={setChartMode}
          tradePlan={tp || null}
          showTradePlan={showTradePlanZones}
          onToggleTradePlan={setShowTradePlanZones}
          canonicalLevels={levels}
          evidences={evidences}
          hoveredEvidenceId={hoveredEvidenceId}
          lockedEvidenceId={lockedEvidenceId}
          activeScenario={activeScenario}
          chartHeight={effectiveChartHeight}
          includeExtended={includeExtended}
          onToggleExtended={setIncludeExtended}
          strategyMode={strategyMode}
          onStrategyModeChange={handleSelectStrategyMode}
          onAnnotationClick={handleAnnotationClick}
          onDismissEvidence={handleDismissEvidence}
          onBackToExplanation={(id) => setScrollTargetId(id)}
          fullscreenPanel={
            <div className="tv-fs-notes">
              <div className="tv-fs-notes-title">Explain on Chart</div>
              {evidences.map((ev) => {
                const locked = lockedEvidenceId === ev.id;
                return (
                  <button
                    key={ev.id}
                    type="button"
                    className={`tv-fs-note-item${locked ? " is-locked" : ""}`}
                    onClick={() => handleToggleLock(ev.id)}
                    onMouseEnter={() => setHoveredEvidenceId(ev.id)}
                    onMouseLeave={() => setHoveredEvidenceId((prev) => (prev === ev.id ? null : prev))}
                  >
                    <span className="tabular">{ev.orderLabel}</span>
                    <span>
                      <strong>{ev.title}</strong>
                      <small>{ev.observation}</small>
                    </span>
                  </button>
                );
              })}
            </div>
          }
        />
        </>
      )}
    </div>
  );

  const analysisNode = (
    <div className="cf-analysis-stack">
      <InteractiveAnalysis
        evidences={evidences}
        timeframe={timeframe}
        asOf={v2?.data_as_of || stock?.data_as_of}
        freshness={v2?.data_freshness || stock?.data_freshness}
        hoveredId={hoveredEvidenceId}
        lockedId={lockedEvidenceId}
        scrollTargetId={scrollTargetId}
        strategyMode={strategyMode}
        onSelectStrategyMode={handleSelectStrategyMode}
        onHover={setHoveredEvidenceId}
        onToggleLock={handleToggleLock}
        onClearLock={() => setLockedEvidenceId(null)}
        onJumpToChart={handleJumpToChart}
        onScrollHandled={() => setScrollTargetId(null)}
      />

      {tp && (
        <ScenarioExplorer
          tradePlan={tp}
          activeScenario={activeScenario}
          mostConsistent={fc?.active_scenario || "neutral"}
          onSelectScenario={(key) => {
            setLockedEvidenceId(null);
            setActiveScenario(key);
          }}
        />
      )}
    </div>
  );

  return (
    <div className="cf-page">
      {/* 1. Minimal Compact Stock Header — ZERO cards above the chart */}
      <StockHeader
        ticker={displayTicker}
        companyName={displayCompany}
        price={lastPrice}
        changePct={v2?.chg_1d_pct ?? null}
        session={v2?.market_session || stock?.market_session}
        dataAsOf={v2?.data_as_of || stock?.data_as_of}
        dataFreshness={v2?.data_freshness || stock?.data_freshness}
        horizon={horizon}
        onHorizonChange={handleHorizonChange}
        viewMode={viewMode}
        onViewModeChange={handleViewModeChange}
        isSaved={isSaved}
        onToggleSave={
          onToggleSave
            ? () => onToggleSave({ ticker: displayTicker, company_name: displayCompany, sector: v2?.sector || "" })
            : undefined
        }
        snapshotLabel={snapMsg}
        onSnapshot={handleSaveSnapshot}
        alertPresets={v2?.smart_alert_presets || []}
        onSelectAlertPreset={openAlertPreset}
        moreItems={moreItems}
      />

      {/* Inline Editable Alert Draft (only when triggered from header Alert menu) */}
      {(alertDraft || alertSavedMsg) && (
        <div className="cf-alert-bar">
          {alertSavedMsg && !alertDraft && (
            <span className="pos" style={{ fontSize: 13 }}>{alertSavedMsg}</span>
          )}
          {alertDraft && (
            <form className="az-alert-drawer" onSubmit={saveDraftAlert}>
              <div className="az-alert-fields">
                <label>
                  <span>Condition</span>
                  <select
                    className="select"
                    value={alertDraft.condition}
                    onChange={(e) => setAlertDraft({ ...alertDraft, condition: e.target.value })}
                  >
                    <option value="above">Crosses above</option>
                    <option value="below">Crosses below</option>
                    <option value="breakout_confirm">Breakout confirm</option>
                  </select>
                </label>
                <label>
                  <span>Target ($)</span>
                  <input
                    className="input tabular"
                    type="number"
                    step="0.01"
                    value={alertDraft.target_price}
                    onChange={(e) => setAlertDraft({ ...alertDraft, target_price: e.target.value })}
                  />
                </label>
                <label>
                  <span>Timeframe</span>
                  <input
                    className="input mono"
                    value={alertDraft.timeframe}
                    onChange={(e) => setAlertDraft({ ...alertDraft, timeframe: e.target.value })}
                  />
                </label>
                <label>
                  <span>Min RVOL</span>
                  <input
                    className="input tabular"
                    placeholder="Optional"
                    value={alertDraft.min_rvol}
                    onChange={(e) => setAlertDraft({ ...alertDraft, min_rvol: e.target.value })}
                  />
                </label>
              </div>
              <div className="toolbar" style={{ justifyContent: "flex-end", gap: 8 }}>
                <button type="button" className="btn btn-sm" onClick={() => setAlertDraft(null)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary btn-sm" disabled={alertSaving}>
                  {alertSaving ? "Saving…" : "Save alert"}
                </button>
              </div>
            </form>
          )}
        </div>
      )}

      {/* 2–4. Chart-First Workspace + Interactive Gemini Analysis + Scenario Explorer */}
      <ResearchLayout
        mode={viewMode}
        chartHeight={effectiveChartHeight}
        onResizeChart={setResearchHeight}
        chart={chartNode}
        analysis={analysisNode}
      />

      {/* 5–7. Supporting Evidence, Levels, Full Gemini Research & Historical Performance */}
      <hr className="ws-divider" />
      <section id="cf-details-anchor" className="cf-details-section" aria-label="Supporting research details">
        <div className="underline-tabs-bar" role="tablist" aria-label="Supporting evidence sections">
          {DETAIL_TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={detailTab === t.key}
              className="u-tab"
              onClick={() => setDetailTab(t.key)}
            >
              <span>{t.label}</span>
              {t.key === "gemini" && geminiLatest?.has_research === false && (
                <span className="u-tab-count">Pending</span>
              )}
            </button>
          ))}
        </div>

        {detailTab === "levels" && (
          <div className="grid-2" style={{ gap: 36, alignItems: "start" }}>
            <div>
              <PriceLevelsTable levels={levels} />
            </div>
            <section className="ws-section">
              <h2 className="ws-section-title">Quantitative vs Gemini</h2>
              <AnalysisComparison
                quantDirection={geminiLatest?.comparison?.quant_direction ?? fc?.market_direction}
                quantAction={geminiLatest?.comparison?.quant_conclusion ?? fc?.label}
                geminiDirection={geminiLatest?.comparison?.gemini_direction}
                geminiAction={geminiLatest?.comparison?.gemini_conclusion}
                agreement={
                  geminiLatest?.has_research && geminiLatest.comparison
                    ? geminiLatest.comparison.agreement_status
                    : "Pending"
                }
                explanation={geminiLatest?.comparison?.disagreement_reason}
                onOpenGemini={() => setDetailTab("gemini")}
              />
              {fc && (
                <div style={{ marginTop: 20 }}>
                  <PropertyList
                    rows={[
                      { label: "Quantitative verdict", value: fc.label },
                      { label: "Market direction", value: fc.market_direction },
                      { label: "Setup quality", value: `${fc.setup_quality} / 100${fc.setup_quality_label ? ` (${fc.setup_quality_label})` : ""}` },
                      { label: "Next trigger", value: fc.next_trigger || "—" },
                    ]}
                  />
                </div>
              )}
            </section>
          </div>
        )}

        {detailTab === "technical" && (
          <div className="page-stack">
            <section className="ws-section">
              <h2 className="ws-section-title">Multi-timeframe alignment</h2>
              <div className="table-wrapper">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Timeframe</th>
                      <th>Role</th>
                      <th>Trend</th>
                      <th className="num">Close</th>
                      <th className="num">RSI (14)</th>
                      <th className="num">Support</th>
                      <th className="num">Resistance</th>
                    </tr>
                  </thead>
                  <tbody>
                    {mtfRows.map((tf) => (
                      <tr key={tf.timeframe}>
                        <td style={{ fontWeight: 500 }}>{tf.timeframe}</td>
                        <td className="secondary">{tf.role}</td>
                        <td className={tf.trend === "Bullish" ? "pos" : tf.trend === "Bearish" ? "neg" : "warn"}>
                          {tf.available ? tf.trend || tf.bias_label : "Unavailable"}
                        </td>
                        <td className="num">{fmtUsd(tf.close)}</td>
                        <td className="num">{fmtNum(tf.rsi_14, 1)}</td>
                        <td className="num">{fmtUsd(tf.support)}</td>
                        <td className="num">{fmtUsd(tf.resistance)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <div className="grid-2">
              <section className="ws-section">
                <h2 className="ws-section-title">Indicators</h2>
                <PropertyList
                  rows={[
                    { label: "EMA 20", value: fmtUsd(stock?.ema_info?.ema_20) },
                    { label: "EMA 50", value: fmtUsd(stock?.ema_info?.ema_50) },
                    { label: "EMA 200", value: fmtUsd(stock?.ema_info?.ema_200) },
                    { label: "SMA 20 / 50 / 200", value: `${fmtUsd(stock?.sma_info?.sma_20)} / ${fmtUsd(stock?.sma_info?.sma_50)} / ${fmtUsd(stock?.sma_info?.sma_200)}` },
                    { label: "RSI (14)", value: stock ? fmtNum(stock.ohlcv.rsi_14[stock.ohlcv.rsi_14.length - 1], 1) : "—" },
                    { label: "MFI (14)", value: stock?.ohlcv.mfi_14 ? fmtNum(stock.ohlcv.mfi_14[stock.ohlcv.mfi_14.length - 1], 1) : "—" },
                    { label: "MACD histogram", value: stock ? fmtNum(stock.ohlcv.macd_hist[stock.ohlcv.macd_hist.length - 1], 3) : "—" },
                    { label: "Relative volume (20D)", value: stock ? `${fmtNum(stock.ohlcv.rvol_20[stock.ohlcv.rvol_20.length - 1], 2)}x` : "—" },
                    {
                      label: "Volume Z-Score (20D)",
                      value:
                        stock?.ohlcv.vol_zscore_20 && stock.ohlcv.vol_zscore_20[stock.ohlcv.vol_zscore_20.length - 1] != null
                          ? `${stock.ohlcv.vol_zscore_20[stock.ohlcv.vol_zscore_20.length - 1]! >= 0 ? "+" : ""}${fmtNum(stock.ohlcv.vol_zscore_20[stock.ohlcv.vol_zscore_20.length - 1], 2)}`
                          : "—",
                    },
                    {
                      label: "AMT Value Area (VAL / POC / VAH)",
                      value: stock?.volume_profile?.poc_price != null
                        ? `${fmtUsd(stock.volume_profile.val)} / ${fmtUsd(stock.volume_profile.poc_price)} / ${fmtUsd(stock.volume_profile.vah)}`
                        : "—",
                    },
                    {
                      label: "POC 50/60/70 stability",
                      value: stock?.volume_profile?.poc_drift_pct != null
                        ? `${stock.volume_profile.poc_stable ? "Stable" : "Fragile"} (drift ${stock.volume_profile.poc_drift_pct}%)`
                        : "—",
                    },
                    ...(stock?.volume_profile?.large_gap_warning && stock.volume_profile.overnight_gap_pct != null
                      ? [{ label: "Overnight gap flag", value: fmtPct(stock.volume_profile.overnight_gap_pct, true) }]
                      : []),
                    { label: "Market structure", value: v2?.structure?.structure_regime || "—" },
                    { label: "Prev day high / low (PDH / PDL)", value: `${fmtUsd(stock?.session_levels?.pdh ?? v2?.structure?.pdh)} / ${fmtUsd(stock?.session_levels?.pdl ?? v2?.structure?.pdl)}` },
                    { label: "Premarket high / HOD", value: `${fmtUsd(stock?.session_levels?.pmh ?? v2?.structure?.pmh)} / ${fmtUsd(stock?.session_levels?.hod ?? v2?.structure?.hod)}` },
                    {
                      label: "First-look 5-gate status",
                      value: (stock?.first_look_checklist || v2?.first_look_checklist)
                        ? `${(stock?.first_look_checklist || v2?.first_look_checklist)!.passed_count}/5 (${(stock?.first_look_checklist || v2?.first_look_checklist)!.verdict})`
                        : "—",
                    },
                  ]}
                />
              </section>

              <section className="ws-section">
                <h2 className="ws-section-title">Fibonacci retracement</h2>
                {fib ? (
                  <>
                    <div className="az-meta">{fib.direction} · 120-bar range {fmtUsd(fib.swing_low)} – {fmtUsd(fib.swing_high)}</div>
                    <PropertyList rows={fib.levels.map((lv) => ({ label: lv.label, value: fmtUsd(lv.price) }))} />
                  </>
                ) : (
                  <EmptyState title="Insufficient data" description="Not enough bars to compute swing Fibonacci levels." />
                )}
              </section>
            </div>

            {sc && (
              <section className="ws-section">
                <div className="ws-section-head">
                  <h2 className="ws-section-title">Setup score breakdown</h2>
                  <span className="ws-section-meta tabular">{sc.total_score} / {sc.max_score} · Heuristic, not win probability</span>
                </div>
                <div className="table-wrapper">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Component</th>
                        <th>Rationale</th>
                        <th className="num">Score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sc.components.map((c) => (
                        <tr key={c.name}>
                          <td style={{ fontWeight: 500, whiteSpace: "nowrap" }}>{c.name}</td>
                          <td className="secondary">{c.reason}</td>
                          <td className="num">{c.points} / {c.max_points}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </div>
        )}

        {detailTab === "fundamentals" && (
          <div className="grid-2">
            <section className="ws-section">
              <h2 className="ws-section-title">Company fundamentals</h2>
              {fund ? (
                <PropertyList
                  rows={[
                    { label: "Fundamental score", value: `${fund.fundamental_score} / 100` },
                    { label: "Market cap", value: fund.market_cap ? `$${(fund.market_cap / 1e9).toFixed(1)}B` : "N/A" },
                    { label: "P/E ratio", value: fund.pe_ratio ?? "—" },
                    { label: "Forward P/E", value: fund.forward_pe ?? "—" },
                    { label: "Revenue growth", value: fund.revenue_growth_pct != null ? `${fund.revenue_growth_pct}%` : "—" },
                    { label: "Earnings growth", value: fund.earnings_growth_pct != null ? `${fund.earnings_growth_pct}%` : "—" },
                    { label: "Gross margin", value: fund.gross_margin_pct != null ? `${fund.gross_margin_pct}%` : "—" },
                    { label: "Operating margin", value: fund.operating_margin_pct != null ? `${fund.operating_margin_pct}%` : "—" },
                    { label: "Net margin", value: fund.net_margin_pct != null ? `${fund.net_margin_pct}%` : "—" },
                    { label: "Free cash flow", value: fund.free_cash_flow != null ? `$${(fund.free_cash_flow / 1e9).toFixed(2)}B` : "—" },
                    { label: "Debt to equity", value: fund.debt_to_equity ?? "—" },
                    { label: "Next earnings", value: fund.next_earnings_date || "—" },
                  ]}
                />
              ) : (
                <EmptyState
                  title="Fundamentals unavailable"
                  description="Switch to Swing or Investing mode, or wait for fundamental data to finish loading."
                />
              )}
            </section>

            <section className="ws-section">
              <h2 className="ws-section-title">Risk &amp; position sizing</h2>
              <div className="toolbar" style={{ gap: 12 }}>
                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12, color: "var(--text-secondary)" }}>
                  <span>Account ($)</span>
                  <input className="input tabular" type="number" min="100" value={accountSize} onChange={(e) => setAccountSize(e.target.value)} style={{ width: 130 }} />
                </label>
                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12, color: "var(--text-secondary)" }}>
                  <span>Risk budget ($)</span>
                  <input className="input tabular" type="number" min="1" value={riskBudget} onChange={(e) => setRiskBudget(e.target.value)} style={{ width: 130 }} />
                </label>
                <button type="button" className="btn btn-sm" style={{ alignSelf: "flex-end" }} onClick={recalcSizing}>
                  Calculate
                </button>
              </div>
              {activeSizing && (
                <PropertyList
                  rows={[
                    { label: "Entry / Stop reference", value: `${fmtUsd(activeSizing.entry_price)} / ${fmtUsd(activeSizing.stop_price)}` },
                    { label: "Shares", value: String(activeSizing.shares) },
                    { label: "Position value", value: fmtUsd(activeSizing.position_value_usd) },
                    { label: "Max planned loss", value: fmtUsd(activeSizing.max_planned_loss_usd), tone: "negative" },
                    { label: "Account risk %", value: activeSizing.risk_pct_of_account != null ? `${fmtNum(activeSizing.risk_pct_of_account, 2)}% (cap 0.5–1.0% rec.)` : "—" },
                    { label: "Account allocation", value: `${fmtNum(activeSizing.account_allocation_pct, 1)}%` },
                    ...(tp?.execution_reality
                      ? [
                          {
                            label: "Friction drag (% of 1R)",
                            value: `${tp.execution_reality.friction_pct_of_1r.toFixed(1)}% ($${tp.execution_reality.rt_cost_per_share.toFixed(3)}/sh RT)`,
                          },
                          {
                            label: "Break-even win rate (p*)",
                            value: tp.execution_reality.p_star_tp1_pct != null
                              ? `TP1 ${tp.execution_reality.p_star_tp1_pct}% · TP2 ${tp.execution_reality.p_star_tp2_pct ?? "—"}%`
                              : "—",
                          },
                          {
                            label: "Dynamic 20-MA trail",
                            value: `EMA 20 ${fmtUsd(tp.execution_reality.dynamic_trailing_exit.ema_20)} / SMA 20 ${fmtUsd(tp.execution_reality.dynamic_trailing_exit.sma_20)}`,
                          },
                        ]
                      : []),
                  ]}
                />
              )}
              {(activeSizing?.risk_cap_exceeded || tp?.execution_reality?.friction_cliff_warning) && (
                <div className="banner banner-warning" style={{ marginTop: 10, fontSize: 12, padding: "8px 10px" }}>
                  {activeSizing?.risk_cap_exceeded && (
                    <div><strong>Risk-Survival Warning:</strong> {activeSizing.risk_survival_note}</div>
                  )}
                  {tp?.execution_reality?.friction_cliff_warning && (
                    <div><strong>Friction Cliff:</strong> {tp.execution_reality.friction_note}</div>
                  )}
                </div>
              )}
              {tp?.execution_reality?.risk_survival?.daily_loss_stop && (
                <div className="az-meta" style={{ marginTop: 8 }}>
                  Rule: {tp.execution_reality.risk_survival.daily_loss_stop}. {tp.execution_reality.dynamic_trailing_exit.rule}
                </div>
              )}
            </section>
          </div>
        )}

        {detailTab === "gemini" && (
          geminiLatest?.has_research && geminiLatest.report ? (
            <ResearchDocument
              report={geminiLatest.report}
              quantDirection={geminiLatest.comparison?.quant_direction ?? fc?.market_direction}
              quantConclusion={geminiLatest.comparison?.quant_conclusion ?? fc?.label}
              agreementOverride={geminiLatest.comparison?.agreement_status}
              disagreementOverride={geminiLatest.comparison?.disagreement_reason}
              scenarios={tp?.scenarios || null}
              onRefresh={() => loadGemini()}
            />
          ) : (
            <EmptyState
              title="AI research pending."
              description={`No genuine Gemini research report has been submitted for ${displayTicker} yet. Rule-based quantitative observations above are strictly separated from Gemini analysis.`}
              codeHint={`python analyst.py analyze ${displayTicker}`}
            />
          )
        )}

        {detailTab === "history" && (
          <div className="page-stack">
            <section className="ws-section">
              <h2 className="ws-section-title">Similar historical setups</h2>
              {sim ? (
                <>
                  <PropertyList
                    rows={[
                      { label: "Matching occurrences", value: String(sim.sample_count) },
                      { label: "Forward window", value: `${sim.horizon_bars} trading days` },
                      { label: "Hit rate", value: sim.success_rate_pct !== null ? `${sim.success_rate_pct}%` : "Sample < 5" },
                      { label: "Average return", value: sim.avg_return_pct !== null ? fmtPct(sim.avg_return_pct, true) : "—" },
                      { label: "Max adverse excursion", value: sim.max_drawdown_pct !== null ? fmtPct(sim.max_drawdown_pct) : "—", tone: "negative" },
                      { label: "Criteria", value: sim.criteria },
                    ]}
                  />
                  <div className="az-meta">{sim.note}</div>
                </>
              ) : (
                <EmptyState title="No historical scan available" />
              )}
            </section>

            <section className="ws-section">
              <h2 className="ws-section-title">Forecast scenarios (1D / 5D / 10D / 20D)</h2>
              {horizons.length > 0 ? (
                <div className="table-wrapper">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Horizon</th>
                        <th>Date</th>
                        <th className="num">Target</th>
                        <th className="num">80% Range</th>
                        <th>Model</th>
                      </tr>
                    </thead>
                    <tbody>
                      {horizons.map((fh: any) => (
                        <tr key={fh.horizon_days}>
                          <td style={{ fontWeight: 500 }}>{fh.horizon_days}D</td>
                          <td className="tabular secondary">{fh.expiration_date}</td>
                          <td className="num">{fmtUsd(fh.predicted_price)}</td>
                          <td className="num">{fmtUsd(fh.predicted_low)} – {fmtUsd(fh.predicted_high)}</td>
                          <td className="mono secondary" style={{ fontSize: 12 }}>{fh.selected_model}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  title="Switch to 1D timeframe for forecasts"
                  description="Multi-horizon price forecasts are calculated from daily trading sessions."
                />
              )}
            </section>

            {quant?.metrics && (
              <section className="ws-section">
                <h2 className="ws-section-title">Quantitative statistics</h2>
                <PropertyList
                  rows={Object.entries(quant.metrics).map(([k, val]) => ({ label: k, value: String(val) }))}
                />
              </section>
            )}

            <ValidationGatesPanel ticker={displayTicker} />
          </div>
        )}
      </section>
    </div>
  );
}
