import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type ISeriesPrimitive,
  type Logical,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import {
  ArrowDown,
  ChevronDown,
  Eye,
  EyeOff,
  Maximize2,
  Minimize2,
  Minus,
  MousePointer2,
  MoveRight,
  PanelRight,
  PenTool,
  RotateCcw,
  Ruler,
  Settings2,
  SlidersHorizontal,
  Layers,
  Trash2,
  TrendingUp,
  Undo2,
  X,
} from "lucide-react";
import {
  FIB_LEVELS,
  computeVisibleAutoFib,
  computeVisibleAutoMeasure,
  computeVisibleAutoSR,
  computeVisibleAutoTrendlines,
  deoverlapYPositions,
  loadAutoDrawPrefs,
  loadDrawings,
  saveAutoDrawPrefs,
  saveDrawings,
  type AutoDrawPrefs,
  type ChartDrawing,
  type ChartPoint,
  type DrawingTool,
} from "./chartDrawings";
import { ChartEvidenceLayer } from "./chart/ChartEvidenceLayer";
import { SetupBoxLayer, computeSetupBoxLevels } from "./chart/SetupBoxLayer";
import type {
  AnalysisEvidence,
  CopilotChartAction,
  PriceLevelsPayload,
  ResolvedTheme,
  ScenarioKey,
  StockPayload,
  StrategyAutomationMode,
  StrategyPlaybookKey,
  TradePlan,
} from "../types";

export type ChartTimeframe = "1M" | "5M" | "15M" | "30M" | "1H" | "4H" | "1D" | "1W" | "1MO";
export type ChartMode = "simple" | "advanced";
export type ChartPreset = "clean" | "trend" | "momentum" | "sr" | "fib" | "trade" | "custom";
type LowerMode = "off" | "rsi" | "mfi" | "macd" | "stoch_rsi" | "adx" | "atr" | "obv";

const CHART_PRESETS: { key: ChartPreset; label: string }[] = [
  { key: "clean", label: "Clean" },
  { key: "trend", label: "Trend" },
  { key: "momentum", label: "Momentum" },
  { key: "sr", label: "Support & Resistance" },
  { key: "fib", label: "Fibonacci" },
  { key: "trade", label: "Trade Setup" },
];

const CHART_MODE_KEY = "stock-analyst-chart-mode-v1";

function loadChartMode(): ChartMode {
  try {
    return window.localStorage.getItem(CHART_MODE_KEY) === "advanced" ? "advanced" : "simple";
  } catch {
    return "simple";
  }
}

interface Props {
  stock: StockPayload;
  theme: ResolvedTheme;
  timeframe: ChartTimeframe;
  onTimeframeChange: (tf: ChartTimeframe) => void;
  showSma?: boolean;
  onShowSmaChange?: (next: boolean) => void;
  tradePlan?: TradePlan | null;
  showTradePlan?: boolean;
  onToggleTradePlan?: (next: boolean) => void;
  canonicalLevels?: PriceLevelsPayload | null;
  externalActionSeq?: number;
  externalActions?: CopilotChartAction[];
  mode?: ChartMode;
  onModeChange?: (m: ChartMode) => void;
  evidences?: AnalysisEvidence[];
  hoveredEvidenceId?: string | null;
  lockedEvidenceId?: string | null;
  activeScenario?: ScenarioKey | null;
  chartHeight?: number;
  includeExtended?: boolean;
  onToggleExtended?: (next: boolean) => void;
  strategyMode?: StrategyAutomationMode;
  onStrategyModeChange?: (mode: StrategyAutomationMode) => void;
  onAnnotationClick?: (evidenceId: string) => void;
  onDismissEvidence?: () => void;
  onBackToExplanation?: (evidenceId: string) => void;
  fullscreenPanel?: React.ReactNode;
}

const RSI_PREFS_KEY = "stock-analyst-rsi-prefs-v1";
const CANDLE_STYLE_KEY = "stock-analyst-candle-style-v1";

interface RsiPrefs {
  period: number;
  ob: number;
  os: number;
}

function loadRsiPrefs(): RsiPrefs {
  try {
    const raw = window.localStorage.getItem(RSI_PREFS_KEY);
    if (raw) {
      const p = JSON.parse(raw);
      const period = Math.max(2, Math.min(50, Math.round(Number(p.period) || 14)));
      const ob = Math.max(55, Math.min(95, Math.round(Number(p.ob) || 70)));
      const os = Math.max(5, Math.min(45, Math.round(Number(p.os) || 30)));
      return { period, ob, os };
    }
  } catch {
    /* ignore */
  }
  return { period: 14, ob: 70, os: 30 };
}

function loadCandleStyle(): "candles" | "heikin_ashi" {
  try {
    return window.localStorage.getItem(CANDLE_STYLE_KEY) === "heikin_ashi" ? "heikin_ashi" : "candles";
  } catch {
    return "candles";
  }
}

/** Deterministic Wilder's RSI computed from real close prices (matches indicators.py). */
function computeWilderRsi(closes: (number | null)[], period: number): (number | null)[] {
  const n = closes.length;
  const out: (number | null)[] = new Array(n).fill(null);
  if (n <= period || period < 2) return out;
  const alpha = 1 / period;
  let avgGain = 0;
  let avgLoss = 0;
  let initialized = false;
  let gainsAcc = 0;
  let lossesAcc = 0;
  let count = 0;

  for (let i = 1; i < n; i++) {
    const prev = closes[i - 1];
    const curr = closes[i];
    if (prev === null || curr === null || !Number.isFinite(prev) || !Number.isFinite(curr)) continue;
    const diff = curr - prev;
    const gain = diff > 0 ? diff : 0;
    const loss = diff < 0 ? -diff : 0;
    if (!initialized) {
      gainsAcc += gain;
      lossesAcc += loss;
      count += 1;
      if (count === period) {
        avgGain = gainsAcc / period;
        avgLoss = lossesAcc / period;
        initialized = true;
        out[i] = avgLoss === 0 ? (avgGain === 0 ? 50 : 100) : 100 - 100 / (1 + avgGain / avgLoss);
      }
    } else {
      avgGain = alpha * gain + (1 - alpha) * avgGain;
      avgLoss = alpha * loss + (1 - alpha) * avgLoss;
      out[i] = avgLoss === 0 ? (avgGain === 0 ? 50 : 100) : 100 - 100 / (1 + avgGain / avgLoss);
    }
  }
  return out;
}

/** Visual-only Heikin Ashi transform (does NOT alter indicators, levels, or HUD Close). */
function computeHeikinAshiBars(
  bars: { time: Time; open: number; high: number; low: number; close: number }[]
): { time: Time; open: number; high: number; low: number; close: number }[] {
  if (!bars.length) return [];
  const out: { time: Time; open: number; high: number; low: number; close: number }[] = [];
  for (let i = 0; i < bars.length; i++) {
    const b = bars[i];
    const haClose = (b.open + b.high + b.low + b.close) / 4;
    const haOpen = i === 0 ? (b.open + b.close) / 2 : (out[i - 1].open + out[i - 1].close) / 2;
    const haHigh = Math.max(b.high, haOpen, haClose);
    const haLow = Math.min(b.low, haOpen, haClose);
    out.push({ time: b.time, open: haOpen, high: haHigh, low: haLow, close: haClose });
  }
  return out;
}

const STRATEGY_MODE_KEY = "stock-analyst-strategy-mode-v2";
const VALID_STRATEGY_MODES = new Set<string>([
  "off",
  "auto",
  "squeeze",
  "breakout",
  "smc",
  "trend_fib",
  "divergence",
  "reversal",
  "heikin_trend",
]);

function loadStrategyMode(): StrategyAutomationMode {
  try {
    const raw = window.localStorage.getItem(STRATEGY_MODE_KEY);
    if (raw && VALID_STRATEGY_MODES.has(raw)) return raw as StrategyAutomationMode;
  } catch {
    /* ignore */
  }
  return "auto";
}

function getResponsiveViewport(
  containerWidth: number,
  isSimple: boolean,
  expandForBox = false
): {
  rightGapBars: number;
  lookbackBars: number;
  isCompact: boolean;
} {
  if (containerWidth < 560) {
    return {
      rightGapBars: expandForBox ? 14 : 11,
      lookbackBars: isSimple ? 40 : 48,
      isCompact: true,
    };
  }
  if (containerWidth < 960) {
    return {
      rightGapBars: expandForBox ? 24 : 15,
      lookbackBars: isSimple ? 58 : 72,
      isCompact: false,
    };
  }
  return {
    rightGapBars: expandForBox ? 36 : 20,
    lookbackBars: isSimple ? 76 : 96,
    isCompact: false,
  };
}

const PRIMARY_TIMEFRAMES: ChartTimeframe[] = ["15M", "1H", "4H", "1D", "1W"];
const EXTRA_TIMEFRAMES: ChartTimeframe[] = ["1M", "5M", "30M", "1MO"];
const INTRADAY_TFS = new Set<string>(["1M", "5M", "15M", "30M", "1H", "4H"]);

const UP_COLOR = "#16805A";
const DOWN_COLOR = "#C64040";
const UP_VOL = "rgba(22, 128, 90, 0.42)";
const DOWN_VOL = "rgba(198, 64, 64, 0.42)";

const EMA_COLORS = {
  ema_20: "#F0B90B",
  ema_50: "#E83EAB",
  ema_200: "#B084F5",
};

const SMA_COLORS = {
  sma_20: "#06B6D4",
  sma_50: "#3B82F6",
  sma_200_light: "#475569",
  sma_200_dark: "#94A3B8",
};

const LOWER_OPTIONS: { key: LowerMode; label: string }[] = [
  { key: "off", label: "None (Price + Volume)" },
  { key: "rsi", label: "RSI (14)" },
  { key: "mfi", label: "MFI (14) — Volume Flow" },
  { key: "macd", label: "MACD (12, 26, 9)" },
  { key: "stoch_rsi", label: "Stochastic RSI" },
  { key: "adx", label: "ADX (14) + DI" },
  { key: "atr", label: "ATR (14)" },
  { key: "obv", label: "On-Balance Volume (OBV)" },
];

const DRAW_TOOLS: { key: DrawingTool; label: string; icon: React.ReactNode }[] = [
  { key: "cursor", label: "Crosshair / Pan (Esc)", icon: <MousePointer2 size={15} aria-hidden="true" /> },
  { key: "trendline", label: "Trend Line (click 2 points)", icon: <TrendingUp size={15} aria-hidden="true" /> },
  { key: "hline", label: "Horizontal Line (click 1 point)", icon: <Minus size={15} aria-hidden="true" /> },
  { key: "ray", label: "Horizontal Ray (click 1 point)", icon: <MoveRight size={15} aria-hidden="true" /> },
  { key: "fib", label: "Fibonacci Retracement (click 2 points)", icon: <SlidersHorizontal size={15} aria-hidden="true" /> },
  { key: "measure", label: "Price Range / Measure (click 2 points)", icon: <Ruler size={15} aria-hidden="true" /> },
];

function getPalette(theme: ResolvedTheme) {
  const isDark = theme === "dark";
  return {
    bg: isDark ? "#191919" : "#FFFFFF",
    grid: isDark ? "#262626" : "#F2F2F0",
    border: isDark ? "#333333" : "#E9E9E7",
    text: isDark ? "#999999" : "#737373",
    crosshair: isDark ? "#666666" : "#999999",
    labelBg: isDark ? "#2C2C2C" : "#252525",
    sma200: isDark ? SMA_COLORS.sma_200_dark : SMA_COLORS.sma_200_light,
    neutralFc: isDark ? "#70A5F5" : "#2563EB",
    rsiLine: isDark ? "#B084F5" : "#7C3AED",
    avgVol: "#06B6D4",
    bbLine: isDark ? "#70A5F5" : "#0284C7",
    bbMid: isDark ? "#666666" : "#94A3B8",
    vwap: "#DFB45D",
    trendDraw: isDark ? "#F0B90B" : "#2563EB",
    hlineDraw: isDark ? "#70A5F5" : "#2563EB",
    markerText: isDark ? "#EDEDED" : "#252525",
  };
}

function fmtPrice(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  return v.toFixed(2);
}

function fmtCompact(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  const av = Math.abs(v);
  if (av >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (av >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  if (av >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
  return v.toFixed(0);
}

function fmtHudDate(raw: string): string {
  return raw.replace(/-/g, "/");
}

function fmtSignedPct(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(2)}%`;
}

function toChartTime(dateStr: string, ts: number | undefined, isIntraday: boolean): Time {
  if (isIntraday && ts !== undefined && Number.isFinite(ts)) {
    return ts as UTCTimestamp;
  }
  return dateStr as Time;
}

interface ForecastHoverInfo {
  date: string;
  bull: number | null;
  neutral: number | null;
  bear: number | null;
  ema_20: number | null;
  ema_50: number | null;
  ema_200: number | null;
  rsi_14: number | null;
}

interface PlotBounds {
  width: number;
  height: number;
}

export function StockTerminalChart({
  stock,
  theme,
  timeframe,
  onTimeframeChange,
  showSma: controlledSma,
  onShowSmaChange,
  tradePlan = null,
  showTradePlan = false,
  onToggleTradePlan,
  canonicalLevels = null,
  externalActionSeq = 0,
  externalActions = [],
  mode: controlledMode,
  onModeChange,
  evidences = [],
  hoveredEvidenceId = null,
  lockedEvidenceId = null,
  activeScenario = null,
  chartHeight,
  includeExtended = false,
  onToggleExtended,
  strategyMode: controlledStrategyMode,
  onStrategyModeChange,
  onAnnotationClick,
  onDismissEvidence,
  onBackToExplanation,
  fullscreenPanel,
}: Props) {
  const [localMode, setLocalMode] = useState<ChartMode>(() => loadChartMode());
  const [activePreset, setActivePreset] = useState<ChartPreset>("custom");
  const [presetMenuOpen, setPresetMenuOpen] = useState(false);
  const [showDrawRail, setShowDrawRail] = useState(false);
  const [showAnalysisOverlays, setShowAnalysisOverlays] = useState(true);
  const [analysisMenuOpen, setAnalysisMenuOpen] = useState(false);
  const [showFullscreenPanel, setShowFullscreenPanel] = useState(false);
  const [settingsMenuOpen, setSettingsMenuOpen] = useState(false);
  const analysisMenuRef = useRef<HTMLDivElement | null>(null);
  const presetMenuRef = useRef<HTMLDivElement | null>(null);
  const settingsMenuRef = useRef<HTMLDivElement | null>(null);
  const chartMode = controlledMode ?? localMode;
  const isSimple = chartMode === "simple";
  const setChartMode = (next: ChartMode) => {
    try {
      window.localStorage.setItem(CHART_MODE_KEY, next);
    } catch {
      /* ignore */
    }
    if (onModeChange) onModeChange(next);
    else setLocalMode(next);
  };

  const [showEma, setShowEma] = useState(true);
  const [showEmaExtra, setShowEmaExtra] = useState(false); // EMA 9 & 100
  const [localSma, setLocalSma] = useState(false);
  const showSma = controlledSma !== undefined ? controlledSma : localSma;
  const toggleSma = () => {
    const next = !showSma;
    if (onShowSmaChange) onShowSmaChange(next);
    else setLocalSma(next);
  };

  const [showBb, setShowBb] = useState(false);
  const [showVwap, setShowVwap] = useState(false);
  const [showAvwap, setShowAvwap] = useState(false);
  const [showPdhPdl, setShowPdhPdl] = useState(false);
  const [showStructure, setShowStructure] = useState(false);
  const [showSDZones, setShowSDZones] = useState(false);
  const [showFvg, setShowFvg] = useState(false);
  const [showCandlePatterns, setShowCandlePatterns] = useState(false);
  const [candleStyle, setCandleStyle] = useState<"candles" | "heikin_ashi">(() => loadCandleStyle());
  const [rsiPrefs, setRsiPrefs] = useState<RsiPrefs>(() => loadRsiPrefs());
  const [rsiPopoverOpen, setRsiPopoverOpen] = useState(false);
  const rsiPopoverRef = useRef<HTMLDivElement | null>(null);
  const [showVolProfile, setShowVolProfile] = useState(false);
  const [localStrategyMode, setLocalStrategyMode] = useState<StrategyAutomationMode>(() => loadStrategyMode());
  const strategyMode = controlledStrategyMode !== undefined ? controlledStrategyMode : localStrategyMode;
  const setStrategyMode = useCallback(
    (next: StrategyAutomationMode) => {
      try {
        window.localStorage.setItem(STRATEGY_MODE_KEY, next);
      } catch {
        /* ignore */
      }
      if (onStrategyModeChange) onStrategyModeChange(next);
      else setLocalStrategyMode(next);
    },
    [onStrategyModeChange]
  );
  const [strategyMenuOpen, setStrategyMenuOpen] = useState(false);
  const strategyMenuRef = useRef<HTMLDivElement | null>(null);
  const lastAppliedStrategyRef = useRef<string>("");
  const [tfMenuOpen, setTfMenuOpen] = useState(false);
  const [autoPrefs, setAutoPrefs] = useState<AutoDrawPrefs>(() => loadAutoDrawPrefs());
  const [autoMenuOpen, setAutoMenuOpen] = useState(false);
  const [pinMsg, setPinMsg] = useState(false);
  const autoRailRef = useRef<HTMLDivElement | null>(null);
  const autoTopBtnRef = useRef<HTMLButtonElement | null>(null);
  const [showSetupBox, setShowSetupBox] = useState(false);
  const isBoxVisible = showSetupBox || activeScenario === "bullish" || activeScenario === "bearish";
  const isBoxVisibleRef = useRef(isBoxVisible);
  isBoxVisibleRef.current = isBoxVisible;
  const boxAxisLinesRef = useRef<IPriceLine[]>([]);
  const toggleSetupBox = useCallback(
    (next: boolean) => {
      setShowSetupBox(next);
      onToggleTradePlan?.(next);
      if (next) setShowSDZones(true);
    },
    [onToggleTradePlan]
  );
  const [showLevels, setShowLevels] = useState(false);
  const [lowerMode, setLowerMode] = useState<LowerMode>("off");
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [indMenuOpen, setIndMenuOpen] = useState(false);
  const indMenuRef = useRef<HTMLDivElement | null>(null);
  const [overrideLowerMode, setOverrideLowerMode] = useState<LowerMode | null>(null);
  const evidencePriceLinesRef = useRef<IPriceLine[]>([]);
  const prevViewRangeRef = useRef<{ from: number; to: number } | null>(null);
  const lastZoomedLockIdRef = useRef<string | null>(null);
  const effLowerMode: LowerMode = overrideLowerMode ?? lowerMode;

  // Persist RSI & Candle Style preferences across stocks and timeframes
  useEffect(() => {
    try {
      window.localStorage.setItem(RSI_PREFS_KEY, JSON.stringify(rsiPrefs));
    } catch {
      /* ignore */
    }
  }, [rsiPrefs]);

  useEffect(() => {
    try {
      window.localStorage.setItem(CANDLE_STYLE_KEY, candleStyle);
    } catch {
      /* ignore */
    }
  }, [candleStyle]);

  useEffect(() => {
    try {
      window.localStorage.setItem(STRATEGY_MODE_KEY, strategyMode);
    } catch {
      /* ignore */
    }
  }, [strategyMode]);

  const applyStrategyPlaybook = useCallback(
    (key: StrategyPlaybookKey, lowerOverride?: LowerMode) => {
      setChartMode("advanced");
      setShowEmaExtra(false);
      setShowPdhPdl(false);
      setShowAvwap(false);
      setOverrideLowerMode(null);
      if (key === "squeeze") {
        setCandleStyle("candles");
        setShowEma(true);
        setShowBb(true);
        setShowSetupBox(true);
        onToggleTradePlan?.(true);
        setShowFvg(false);
        setShowStructure(false);
        setShowSDZones(false);
        setShowVwap(false);
        setShowVolProfile(false);
        setShowCandlePatterns(false);
        setShowLevels(false);
        setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
        setLowerMode("mfi");
      } else if (key === "smc") {
        setCandleStyle("candles");
        setShowEma(true);
        setShowStructure(true);
        setShowFvg(true);
        setShowSDZones(true);
        setShowSetupBox(true);
        onToggleTradePlan?.(true);
        setShowCandlePatterns(false);
        setShowBb(false);
        setShowVwap(false);
        setShowVolProfile(false);
        setShowLevels(false);
        setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
        setLowerMode("off");
      } else if (key === "breakout") {
        setCandleStyle("candles");
        setShowEma(true);
        setShowSetupBox(true);
        onToggleTradePlan?.(true);
        setShowLevels(false);
        setShowVolProfile(false);
        setAutoPrefs({ trendlines: true, srLines: false, fib: false, measure: false });
        setShowFvg(false);
        setShowStructure(false);
        setShowSDZones(false);
        setShowBb(false);
        setShowVwap(false);
        setShowCandlePatterns(false);
        setLowerMode("off");
      } else if (key === "trend_fib") {
        setCandleStyle("candles");
        setShowEma(true);
        setShowVwap(true);
        setShowSetupBox(true);
        onToggleTradePlan?.(true);
        setAutoPrefs({ trendlines: false, srLines: false, fib: true, measure: false });
        setShowFvg(false);
        setShowStructure(false);
        setShowSDZones(false);
        setShowBb(false);
        setShowVolProfile(false);
        setShowCandlePatterns(false);
        setShowLevels(false);
        setLowerMode("adx");
      } else if (key === "divergence") {
        setCandleStyle("candles");
        setShowEma(true);
        setShowCandlePatterns(true);
        setShowSetupBox(false);
        onToggleTradePlan?.(false);
        setShowFvg(false);
        setShowStructure(false);
        setShowSDZones(false);
        setShowBb(false);
        setShowVwap(false);
        setShowVolProfile(false);
        setShowLevels(false);
        setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
        setLowerMode(lowerOverride || "rsi");
      } else if (key === "reversal") {
        setCandleStyle("candles");
        setShowEma(true);
        setShowBb(true);
        setShowCandlePatterns(true);
        setShowLevels(true);
        setShowSetupBox(true);
        onToggleTradePlan?.(true);
        setShowFvg(false);
        setShowStructure(false);
        setShowSDZones(false);
        setShowVwap(false);
        setShowVolProfile(false);
        setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
        setLowerMode("stoch_rsi");
      } else if (key === "heikin_trend") {
        setCandleStyle("heikin_ashi");
        setShowEma(true);
        setAutoPrefs({ trendlines: true, srLines: false, fib: false, measure: false });
        setShowSetupBox(false);
        onToggleTradePlan?.(false);
        setShowFvg(false);
        setShowStructure(false);
        setShowSDZones(false);
        setShowBb(false);
        setShowVwap(false);
        setShowVolProfile(false);
        setShowCandlePatterns(false);
        setShowLevels(false);
        setLowerMode("macd");
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [onToggleTradePlan]
  );

  const resetToCleanChart = useCallback(() => {
    setStrategyMode("off");
    setStrategyMenuOpen(false);
    lastAppliedStrategyRef.current = "";
    setCandleStyle("candles");
    setShowEma(true);
    setShowEmaExtra(false);
    setShowBb(false);
    setShowVwap(false);
    setShowAvwap(false);
    setShowPdhPdl(false);
    setShowStructure(false);
    setShowSDZones(false);
    setShowFvg(false);
    setShowCandlePatterns(false);
    setShowVolProfile(false);
    setShowSetupBox(false);
    onToggleTradePlan?.(false);
    setShowLevels(false);
    setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
    setLowerMode("off");
    setOverrideLowerMode(null);
    setChartMode("simple");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onToggleTradePlan]);

  // Automatically evaluate and apply the selected or best-fit strategy across stocks/timeframes
  const stratAuto = stock.strategy_automation;
  const resolvedStrategyKey: StrategyPlaybookKey | null =
    strategyMode === "off"
      ? null
      : strategyMode === "auto"
      ? (stratAuto?.recommended_key || "smc")
      : strategyMode;

  useEffect(() => {
    if (strategyMode === "off" || !resolvedStrategyKey) {
      lastAppliedStrategyRef.current = "";
      return;
    }
    const pb = stratAuto?.playbooks.find((p) => p.key === resolvedStrategyKey);
    const sig = `${stock.ticker}:${stock.timeframe}:${strategyMode}:${resolvedStrategyKey}:${pb?.lower_panel || ""}`;
    if (lastAppliedStrategyRef.current === sig) return;
    lastAppliedStrategyRef.current = sig;
    const panel = pb?.lower_panel === "macd" ? "macd" : pb?.lower_panel === "rsi" ? "rsi" : undefined;
    applyStrategyPlaybook(resolvedStrategyKey, panel);
  }, [strategyMode, resolvedStrategyKey, stock.ticker, stock.timeframe, stratAuto, applyStrategyPlaybook]);

  const rsiValues = useMemo<(number | null)[]>(() => {
    if (rsiPrefs.period === 14) return stock.ohlcv.rsi_14;
    return computeWilderRsi(stock.ohlcv.close, rsiPrefs.period);
  }, [stock.ohlcv.close, stock.ohlcv.rsi_14, rsiPrefs.period]);

  // Persist Auto-Apply preferences so active tools follow across all stocks & timeframes
  useEffect(() => {
    saveAutoDrawPrefs(autoPrefs);
  }, [autoPrefs]);

  const activeAutoCount =
    Number(autoPrefs.trendlines) + Number(autoPrefs.srLines) + Number(autoPrefs.fib) + Number(autoPrefs.measure);
  const allAutoOn = activeAutoCount === 4;

  const setAutoKey = (k: keyof AutoDrawPrefs, val: boolean) =>
    setAutoPrefs((prev) => ({ ...prev, [k]: val }));
  const toggleAllAuto = () =>
    setAutoPrefs(
      allAutoOn
        ? { trendlines: false, srLines: false, fib: false, measure: false }
        : { trendlines: true, srLines: true, fib: true, measure: true }
    );

  // Drawing tools state (persisted per ticker + timeframe)
  const chartKey = `${stock.ticker}:${timeframe}`;
  const [activeTool, setActiveTool] = useState<DrawingTool>("cursor");
  const [drawings, setDrawings] = useState<ChartDrawing[]>(() => loadDrawings(chartKey));
  const [selectedDrawingId, setSelectedDrawingId] = useState<string | null>(null);
  const [draftStart, setDraftStart] = useState<ChartPoint | null>(null);
  const [draftCursor, setDraftCursor] = useState<ChartPoint | null>(null);
  const [overlayTick, setOverlayTick] = useState(0);
  const [plotBounds, setPlotBounds] = useState<PlotBounds>({ width: 700, height: 360 });
  const rafRef = useRef<number | null>(null);

  const removeDrawing = useCallback((id: string) => {
    setDrawings((prev) => prev.filter((item) => item.id !== id));
    setSelectedDrawingId((cur) => (cur === id ? null : cur));
  }, []);

  const isIntraday = INTRADAY_TFS.has(stock.timeframe);
  const hasForecast = Boolean(stock.forecast && stock.forecast.price_points && stock.forecast.price_points.length > 0);

  // Apply validated chart actions dispatched by the AI Chart Copilot
  useEffect(() => {
    if (!externalActionSeq || !externalActions.length) return;
    for (const act of externalActions) {
      if (act.type === "draw_level" && typeof act.price === "number" && Number.isFinite(act.price)) {
        const lastIdx = Math.max(0, stock.ohlcv.dates.length - 1);
        setDrawings((prev) => [
          ...prev,
          {
            id: `copilot-${Date.now()}-${Math.random()}`,
            type: "hline",
            p1: { logical: lastIdx, price: Number(act.price!.toFixed(2)) },
            color: act.color || "#0ECB81",
            label: act.label,
          },
        ]);
      } else if (act.type === "enable_auto" && act.key) {
        if (act.key === "trendlines" || act.key === "srLines" || act.key === "fib" || act.key === "measure") {
          setAutoPrefs((prev) => ({ ...prev, [act.key!]: Boolean(act.value ?? true) }));
        }
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [externalActionSeq]);

  // Load saved drawings whenever ticker/timeframe changes
  useEffect(() => {
    setDrawings(loadDrawings(chartKey));
    setSelectedDrawingId(null);
    setDraftStart(null);
    setDraftCursor(null);
  }, [chartKey]);

  // Persist drawings to localStorage
  useEffect(() => {
    saveDrawings(chartKey, drawings);
  }, [chartKey, drawings]);

  const applyPreset = (preset: ChartPreset) => {
    setActivePreset(preset);
    setPresetMenuOpen(false);
    if (preset === "clean") {
      setShowEma(true); setShowEmaExtra(false); setShowBb(false); setShowVwap(false); setShowAvwap(false);
      setShowPdhPdl(false); setShowStructure(false); setShowSDZones(false); setShowVolProfile(false);
      setShowSetupBox(false); setShowLevels(false); setLowerMode("off");
      setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
      onToggleTradePlan?.(false);
    } else if (preset === "trend") {
      setShowEma(true); setShowEmaExtra(false); setShowBb(false); setShowVwap(false); setShowAvwap(false);
      setShowPdhPdl(false); setShowStructure(true); setShowSDZones(false); setShowVolProfile(false);
      setShowSetupBox(false); setShowLevels(false); setLowerMode("off");
      setAutoPrefs({ trendlines: true, srLines: false, fib: false, measure: false });
      onToggleTradePlan?.(false);
    } else if (preset === "momentum") {
      setShowEma(true); setShowEmaExtra(false); setShowBb(true); setShowVwap(true); setShowAvwap(false);
      setShowPdhPdl(false); setShowStructure(false); setShowSDZones(false); setShowVolProfile(false);
      setShowSetupBox(false); setShowLevels(false); setLowerMode("rsi");
      setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
      onToggleTradePlan?.(false);
    } else if (preset === "sr") {
      setShowEma(true); setShowEmaExtra(false); setShowBb(false); setShowVwap(false); setShowAvwap(false);
      setShowPdhPdl(true); setShowStructure(false); setShowSDZones(true); setShowVolProfile(true);
      setShowSetupBox(false); setShowLevels(false); setLowerMode("off");
      setAutoPrefs({ trendlines: false, srLines: true, fib: false, measure: false });
      onToggleTradePlan?.(false);
    } else if (preset === "fib") {
      setShowEma(true); setShowEmaExtra(false); setShowBb(false); setShowVwap(false); setShowAvwap(false);
      setShowPdhPdl(false); setShowStructure(false); setShowSDZones(false); setShowVolProfile(false);
      setShowSetupBox(false); setShowLevels(false); setLowerMode("off");
      setAutoPrefs({ trendlines: false, srLines: false, fib: true, measure: false });
      onToggleTradePlan?.(false);
    } else if (preset === "trade") {
      setShowEma(true); setShowEmaExtra(false); setShowBb(false); setShowVwap(false); setShowAvwap(false);
      setShowPdhPdl(false); setShowStructure(false); setShowSDZones(true); setShowVolProfile(false);
      setShowSetupBox(true); setShowLevels(false); setLowerMode("off");
      setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
      onToggleTradePlan?.(true);
    }
  };

  // Close popovers on outside click
  useEffect(() => {
    if (!indMenuOpen && !autoMenuOpen && !presetMenuOpen && !analysisMenuOpen && !tfMenuOpen && !settingsMenuOpen && !rsiPopoverOpen && !strategyMenuOpen) return;
    const onDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (indMenuOpen && indMenuRef.current && !indMenuRef.current.contains(target)) {
        setIndMenuOpen(false);
      }
      if (presetMenuOpen && presetMenuRef.current && !presetMenuRef.current.contains(target)) {
        setPresetMenuOpen(false);
      }
      if (analysisMenuOpen && analysisMenuRef.current && !analysisMenuRef.current.contains(target)) {
        setAnalysisMenuOpen(false);
      }
      if (settingsMenuOpen && settingsMenuRef.current && !settingsMenuRef.current.contains(target)) {
        setSettingsMenuOpen(false);
      }
      if (rsiPopoverOpen && rsiPopoverRef.current && !rsiPopoverRef.current.contains(target)) {
        setRsiPopoverOpen(false);
      }
      if (strategyMenuOpen && strategyMenuRef.current && !strategyMenuRef.current.contains(target)) {
        setStrategyMenuOpen(false);
      }
      if (
        autoMenuOpen &&
        autoRailRef.current &&
        !autoRailRef.current.contains(target) &&
        !(autoTopBtnRef.current && autoTopBtnRef.current.contains(target))
      ) {
        setAutoMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [indMenuOpen, autoMenuOpen, presetMenuOpen, analysisMenuOpen, tfMenuOpen, settingsMenuOpen, rsiPopoverOpen, strategyMenuOpen]);

  // Build normalized bar times & lookup maps
  const prepared = useMemo(() => {
    const o = stock.ohlcv;
    const len = o.dates.length;
    const times: Time[] = [];
    const timeToIdx = new Map<string, number>();

    for (let i = 0; i < len; i++) {
      const t = toChartTime(o.dates[i], o.timestamps?.[i], isIntraday);
      times.push(t);
      timeToIdx.set(String(t), i);
    }

    const lastDateStr = len > 0 ? o.dates[len - 1] : "";
    const lastClose = len > 0 ? o.close[len - 1] : null;
    const lastTime = len > 0 ? times[len - 1] : null;

    const fcMap = new Map<string, ForecastHoverInfo>();
    const fcDates: string[] = [];
    const fcBull: { time: Time; value: number }[] = [];
    const fcNeut: { time: Time; value: number }[] = [];
    const fcBear: { time: Time; value: number }[] = [];
    const fcEma20: { time: Time; value: number }[] = [];
    const fcEma50: { time: Time; value: number }[] = [];
    const fcEma200: { time: Time; value: number }[] = [];
    const fcSma20: { time: Time; value: number }[] = [];
    const fcSma50: { time: Time; value: number }[] = [];
    const fcSma200: { time: Time; value: number }[] = [];
    const fcRsi: { time: Time; value: number }[] = [];

    if (!isIntraday && stock.forecast && stock.forecast.price_points.length > 0 && lastTime !== null && lastClose !== null) {
      fcBull.push({ time: lastTime, value: lastClose });
      fcNeut.push({ time: lastTime, value: lastClose });
      fcBear.push({ time: lastTime, value: lastClose });
      const lastE20 = o.ema_20[len - 1];
      const lastE50 = o.ema_50[len - 1];
      const lastE200 = o.ema_200[len - 1];
      const lastS20 = o.sma_20[len - 1];
      const lastS50 = o.sma_50[len - 1];
      const lastS200 = o.sma_200[len - 1];
      const lastRsi = o.rsi_14[len - 1];
      if (lastE20 !== null) fcEma20.push({ time: lastTime, value: lastE20 });
      if (lastE50 !== null) fcEma50.push({ time: lastTime, value: lastE50 });
      if (lastE200 !== null) fcEma200.push({ time: lastTime, value: lastE200 });
      if (lastS20 !== null) fcSma20.push({ time: lastTime, value: lastS20 });
      if (lastS50 !== null) fcSma50.push({ time: lastTime, value: lastS50 });
      if (lastS200 !== null) fcSma200.push({ time: lastTime, value: lastS200 });
      if (lastRsi !== null) fcRsi.push({ time: lastTime, value: lastRsi });

      const indByDate = new Map<string, any>();
      for (const ip of stock.forecast.neutral_indicators || []) {
        if (ip?.target_date) indByDate.set(String(ip.target_date), ip);
      }

      const sortedPts = [...stock.forecast.price_points]
        .filter((p) => p && typeof p.target_date === "string" && p.target_date > lastDateStr)
        .sort((a, b) => a.target_date.localeCompare(b.target_date));

      let prevDate = lastDateStr;
      for (const p of sortedPts) {
        const dt = String(p.target_date);
        if (dt <= prevDate) continue;
        prevDate = dt;
        const ft = dt as Time;
        fcDates.push(dt);
        if (Number.isFinite(p.bullish_price)) fcBull.push({ time: ft, value: Number(p.bullish_price) });
        if (Number.isFinite(p.neutral_price)) fcNeut.push({ time: ft, value: Number(p.neutral_price) });
        if (Number.isFinite(p.bearish_price)) fcBear.push({ time: ft, value: Number(p.bearish_price) });

        const ip = indByDate.get(dt);
        if (ip) {
          if (Number.isFinite(ip.ema_20)) fcEma20.push({ time: ft, value: Number(ip.ema_20) });
          if (Number.isFinite(ip.ema_50)) fcEma50.push({ time: ft, value: Number(ip.ema_50) });
          if (Number.isFinite(ip.ema_200)) fcEma200.push({ time: ft, value: Number(ip.ema_200) });
          if (Number.isFinite(ip.sma_20)) fcSma20.push({ time: ft, value: Number(ip.sma_20) });
          if (Number.isFinite(ip.sma_50)) fcSma50.push({ time: ft, value: Number(ip.sma_50) });
          if (Number.isFinite(ip.sma_200)) fcSma200.push({ time: ft, value: Number(ip.sma_200) });
          if (Number.isFinite(ip.rsi_14)) fcRsi.push({ time: ft, value: Number(ip.rsi_14) });
        }

        fcMap.set(dt, {
          date: dt,
          bull: Number.isFinite(p.bullish_price) ? Number(p.bullish_price) : null,
          neutral: Number.isFinite(p.neutral_price) ? Number(p.neutral_price) : null,
          bear: Number.isFinite(p.bearish_price) ? Number(p.bearish_price) : null,
          ema_20: ip && Number.isFinite(ip.ema_20) ? Number(ip.ema_20) : null,
          ema_50: ip && Number.isFinite(ip.ema_50) ? Number(ip.ema_50) : null,
          ema_200: ip && Number.isFinite(ip.ema_200) ? Number(ip.ema_200) : null,
          rsi_14: ip && Number.isFinite(ip.rsi_14) ? Number(ip.rsi_14) : null,
        });
      }
    }

    return {
      times,
      timeToIdx,
      lastIdx: Math.max(0, len - 1),
      len,
      fcDates,
      fcMap,
      fcBull,
      fcNeut,
      fcBear,
      fcEma20,
      fcEma50,
      fcEma200,
      fcSma20,
      fcSma50,
      fcSma200,
      fcRsi,
    };
  }, [stock, isIntraday]);

  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [hoverForecast, setHoverForecast] = useState<ForecastHoverInfo | null>(null);
  const [paneTops, setPaneTops] = useState<{ volTop: number; momTop: number }>({ volTop: 340, momTop: 430 });

  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const emaRefs = useRef<ISeriesApi<"Line">[]>([]);
  const emaExtraRefs = useRef<ISeriesApi<"Line">[]>([]);
  const smaRefs = useRef<ISeriesApi<"Line">[]>([]);
  const sma200Ref = useRef<ISeriesApi<"Line"> | null>(null);
  const bbRefs = useRef<ISeriesApi<"Line">[]>([]);
  const vwapRef = useRef<ISeriesApi<"Line"> | null>(null);
  const avwapRef = useRef<ISeriesApi<"Line"> | null>(null);
  const pdhLinesRef = useRef<IPriceLine[]>([]);
  const fcRefs = useRef<ISeriesApi<"Line">[]>([]);
  const fcEmaRefs = useRef<ISeriesApi<"Line">[]>([]);
  const fcSmaRefs = useRef<ISeriesApi<"Line">[]>([]);
  const fcSma200Ref = useRef<ISeriesApi<"Line"> | null>(null);
  const fcRsiRef = useRef<ISeriesApi<"Line"> | null>(null);
  const rsiSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const rsiObLineRef = useRef<IPriceLine | null>(null);
  const rsiOsLineRef = useRef<IPriceLine | null>(null);
  const rawBarsRef = useRef<{ time: Time; open: number; high: number; low: number; close: number }[]>([]);
  const levelLinesRef = useRef<{ line: IPriceLine; price: number; title: string }[]>([]);

  const scheduleOverlaySync = useCallback(() => {
    if (rafRef.current !== null) return;
    rafRef.current = window.requestAnimationFrame(() => {
      rafRef.current = null;
      const chart = chartRef.current;
      const el = containerRef.current;
      if (chart && el) {
        const panes = chart.panes();
        const h0 = panes[0]?.getHeight() || 340;
        const h1 = panes[1]?.getHeight() || 100;
        const rightW = chart.priceScale("right").width() || 62;
        const pw = Math.max(120, Math.floor((el.clientWidth || 800) - rightW));
        setPlotBounds((prev) => (prev.width === pw && prev.height === h0 ? prev : { width: pw, height: h0 }));
        setPaneTops((prev) =>
          prev.volTop === h0 + 6 && prev.momTop === h0 + h1 + 10 ? prev : { volTop: h0 + 6, momTop: h0 + h1 + 10 }
        );
      }
      setOverlayTick((t) => t + 1);
    });
  }, []);

  // Keyboard shortcuts: Esc cancels draft/selection/tool/menu/fullscreen; Delete/Backspace removes selected drawing
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toUpperCase();
      const inInput = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target?.isContentEditable;

      if ((e.key === "Delete" || e.key === "Backspace") && selectedDrawingId && !inInput) {
        e.preventDefault();
        removeDrawing(selectedDrawingId);
        return;
      }
      if (e.key !== "Escape") return;
      if (tfMenuOpen) {
        setTfMenuOpen(false);
      } else if (autoMenuOpen) {
        setAutoMenuOpen(false);
      } else if (indMenuOpen) {
        setIndMenuOpen(false);
      } else if (draftStart) {
        setDraftStart(null);
        setDraftCursor(null);
      } else if (selectedDrawingId) {
        setSelectedDrawingId(null);
      } else if (activeTool !== "cursor") {
        setActiveTool("cursor");
      } else if (isFullscreen) {
        setIsFullscreen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [autoMenuOpen, indMenuOpen, draftStart, selectedDrawingId, activeTool, isFullscreen, removeDrawing]);

  useEffect(() => {
    setHoverIdx(null);
    setHoverForecast(null);
  }, [stock]);

  // Build chart when stock, lowerMode, or prepared changes
  useEffect(() => {
    const el = containerRef.current;
    if (!el || prepared.len === 0) return;

    const pal = getPalette(theme);
    const o = stock.ohlcv;
    const effLower: LowerMode = effLowerMode;
    const baseHeight = isFullscreen
      ? Math.max(480, window.innerHeight - 98)
      : chartHeight
      ? chartHeight
      : effLower === "off"
      ? 480
      : 590;

    const initWidth = el.clientWidth || 960;
    const initVp = getResponsiveViewport(initWidth, isSimple, isBoxVisible);

    const chart = createChart(el, {
      width: initWidth,
      height: baseHeight,
      layout: {
        background: { type: ColorType.Solid, color: pal.bg },
        textColor: pal.text,
        fontFamily: '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        fontSize: 11,
        panes: {
          separatorColor: pal.border,
          separatorHoverColor: pal.crosshair,
          enableResize: true,
        },
      },
      grid: {
        vertLines: { color: pal.grid },
        horzLines: { color: pal.grid },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: {
          color: pal.crosshair,
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: pal.labelBg,
        },
        horzLine: {
          color: pal.crosshair,
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: pal.labelBg,
        },
      },
      rightPriceScale: {
        borderColor: pal.border,
        scaleMargins: { top: 0.14, bottom: 0.14 },
      },
      timeScale: {
        borderColor: pal.border,
        timeVisible: isIntraday,
        secondsVisible: false,
        minBarSpacing: 3,
        rightOffset: initVp.rightGapBars,
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: false,
      },
      handleScale: {
        axisPressedMouseMove: true,
        mouseWheel: true,
        pinch: true,
      },
    });
    chartRef.current = chart;

    // Pane 0: Candlesticks
    const candleSeries = chart.addSeries(
      CandlestickSeries,
      {
        upColor: UP_COLOR,
        downColor: DOWN_COLOR,
        wickUpColor: UP_COLOR,
        wickDownColor: DOWN_COLOR,
        borderVisible: false,
        lastValueVisible: true,
        priceLineVisible: true,
        priceLineStyle: LineStyle.Dotted,
        priceFormat: { type: "price", precision: 2, minMove: 0.01 },
      },
      0
    );
    candleRef.current = candleSeries;

    const candleData: { time: Time; open: number; high: number; low: number; close: number }[] = [];
    for (let i = 0; i < prepared.len; i++) {
      const op = o.open[i];
      const hi = o.high[i];
      const lo = o.low[i];
      const cl = o.close[i];
      if (op === null || hi === null || lo === null || cl === null) continue;
      candleData.push({ time: prepared.times[i], open: op, high: hi, low: lo, close: cl });
    }
    rawBarsRef.current = candleData;
    candleSeries.setData(candleStyle === "heikin_ashi" ? computeHeikinAshiBars(candleData) : candleData);

    // Lightweight primitive hook so every pan/zoom/Y-drag updates the SVG drawing layer 1:1
    const syncPrimitive: ISeriesPrimitive<Time> = {
      updateAllViews: () => {
        scheduleOverlaySync();
      },
    };
    candleSeries.attachPrimitive(syncPrimitive);

    // High / Low visible wick callout markers (skip index `from` to avoid left-edge clipping)
    const markersApi = createSeriesMarkers(candleSeries, []);
    markersRef.current = markersApi;

    const updateExtremeMarkers = () => {
      const range = chart.timeScale().getVisibleLogicalRange();
      let from = 0;
      let to = prepared.len - 1;
      if (range) {
        from = Math.max(0, Math.floor(range.from));
        to = Math.min(prepared.len - 1, Math.ceil(range.to));
      }
      if (to - from > 8) from = Math.min(to, from + 1);
      if (from > to || prepared.len === 0) {
        markersApi.setMarkers([]);
        return;
      }
      let hiIdx = -1;
      let hiVal = -Infinity;
      let loIdx = -1;
      let loVal = Infinity;
      for (let i = from; i <= to; i++) {
        const hi = o.high[i];
        const lo = o.low[i];
        if (hi !== null && hi > hiVal) {
          hiVal = hi;
          hiIdx = i;
        }
        if (lo !== null && lo < loVal) {
          loVal = lo;
          loIdx = i;
        }
      }
      const next: SeriesMarker<Time>[] = [];
      const mColor = getPalette(theme).markerText;
      if (hiIdx >= 0) {
        next.push({
          time: prepared.times[hiIdx],
          position: "aboveBar",
          shape: "circle",
          size: 0,
          color: mColor,
          text: hiVal.toFixed(2),
        });
      }
      if (loIdx >= 0 && loIdx !== hiIdx) {
        next.push({
          time: prepared.times[loIdx],
          position: "belowBar",
          shape: "circle",
          size: 0,
          color: mColor,
          text: loVal.toFixed(2),
        });
      }
      next.sort((a, b) => (prepared.timeToIdx.get(String(a.time)) ?? 0) - (prepared.timeToIdx.get(String(b.time)) ?? 0));
      markersApi.setMarkers(next);
      scheduleOverlaySync();
    };

    const buildLineData = (vals: (number | null)[] | undefined) => {
      if (!vals) return [];
      const out: { time: Time; value: number }[] = [];
      for (let i = 0; i < prepared.len; i++) {
        const v = vals[i];
        if (v !== null && v !== undefined && Number.isFinite(v)) {
          out.push({ time: prepared.times[i], value: v });
        }
      }
      return out;
    };

    // Pane 0: Primary EMA 20 / 50 / 200
    const emaSeries: ISeriesApi<"Line">[] = [];
    for (const [key, color] of [
      ["ema_20", EMA_COLORS.ema_20],
      ["ema_50", EMA_COLORS.ema_50],
      ["ema_200", EMA_COLORS.ema_200],
    ] as const) {
      const ls = chart.addSeries(
        LineSeries,
        {
          color,
          lineWidth: 1,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
          visible: showEma,
        },
        0
      );
      ls.setData(buildLineData(o[key]));
      emaSeries.push(ls);
    }
    emaRefs.current = emaSeries;

    // Optional EMA 9 & EMA 100
    const emaExtra: ISeriesApi<"Line">[] = [];
    for (const [vals, color] of [
      [o.ema_9, "#22C55E"],
      [o.ema_100, "#6366F1"],
    ] as const) {
      const ls = chart.addSeries(
        LineSeries,
        {
          color,
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
          visible: showEmaExtra,
        },
        0
      );
      ls.setData(buildLineData(vals));
      emaExtra.push(ls);
    }
    emaExtraRefs.current = emaExtra;

    // Pane 0: Secondary SMA 20 / 50 / 200
    const smaSeries: ISeriesApi<"Line">[] = [];
    let s200Ref: ISeriesApi<"Line"> | null = null;
    for (const [key, color] of [
      ["sma_20", SMA_COLORS.sma_20],
      ["sma_50", SMA_COLORS.sma_50],
      ["sma_200", pal.sma200],
    ] as const) {
      const ls = chart.addSeries(
        LineSeries,
        {
          color,
          lineWidth: 1,
          lineStyle: LineStyle.Solid,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
          visible: showSma,
        },
        0
      );
      ls.setData(buildLineData(o[key]));
      smaSeries.push(ls);
      if (key === "sma_200") s200Ref = ls;
    }
    smaRefs.current = smaSeries;
    sma200Ref.current = s200Ref;

    // Pane 0: Bollinger Bands (20, 2)
    const bbArr: ISeriesApi<"Line">[] = [];
    for (const [vals, color, style] of [
      [o.bb_upper, pal.bbLine, LineStyle.Solid],
      [o.bb_mid, pal.bbMid, LineStyle.Dotted],
      [o.bb_lower, pal.bbLine, LineStyle.Solid],
    ] as const) {
      const ls = chart.addSeries(
        LineSeries,
        {
          color,
          lineWidth: 1,
          lineStyle: style,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
          visible: showBb,
        },
        0
      );
      ls.setData(buildLineData(vals));
      bbArr.push(ls);
    }
    bbRefs.current = bbArr;

    // Pane 0: VWAP (20)
    const vwapLs = chart.addSeries(
      LineSeries,
      {
        color: pal.vwap,
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
        visible: showVwap,
      },
      0
    );
    vwapLs.setData(buildLineData(o.vwap_20));
    vwapRef.current = vwapLs;

    // Optional Anchored VWAP (from visible swing low)
    const avwapLs = chart.addSeries(
      LineSeries,
      {
        color: "#A855F7",
        lineWidth: 1,
        lineStyle: LineStyle.SparseDotted,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
        visible: showAvwap,
      },
      0
    );
    avwapLs.setData(buildLineData(o.anchored_vwap));
    avwapRef.current = avwapLs;

    // Parabolic dashed forecast curves removed in favor of SetupBoxLayer
    fcRefs.current = [];
    fcEmaRefs.current = [];
    fcSmaRefs.current = [];
    fcSma200Ref.current = null;

    // Pane 1: Synchronized Volume Histogram + AvgVol(20)
    const volSeries = chart.addSeries(
      HistogramSeries,
      { priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false },
      1
    );
    const volData = [];
    for (let i = 0; i < prepared.len; i++) {
      const v = o.volume[i];
      if (v === null || v === undefined || !Number.isFinite(v)) continue;
      volData.push({ time: prepared.times[i], value: v, color: (o.close[i] ?? 0) >= (o.open[i] ?? 0) ? UP_VOL : DOWN_VOL });
    }
    volSeries.setData(volData);

    const avgVolSeries = chart.addSeries(
      LineSeries,
      {
        color: pal.avgVol,
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
        visible: !isSimple,
      },
      1
    );
    avgVolSeries.setData(buildLineData(o.avg_vol_20));

    // Pane 2: Optional Lower Indicator (hidden in Simple Mode)
    const projRsiSeries: ISeriesApi<"Line"> | null = null;
    if (effLower === "rsi") {
      const rsiSeries = chart.addSeries(
        LineSeries,
        {
          color: pal.rsiLine,
          lineWidth: 2,
          priceLineVisible: false,
          lastValueVisible: true,
          priceFormat: { type: "price", precision: 1, minMove: 0.1 },
        },
        2
      );
      rsiSeries.setData(buildLineData(rsiValues));
      rsiSeriesRef.current = rsiSeries;
      rsiObLineRef.current = rsiSeries.createPriceLine({ price: rsiPrefs.ob, color: DOWN_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "OB" });
      rsiOsLineRef.current = rsiSeries.createPriceLine({ price: rsiPrefs.os, color: UP_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "OS" });
    } else if (effLower === "mfi") {
      rsiSeriesRef.current = null;
      rsiObLineRef.current = null;
      rsiOsLineRef.current = null;
      const mfiLs = chart.addSeries(
        LineSeries,
        {
          color: "#10B981",
          lineWidth: 2,
          priceLineVisible: false,
          lastValueVisible: true,
          priceFormat: { type: "price", precision: 1, minMove: 0.1 },
        },
        2
      );
      mfiLs.setData(buildLineData(o.mfi_14));
      mfiLs.createPriceLine({ price: 80, color: DOWN_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "80" });
      mfiLs.createPriceLine({ price: 50, color: pal.text, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: "" });
      mfiLs.createPriceLine({ price: 20, color: UP_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "20" });
    } else if (effLower === "macd") {
      rsiSeriesRef.current = null;
      rsiObLineRef.current = null;
      rsiOsLineRef.current = null;
      const histSeries = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, 2);
      const histData = [];
      for (let i = 0; i < prepared.len; i++) {
        const hv = o.macd_hist[i];
        if (hv === null || hv === undefined || !Number.isFinite(hv)) continue;
        histData.push({ time: prepared.times[i], value: hv, color: hv >= 0 ? UP_VOL : DOWN_VOL });
      }
      histSeries.setData(histData);
      chart.addSeries(LineSeries, { color: "#0EA5E9", lineWidth: 1, priceLineVisible: false, lastValueVisible: true }, 2).setData(buildLineData(o.macd));
      chart.addSeries(LineSeries, { color: "#F97316", lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, 2).setData(buildLineData(o.macd_signal));
    } else if (effLower === "stoch_rsi") {
      const kLs = chart.addSeries(LineSeries, { color: "#3B82F6", lineWidth: 1, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: "price", precision: 1, minMove: 0.1 } }, 2);
      kLs.setData(buildLineData(o.stoch_rsi_k));
      kLs.createPriceLine({ price: 80, color: DOWN_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      kLs.createPriceLine({ price: 20, color: UP_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      chart.addSeries(LineSeries, { color: "#F97316", lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, 2).setData(buildLineData(o.stoch_rsi_d));
    } else if (effLower === "adx") {
      const adxLs = chart.addSeries(LineSeries, { color: "#F0B90B", lineWidth: 2, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: "price", precision: 1, minMove: 0.1 } }, 2);
      adxLs.setData(buildLineData(o.adx_14));
      adxLs.createPriceLine({ price: 25, color: pal.text, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      chart.addSeries(LineSeries, { color: UP_COLOR, lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, 2).setData(buildLineData(o.plus_di_14));
      chart.addSeries(LineSeries, { color: DOWN_COLOR, lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, 2).setData(buildLineData(o.minus_di_14));
    } else if (effLower === "atr") {
      chart.addSeries(LineSeries, { color: "#FB923C", lineWidth: 2, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: "price", precision: 2, minMove: 0.01 } }, 2).setData(buildLineData(o.atr_14));
    } else if (effLower === "obv") {
      chart.addSeries(LineSeries, { color: "#38BDF8", lineWidth: 2, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: "volume" } }, 2).setData(buildLineData(o.obv));
    }
    fcRsiRef.current = projRsiSeries;

    // Pane stretch factors & clean top/bottom margins on pane 2 so ticks never hit divider
    const panes = chart.panes();
    if (effLower === "off") {
      panes[0]?.setStretchFactor(isSimple ? 4.0 : 3.3);
      panes[1]?.setStretchFactor(1.0);
    } else {
      panes[0]?.setStretchFactor(3.0);
      panes[1]?.setStretchFactor(0.95);
      panes[2]?.setStretchFactor(1.15);
      chart.priceScale("right", 2).applyOptions({ scaleMargins: { top: 0.16, bottom: 0.12 } });
    }

    // Apply initial S/R price lines
    levelLinesRef.current = [];
    if (isSimple) {
      const immR = canonicalLevels?.immediate_resistance ?? stock.structure?.immediate_resistance ?? stock.levels.resistance;
      const immS = canonicalLevels?.immediate_support ?? stock.structure?.immediate_support ?? stock.levels.support;
      if (immR !== null && immR !== undefined && Number.isFinite(immR)) {
        const title = initVp.isCompact ? "Res" : "Resistance";
        levelLinesRef.current.push({
          line: candleSeries.createPriceLine({ price: immR, color: DOWN_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title }),
          price: immR,
          title,
        });
      }
      if (immS !== null && immS !== undefined && Number.isFinite(immS)) {
        const title = initVp.isCompact ? "Sup" : "Support";
        levelLinesRef.current.push({
          line: candleSeries.createPriceLine({ price: immS, color: UP_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title }),
          price: immS,
          title,
        });
      }
    } else if (showLevels) {
      const lv = stock.levels;
      for (const [price, color, title] of [
        [lv.resistance, "#F0B90B", "Res"],
        [lv.support, UP_COLOR, "Sup"],
        [lv.invalidation, DOWN_COLOR, "Stop"],
      ] as [number | null, string, string][]) {
        if (price !== null && price !== undefined && Number.isFinite(price)) {
          levelLinesRef.current.push({
            line: candleSeries.createPriceLine({ price, color, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title }),
            price,
            title,
          });
        }
      }
    }

    chart.timeScale().setVisibleLogicalRange({
      from: Math.max(0, prepared.len - initVp.lookbackBars),
      to: prepared.len - 1 + initVp.rightGapBars,
    });

    requestAnimationFrame(() => {
      updateExtremeMarkers();
      scheduleOverlaySync();
    });

    chart.timeScale().subscribeVisibleLogicalRangeChange(updateExtremeMarkers);

    const handleChartClick = () => {
      setSelectedDrawingId(null);
    };
    chart.subscribeClick(handleChartClick);

    chart.subscribeCrosshairMove((param) => {
      if (!param.time) {
        setHoverIdx(null);
        setHoverForecast(null);
        return;
      }
      const key = String(param.time);
      const idx = prepared.timeToIdx.get(key);
      if (idx !== undefined) {
        setHoverIdx(idx);
        setHoverForecast(null);
        return;
      }
      const fInfo = prepared.fcMap.get(key);
      if (fInfo) {
        setHoverForecast(fInfo);
        setHoverIdx(null);
        return;
      }
      setHoverIdx(null);
      setHoverForecast(null);
    });

    const ro = new ResizeObserver((entries) => {
      const cr = entries[0]?.contentRect;
      if (!cr) return;
      const w = Math.max(300, Math.floor(cr.width));
      const rvp = getResponsiveViewport(w, isSimple, isBoxVisibleRef.current);
      chart.applyOptions({ width: w });
      chart.timeScale().applyOptions({ rightOffset: rvp.rightGapBars });
      scheduleOverlaySync();
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      chart.timeScale().unsubscribeVisibleLogicalRangeChange(updateExtremeMarkers);
      chart.unsubscribeClick(handleChartClick);
      candleSeries.detachPrimitive(syncPrimitive);
      chart.remove();
      chartRef.current = null;
      candleRef.current = null;
      markersRef.current = null;
      emaRefs.current = [];
      emaExtraRefs.current = [];
      smaRefs.current = [];
      sma200Ref.current = null;
      bbRefs.current = [];
      vwapRef.current = null;
      avwapRef.current = null;
      pdhLinesRef.current = [];
      fcRefs.current = [];
      fcEmaRefs.current = [];
      fcSmaRefs.current = [];
      fcSma200Ref.current = null;
      fcRsiRef.current = null;
      levelLinesRef.current = [];
      evidencePriceLinesRef.current = [];
      boxAxisLinesRef.current = [];
      rsiSeriesRef.current = null;
      rsiObLineRef.current = null;
      rsiOsLineRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stock, effLowerMode, isIntraday, isSimple, prepared]);

  // Dynamic theme update without losing zoom
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    const pal = getPalette(theme);
    chart.applyOptions({
      layout: {
        background: { type: ColorType.Solid, color: pal.bg },
        textColor: pal.text,
        panes: { separatorColor: pal.border, separatorHoverColor: pal.crosshair, enableResize: true },
      },
      grid: { vertLines: { color: pal.grid }, horzLines: { color: pal.grid } },
      crosshair: {
        vertLine: { color: pal.crosshair, labelBackgroundColor: pal.labelBg },
        horzLine: { color: pal.crosshair, labelBackgroundColor: pal.labelBg },
      },
      rightPriceScale: { borderColor: pal.border },
      timeScale: { borderColor: pal.border },
    });
    sma200Ref.current?.applyOptions({ color: pal.sma200 });
    fcSma200Ref.current?.applyOptions({ color: pal.sma200 });
    bbRefs.current[0]?.applyOptions({ color: pal.bbLine });
    bbRefs.current[1]?.applyOptions({ color: pal.bbMid });
    bbRefs.current[2]?.applyOptions({ color: pal.bbLine });
    if (fcRefs.current[1]) fcRefs.current[1].applyOptions({ color: pal.neutralFc });
    if (fcRsiRef.current) fcRsiRef.current.applyOptions({ color: pal.rsiLine });
    scheduleOverlaySync();
  }, [theme, scheduleOverlaySync]);

  // Fullscreen & dynamic Research-mode height resize
  useEffect(() => {
    const chart = chartRef.current;
    const el = containerRef.current;
    if (!chart || !el) return;
    const h = isFullscreen
      ? Math.max(480, window.innerHeight - 98)
      : chartHeight
      ? chartHeight
      : effLowerMode === "off"
      ? 480
      : 590;
    chart.applyOptions({ width: el.clientWidth || 800, height: h });
    scheduleOverlaySync();
  }, [isFullscreen, chartHeight, effLowerMode, scheduleOverlaySync]);

  // Zero-reinit interactive Evidence Hover / Lock synchronization
  useEffect(() => {
    const cs = candleRef.current;
    const chart = chartRef.current;
    // Remove previous temporary native price lines
    if (cs) {
      for (const pl of evidencePriceLinesRef.current) {
        try {
          cs.removePriceLine(pl);
        } catch {
          /* ignore */
        }
      }
    }
    evidencePriceLinesRef.current = [];

    const activeId = lockedEvidenceId || hoveredEvidenceId;
    const activeEv = activeId ? evidences.find((e) => e.id === activeId && e.chartAvailable) || null : null;

    // Reset temporary EMA emphasis to user preference
    const wantEma = Boolean(activeEv && (activeEv.category === "moving_average" || activeEv.category === "trend"));
    emaRefs.current.forEach((s, i) => {
      if (wantEma) {
        s.applyOptions({ visible: true, lineWidth: i === 0 ? 2 : 2 });
      } else {
        s.applyOptions({ visible: isSimple ? i < 2 : showEma, lineWidth: 1 });
      }
    });

    // Add temporary axis price labels for active horizontal evidence & dedupe overlapping passive S/R lines
    const evVp = getResponsiveViewport(containerRef.current?.clientWidth || 960, isSimple);
    const activePrices: number[] = [];
    if (cs && activeEv) {
      const ref = activeEv.chartReferences;
      if (ref.upperPrice !== undefined && ref.lowerPrice !== undefined) {
        activePrices.push(ref.upperPrice, ref.lowerPrice);
        evidencePriceLinesRef.current.push(
          cs.createPriceLine({ price: ref.upperPrice, color: DOWN_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: evVp.isCompact ? "Hi" : "Range Hi" }),
          cs.createPriceLine({ price: ref.lowerPrice, color: UP_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: evVp.isCompact ? "Lo" : "Range Lo" })
        );
      } else if (ref.price !== undefined && ["support", "resistance", "breakout", "breakdown"].includes(activeEv.category)) {
        const col = activeEv.category === "breakout" || activeEv.category === "support" ? UP_COLOR : DOWN_COLOR;
        const evTitle =
          activeEv.category === "breakout"
            ? evVp.isCompact ? "Trig" : "Trigger"
            : activeEv.category === "breakdown"
            ? evVp.isCompact ? "Inv" : "Invalid."
            : "Level";
        activePrices.push(ref.price);
        evidencePriceLinesRef.current.push(
          cs.createPriceLine({
            price: ref.price,
            color: col,
            lineWidth: 1,
            lineStyle: activeEv.status === "conditional" ? LineStyle.Dashed : LineStyle.Solid,
            axisLabelVisible: true,
            title: evTitle,
          })
        );
      }
    }

    for (const entry of levelLinesRef.current) {
      const overlapsActive =
        isBoxVisible ||
        activePrices.some((p) => Math.abs(p - entry.price) / Math.max(1e-6, entry.price) < 0.006);
      entry.line.applyOptions({
        lineVisible: !overlapsActive,
        axisLabelVisible: !overlapsActive,
        title: overlapsActive ? "" : entry.title,
      });
    }

    // Only alter lower pane or viewport when LOCKED (click), never on hover!
    if (lockedEvidenceId && activeEv) {
      const wantRsi = activeEv.category === "rsi" || (activeEv.category === "divergence" && activeEv.chartReferences.indicator === "rsi");
      const wantMacd = activeEv.category === "macd" || (activeEv.category === "divergence" && activeEv.chartReferences.indicator === "macd");
      if (wantRsi && lowerMode !== "rsi") {
        setOverrideLowerMode("rsi");
      } else if (wantMacd && lowerMode !== "macd") {
        setOverrideLowerMode("macd");
      } else if (!wantRsi && !wantMacd && overrideLowerMode !== null) {
        setOverrideLowerMode(null);
      }

      if (
        chart &&
        lastZoomedLockIdRef.current !== lockedEvidenceId &&
        activeEv.chartReferences.startIdx !== undefined &&
        activeEv.chartReferences.endIdx !== undefined
      ) {
        if (!prevViewRangeRef.current) {
          const cur = chart.timeScale().getVisibleLogicalRange();
          if (cur) prevViewRangeRef.current = { from: cur.from, to: cur.to };
        }
        const pad = evVp.isCompact ? 6 : 12;
        const rightEnd = Math.max(
          activeEv.chartReferences.endIdx + evVp.rightGapBars,
          activeEv.chartReferences.endIdx >= prepared.len - 10
            ? prepared.len - 1 + evVp.rightGapBars
            : activeEv.chartReferences.endIdx + Math.round(evVp.rightGapBars * 0.75)
        );
        chart.timeScale().setVisibleLogicalRange({
          from: Math.max(0, activeEv.chartReferences.startIdx - pad),
          to: rightEnd,
        });
        lastZoomedLockIdRef.current = lockedEvidenceId;
      }
    } else if (!lockedEvidenceId) {
      if (overrideLowerMode !== null) setOverrideLowerMode(null);
      lastZoomedLockIdRef.current = null;
      if (chart && prevViewRangeRef.current) {
        chart.timeScale().setVisibleLogicalRange(prevViewRangeRef.current);
        prevViewRangeRef.current = null;
      }
    }
    scheduleOverlaySync();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hoveredEvidenceId, lockedEvidenceId, evidences, isSimple, showEma, effLowerMode, isBoxVisible]);

  // In-place Heikin Ashi / Candles switch (zero zoom loss)
  useEffect(() => {
    const cs = candleRef.current;
    if (!cs || rawBarsRef.current.length === 0) return;
    cs.setData(candleStyle === "heikin_ashi" ? computeHeikinAshiBars(rawBarsRef.current) : rawBarsRef.current);
  }, [candleStyle]);

  // In-place RSI period & OB/OS threshold update (zero chart recreate)
  useEffect(() => {
    const rs = rsiSeriesRef.current;
    if (!rs) return;
    const pts: { time: Time; value: number }[] = [];
    for (let i = 0; i < prepared.len; i++) {
      const v = rsiValues[i];
      if (v === null || v === undefined || !Number.isFinite(v)) continue;
      pts.push({ time: prepared.times[i], value: v });
    }
    rs.setData(pts);
    rsiObLineRef.current?.applyOptions({ price: rsiPrefs.ob });
    rsiOsLineRef.current?.applyOptions({ price: rsiPrefs.os });
  }, [rsiValues, rsiPrefs.ob, rsiPrefs.os, prepared]);

  // In-place overlay toggles (Simple Mode keeps ONLY EMA 20 & EMA 50 + nearest Support/Resistance)
  useEffect(() => {
    emaRefs.current.forEach((s, i) => s.applyOptions({ visible: isSimple ? i < 2 : showEma }));
  }, [showEma, isSimple]);

  useEffect(() => {
    smaRefs.current.forEach((s) => s.applyOptions({ visible: !isSimple && showSma }));
  }, [showSma, isSimple]);

  useEffect(() => {
    bbRefs.current.forEach((s) => s.applyOptions({ visible: !isSimple && showBb }));
  }, [showBb, isSimple]);

  useEffect(() => {
    vwapRef.current?.applyOptions({ visible: !isSimple && showVwap });
  }, [showVwap, isSimple]);

  useEffect(() => {
    emaExtraRefs.current.forEach((s) => s.applyOptions({ visible: !isSimple && showEmaExtra }));
  }, [showEmaExtra, isSimple]);

  useEffect(() => {
    avwapRef.current?.applyOptions({ visible: !isSimple && showAvwap });
  }, [showAvwap, isSimple]);

  useEffect(() => {
    const cs = candleRef.current;
    if (!cs) return;
    for (const pl of pdhLinesRef.current) cs.removePriceLine(pl);
    pdhLinesRef.current = [];
    if (!showPdhPdl) return;
    const sl = stock.session_levels;
    const st = stock.structure;
    const specs: [number | null | undefined, string, string][] = [
      [sl?.pdh ?? st?.pdh, "#94A3B8", "PDH"],
      [sl?.pdl ?? st?.pdl, "#64748B", "PDL"],
      [sl?.pmh ?? st?.pmh, "#06B6D4", "PMH"],
      [sl?.hod ?? st?.hod, UP_COLOR, "HOD"],
      [sl?.sma_200_daily ?? st?.sma_200_daily, "#3B82F6", "200D SMA"],
    ];
    const usedPrices: number[] = [];
    for (const [price, color, title] of specs) {
      if (price !== null && price !== undefined && Number.isFinite(price)) {
        if (usedPrices.some((p) => Math.abs(p - price) / Math.max(1e-6, price) < 0.002)) {
          continue;
        }
        usedPrices.push(price);
        pdhLinesRef.current.push(
          cs.createPriceLine({ price, color, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: true, title })
        );
      }
    }
  }, [showPdhPdl, stock.structure, stock.session_levels]);

  // Sync Setup Box axis-only colored price tags & expand right breathing room when visible
  useEffect(() => {
    const cs = candleRef.current;
    const chart = chartRef.current;
    if (cs) {
      for (const pl of boxAxisLinesRef.current) {
        try {
          cs.removePriceLine(pl);
        } catch {
          /* ignore */
        }
      }
    }
    boxAxisLinesRef.current = [];

    const vp = getResponsiveViewport(containerRef.current?.clientWidth || 960, isSimple, isBoxVisible);
    if (chart) {
      chart.timeScale().applyOptions({ rightOffset: vp.rightGapBars });
      if (isBoxVisible && !lockedEvidenceId) {
        const range = {
          from: Math.max(0, prepared.len - vp.lookbackBars),
          to: prepared.len - 1 + vp.rightGapBars,
        };
        chart.timeScale().setVisibleLogicalRange(range);
        window.requestAnimationFrame(() => {
          chartRef.current?.timeScale().setVisibleLogicalRange(range);
          scheduleOverlaySync();
        });
      }
    }

    if (cs && isBoxVisible) {
      const ema50Arr = stock.ohlcv.ema_50;
      const ema50Last = ema50Arr && ema50Arr.length ? ema50Arr[ema50Arr.length - 1] : null;
      const model = computeSetupBoxLevels({
        dates: stock.ohlcv.dates,
        ema50Last,
        tradePlan,
        structure: stock.structure,
        canonicalLevels,
        forecast: stock.forecast,
        activeScenario,
      });
      if (model) {
        const badgeSpecs: [number, string][] = [
          [model.tp1, "#F0B90B"],
          [model.entryPrice, "#64748B"],
          [model.stopPrice, DOWN_COLOR],
        ];
        if (model.tp2) badgeSpecs.push([model.tp2, "#16A34A"]);
        for (const [price, color] of badgeSpecs) {
          if (Number.isFinite(price)) {
            boxAxisLinesRef.current.push(
              cs.createPriceLine({
                price,
                color,
                lineWidth: 1,
                lineVisible: false,
                axisLabelVisible: true,
                title: "",
              })
            );
          }
        }
      }
    }
    scheduleOverlaySync();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isBoxVisible, activeScenario, tradePlan, canonicalLevels, stock, isSimple, effLowerMode]);

  useEffect(() => {
    const cs = candleRef.current;
    if (!cs) return;
    for (const entry of levelLinesRef.current) cs.removePriceLine(entry.line);
    levelLinesRef.current = [];
    const vp = getResponsiveViewport(containerRef.current?.clientWidth || 960, isSimple);
    if (isSimple) {
      const immR = canonicalLevels?.immediate_resistance ?? stock.structure?.immediate_resistance ?? stock.levels.resistance;
      const immS = canonicalLevels?.immediate_support ?? stock.structure?.immediate_support ?? stock.levels.support;
      if (immR !== null && immR !== undefined && Number.isFinite(immR)) {
        const title = vp.isCompact ? "Res" : "Resistance";
        levelLinesRef.current.push({
          line: cs.createPriceLine({ price: immR, color: DOWN_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title }),
          price: immR,
          title,
        });
      }
      if (immS !== null && immS !== undefined && Number.isFinite(immS)) {
        const title = vp.isCompact ? "Sup" : "Support";
        levelLinesRef.current.push({
          line: cs.createPriceLine({ price: immS, color: UP_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title }),
          price: immS,
          title,
        });
      }
      return;
    }
    if (!showLevels) return;
    const lv = stock.levels;
    for (const [price, color, title] of [
      [lv.resistance, "#F0B90B", "Res"],
      [lv.support, UP_COLOR, "Sup"],
      [lv.invalidation, DOWN_COLOR, "Stop"],
    ] as [number | null, string, string][]) {
      if (price !== null && price !== undefined && Number.isFinite(price)) {
        levelLinesRef.current.push({
          line: cs.createPriceLine({ price, color, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title }),
          price,
          title,
        });
      }
    }
  }, [showLevels, isSimple, stock, canonicalLevels]);

  // Coordinate conversion helper for SVG drawing overlay
  const pointToPx = useCallback((pt: ChartPoint): { x: number; y: number } | null => {
    const chart = chartRef.current;
    const cs = candleRef.current;
    if (!chart || !cs) return null;
    const x = chart.timeScale().logicalToCoordinate(pt.logical as Logical);
    const y = cs.priceToCoordinate(pt.price);
    if (x === null || y === null || !Number.isFinite(x) || !Number.isFinite(y)) return null;
    return { x, y };
  }, []);

  const pointerToChartPoint = useCallback((e: React.PointerEvent<SVGSVGElement>): ChartPoint | null => {
    const chart = chartRef.current;
    const cs = candleRef.current;
    if (!chart || !cs) return null;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const logical = chart.timeScale().coordinateToLogical(x);
    const price = cs.coordinateToPrice(y);
    if (logical === null || price === null || !Number.isFinite(price)) return null;
    return { logical: Math.round(logical), price: Number(price.toFixed(2)) };
  }, []);

  function handleOverlayPointerDown(e: React.PointerEvent<SVGSVGElement>) {
    if (activeTool === "cursor") return;
    const pt = pointerToChartPoint(e);
    if (!pt) return;

    if (activeTool === "hline" || activeTool === "ray") {
      const next: ChartDrawing = { id: `${Date.now()}-${Math.random()}`, type: activeTool, p1: pt };
      setDrawings((prev) => [...prev, next]);
      setActiveTool("cursor");
      setDraftStart(null);
      setDraftCursor(null);
      return;
    }

    if (!draftStart) {
      setDraftStart(pt);
      setDraftCursor(pt);
    } else {
      const next: ChartDrawing = {
        id: `${Date.now()}-${Math.random()}`,
        type: activeTool,
        p1: draftStart,
        p2: pt,
      };
      setDrawings((prev) => [...prev, next]);
      setDraftStart(null);
      setDraftCursor(null);
      setActiveTool("cursor");
    }
  }

  function handleOverlayPointerMove(e: React.PointerEvent<SVGSVGElement>) {
    if (!draftStart) return;
    const pt = pointerToChartPoint(e);
    if (pt) setDraftCursor(pt);
  }

  function handleResetZoom() {
    const chart = chartRef.current;
    if (!chart) return;
    const vp = getResponsiveViewport(containerRef.current?.clientWidth || 960, isSimple, isBoxVisible);
    chart.timeScale().setVisibleLogicalRange({
      from: Math.max(0, prepared.len - vp.lookbackBars),
      to: prepared.len - 1 + vp.rightGapBars,
    });
    scheduleOverlaySync();
  }

  // Compute all enabled Auto-Apply drawings over visible bars
  const autoDrawings = useMemo<ChartDrawing[]>(() => {
    if (activeAutoCount === 0 || !chartRef.current || prepared.len === 0) return [];
    const range = chartRef.current.timeScale().getVisibleLogicalRange();
    const from = range ? range.from : Math.max(0, prepared.len - 110);
    const to = range ? range.to : prepared.len - 1;
    const out: ChartDrawing[] = [];
    if (autoPrefs.srLines) {
      out.push(...computeVisibleAutoSR(stock.ohlcv.high, stock.ohlcv.low, stock.ohlcv.close, from, to));
    }
    if (autoPrefs.fib) {
      const res = computeVisibleAutoFib(stock.ohlcv.high, stock.ohlcv.low, from, to);
      if (res) out.push({ id: "__auto_fib__", type: "fib", p1: res.p1, p2: res.p2 });
    }
    if (autoPrefs.trendlines) {
      out.push(...computeVisibleAutoTrendlines(stock.ohlcv.high, stock.ohlcv.low, from, to));
    }
    if (autoPrefs.measure) {
      const m = computeVisibleAutoMeasure(stock.ohlcv.high, stock.ohlcv.low, from, to);
      if (m) out.push(m);
    }
    return out;
    // overlayTick triggers recalculation smoothly on pan/zoom/resize
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoPrefs, activeAutoCount, stock, prepared.len, overlayTick]);

  function handlePinAutoDrawings() {
    if (autoDrawings.length === 0) return;
    const ts = Date.now();
    const cloned: ChartDrawing[] = autoDrawings.map((d, i) => ({
      ...d,
      id: `pinned-${ts}-${i}`,
    }));
    setDrawings((prev) => [...prev, ...cloned]);
    setPinMsg(true);
    window.setTimeout(() => setPinMsg(false), 1800);
  }

  // Precompute non-overlapping vertical positions for all visible horizontal pills
  const hlinePillYMap = useMemo(() => {
    const items: { id: string; y: number }[] = [];
    const cs = candleRef.current;
    if (!cs) return new Map<string, number>();
    for (const d of [...autoDrawings, ...drawings]) {
      if (d.type !== "hline") continue;
      const y = cs.priceToCoordinate(d.p1.price);
      if (y !== null && Number.isFinite(y)) items.push({ id: d.id, y });
    }
    return deoverlapYPositions(items, 19, 12, Math.max(120, plotBounds.height - 12));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoDrawings, drawings, plotBounds.height, overlayTick]);

  // Render helper for a single drawing element inside the SVG overlay
  const renderDrawing = (d: ChartDrawing, isDraft = false, isAuto = false) => {
    const pal = getPalette(theme);
    const a = pointToPx(d.p1);
    if (!a) return null;
    const op = isDraft ? 0.72 : 1;
    const isInteractive = !isDraft && !isAuto && activeTool === "cursor";
    const isSelected = isInteractive && selectedDrawingId === d.id;

    const selectDrawing = (e: React.PointerEvent) => {
      if (!isInteractive) return;
      e.stopPropagation();
      setSelectedDrawingId(d.id);
    };
    const rightClickDelete = (e: React.MouseEvent) => {
      if (!isInteractive) return;
      e.preventDefault();
      e.stopPropagation();
      removeDrawing(d.id);
    };
    const renderCloseBtn = (cx: number, cy: number) => {
      if (!isInteractive) return null;
      const clampedX = Math.max(12, Math.min(plotBounds.width - 12, cx));
      const clampedY = Math.max(12, Math.min(plotBounds.height - 12, cy));
      return (
        <g
          className={`tv-svg-close tv-close-reveal${isSelected ? " is-selected" : ""}`}
          style={{ pointerEvents: "all", cursor: "pointer" }}
          onPointerDown={(e) => {
            e.stopPropagation();
            removeDrawing(d.id);
          }}
        >
          <title>Delete drawing (or right-click line / press Delete)</title>
          <circle cx={clampedX} cy={clampedY} r={8.5} />
          <line x1={clampedX - 3.2} y1={clampedY - 3.2} x2={clampedX + 3.2} y2={clampedY + 3.2} strokeWidth={1.6} strokeLinecap="round" />
          <line x1={clampedX + 3.2} y1={clampedY - 3.2} x2={clampedX - 3.2} y2={clampedY + 3.2} strokeWidth={1.6} strokeLinecap="round" />
        </g>
      );
    };

    if (d.type === "hline") {
      // Clean human-readable label with numeric price rendered strictly ONCE
      const rawLbl = (d.label || "").replace(/\s*\$?\d+(?:\.\d+)?\s*$/g, "").trim();
      const friendlyMap: Record<string, string> = {
        "imm res": "Resistance",
        "res": "Resistance",
        "major res": "Major Resistance",
        "r1": "Resistance 1",
        "r2": "Resistance 2",
        "imm sup": "Support",
        "sup": "Support",
        "major sup": "Major Support",
        "s1": "Support 1",
        "s2": "Support 2",
        "alert": "Alert",
      };
      const niceLabel = friendlyMap[rawLbl.toLowerCase()] || rawLbl;
      const pillText = niceLabel ? `${niceLabel} $${d.p1.price.toFixed(2)}` : `$${d.p1.price.toFixed(2)}`;
      const pillCol = d.color || pal.hlineDraw;
      const closeSlot = isInteractive ? 15 : 0;
      const pillW = Math.max(66, Math.ceil(pillText.length * 5.85) + 12) + closeSlot;
      const pillX = plotBounds.width - pillW - 4;
      const pillY = hlinePillYMap.get(d.id) ?? a.y;
      return (
        <g key={d.id} className={`tv-drawing-item${isSelected ? " is-selected" : ""}`} opacity={isSelected ? 1 : 0.92}>
          {isInteractive && (
            <line
              x1={0}
              x2={plotBounds.width}
              y1={a.y}
              y2={a.y}
              stroke="transparent"
              strokeWidth={14}
              style={{ pointerEvents: "stroke", cursor: "pointer" }}
              onPointerDown={selectDrawing}
              onContextMenu={rightClickDelete}
            />
          )}
          <line x1={0} x2={plotBounds.width} y1={a.y} y2={a.y} stroke={pillCol} strokeWidth={isSelected ? 2.2 : isAuto ? 1.15 : 1.3} strokeDasharray="4 4" />
          <g style={isInteractive ? { pointerEvents: "all", cursor: "pointer" } : undefined} onPointerDown={selectDrawing}>
            <rect x={pillX} y={pillY - 8} width={pillW} height={16} rx={3} fill={pillCol} />
            <text x={pillX + 6} y={pillY + 3.2} fill="#FFFFFF" fontSize={9.5} fontWeight={600} className="mono">
              {pillText}
            </text>
          </g>
          {isInteractive && (
            <g
              className="tv-close-reveal"
              style={{ pointerEvents: "all", cursor: "pointer" }}
              onPointerDown={(e) => {
                e.stopPropagation();
                removeDrawing(d.id);
              }}
            >
              <title>Remove line</title>
              <rect x={pillX + pillW - 15} y={pillY - 8} width={15} height={16} rx={3} fill="rgba(0,0,0,0.28)" />
              <line x1={pillX + pillW - 10} y1={pillY - 2.6} x2={pillX + pillW - 5} y2={pillY + 2.6} stroke="#FFFFFF" strokeWidth={1.5} strokeLinecap="round" />
              <line x1={pillX + pillW - 5} y1={pillY - 2.6} x2={pillX + pillW - 10} y2={pillY + 2.6} stroke="#FFFFFF" strokeWidth={1.5} strokeLinecap="round" />
            </g>
          )}
        </g>
      );
    }

    if (d.type === "ray") {
      return (
        <g key={d.id} opacity={op}>
          {isInteractive && (
            <line
              x1={a.x}
              x2={plotBounds.width}
              y1={a.y}
              y2={a.y}
              stroke="transparent"
              strokeWidth={14}
              style={{ pointerEvents: "stroke", cursor: "pointer" }}
              onPointerDown={selectDrawing}
              onContextMenu={rightClickDelete}
            />
          )}
          <line x1={a.x} x2={plotBounds.width} y1={a.y} y2={a.y} stroke={d.color || pal.hlineDraw} strokeWidth={isSelected ? 2.5 : 1.6} />
          <circle cx={a.x} cy={a.y} r={isSelected ? 4.5 : 3.5} fill={d.color || pal.hlineDraw} />
          <text x={a.x + 8} y={a.y - 5} fill={d.color || pal.hlineDraw} fontSize={10} fontWeight={600} className="mono">
            {d.p1.price.toFixed(2)}
          </text>
          {renderCloseBtn(plotBounds.width - 18, a.y)}
        </g>
      );
    }

    if (!d.p2) return null;
    const b = pointToPx(d.p2);
    if (!b) return null;

    if (d.type === "trendline") {
      const col = d.color || pal.trendDraw;
      return (
        <g key={d.id} opacity={op}>
          {isInteractive && (
            <line
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke="transparent"
              strokeWidth={16}
              style={{ pointerEvents: "stroke", cursor: "pointer" }}
              onPointerDown={selectDrawing}
              onContextMenu={rightClickDelete}
            />
          )}
          <line
            x1={a.x}
            y1={a.y}
            x2={b.x}
            y2={b.y}
            stroke={col}
            strokeWidth={isSelected ? 2.8 : isAuto ? 1.65 : 2}
            strokeDasharray={isAuto ? "6 3" : undefined}
          />
          {isSelected && <circle cx={a.x} cy={a.y} r={7} fill="none" stroke={col} strokeWidth={1.2} opacity={0.45} />}
          {isSelected && <circle cx={b.x} cy={b.y} r={7} fill="none" stroke={col} strokeWidth={1.2} opacity={0.45} />}
          <circle cx={a.x} cy={a.y} r={isAuto ? 2.8 : isSelected ? 4.2 : 3.5} fill={pal.bg} stroke={col} strokeWidth={isAuto ? 1.6 : 2} />
          <circle cx={b.x} cy={b.y} r={isAuto ? 2.8 : isSelected ? 4.2 : 3.5} fill={pal.bg} stroke={col} strokeWidth={isAuto ? 1.6 : 2} />
          {isAuto && d.label && (
            <text x={Math.min(b.x, plotBounds.width - 42)} y={b.y - 6} fill={col} fontSize={9.5} fontWeight={600} className="mono">
              {d.label}
            </text>
          )}
          {renderCloseBtn(b.x + (b.x >= a.x ? 16 : -16), b.y - 14)}
        </g>
      );
    }

    if (d.type === "measure") {
      const x1 = Math.min(a.x, b.x);
      const y1 = Math.min(a.y, b.y);
      const w = Math.max(2, Math.abs(b.x - a.x));
      const h = Math.max(2, Math.abs(b.y - a.y));
      const diff = d.p2.price - d.p1.price;
      const pct = d.p1.price !== 0 ? (diff / d.p1.price) * 100 : 0;
      const bars = Math.abs(d.p2.logical - d.p1.logical);
      const isUp = diff >= 0;
      const col = isUp ? UP_COLOR : DOWN_COLOR;
      const fill = isUp ? "rgba(14, 203, 129, 0.09)" : "rgba(246, 70, 93, 0.09)";
      const label = `${diff >= 0 ? "+" : ""}${diff.toFixed(2)} (${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%) · ${bars} bars`;
      const cx = Math.max(92, Math.min(plotBounds.width - 92, x1 + w / 2));
      const labelY = isAuto ? Math.min(plotBounds.height - 14, y1 + h + 16) : Math.max(18, y1 - 8);
      return (
        <g key={d.id} opacity={op}>
          <rect
            x={x1}
            y={y1}
            width={w}
            height={h}
            fill={fill}
            stroke={col}
            strokeWidth={isSelected ? 1.8 : 1.1}
            strokeDasharray="3 3"
            style={isInteractive ? { pointerEvents: "stroke", cursor: "pointer" } : undefined}
            onPointerDown={selectDrawing}
            onContextMenu={rightClickDelete}
          />
          <rect x={cx - 88} y={labelY - 12} width={176} height={18} rx={4} fill={col} />
          <text x={cx} y={labelY + 1} textAnchor="middle" fill="#FFFFFF" fontSize={10} fontWeight={600} className="mono">
            {label}
          </text>
          {renderCloseBtn(x1 + w, y1)}
        </g>
      );
    }

    // Fibonacci Retracement (standard TradingView ratios & colored zones; right-aligned labels when Auto)
    const xLeft = Math.min(a.x, b.x);
    const xRight = isAuto ? Math.max(Math.max(a.x, b.x), plotBounds.width - 8) : Math.max(a.x, b.x);
    const lineWidth = Math.max(60, xRight - xLeft);
    const xEnd = xLeft + lineWidth;
    const priceDiff = d.p2.price - d.p1.price;
    const cs = candleRef.current;
    if (!cs) return null;

    const coords = FIB_LEVELS.map((lv) => {
      const price = d.p2!.price - priceDiff * lv.ratio;
      const y = cs.priceToCoordinate(price);
      return { ...lv, price, y };
    });

    const labelPillBg = theme === "dark" ? "rgba(22, 26, 30, 0.88)" : "rgba(255, 255, 255, 0.90)";
    const fibLabelRight = isAuto && autoPrefs.srLines ? xEnd - 82 : xEnd - 6;

    return (
      <g key={d.id} opacity={isAuto ? 0.92 : op}>
        {/* Translucent bands between levels */}
        {coords.map((lv, i) => {
          if (i === 0 || lv.y === null || coords[i - 1].y === null || !lv.fill) return null;
          const top = Math.min(lv.y, coords[i - 1].y!);
          const bh = Math.abs(lv.y - coords[i - 1].y!);
          return <rect key={`band-${i}`} x={xLeft} y={top} width={lineWidth} height={bh} fill={lv.fill} />;
        })}
        {/* Diagonal anchor guide */}
        <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#787B86" strokeWidth={1} strokeDasharray="3 3" />
        {/* Level lines & clean non-overlapping labels */}
        {coords.map((lv) => {
          if (lv.y === null) return null;
          const txt = `${isAuto && lv.ratio === 0 ? "Fib 0" : lv.label} ($${lv.price.toFixed(2)})`;
          const tw = txt.length * 6.2 + 8;
          return (
            <g key={`ln-${lv.label}`}>
              {isInteractive && (
                <line
                  x1={xLeft}
                  x2={xEnd}
                  y1={lv.y}
                  y2={lv.y}
                  stroke="transparent"
                  strokeWidth={10}
                  style={{ pointerEvents: "stroke", cursor: "pointer" }}
                  onPointerDown={selectDrawing}
                  onContextMenu={rightClickDelete}
                />
              )}
              <line x1={xLeft} x2={xEnd} y1={lv.y} y2={lv.y} stroke={lv.color} strokeWidth={lv.ratio === 0.618 || lv.ratio === 0.5 || isSelected ? 1.8 : 1} />
              {isAuto ? (
                <>
                  <rect x={fibLabelRight - tw + 4} y={lv.y - 12} width={tw} height={13} rx={2} fill={labelPillBg} />
                  <text x={fibLabelRight} y={lv.y - 2} textAnchor="end" fill={lv.color} fontSize={9.5} fontWeight={600} className="mono">
                    {txt}
                  </text>
                </>
              ) : (
                <text x={xLeft + 4} y={lv.y - 3} fill={lv.color} fontSize={10} fontWeight={600} className="mono">
                  {txt}
                </text>
              )}
            </g>
          );
        })}
        {renderCloseBtn(xEnd, Math.min(a.y, b.y))}
      </g>
    );
  };

  // Active HUD values
  const o = stock.ohlcv;
  const idx = hoverIdx !== null && hoverIdx < prepared.len ? hoverIdx : prepared.lastIdx;
  const dtStr = o.dates[idx] ? fmtHudDate(o.dates[idx]) : "";
  const op = o.open[idx];
  const hi = o.high[idx];
  const lo = o.low[idx];
  const cl = o.close[idx];
  const prevCl = idx > 0 ? o.close[idx - 1] : op;
  const chgPct = prevCl && cl !== null ? ((cl - prevCl) / prevCl) * 100 : null;
  const rangePct = op && hi !== null && lo !== null ? ((hi - lo) / op) * 100 : null;
  const barCls = (cl ?? 0) >= (op ?? 0) ? "tv-hud-up" : "tv-hud-down";
  const sma200Color = theme === "dark" ? SMA_COLORS.sma_200_dark : SMA_COLORS.sma_200_light;
  const activeOverlayCount = [showEma, showSma, showBb, showVwap, autoPrefs.fib, showLevels, showSDZones, showSetupBox, showFvg, showCandlePatterns].filter(Boolean).length;
  const lockedEvidence = lockedEvidenceId ? evidences.find((e) => e.id === lockedEvidenceId) ?? null : null;
  const activeStrategyObj = resolvedStrategyKey
    ? stratAuto?.playbooks.find((p) => p.key === resolvedStrategyKey) || null
    : null;
  const strategyBtnLabel =
    strategyMode === "off"
      ? "Strategy"
      : strategyMode === "auto"
      ? `Auto · ${activeStrategyObj?.short_name || "Best Fit"}`
      : activeStrategyObj?.short_name || strategyMode;

  return (
    <div className={`tv-chart-shell${isFullscreen ? " is-fullscreen" : ""}`}>
      {/* Simplified 3-Zone Chart Toolbar */}
      <div className="tv-toolbar">
        {/* LEFT: Primary Timeframes */}
        <div className="tv-toolbar-left">
          <div role="group" aria-label="Timeframe" style={{ display: "inline-flex", gap: 2, position: "relative" }}>
            {PRIMARY_TIMEFRAMES.map((tf) => (
              <button
                key={tf}
                type="button"
                className="tv-tf-btn mono"
                aria-pressed={timeframe === tf}
                onClick={() => onTimeframeChange(tf)}
              >
                {tf}
              </button>
            ))}
            <button
              type="button"
              className="tv-tf-btn mono"
              aria-pressed={EXTRA_TIMEFRAMES.includes(timeframe)}
              aria-expanded={tfMenuOpen}
              onClick={() => setTfMenuOpen((v) => !v)}
              title="More timeframes"
            >
              {EXTRA_TIMEFRAMES.includes(timeframe) ? timeframe : "More"}
              <ChevronDown size={11} aria-hidden="true" />
            </button>
            {tfMenuOpen && (
              <div className="tv-tf-popover" role="menu">
                {EXTRA_TIMEFRAMES.map((tf) => (
                  <button
                    key={tf}
                    type="button"
                    className="tv-ind-radio mono"
                    aria-pressed={timeframe === tf}
                    onClick={() => {
                      onTimeframeChange(tf);
                      setTfMenuOpen(false);
                    }}
                  >
                    {tf}
                  </button>
                ))}
              </div>
            )}
          </div>
          {INTRADAY_TFS.has(timeframe) && timeframe !== "4H" && onToggleExtended && (
            <button
              type="button"
              className="tv-tf-btn mono"
              aria-pressed={includeExtended}
              title="Toggle Extended Hours (04:00–20:00 ET premarket & after-hours candles). PMH is always calculated in background."
              onClick={() => onToggleExtended(!includeExtended)}
              style={{ marginLeft: 4 }}
            >
              Ext
            </button>
          )}
        </div>

        {/* CENTER: Indicators, Drawings, Analysis Overlays */}
        <div className="tv-toolbar-center">
          {/* Indicators Dropdown */}
          <div ref={indMenuRef} style={{ position: "relative" }}>
            <button
              type="button"
              className="tv-ind-btn"
              aria-expanded={indMenuOpen}
              onClick={() => setIndMenuOpen((v) => !v)}
            >
              <SlidersHorizontal size={12} aria-hidden="true" />
              <span>Indicators{activeOverlayCount + (effLowerMode !== "off" ? 1 : 0) > 0 ? ` (${activeOverlayCount + (effLowerMode !== "off" ? 1 : 0)})` : ""}</span>
              <ChevronDown size={11} aria-hidden="true" />
            </button>
            {indMenuOpen && (
              <div className="tv-ind-popover" role="menu" aria-label="Chart indicators">
                <div className="tv-ind-head">
                  <strong>Indicators &amp; Presets</strong>
                  <button
                    type="button"
                    className="tv-icon-btn"
                    style={{ width: 22, height: 22 }}
                    aria-label="Close indicators menu"
                    onClick={() => setIndMenuOpen(false)}
                  >
                    <X size={13} aria-hidden="true" />
                  </button>
                </div>

                <div className="tv-ind-presets">
                  {CHART_PRESETS.slice(0, 6).map((p) => (
                    <button
                      key={p.key}
                      type="button"
                      className="tv-ind-chip"
                      aria-pressed={activePreset === p.key}
                      onClick={() => {
                        setChartMode("advanced");
                        applyPreset(p.key);
                      }}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>

                <div className="tv-ind-cols">
                  <div className="tv-ind-section">
                    <div className="tv-ind-title">Price Overlays</div>
                    <div className="tv-ind-grid">
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showEma}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowEma(e.target.checked);
                          }}
                        />
                        <span>EMA (20/50/200)</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showSma}
                          onChange={() => {
                            if (isSimple) setChartMode("advanced");
                            toggleSma();
                          }}
                        />
                        <span>SMA (20/50/200)</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showBb}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowBb(e.target.checked);
                          }}
                        />
                        <span>Bollinger Bands</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showVwap}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowVwap(e.target.checked);
                          }}
                        />
                        <span>VWAP (20-bar)</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showAvwap}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowAvwap(e.target.checked);
                          }}
                        />
                        <span>Anchored VWAP</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showEmaExtra}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowEmaExtra(e.target.checked);
                          }}
                        />
                        <span>EMA (9 / 100)</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showPdhPdl}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowPdhPdl(e.target.checked);
                          }}
                        />
                        <span>Session Levels (PDH/PMH/HOD)</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showStructure}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowStructure(e.target.checked);
                          }}
                        />
                        <span>Structure (BOS)</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showSDZones}
                          onChange={(e) => setShowSDZones(e.target.checked)}
                        />
                        <span>Supply &amp; Support Zones</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showVolProfile}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowVolProfile(e.target.checked);
                          }}
                        />
                        <span>Volume Profile</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={autoPrefs.fib}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setAutoKey("fib", e.target.checked);
                          }}
                        />
                        <span>Auto Fibonacci</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showLevels}
                          onChange={(e) => {
                            if (isSimple) setChartMode("advanced");
                            setShowLevels(e.target.checked);
                          }}
                        />
                        <span>S/R &amp; Stop Lines</span>
                      </label>
                      <label className="tv-ind-item">
                        <input
                          type="checkbox"
                          checked={showSetupBox}
                          onChange={(e) => toggleSetupBox(e.target.checked)}
                        />
                        <span>Setup &amp; Target Box</span>
                      </label>
                    </div>
                  </div>
                  <div className="tv-ind-section">
                    <div className="tv-ind-title">Lower Panel</div>
                    <div className="tv-ind-grid">
                      {LOWER_OPTIONS.map((opt) => (
                        <button
                          key={opt.key}
                          type="button"
                          className="tv-ind-radio"
                          aria-pressed={lowerMode === opt.key}
                          onClick={() => {
                            setLowerMode(opt.key);
                            setOverrideLowerMode(null);
                            if (opt.key !== "rsi") setIndMenuOpen(false);
                          }}
                        >
                          {opt.key === "rsi" ? `RSI (${rsiPrefs.period})` : opt.label}
                        </button>
                      ))}
                    </div>
                    <div style={{ marginTop: 10, paddingTop: 8, borderTop: "1px solid var(--divider)" }}>
                      <div className="tv-ind-title" style={{ marginBottom: 6 }}>RSI Settings</div>
                      <div style={{ display: "flex", gap: 4, marginBottom: 6, flexWrap: "wrap" }}>
                        {[6, 7, 14, 21].map((p) => (
                          <button
                            key={p}
                            type="button"
                            className="tv-ind-chip"
                            aria-pressed={rsiPrefs.period === p}
                            onClick={() => {
                              setRsiPrefs((prev) => ({ ...prev, period: p }));
                              setLowerMode("rsi");
                              setOverrideLowerMode(null);
                            }}
                          >
                            {p}
                          </button>
                        ))}
                        <button
                          type="button"
                          className="tv-ind-chip"
                          onClick={() => setRsiPrefs({ period: 14, ob: 70, os: 30 })}
                        >
                          Reset
                        </button>
                      </div>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6 }}>
                        <label style={{ fontSize: 10.5, color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 2 }}>
                          <span>Length</span>
                          <input
                            className="input tabular"
                            type="number"
                            min={2}
                            max={50}
                            value={rsiPrefs.period}
                            onChange={(e) => {
                              const v = Math.max(2, Math.min(50, Math.round(Number(e.target.value) || 14)));
                              setRsiPrefs((prev) => ({ ...prev, period: v }));
                              setLowerMode("rsi");
                            }}
                            style={{ padding: "3px 5px", fontSize: 12 }}
                          />
                        </label>
                        <label style={{ fontSize: 10.5, color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 2 }}>
                          <span>OB</span>
                          <input
                            className="input tabular"
                            type="number"
                            min={55}
                            max={95}
                            value={rsiPrefs.ob}
                            onChange={(e) => {
                              const v = Math.max(55, Math.min(95, Math.round(Number(e.target.value) || 70)));
                              setRsiPrefs((prev) => ({ ...prev, ob: v }));
                            }}
                            style={{ padding: "3px 5px", fontSize: 12 }}
                          />
                        </label>
                        <label style={{ fontSize: 10.5, color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 2 }}>
                          <span>OS</span>
                          <input
                            className="input tabular"
                            type="number"
                            min={5}
                            max={45}
                            value={rsiPrefs.os}
                            onChange={(e) => {
                              const v = Math.max(5, Math.min(45, Math.round(Number(e.target.value) || 30)));
                              setRsiPrefs((prev) => ({ ...prev, os: v }));
                            }}
                            style={{ padding: "3px 5px", fontSize: 12 }}
                          />
                        </label>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Drawings Rail Toggle */}
          <button
            type="button"
            className="tv-ind-btn"
            aria-pressed={!isSimple && showDrawRail}
            onClick={() => {
              if (isSimple) {
                setChartMode("advanced");
                setShowDrawRail(true);
              } else {
                setShowDrawRail((v) => !v);
              }
            }}
            title="Show or hide drawing tools"
          >
            <PenTool size={12} aria-hidden="true" />
            <span>Drawings</span>
          </button>

          {/* Auto Strategy Playbook Selector */}
          <div ref={strategyMenuRef} style={{ position: "relative" }}>
            <button
              type="button"
              className="tv-ind-btn"
              aria-expanded={strategyMenuOpen}
              aria-pressed={strategyMode !== "off"}
              onClick={() => setStrategyMenuOpen((v) => !v)}
              title="Automatically apply implemented trading strategies onto the chart"
            >
              <Layers size={12} aria-hidden="true" />
              <span>{strategyBtnLabel}</span>
              <ChevronDown size={11} aria-hidden="true" />
            </button>
            {strategyMenuOpen && (
              <div
                className="tv-tf-popover"
                role="menu"
                aria-label="Automated chart strategies"
                style={{ left: 0, right: "auto", minWidth: 290, maxWidth: 330, padding: 8, zIndex: 35 }}
              >
                <button
                  type="button"
                  className="tv-ind-radio"
                  aria-pressed={strategyMode === "auto"}
                  style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 2, padding: "7px 8px" }}
                  onClick={() => {
                    lastAppliedStrategyRef.current = "";
                    setStrategyMode("auto");
                    setStrategyMenuOpen(false);
                  }}
                >
                  <span style={{ fontWeight: 600 }}>Auto (Best Fit · Tier 1/2 only)</span>
                  <span style={{ fontSize: 11, color: "var(--text-muted)", fontWeight: 400, textAlign: "left" }}>
                    {stratAuto?.reason || "Selects the strongest Tier 1/2 playbook automatically (excludes Tier 3 visual-only tools)"}
                  </span>
                </button>
                <label className="tv-ind-item">
                  <input
                    type="checkbox"
                    checked={showPdhPdl}
                    onChange={(e) => {
                      if (isSimple && e.target.checked) setChartMode("advanced");
                      setShowPdhPdl(e.target.checked);
                    }}
                  />
                  <span>Session Levels (PDH/PMH/HOD)</span>
                </label>
                <div className="tv-menu-sep" />
                {(stratAuto?.playbooks || []).map((pb) => {
                  const isActive = strategyMode === pb.key;
                  const isRec = stratAuto?.recommended_key === pb.key;
                  const tierBadge =
                    pb.evidence_tier === 1 ? "T1" : pb.evidence_tier === 3 ? "T3 · Visual" : "T2";
                  return (
                    <button
                      key={pb.key}
                      type="button"
                      className="tv-ind-radio"
                      aria-pressed={isActive}
                      style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 2, padding: "6px 8px" }}
                      onClick={() => {
                        lastAppliedStrategyRef.current = "";
                        setStrategyMode(pb.key);
                        setStrategyMenuOpen(false);
                      }}
                    >
                      <span style={{ display: "flex", width: "100%", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        <span style={{ fontWeight: 500, display: "inline-flex", alignItems: "center", gap: 5 }}>
                          <span>
                            {pb.name}
                            {isRec ? " · Best" : ""}
                          </span>
                          <span
                            style={{
                              fontSize: 9.5,
                              fontWeight: 600,
                              padding: "0 4px",
                              borderRadius: 3,
                              border: "1px solid var(--divider)",
                              color: pb.evidence_tier === 1 ? "var(--positive)" : pb.evidence_tier === 3 ? "var(--warning)" : "var(--text-secondary)",
                            }}
                          >
                            {tierBadge}
                          </span>
                        </span>
                        <span className="tabular" style={{ fontSize: 10.5, color: pb.active ? "var(--positive)" : "var(--text-muted)" }}>
                          {pb.match_score}/100 · {pb.signal_count} sig
                        </span>
                      </span>
                      <span style={{ fontSize: 11, color: "var(--text-muted)", fontWeight: 400, textAlign: "left" }}>
                        {pb.signals.length > 0 ? pb.signals.join(" · ") : `Layers: ${pb.layers.slice(0, 3).join(", ")}`}
                      </span>
                    </button>
                  );
                })}
                <label className="tv-ind-item">
                  <input
                    type="checkbox"
                    checked={showPdhPdl}
                    onChange={(e) => {
                      if (isSimple && e.target.checked) setChartMode("advanced");
                      setShowPdhPdl(e.target.checked);
                    }}
                  />
                  <span>Session Levels (PDH/PMH/HOD)</span>
                </label>
                <div className="tv-menu-sep" />
                <button
                  type="button"
                  className="tv-ind-radio"
                  disabled={strategyMode === "off"}
                  onClick={resetToCleanChart}
                >
                  Off (Clean Chart)
                </button>
              </div>
            )}
          </div>

          {/* Analysis Overlays Dropdown */}
          <div ref={analysisMenuRef} style={{ position: "relative" }}>
            <button
              type="button"
              className="tv-ind-btn"
              aria-expanded={analysisMenuOpen}
              aria-pressed={showAnalysisOverlays || Boolean(lockedEvidenceId || activeScenario)}
              onClick={() => setAnalysisMenuOpen((v) => !v)}
            >
              {showAnalysisOverlays ? <Eye size={12} aria-hidden="true" /> : <EyeOff size={12} aria-hidden="true" />}
              <span>Analysis</span>
              <ChevronDown size={11} aria-hidden="true" />
            </button>
            {analysisMenuOpen && (
              <div className="tv-tf-popover" role="menu" style={{ left: 0, right: "auto", minWidth: 220, padding: 10 }}>
                <label className="tv-ind-item">
                  <input
                    type="checkbox"
                    checked={showAnalysisOverlays}
                    onChange={(e) => setShowAnalysisOverlays(e.target.checked)}
                  />
                  <span>Show S/R anchor labels</span>
                </label>
                <label className="tv-ind-item">
                  <input
                    type="checkbox"
                    checked={showSetupBox}
                    onChange={(e) => toggleSetupBox(e.target.checked)}
                  />
                  <span>Setup &amp; Target Box</span>
                </label>
                <label className="tv-ind-item">
                  <input
                    type="checkbox"
                    checked={showSDZones}
                    onChange={(e) => setShowSDZones(e.target.checked)}
                  />
                  <span>Supply &amp; Support zones</span>
                </label>
                <label className="tv-ind-item">
                  <input
                    type="checkbox"
                    checked={showFvg}
                    onChange={(e) => setShowFvg(e.target.checked)}
                  />
                  <span>Fair Value Gaps (FVG)</span>
                </label>
                <label className="tv-ind-item">
                  <input
                    type="checkbox"
                    checked={showCandlePatterns}
                    onChange={(e) => setShowCandlePatterns(e.target.checked)}
                  />
                  <span>Candlestick Patterns</span>
                </label>
                <label className="tv-ind-item">
                  <input
                    type="checkbox"
                    checked={showPdhPdl}
                    onChange={(e) => {
                      if (isSimple && e.target.checked) setChartMode("advanced");
                      setShowPdhPdl(e.target.checked);
                    }}
                  />
                  <span>Session Levels (PDH/PMH/HOD)</span>
                </label>
                <div className="tv-menu-sep" />
                <button
                  type="button"
                  className="tv-ind-radio"
                  disabled={!lockedEvidenceId && !activeScenario && !showSetupBox}
                  onClick={() => {
                    onDismissEvidence?.();
                    setAnalysisMenuOpen(false);
                  }}
                >
                  Clear active highlight
                </button>
              </div>
            )}
          </div>
        </div>

        {/* RIGHT: Reset, Settings, Notes (Fullscreen), Fullscreen */}
        <div className="tv-toolbar-right">
          <button type="button" className="tv-icon-btn" title="Reset view" aria-label="Reset view" onClick={handleResetZoom}>
            <RotateCcw size={14} aria-hidden="true" />
          </button>

          <div ref={settingsMenuRef} style={{ position: "relative" }}>
            <button
              type="button"
              className="tv-icon-btn"
              title="Chart settings"
              aria-label="Chart settings"
              aria-expanded={settingsMenuOpen}
              onClick={() => setSettingsMenuOpen((v) => !v)}
            >
              <Settings2 size={14} aria-hidden="true" />
            </button>
            {settingsMenuOpen && (
              <div className="tv-tf-popover" role="menu" style={{ right: 0, left: "auto", minWidth: 215, padding: 10 }}>
                <div className="tv-ind-title" style={{ marginBottom: 6 }}>Candle Type</div>
                <div className="tv-mode-switch" role="group" aria-label="Candle type" style={{ width: "100%", marginBottom: 10 }}>
                  <button type="button" style={{ flex: 1 }} aria-pressed={candleStyle === "candles"} onClick={() => setCandleStyle("candles")}>
                    Candles
                  </button>
                  <button type="button" style={{ flex: 1 }} aria-pressed={candleStyle === "heikin_ashi"} onClick={() => setCandleStyle("heikin_ashi")}>
                    Heikin Ashi
                  </button>
                </div>
                <div className="tv-ind-title" style={{ marginBottom: 6 }}>Chart Style</div>
                <div className="tv-mode-switch" role="group" aria-label="Chart mode" style={{ width: "100%", marginBottom: 8 }}>
                  <button type="button" style={{ flex: 1 }} aria-pressed={isSimple} onClick={() => setChartMode("simple")}>
                    Clean
                  </button>
                  <button type="button" style={{ flex: 1 }} aria-pressed={!isSimple} onClick={() => setChartMode("advanced")}>
                    Advanced
                  </button>
                </div>
                <div className="tv-auto-note" style={{ marginTop: 4 }}>
                  Data: {stock.data_as_of} · {stock.data_freshness.includes("delayed") ? "Delayed" : "EOD"}
                  {stock.forecast ? ` · ${stock.forecast.selected_model}` : ""}
                </div>
              </div>
            )}
          </div>

          {isFullscreen && fullscreenPanel && (
            <button
              type="button"
              className="tv-icon-btn"
              title={showFullscreenPanel ? "Hide analysis notes" : "Show analysis notes"}
              aria-label={showFullscreenPanel ? "Hide analysis notes" : "Show analysis notes"}
              aria-pressed={showFullscreenPanel}
              onClick={() => setShowFullscreenPanel((v) => !v)}
            >
              <PanelRight size={14} aria-hidden="true" />
            </button>
          )}

          <button
            type="button"
            className="tv-icon-btn"
            title={isFullscreen ? "Exit fullscreen (Esc)" : "Fullscreen"}
            aria-label={isFullscreen ? "Exit fullscreen" : "Enter fullscreen"}
            onClick={() => setIsFullscreen((f) => !f)}
          >
            {isFullscreen ? <Minimize2 size={14} aria-hidden="true" /> : <Maximize2 size={14} aria-hidden="true" />}
          </button>
        </div>
      </div>

      {/* Active Locked Evidence / Scenario Context Bar (shown only when user locks an item) */}
      {(lockedEvidence || activeScenario) && (
        <div className="tv-evidence-bar" role="status" aria-live="polite">
          <div className="tv-evidence-bar-text">
            {lockedEvidence ? (
              <>
                <strong className="tabular">{lockedEvidence.orderLabel}</strong>
                <span>{lockedEvidence.title}</span>
                {lockedEvidence.chartReferences?.label && (
                  <span className="muted"> — {lockedEvidence.chartReferences.label}</span>
                )}
              </>
            ) : (
              <>
                <strong>Scenario preview</strong>
                <span className="muted">
                  {" "}
                  — {activeScenario === "bullish" ? "Bullish conditional path (dashed)" : activeScenario === "bearish" ? "Bearish conditional path (dashed)" : "Neutral trading range"}
                </span>
              </>
            )}
          </div>
          <div className="tv-evidence-bar-actions">
            {lockedEvidence && onBackToExplanation && (
              <button type="button" className="ia-action-link" onClick={() => onBackToExplanation(lockedEvidence.id)}>
                <ArrowDown size={11} aria-hidden="true" />
                Back to explanation
              </button>
            )}
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => onDismissEvidence?.()}>
              Restore view (Esc)
            </button>
          </div>
        </div>
      )}

      {/* Active Strategy Strip (shown when Auto/Pinned strategy is active & no locked observation overrides) */}
      {strategyMode !== "off" && !lockedEvidence && !activeScenario && (
        <div className="tv-evidence-bar" role="status" aria-live="polite">
          <div className="tv-evidence-bar-text" style={{ flexWrap: "wrap" }}>
            <strong>{strategyMode === "auto" ? "Auto Strategy:" : "Strategy:"}</strong>
            <span>{activeStrategyObj?.name || resolvedStrategyKey}</span>
            {activeStrategyObj && (
              <>
                <span className="muted">
                  {" "}
                  — {activeStrategyObj.tier_label ? `${activeStrategyObj.tier_label} · ` : ""}{activeStrategyObj.bias} · {activeStrategyObj.match_score}/100
                  {activeStrategyObj.evidence_tier === 3 ? " · Visual only (Execute on OHLC)" : ""}
                  {activeStrategyObj.signals.length ? ` · ${activeStrategyObj.signals.slice(0, 2).join(" · ")}` : ""}
                </span>
              </>
            )}
          </div>
          <div className="tv-evidence-bar-actions">
            {activeStrategyObj && (
              <span className="muted" style={{ fontSize: 11.5 }}>
                {activeStrategyObj.layers.join(" · ")}
              </span>
            )}
            <button type="button" className="btn btn-ghost btn-sm" onClick={resetToCleanChart}>
              Off
            </button>
          </div>
        </div>
      )}

      {/* Main Workspace Row: Left Vertical Drawing Rail (Advanced only) + Chart Canvas + Synchronized SVG Overlay */}
      <div className="tv-workspace-row">
        {!isSimple && showDrawRail && (
        <div className="tv-draw-rail" role="toolbar" aria-label="Chart drawing tools" aria-orientation="vertical">
          {DRAW_TOOLS.map((t) => (
            <button
              key={t.key}
              type="button"
              className="tv-draw-btn"
              title={t.label}
              aria-label={t.label}
              aria-pressed={activeTool === t.key}
              onClick={() => {
                setActiveTool(t.key);
                setDraftStart(null);
                setDraftCursor(null);
              }}
            >
              {t.icon}
            </button>
          ))}
          <div className="tv-draw-sep" />
          <div ref={autoRailRef} style={{ position: "relative" }}>
            <button
              type="button"
              className="tv-draw-btn"
              title="Auto-Apply Drawings (Trendlines, S/R, Fib, Measure)"
              aria-label="Auto-Apply Drawings"
              aria-pressed={activeAutoCount > 0}
              aria-expanded={autoMenuOpen}
              onClick={() => setAutoMenuOpen((v) => !v)}
            >
              <Layers size={15} aria-hidden="true" />
              {activeAutoCount > 0 && <span className="tv-draw-badge">{activeAutoCount}</span>}
            </button>

            {autoMenuOpen && (
              <div className="tv-auto-popover" role="dialog" aria-label="Auto-Apply Drawing Tools">
                <div className="tv-auto-header">
                  <strong>Auto-Apply Drawings</strong>
                  <span className="card-sub">{activeAutoCount}/4 active</span>
                </div>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  style={{ width: "100%", justifyContent: "center" }}
                  onClick={toggleAllAuto}
                >
                  <Layers size={12} aria-hidden="true" />
                  {allAutoOn ? "Turn All Off" : "Auto-Apply All"}
                </button>
                <div className="tv-ind-grid">
                  <label className="tv-ind-item">
                    <input
                      type="checkbox"
                      checked={autoPrefs.trendlines}
                      onChange={(e) => setAutoKey("trendlines", e.target.checked)}
                    />
                    <span>Auto Trendlines (Res / Sup)</span>
                  </label>
                  <label className="tv-ind-item">
                    <input
                      type="checkbox"
                      checked={autoPrefs.srLines}
                      onChange={(e) => setAutoKey("srLines", e.target.checked)}
                    />
                    <span>Auto S/R Lines (R1/R2, S1/S2)</span>
                  </label>
                  <label className="tv-ind-item">
                    <input
                      type="checkbox"
                      checked={autoPrefs.fib}
                      onChange={(e) => setAutoKey("fib", e.target.checked)}
                    />
                    <span>Auto Fibonacci Retracement</span>
                  </label>
                  <label className="tv-ind-item">
                    <input
                      type="checkbox"
                      checked={autoPrefs.measure}
                      onChange={(e) => setAutoKey("measure", e.target.checked)}
                    />
                    <span>Auto Swing Measure ($ / %)</span>
                  </label>
                </div>
                <div className="tv-auto-note">
                  Automatically re-applies across every stock &amp; timeframe.
                </div>
                {autoDrawings.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ width: "100%", justifyContent: "center" }}
                    onClick={handlePinAutoDrawings}
                  >
                    {pinMsg ? "Pinned to My Drawings!" : "Pin Current to My Drawings"}
                  </button>
                )}
              </div>
            )}
          </div>
          <button
            type="button"
            className="tv-draw-btn"
            title="Undo last drawing"
            aria-label="Undo last drawing"
            disabled={drawings.length === 0}
            onClick={() => setDrawings((prev) => prev.slice(0, -1))}
          >
            <Undo2 size={15} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="tv-draw-btn"
            title={drawings.length > 0 ? "Clear all drawings on this chart" : "Turn off Auto-Apply overlays"}
            aria-label={drawings.length > 0 ? "Clear all drawings" : "Turn off Auto-Apply overlays"}
            disabled={drawings.length === 0 && activeAutoCount === 0}
            onClick={() => {
              if (drawings.length > 0) {
                setDrawings([]);
                setSelectedDrawingId(null);
              } else if (activeAutoCount > 0) {
                setAutoPrefs({ trendlines: false, srLines: false, fib: false, measure: false });
              }
              setDraftStart(null);
              setDraftCursor(null);
            }}
          >
            <Trash2 size={15} aria-hidden="true" />
          </button>
        </div>
        )}

        <div className="tv-stage">
          <div
            ref={containerRef}
            className="tv-canvas-host"
            aria-label={`${stock.ticker} ${stock.timeframe} candlestick chart`}
          />

          {/* Synchronized Clipped SVG Overlay: Interactive Evidence + User Drawings */}
          <svg
            className="tv-draw-svg"
            width={plotBounds.width}
            height={plotBounds.height}
            style={{
              pointerEvents: !isSimple && activeTool !== "cursor" ? "auto" : "none",
              cursor: !isSimple && activeTool !== "cursor" ? "crosshair" : "default",
            }}
            onPointerDown={handleOverlayPointerDown}
            onPointerMove={handleOverlayPointerMove}
          >
            {/* Extended-Hours (Premarket / After-Hours) Background Session Shading when Ext is ON */}
            {includeExtended && stock.ohlcv.is_extended && chartRef.current && (() => {
              const ts = chartRef.current!.timeScale();
              const flags = stock.ohlcv.is_extended!;
              const spans: { start: number; end: number }[] = [];
              let curStart: number | null = null;
              for (let i = 0; i < flags.length; i++) {
                if (flags[i]) {
                  if (curStart === null) curStart = i;
                } else if (curStart !== null) {
                  spans.push({ start: curStart, end: i - 1 });
                  curStart = null;
                }
              }
              if (curStart !== null) spans.push({ start: curStart, end: flags.length - 1 });
              if (!spans.length) return null;
              const fillCol = theme === "dark" ? "rgba(148, 163, 184, 0.055)" : "rgba(100, 116, 139, 0.065)";
              return (
                <g className="tv-eth-shading" style={{ pointerEvents: "none" }}>
                  {spans.map((sp, idx) => {
                    const x1 = ts.logicalToCoordinate((sp.start - 0.5) as Logical) ?? ts.logicalToCoordinate(sp.start as Logical);
                    const x2 = ts.logicalToCoordinate((sp.end + 0.5) as Logical) ?? ts.logicalToCoordinate(sp.end as Logical);
                    if (x1 === null || x2 === null) return null;
                    const left = Math.max(0, Math.min(x1, x2));
                    const right = Math.min(plotBounds.width, Math.max(x1, x2));
                    if (right <= left + 1) return null;
                    return <rect key={`eth-${idx}`} x={left} y={0} width={right - left} height={plotBounds.height} fill={fillCol} />;
                  })}
                </g>
              );
            })()}

            {/* TradingView-style Setup & Target Box + Structural Supply/Support Zones */}
            {(showSetupBox || showSDZones || activeScenario === "bullish" || activeScenario === "bearish") && (
              <SetupBoxLayer
                chart={chartRef.current}
                candleSeries={candleRef.current}
                width={plotBounds.width}
                height={plotBounds.height}
                isDark={theme === "dark"}
                dates={stock.ohlcv.dates}
                ema50Last={stock.ohlcv.ema_50[stock.ohlcv.ema_50.length - 1] ?? null}
                tradePlan={tradePlan}
                structure={stock.structure}
                canonicalLevels={canonicalLevels}
                forecast={stock.forecast}
                showBox={showSetupBox}
                showZones={showSDZones}
                activeScenario={activeScenario}
                overlayTick={overlayTick}
              />
            )}

            {/* Active Fair Value Gaps (FVG) Overlay — de-overlapped & capped to nearest 3 */}
            {showFvg && stock.structure?.fair_value_gaps && chartRef.current && candleRef.current && (() => {
              const ts = chartRef.current!.timeScale();
              const cs = candleRef.current!;
              const lastClose = stock.ohlcv.close[stock.ohlcv.close.length - 1] ?? 0;
              const activeFvgs = stock.structure.fair_value_gaps
                .filter((g) => g.status !== "mitigated")
                .slice()
                .sort((a, b) => Math.abs((a.top + a.bottom) / 2 - lastClose) - Math.abs((b.top + b.bottom) / 2 - lastClose))
                .slice(0, 3);
              const labelRaw: { id: string; y: number }[] = [];
              const mapped = activeFvgs.map((g, gi) => {
                const yTop = cs.priceToCoordinate(g.top);
                const yBot = cs.priceToCoordinate(g.bottom);
                const x1 = ts.logicalToCoordinate(g.idx as Logical);
                if (yTop === null || yBot === null || x1 === null) return null;
                const top = Math.min(yTop, yBot);
                const h = Math.max(3, Math.abs(yBot - yTop));
                const rawY = h >= 14 ? top + h / 2 + 3 : top - 4;
                labelRaw.push({ id: `fvg-${gi}`, y: rawY });
                return { g, gi, top, h, left: Math.max(0, Math.min(plotBounds.width - 18, x1)) };
              }).filter(Boolean) as { g: NonNullable<NonNullable<StockPayload["structure"]>["fair_value_gaps"]>[number]; gi: number; top: number; h: number; left: number }[];
              const labelY = deoverlapYPositions(labelRaw, 15, 36, Math.max(48, plotBounds.height - 14));
              return (
                <g className="tv-fvg-layer" style={{ pointerEvents: "none" }}>
                  {mapped.map(({ g, gi, top, h, left }) => {
                    const isBull = g.kind === "bullish";
                    const col = isBull ? "#16805A" : "#C64040";
                    const textCol = theme === "dark" ? (isBull ? "#55BD91" : "#F07878") : col;
                    const ly = labelY.get(`fvg-${gi}`) ?? (top + h / 2 + 3);
                    const lbl = `${isBull ? "Bull" : "Bear"} FVG $${g.bottom.toFixed(2)}–$${g.top.toFixed(2)}`;
                    return (
                      <g key={`fvg-${gi}`}>
                        <rect
                          x={left}
                          y={top}
                          width={Math.max(18, plotBounds.width - left - 6)}
                          height={h}
                          fill={isBull ? "rgba(22, 128, 90, 0.12)" : "rgba(198, 64, 64, 0.11)"}
                          stroke={col}
                          strokeWidth={0.9}
                          strokeDasharray="4 3"
                        />
                        <rect
                          x={left + 4}
                          y={ly - 9}
                          width={lbl.length * 5.2 + 8}
                          height={12}
                          rx={3}
                          fill={theme === "dark" ? "rgba(25, 25, 25, 0.88)" : "rgba(255, 255, 255, 0.9)"}
                        />
                        <text
                          x={left + 8}
                          y={ly}
                          fontSize={9}
                          fontWeight={600}
                          fill={textCol}
                          fontFamily="Inter, system-ui, sans-serif"
                        >
                          {lbl}
                        </text>
                      </g>
                    );
                  })}
                </g>
              );
            })()}

            {/* Rule-Based Candlestick Pattern Markers — staggered to avoid overlaps */}
            {showCandlePatterns && stock.structure?.candlestick_patterns && chartRef.current && candleRef.current && (() => {
              const ts = chartRef.current!.timeScale();
              const cs = candleRef.current!;
              const shortLabel = (name: string) =>
                name.includes("Engulfing") ? (name.startsWith("Bull") ? "B.Eng" : "S.Eng")
                : name === "Shooting Star" ? "Star"
                : name === "Inside Bar" ? "IB"
                : name;
              let lastBullX = -999;
              let lastBearX = -999;
              let bullRow = 0;
              let bearRow = 0;
              return (
                <g className="tv-cp-layer" style={{ pointerEvents: "none" }}>
                  {stock.structure.candlestick_patterns.map((cp, ci) => {
                    const x = ts.logicalToCoordinate(cp.idx as Logical);
                    const y = cs.priceToCoordinate(cp.price);
                    if (x === null || y === null || x < 8 || x > plotBounds.width - 12) return null;
                    const isBull = cp.bias === "bullish";
                    const isBear = cp.bias === "bearish";
                    const col = isBull ? (theme === "dark" ? "#55BD91" : "#16805A") : isBear ? (theme === "dark" ? "#F07878" : "#C64040") : "#F0B90B";
                    const sym = isBull ? "▲" : isBear ? "▼" : "◆";
                    let ly: number;
                    if (isBull) {
                      bullRow = Math.abs(x - lastBullX) < 38 ? (bullRow + 1) % 2 : 0;
                      lastBullX = x;
                      ly = y + 14 + bullRow * 12;
                    } else {
                      bearRow = Math.abs(x - lastBearX) < 38 ? (bearRow + 1) % 2 : 0;
                      lastBearX = x;
                      ly = y - 10 - bearRow * 12;
                    }
                    return (
                      <text key={`cp-${ci}`} x={x} y={ly} textAnchor="middle" fill={col} fontSize={9} fontWeight={700} fontFamily="Inter, system-ui, sans-serif">
                        {sym} {shortLabel(cp.name)}
                      </text>
                    );
                  })}
                </g>
              );
            })()}

            {/* Strategy Automation: Divergence Connector Line when Divergence Playbook is active */}
            {resolvedStrategyKey === "divergence" && stock.structure?.divergences && stock.structure.divergences.length > 0 && chartRef.current && candleRef.current && (() => {
              const ts = chartRef.current!.timeScale();
              const cs = candleRef.current!;
              const div = stock.structure.divergences[stock.structure.divergences.length - 1];
              const x1 = ts.logicalToCoordinate(div.idx1 as Logical);
              const y1 = cs.priceToCoordinate(div.price1);
              const x2 = ts.logicalToCoordinate(div.idx2 as Logical);
              const y2 = cs.priceToCoordinate(div.price2);
              if (x1 === null || y1 === null || x2 === null || y2 === null) return null;
              const col = div.kind === "bullish" ? (theme === "dark" ? "#55BD91" : "#16805A") : (theme === "dark" ? "#F07878" : "#C64040");
              const lbl = `${div.kind === "bullish" ? "Bull" : "Bear"} ${div.indicator.toUpperCase()} Div`;
              return (
                <g className="tv-auto-div-layer" style={{ pointerEvents: "none" }}>
                  <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={col} strokeWidth={2} strokeDasharray="5 3" />
                  <circle cx={x1} cy={y1} r={3.8} fill={col} stroke={theme === "dark" ? "#191919" : "#FFFFFF"} strokeWidth={1.2} />
                  <circle cx={x2} cy={y2} r={4.2} fill={col} stroke={theme === "dark" ? "#191919" : "#FFFFFF"} strokeWidth={1.2} />
                  <text x={(x1 + x2) / 2} y={Math.min(y1, y2) - 8} textAnchor="middle" fill={col} fontSize={10} fontWeight={600} fontFamily="Inter, system-ui, sans-serif">
                    {lbl}
                  </text>
                </g>
              );
            })()}

            {/* Interactive Evidence & Scenario Overlay (Always active, zero-reinit!) */}
            {(showAnalysisOverlays || hoveredEvidenceId || lockedEvidenceId || activeScenario) && (
              <ChartEvidenceLayer
                chart={chartRef.current}
                candleSeries={candleRef.current}
                width={plotBounds.width}
                height={plotBounds.height}
                isDark={theme === "dark"}
                evidences={evidences}
                hoveredId={hoveredEvidenceId}
                lockedId={lockedEvidenceId}
                activeScenario={activeScenario}
                tradePlan={tradePlan}
                showPassiveAnchors={showAnalysisOverlays}
                hidePassiveAnchors={isBoxVisible}
                highs={stock.ohlcv.high}
                lows={stock.ohlcv.low}
                onSelectEvidence={(id) => onAnnotationClick?.(id)}
                overlayTick={overlayTick}
              />
            )}

            {/* Contextual AMT Volume Profile Bars + VAH / POC / VAL lines (Right Edge) */}
            {!isSimple && showVolProfile && stock.volume_profile && candleRef.current && (() => {
              const vp = stock.volume_profile!;
              const cs = candleRef.current!;
              const pocUnstable = vp.poc_stable === false;
              const amtLevels: { key: string; price: number | null | undefined; color: string; label: string }[] = [
                { key: "vah", price: vp.vah, color: "#38BDF8", label: vp.vah != null ? `VAH $${vp.vah.toFixed(2)}` : "" },
                {
                  key: "poc",
                  price: vp.poc_price,
                  color: pocUnstable ? "#F59E0B" : "#F0B90B",
                  label: vp.poc_price != null ? `${pocUnstable ? "POC? " : "POC "}$${vp.poc_price.toFixed(2)}` : "",
                },
                { key: "val", price: vp.val, color: "#38BDF8", label: vp.val != null ? `VAL $${vp.val.toFixed(2)}` : "" },
              ];
              return (
                <g className="tv-vp-layer" style={{ pointerEvents: "none" }}>
                  {vp.bins.map((bin, bi) => {
                    const yTop = cs.priceToCoordinate(bin.price_high);
                    const yBot = cs.priceToCoordinate(bin.price_low);
                    if (yTop === null || yBot === null) return null;
                    const barH = Math.max(1.5, Math.abs(yBot - yTop) - 1);
                    const barW = (bin.pct_of_max / 100) * Math.min(115, plotBounds.width * 0.16);
                    return (
                      <rect
                        key={`vp-${bi}`}
                        x={plotBounds.width - barW - 4}
                        y={Math.min(yTop, yBot)}
                        width={barW}
                        height={barH}
                        fill={bin.is_poc ? "rgba(240, 185, 11, 0.44)" : "rgba(56, 189, 248, 0.22)"}
                      />
                    );
                  })}
                  {amtLevels.map((lv) => {
                    if (lv.price == null || !Number.isFinite(lv.price)) return null;
                    const y = cs.priceToCoordinate(lv.price);
                    if (y === null || y < 8 || y > plotBounds.height - 8) return null;
                    return (
                      <g key={lv.key}>
                        <line
                          x1={Math.max(0, plotBounds.width - 140)}
                          x2={plotBounds.width - 4}
                          y1={y}
                          y2={y}
                          stroke={lv.color}
                          strokeWidth={lv.key === "poc" ? 1.2 : 0.9}
                          strokeDasharray={lv.key === "poc" ? "4 2" : "3 3"}
                        />
                        <text
                          x={plotBounds.width - 144}
                          y={y + 3}
                          textAnchor="end"
                          fontSize={9}
                          fontWeight={600}
                          fill={lv.color}
                          fontFamily="Inter, system-ui, sans-serif"
                        >
                          {lv.label}
                        </text>
                      </g>
                    );
                  })}
                </g>
              );
            })()}

            {/* Non-Repainting Market Structure Markers (BOS/CHoCH & HH/HL/LH/LL) */}
            {showStructure && stock.structure && chartRef.current && candleRef.current && (() => {
              const ts = chartRef.current!.timeScale();
              const cs = candleRef.current!;
              return (
                <g key="mkt-struct">
                  {stock.structure.swings.slice(-10).map((sw, si) => {
                    const x = ts.logicalToCoordinate(sw.idx as Logical);
                    const y = cs.priceToCoordinate(sw.price);
                    if (x === null || y === null || x < 8 || x > plotBounds.width - 12) return null;
                    const isH = sw.kind === "high";
                    const col = sw.label === "HH" || sw.label === "HL" ? "#0ECB81" : "#F6465D";
                    return (
                      <text key={`sw-${si}`} x={x} y={isH ? y - 10 : y + 16} textAnchor="middle" fill={col} fontSize={9} fontWeight={700} className="mono">
                        {sw.label}
                      </text>
                    );
                  })}
                  {stock.structure.bos_choch.slice(-4).map((ev, ei) => {
                    const x = ts.logicalToCoordinate(ev.idx as Logical);
                    const y = cs.priceToCoordinate(ev.level);
                    if (x === null || y === null || x < 8 || x > plotBounds.width - 12) return null;
                    const col = ev.direction === "bullish" ? "#0ECB81" : "#F6465D";
                    return (
                      <g key={`bc-${ei}`}>
                        <line x1={Math.max(0, x - 34)} x2={x + 6} y1={y} y2={y} stroke={col} strokeWidth={1.1} strokeDasharray="3 2" />
                        <text x={Math.max(12, x - 14)} y={y - 3} textAnchor="middle" fill={col} fontSize={8.5} fontWeight={700} className="mono">
                          {ev.type}
                        </text>
                      </g>
                    );
                  })}
                </g>
              );
            })()}

            {!isSimple && autoDrawings.map((d) => renderDrawing(d, false, true))}
            {!isSimple && drawings.map((d) => renderDrawing(d, false, false))}
            {!isSimple && draftStart && activeTool !== "cursor" && renderDrawing({ id: "__draft__", type: activeTool, p1: draftStart, p2: draftCursor ?? draftStart }, true, false)}
          </svg>

          {!isSimple && activeTool !== "cursor" && (
            <div className="tv-draw-hint">
              {draftStart
                ? `Click 2nd point to finish ${activeTool} · Esc to cancel`
                : activeTool === "hline" || activeTool === "ray"
                ? `Click chart to place ${activeTool === "hline" ? "Horizontal Line" : "Ray"} · Esc to cancel`
                : `Click 1st point for ${activeTool === "fib" ? "Fibonacci Retracement" : activeTool === "measure" ? "Price Range" : "Trend Line"} · Esc to cancel`}
            </div>
          )}

          {/* Price Pane Live HUD */}
          <div className="tv-hud" aria-hidden="true">
            {!isSimple && hoverForecast ? (
              <>
                <div className="tv-hud-row">
                  <span className="tv-hud-label">Forecast</span>
                  <span className="tv-hud-val mono">{fmtHudDate(hoverForecast.date)}</span>
                  <span className="tv-hud-label">Bull</span>
                  <span className="tv-hud-val mono tv-hud-up">{fmtPrice(hoverForecast.bull)}</span>
                  <span className="tv-hud-label">Neutral</span>
                  <span className="tv-hud-val mono" style={{ color: theme === "dark" ? "#60A5FA" : "#2563EB" }}>
                    {fmtPrice(hoverForecast.neutral)}
                  </span>
                  <span className="tv-hud-label">Bear</span>
                  <span className="tv-hud-val mono tv-hud-down">{fmtPrice(hoverForecast.bear)}</span>
                </div>
                <div className="tv-hud-row">
                  <span className="tv-hud-label">Model</span>
                  <span className="tv-hud-val mono">{stock.forecast?.selected_model || "—"}</span>
                  {showEma && (
                    <>
                      <span className="tv-hud-label">Proj EMA(20)</span>
                      <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_20 }}>{fmtPrice(hoverForecast.ema_20)}</span>
                      <span className="tv-hud-label">EMA(50)</span>
                      <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_50 }}>{fmtPrice(hoverForecast.ema_50)}</span>
                      <span className="tv-hud-label">EMA(200)</span>
                      <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_200 }}>{fmtPrice(hoverForecast.ema_200)}</span>
                    </>
                  )}
                </div>
              </>
            ) : (
              <>
                <div className="tv-hud-row">
                  <span className="tv-hud-date mono">{dtStr}</span>
                  {candleStyle === "heikin_ashi" && (
                    <span className="ia-tag is-scenario" style={{ fontSize: 10, padding: "0 4px" }} title="Heikin Ashi visual mode — indicators use real OHLC">
                      HA
                    </span>
                  )}
                  <span className="tv-hud-label">Open</span>
                  <span className={`tv-hud-val mono ${barCls}`}>{fmtPrice(op)}</span>
                  <span className="tv-hud-label">High</span>
                  <span className={`tv-hud-val mono ${barCls}`}>{fmtPrice(hi)}</span>
                  <span className="tv-hud-label">Low</span>
                  <span className={`tv-hud-val mono ${barCls}`}>{fmtPrice(lo)}</span>
                  <span className="tv-hud-label">Close</span>
                  <span className={`tv-hud-val mono ${barCls}`}>{fmtPrice(cl)}</span>
                  <span className="tv-hud-label">CHANGE</span>
                  <span className={`tv-hud-val mono ${barCls}`}>{fmtSignedPct(chgPct)}</span>
                  {!isSimple && (
                    <>
                      <span className="tv-hud-label">Range</span>
                      <span className={`tv-hud-val mono ${barCls}`}>{rangePct !== null ? `${rangePct.toFixed(2)}%` : "—"}</span>
                    </>
                  )}
                </div>
                {(isSimple || showEma) && (
                  <div className="tv-hud-row">
                    <span className="tv-hud-label">EMA(20)</span>
                    <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_20 }}>{fmtPrice(o.ema_20[idx])}</span>
                    <span className="tv-hud-label">EMA(50)</span>
                    <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_50 }}>{fmtPrice(o.ema_50[idx])}</span>
                    {!isSimple && (
                      <>
                        <span className="tv-hud-label">EMA(200)</span>
                        <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_200 }}>{fmtPrice(o.ema_200[idx])}</span>
                        {rsiValues[idx] !== null && (
                          <>
                            <span className="tv-hud-label" style={{ marginLeft: 4 }}>RSI({rsiPrefs.period})</span>
                            <span className="tv-hud-val mono" style={{ color: theme === "dark" ? "#C084FC" : "#7C3AED" }}>
                              {rsiValues[idx]!.toFixed(1)}
                            </span>
                          </>
                        )}
                      </>
                    )}
                  </div>
                )}
                {!isSimple && (showSma || showBb || showVwap) && (
                  <div className="tv-hud-row">
                    {showSma && (
                      <>
                        <span className="tv-hud-label">SMA(20)</span>
                        <span className="tv-hud-val mono" style={{ color: SMA_COLORS.sma_20 }}>{fmtPrice(o.sma_20[idx])}</span>
                        <span className="tv-hud-label">SMA(50)</span>
                        <span className="tv-hud-val mono" style={{ color: SMA_COLORS.sma_50 }}>{fmtPrice(o.sma_50[idx])}</span>
                        <span className="tv-hud-label">SMA(200)</span>
                        <span className="tv-hud-val mono" style={{ color: sma200Color }}>{fmtPrice(o.sma_200[idx])}</span>
                      </>
                    )}
                    {showBb && (
                      <>
                        <span className="tv-hud-label">BB(20,2)</span>
                        <span className="tv-hud-val mono" style={{ color: "#38BDF8" }}>
                          {fmtPrice(o.bb_upper?.[idx])} / {fmtPrice(o.bb_lower?.[idx])}
                        </span>
                      </>
                    )}
                    {showVwap && (
                      <>
                        <span className="tv-hud-label">VWAP(20)</span>
                        <span className="tv-hud-val mono" style={{ color: "#F59E0B" }}>{fmtPrice(o.vwap_20?.[idx])}</span>
                      </>
                    )}
                  </div>
                )}
              </>
            )}
          </div>

          {/* Volume Pane Live HUD */}
          <div className="tv-pane-hud" style={{ top: paneTops.volTop }} aria-hidden="true">
            <span className="tv-hud-label">Vol</span>
            <span className={`tv-hud-val mono ${barCls}`}>{fmtCompact(o.volume[idx])}</span>
            {!isSimple && (
              <>
                <span className="tv-hud-label">AvgVol(20)</span>
                <span className="tv-hud-val mono" style={{ color: "#06B6D4" }}>{fmtCompact(o.avg_vol_20[idx])}</span>
                {o.rvol_20[idx] !== null && (
                  <>
                    <span className="tv-hud-label">RVOL</span>
                    <span className="tv-hud-val mono">{o.rvol_20[idx]!.toFixed(2)}x</span>
                  </>
                )}
              </>
            )}
          </div>

          {/* Optional Lower Pane Live HUD */}
          {effLowerMode !== "off" && (
            <div className="tv-pane-hud" style={{ top: paneTops.momTop, pointerEvents: effLowerMode === "rsi" ? "auto" : "none" }} ref={effLowerMode === "rsi" ? rsiPopoverRef : undefined}>
              {effLowerMode === "rsi" && (
                <>
                  <span className="tv-hud-label">RSI({rsiPrefs.period})</span>
                  <span className="tv-hud-val mono" style={{ color: theme === "dark" ? "#C084FC" : "#7C3AED" }}>
                    {fmtPrice(rsiValues[idx])}
                  </span>
                  <button
                    type="button"
                    className="tv-icon-btn"
                    style={{ width: 18, height: 18, marginLeft: 4 }}
                    title="RSI settings (length, overbought, oversold)"
                    aria-label="RSI settings"
                    aria-expanded={rsiPopoverOpen}
                    onClick={() => setRsiPopoverOpen((v) => !v)}
                  >
                    <Settings2 size={11} aria-hidden="true" />
                  </button>
                  {rsiPopoverOpen && (
                    <div
                      className="tv-tf-popover"
                      role="dialog"
                      aria-label="RSI settings"
                      style={{ bottom: 22, top: "auto", left: 0, right: "auto", minWidth: 210, padding: 10, zIndex: 30 }}
                    >
                      <div className="tv-ind-title" style={{ marginBottom: 6 }}>RSI Settings</div>
                      <div style={{ display: "flex", gap: 4, marginBottom: 6, flexWrap: "wrap" }}>
                        {[6, 7, 14, 21].map((p) => (
                          <button
                            key={p}
                            type="button"
                            className="tv-ind-chip"
                            aria-pressed={rsiPrefs.period === p}
                            onClick={() => setRsiPrefs((prev) => ({ ...prev, period: p }))}
                          >
                            {p}
                          </button>
                        ))}
                        <button
                          type="button"
                          className="tv-ind-chip"
                          onClick={() => setRsiPrefs({ period: 14, ob: 70, os: 30 })}
                        >
                          Reset
                        </button>
                      </div>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6 }}>
                        <label style={{ fontSize: 10.5, color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 2 }}>
                          <span>Length</span>
                          <input
                            className="input tabular"
                            type="number"
                            min={2}
                            max={50}
                            value={rsiPrefs.period}
                            onChange={(e) => setRsiPrefs((prev) => ({ ...prev, period: Math.max(2, Math.min(50, Math.round(Number(e.target.value) || 14))) }))}
                            style={{ padding: "3px 5px", fontSize: 12 }}
                          />
                        </label>
                        <label style={{ fontSize: 10.5, color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 2 }}>
                          <span>OB</span>
                          <input
                            className="input tabular"
                            type="number"
                            min={55}
                            max={95}
                            value={rsiPrefs.ob}
                            onChange={(e) => setRsiPrefs((prev) => ({ ...prev, ob: Math.max(55, Math.min(95, Math.round(Number(e.target.value) || 70))) }))}
                            style={{ padding: "3px 5px", fontSize: 12 }}
                          />
                        </label>
                        <label style={{ fontSize: 10.5, color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 2 }}>
                          <span>OS</span>
                          <input
                            className="input tabular"
                            type="number"
                            min={5}
                            max={45}
                            value={rsiPrefs.os}
                            onChange={(e) => setRsiPrefs((prev) => ({ ...prev, os: Math.max(5, Math.min(45, Math.round(Number(e.target.value) || 30))) }))}
                            style={{ padding: "3px 5px", fontSize: 12 }}
                          />
                        </label>
                      </div>
                    </div>
                  )}
                </>
              )}
              {effLowerMode === "mfi" && (
                <>
                  <span className="tv-hud-label">MFI(14)</span>
                  <span className="tv-hud-val mono" style={{ color: "#10B981" }}>{fmtPrice(o.mfi_14?.[idx])}</span>
                  {o.vol_zscore_20?.[idx] !== null && o.vol_zscore_20?.[idx] !== undefined && (
                    <>
                      <span className="tv-hud-label">VolZ</span>
                      <span className="tv-hud-val mono">
                        {(o.vol_zscore_20[idx]! >= 0 ? "+" : "") + o.vol_zscore_20[idx]!.toFixed(2)}
                      </span>
                    </>
                  )}
                </>
              )}
              {effLowerMode === "macd" && (
                <>
                  <span className="tv-hud-label">MACD(12,26,9)</span>
                  <span className="tv-hud-val mono" style={{ color: "#0EA5E9" }}>{fmtPrice(o.macd[idx])}</span>
                  <span className="tv-hud-label">Sig</span>
                  <span className="tv-hud-val mono" style={{ color: "#F97316" }}>{fmtPrice(o.macd_signal[idx])}</span>
                  <span className="tv-hud-label">Hist</span>
                  <span className={`tv-hud-val mono ${(o.macd_hist[idx] ?? 0) >= 0 ? "tv-hud-up" : "tv-hud-down"}`}>
                    {fmtPrice(o.macd_hist[idx])}
                  </span>
                </>
              )}
              {effLowerMode === "stoch_rsi" && (
                <>
                  <span className="tv-hud-label">Stoch RSI</span>
                  <span className="tv-hud-val mono" style={{ color: "#3B82F6" }}>%K {fmtPrice(o.stoch_rsi_k?.[idx])}</span>
                  <span className="tv-hud-val mono" style={{ color: "#F97316" }}>%D {fmtPrice(o.stoch_rsi_d?.[idx])}</span>
                </>
              )}
              {effLowerMode === "adx" && (
                <>
                  <span className="tv-hud-label">ADX(14)</span>
                  <span className="tv-hud-val mono" style={{ color: "#F0B90B" }}>{fmtPrice(o.adx_14?.[idx])}</span>
                  <span className="tv-hud-val mono tv-hud-up">+DI {fmtPrice(o.plus_di_14?.[idx])}</span>
                  <span className="tv-hud-val mono tv-hud-down">-DI {fmtPrice(o.minus_di_14?.[idx])}</span>
                </>
              )}
              {effLowerMode === "atr" && (
                <>
                  <span className="tv-hud-label">ATR(14)</span>
                  <span className="tv-hud-val mono" style={{ color: "#FB923C" }}>{fmtPrice(o.atr_14?.[idx])}</span>
                </>
              )}
              {effLowerMode === "obv" && (
                <>
                  <span className="tv-hud-label">OBV</span>
                  <span className="tv-hud-val mono" style={{ color: "#38BDF8" }}>{fmtCompact(o.obv?.[idx])}</span>
                </>
              )}
            </div>
          )}
        </div>

        {isFullscreen && showFullscreenPanel && fullscreenPanel && (
          <aside className="tv-fs-drawer" aria-label="Analysis notes">
            {fullscreenPanel}
          </aside>
        )}
      </div>
    </div>
  );
}
