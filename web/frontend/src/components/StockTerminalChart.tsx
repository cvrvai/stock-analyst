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
  ChevronDown,
  Maximize2,
  Minimize2,
  Minus,
  MousePointer2,
  MoveRight,
  RotateCcw,
  Ruler,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  TrendingUp,
  Undo2,
} from "lucide-react";
import {
  FIB_LEVELS,
  computeVisibleAutoFib,
  computeVisibleAutoMeasure,
  computeVisibleAutoSR,
  computeVisibleAutoTrendlines,
  loadAutoDrawPrefs,
  loadDrawings,
  saveAutoDrawPrefs,
  saveDrawings,
  type AutoDrawPrefs,
  type ChartDrawing,
  type ChartPoint,
  type DrawingTool,
} from "./chartDrawings";
import type { ResolvedTheme, StockPayload } from "../types";

export type ChartTimeframe = "1H" | "4H" | "1D" | "1W";
type LowerMode = "off" | "rsi" | "macd" | "stoch_rsi" | "adx" | "atr" | "obv";

interface Props {
  stock: StockPayload;
  theme: ResolvedTheme;
  timeframe: ChartTimeframe;
  onTimeframeChange: (tf: ChartTimeframe) => void;
  showSma?: boolean;
  onShowSmaChange?: (next: boolean) => void;
}

const TIMEFRAMES: ChartTimeframe[] = ["1H", "4H", "1D", "1W"];

const UP_COLOR = "#0ECB81";
const DOWN_COLOR = "#F6465D";
const UP_VOL = "rgba(14, 203, 129, 0.55)";
const DOWN_VOL = "rgba(246, 70, 93, 0.55)";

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
    bg: isDark ? "#161A1E" : "#FFFFFF",
    grid: isDark ? "#232931" : "#F1F5F9",
    border: isDark ? "#2B3139" : "#E2E8F0",
    text: isDark ? "#848E9C" : "#64748B",
    crosshair: isDark ? "#64748B" : "#94A3B8",
    labelBg: isDark ? "#2B3139" : "#334155",
    sma200: isDark ? SMA_COLORS.sma_200_dark : SMA_COLORS.sma_200_light,
    neutralFc: isDark ? "#60A5FA" : "#2563EB",
    rsiLine: isDark ? "#C084FC" : "#7C3AED",
    avgVol: "#06B6D4",
    bbLine: isDark ? "#38BDF8" : "#0284C7",
    bbMid: isDark ? "#64748B" : "#94A3B8",
    vwap: "#F59E0B",
    trendDraw: isDark ? "#F0B90B" : "#1D4ED8",
    hlineDraw: isDark ? "#38BDF8" : "#0284C7",
    markerText: isDark ? "#CBD5E1" : "#334155",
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
}: Props) {
  const [showEma, setShowEma] = useState(true);
  const [localSma, setLocalSma] = useState(false);
  const showSma = controlledSma !== undefined ? controlledSma : localSma;
  const toggleSma = () => {
    const next = !showSma;
    if (onShowSmaChange) onShowSmaChange(next);
    else setLocalSma(next);
  };

  const [showBb, setShowBb] = useState(false);
  const [showVwap, setShowVwap] = useState(false);
  const [autoPrefs, setAutoPrefs] = useState<AutoDrawPrefs>(() => loadAutoDrawPrefs());
  const [autoMenuOpen, setAutoMenuOpen] = useState(false);
  const [pinMsg, setPinMsg] = useState(false);
  const autoRailRef = useRef<HTMLDivElement | null>(null);
  const autoTopBtnRef = useRef<HTMLButtonElement | null>(null);
  const [showForecast, setShowForecast] = useState(true);
  const [showLevels, setShowLevels] = useState(false);
  const [lowerMode, setLowerMode] = useState<LowerMode>("off");
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [indMenuOpen, setIndMenuOpen] = useState(false);
  const indMenuRef = useRef<HTMLDivElement | null>(null);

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

  const isIntraday = stock.timeframe === "1H" || stock.timeframe === "4H";
  const hasForecast = Boolean(stock.forecast && stock.forecast.price_points && stock.forecast.price_points.length > 0);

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

  // Close Indicators or Auto-Apply popovers on outside click
  useEffect(() => {
    if (!indMenuOpen && !autoMenuOpen) return;
    const onDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (indMenuOpen && indMenuRef.current && !indMenuRef.current.contains(target)) {
        setIndMenuOpen(false);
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
  }, [indMenuOpen, autoMenuOpen]);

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
  const smaRefs = useRef<ISeriesApi<"Line">[]>([]);
  const sma200Ref = useRef<ISeriesApi<"Line"> | null>(null);
  const bbRefs = useRef<ISeriesApi<"Line">[]>([]);
  const vwapRef = useRef<ISeriesApi<"Line"> | null>(null);
  const fcRefs = useRef<ISeriesApi<"Line">[]>([]);
  const fcEmaRefs = useRef<ISeriesApi<"Line">[]>([]);
  const fcSmaRefs = useRef<ISeriesApi<"Line">[]>([]);
  const fcSma200Ref = useRef<ISeriesApi<"Line"> | null>(null);
  const fcRsiRef = useRef<ISeriesApi<"Line"> | null>(null);
  const levelLinesRef = useRef<IPriceLine[]>([]);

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
      if (autoMenuOpen) {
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
    const baseHeight = isFullscreen ? Math.max(480, window.innerHeight - 98) : lowerMode === "off" ? 510 : 610;

    const chart = createChart(el, {
      width: el.clientWidth || 800,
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
        scaleMargins: { top: 0.14, bottom: 0.08 },
      },
      timeScale: {
        borderColor: pal.border,
        timeVisible: isIntraday,
        secondsVisible: false,
        rightOffset: prepared.fcDates.length > 0 ? 4 : 6,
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

    const candleData = [];
    for (let i = 0; i < prepared.len; i++) {
      const op = o.open[i];
      const hi = o.high[i];
      const lo = o.low[i];
      const cl = o.close[i];
      if (op === null || hi === null || lo === null || cl === null) continue;
      candleData.push({ time: prepared.times[i], open: op, high: hi, low: lo, close: cl });
    }
    candleSeries.setData(candleData);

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

    // Pane 0: Forecast dashed scenarios & projected indicators (1D)
    const fcSeries: ISeriesApi<"Line">[] = [];
    const fcEma: ISeriesApi<"Line">[] = [];
    const fcSma: ISeriesApi<"Line">[] = [];
    let fcS200: ISeriesApi<"Line"> | null = null;

    if (prepared.fcDates.length > 0) {
      for (const [dataArr, color] of [
        [prepared.fcBull, UP_COLOR],
        [prepared.fcNeut, pal.neutralFc],
        [prepared.fcBear, DOWN_COLOR],
      ] as const) {
        if (dataArr.length > 1) {
          const s = chart.addSeries(
            LineSeries,
            {
              color,
              lineWidth: 2,
              lineStyle: LineStyle.Dashed,
              priceLineVisible: false,
              lastValueVisible: true,
              crosshairMarkerVisible: true,
              visible: showForecast,
            },
            0
          );
          s.setData(dataArr);
          fcSeries.push(s);
        }
      }
      for (const [dataArr, color] of [
        [prepared.fcEma20, EMA_COLORS.ema_20],
        [prepared.fcEma50, EMA_COLORS.ema_50],
        [prepared.fcEma200, EMA_COLORS.ema_200],
      ] as const) {
        if (dataArr.length > 1) {
          const s = chart.addSeries(
            LineSeries,
            {
              color,
              lineWidth: 1,
              lineStyle: LineStyle.Dashed,
              priceLineVisible: false,
              lastValueVisible: false,
              crosshairMarkerVisible: false,
              visible: showForecast && showEma,
            },
            0
          );
          s.setData(dataArr);
          fcEma.push(s);
        }
      }
      for (const [dataArr, color, is200] of [
        [prepared.fcSma20, SMA_COLORS.sma_20, false],
        [prepared.fcSma50, SMA_COLORS.sma_50, false],
        [prepared.fcSma200, pal.sma200, true],
      ] as const) {
        if (dataArr.length > 1) {
          const s = chart.addSeries(
            LineSeries,
            {
              color,
              lineWidth: 1,
              lineStyle: LineStyle.Dashed,
              priceLineVisible: false,
              lastValueVisible: false,
              crosshairMarkerVisible: false,
              visible: showForecast && showSma,
            },
            0
          );
          s.setData(dataArr);
          fcSma.push(s);
          if (is200) fcS200 = s;
        }
      }
    }
    fcRefs.current = fcSeries;
    fcEmaRefs.current = fcEma;
    fcSmaRefs.current = fcSma;
    fcSma200Ref.current = fcS200;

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
      { color: pal.avgVol, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false },
      1
    );
    avgVolSeries.setData(buildLineData(o.avg_vol_20));

    // Pane 2: Optional Lower Indicator
    let projRsiSeries: ISeriesApi<"Line"> | null = null;
    if (lowerMode === "rsi") {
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
      rsiSeries.setData(buildLineData(o.rsi_14));
      rsiSeries.createPriceLine({ price: 70, color: DOWN_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "OB" });
      rsiSeries.createPriceLine({ price: 30, color: UP_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "OS" });
      if (prepared.fcRsi.length > 1) {
        projRsiSeries = chart.addSeries(
          LineSeries,
          { color: pal.rsiLine, lineWidth: 1, lineStyle: LineStyle.Dashed, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, visible: showForecast },
          2
        );
        projRsiSeries.setData(prepared.fcRsi);
      }
    } else if (lowerMode === "macd") {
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
    } else if (lowerMode === "stoch_rsi") {
      const kLs = chart.addSeries(LineSeries, { color: "#3B82F6", lineWidth: 1, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: "price", precision: 1, minMove: 0.1 } }, 2);
      kLs.setData(buildLineData(o.stoch_rsi_k));
      kLs.createPriceLine({ price: 80, color: DOWN_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      kLs.createPriceLine({ price: 20, color: UP_COLOR, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      chart.addSeries(LineSeries, { color: "#F97316", lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, 2).setData(buildLineData(o.stoch_rsi_d));
    } else if (lowerMode === "adx") {
      const adxLs = chart.addSeries(LineSeries, { color: "#F0B90B", lineWidth: 2, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: "price", precision: 1, minMove: 0.1 } }, 2);
      adxLs.setData(buildLineData(o.adx_14));
      adxLs.createPriceLine({ price: 25, color: pal.text, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      chart.addSeries(LineSeries, { color: UP_COLOR, lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, 2).setData(buildLineData(o.plus_di_14));
      chart.addSeries(LineSeries, { color: DOWN_COLOR, lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, 2).setData(buildLineData(o.minus_di_14));
    } else if (lowerMode === "atr") {
      chart.addSeries(LineSeries, { color: "#FB923C", lineWidth: 2, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: "price", precision: 2, minMove: 0.01 } }, 2).setData(buildLineData(o.atr_14));
    } else if (lowerMode === "obv") {
      chart.addSeries(LineSeries, { color: "#38BDF8", lineWidth: 2, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: "volume" } }, 2).setData(buildLineData(o.obv));
    }
    fcRsiRef.current = projRsiSeries;

    // Pane stretch factors & clean top/bottom margins on pane 2 so ticks never hit divider
    const panes = chart.panes();
    if (lowerMode === "off") {
      panes[0]?.setStretchFactor(3.3);
      panes[1]?.setStretchFactor(1.0);
    } else {
      panes[0]?.setStretchFactor(3.0);
      panes[1]?.setStretchFactor(0.95);
      panes[2]?.setStretchFactor(1.15);
      chart.priceScale("right", 2).applyOptions({ scaleMargins: { top: 0.16, bottom: 0.12 } });
    }

    // Apply initial S/R price lines
    levelLinesRef.current = [];
    if (showLevels) {
      const lv = stock.levels;
      for (const [price, color, title] of [
        [lv.resistance, "#F0B90B", "Res"],
        [lv.support, UP_COLOR, "Sup"],
        [lv.invalidation, DOWN_COLOR, "Stop"],
      ] as [number | null, string, string][]) {
        if (price !== null && price !== undefined && Number.isFinite(price)) {
          levelLinesRef.current.push(
            candleSeries.createPriceLine({ price, color, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title })
          );
        }
      }
    }

    const showFcRoom = showForecast && prepared.fcDates.length > 0 ? Math.min(26, prepared.fcDates.length + 4) : 6;
    chart.timeScale().setVisibleLogicalRange({
      from: Math.max(0, prepared.len - 110),
      to: prepared.len + showFcRoom,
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
      chart.applyOptions({ width: Math.max(300, Math.floor(cr.width)) });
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
      smaRefs.current = [];
      sma200Ref.current = null;
      bbRefs.current = [];
      vwapRef.current = null;
      fcRefs.current = [];
      fcEmaRefs.current = [];
      fcSmaRefs.current = [];
      fcSma200Ref.current = null;
      fcRsiRef.current = null;
      levelLinesRef.current = [];
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stock, lowerMode, isIntraday, prepared]);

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

  // Fullscreen height resize
  useEffect(() => {
    const chart = chartRef.current;
    const el = containerRef.current;
    if (!chart || !el) return;
    const h = isFullscreen ? Math.max(480, window.innerHeight - 98) : lowerMode === "off" ? 510 : 610;
    chart.applyOptions({ width: el.clientWidth || 800, height: h });
    scheduleOverlaySync();
  }, [isFullscreen, lowerMode, scheduleOverlaySync]);

  // In-place overlay toggles
  useEffect(() => {
    emaRefs.current.forEach((s) => s.applyOptions({ visible: showEma }));
    fcEmaRefs.current.forEach((s) => s.applyOptions({ visible: showForecast && showEma }));
  }, [showEma, showForecast]);

  useEffect(() => {
    smaRefs.current.forEach((s) => s.applyOptions({ visible: showSma }));
    fcSmaRefs.current.forEach((s) => s.applyOptions({ visible: showForecast && showSma }));
  }, [showSma, showForecast]);

  useEffect(() => {
    bbRefs.current.forEach((s) => s.applyOptions({ visible: showBb }));
  }, [showBb]);

  useEffect(() => {
    vwapRef.current?.applyOptions({ visible: showVwap });
  }, [showVwap]);

  useEffect(() => {
    fcRefs.current.forEach((s) => s.applyOptions({ visible: showForecast }));
    fcEmaRefs.current.forEach((s) => s.applyOptions({ visible: showForecast && showEma }));
    fcSmaRefs.current.forEach((s) => s.applyOptions({ visible: showForecast && showSma }));
    fcRsiRef.current?.applyOptions({ visible: showForecast });
  }, [showForecast, showEma, showSma]);

  useEffect(() => {
    const cs = candleRef.current;
    if (!cs) return;
    for (const pl of levelLinesRef.current) cs.removePriceLine(pl);
    levelLinesRef.current = [];
    if (!showLevels) return;
    const lv = stock.levels;
    for (const [price, color, title] of [
      [lv.resistance, "#F0B90B", "Res"],
      [lv.support, UP_COLOR, "Sup"],
      [lv.invalidation, DOWN_COLOR, "Stop"],
    ] as [number | null, string, string][]) {
      if (price !== null && price !== undefined && Number.isFinite(price)) {
        levelLinesRef.current.push(
          cs.createPriceLine({ price, color, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title })
        );
      }
    }
  }, [showLevels, stock]);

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
    const showFcRoom = showForecast && prepared.fcDates.length > 0 ? Math.min(26, prepared.fcDates.length + 4) : 6;
    chart.timeScale().setVisibleLogicalRange({
      from: Math.max(0, prepared.len - 110),
      to: prepared.len + showFcRoom,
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
          className={`tv-svg-close${isSelected ? " is-selected" : ""}`}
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
      const pillText = d.label ? `${d.label} ${d.p1.price.toFixed(2)}` : d.p1.price.toFixed(2);
      const pillW = d.label ? 74 : 54;
      const pillCol = d.color || pal.hlineDraw;
      return (
        <g key={d.id} opacity={op}>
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
          <line x1={0} x2={plotBounds.width} y1={a.y} y2={a.y} stroke={pillCol} strokeWidth={isSelected ? 2.4 : isAuto ? 1.25 : 1.5} strokeDasharray="5 4" />
          <rect x={plotBounds.width - pillW - 2} y={a.y - 9} width={pillW} height={18} rx={3} fill={pillCol} />
          <text x={plotBounds.width - pillW / 2 - 2} y={a.y + 4} textAnchor="middle" fill="#FFFFFF" fontSize={10} fontWeight={600} className="mono">
            {pillText}
          </text>
          {renderCloseBtn(plotBounds.width - pillW - 16, a.y)}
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
  const activeOverlayCount = [showEma, showSma, showBb, showVwap, autoPrefs.fib, showLevels, showForecast && hasForecast].filter(Boolean).length;

  return (
    <div className={`tv-chart-shell${isFullscreen ? " is-fullscreen" : ""}`}>
      {/* Single Compact Standard Top Toolbar */}
      <div className="tv-toolbar">
        <div className="tv-toolbar-left">
          <span className="tv-toolbar-label">Time</span>
          <div role="group" aria-label="Timeframe" style={{ display: "inline-flex", gap: 2 }}>
            {TIMEFRAMES.map((tf) => (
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
          </div>

          <span className="tv-sep" aria-hidden="true" />

          <button type="button" className="tv-ind-btn" aria-pressed={showEma} onClick={() => setShowEma((v) => !v)}>
            <span className="swatch" style={{ background: EMA_COLORS.ema_20 }} />
            EMA
          </button>
          <button type="button" className="tv-ind-btn" aria-pressed={showSma} onClick={toggleSma}>
            <span className="swatch" style={{ background: SMA_COLORS.sma_20 }} />
            SMA
          </button>
          <button
            type="button"
            className="tv-ind-btn"
            aria-pressed={autoPrefs.fib}
            onClick={() => setAutoKey("fib", !autoPrefs.fib)}
            title="Toggle Auto Fibonacci Retracement on visible swing high/low"
          >
            <span className="swatch" style={{ background: "#2196F3" }} />
            Fib
          </button>
          <button
            ref={autoTopBtnRef}
            type="button"
            className="tv-ind-btn"
            aria-pressed={activeAutoCount > 0}
            aria-expanded={autoMenuOpen}
            onClick={() => setAutoMenuOpen((v) => !v)}
            title="Auto-Apply Trendlines, S/R Lines, Fibonacci & Swing Measure"
          >
            <Sparkles size={12} aria-hidden="true" />
            Auto{activeAutoCount > 0 ? ` (${activeAutoCount})` : ""}
          </button>

          {/* Categorized Indicators Popover */}
          <div ref={indMenuRef} style={{ position: "relative" }}>
            <button
              type="button"
              className="tv-ind-btn"
              aria-expanded={indMenuOpen}
              onClick={() => setIndMenuOpen((v) => !v)}
            >
              Indicators ({activeOverlayCount + (lowerMode !== "off" ? 1 : 0)})
              <ChevronDown size={13} aria-hidden="true" />
            </button>
            {indMenuOpen && (
              <div className="tv-ind-popover" role="menu" aria-label="Chart indicators">
                <div className="tv-ind-section">
                  <div className="tv-ind-title">Price Overlays</div>
                  <div className="tv-ind-grid">
                    <label className="tv-ind-item">
                      <input type="checkbox" checked={showEma} onChange={(e) => setShowEma(e.target.checked)} />
                      <span>EMA (20 / 50 / 200)</span>
                    </label>
                    <label className="tv-ind-item">
                      <input type="checkbox" checked={showSma} onChange={toggleSma} />
                      <span>SMA (20 / 50 / 200)</span>
                    </label>
                    <label className="tv-ind-item">
                      <input type="checkbox" checked={showBb} onChange={(e) => setShowBb(e.target.checked)} />
                      <span>Bollinger Bands (20, 2)</span>
                    </label>
                    <label className="tv-ind-item">
                      <input type="checkbox" checked={showVwap} onChange={(e) => setShowVwap(e.target.checked)} />
                      <span>VWAP (20-bar)</span>
                    </label>
                    <label className="tv-ind-item">
                      <input type="checkbox" checked={autoPrefs.fib} onChange={(e) => setAutoKey("fib", e.target.checked)} />
                      <span>Auto Fibonacci Retracement</span>
                    </label>
                    <label className="tv-ind-item">
                      <input type="checkbox" checked={showLevels} onChange={(e) => setShowLevels(e.target.checked)} />
                      <span>S/R &amp; Stop Loss Lines</span>
                    </label>
                    {hasForecast && (
                      <label className="tv-ind-item">
                        <input type="checkbox" checked={showForecast} onChange={(e) => setShowForecast(e.target.checked)} />
                        <span>AI Forecast Scenarios (1D)</span>
                      </label>
                    )}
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
                          setIndMenuOpen(false);
                        }}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>

          <span className="tv-sep" aria-hidden="true" />

          <button
            type="button"
            className="tv-ind-btn"
            aria-pressed={lowerMode === "rsi"}
            onClick={() => setLowerMode((m) => (m === "rsi" ? "off" : "rsi"))}
          >
            RSI
          </button>
          <button
            type="button"
            className="tv-ind-btn"
            aria-pressed={lowerMode === "macd"}
            onClick={() => setLowerMode((m) => (m === "macd" ? "off" : "macd"))}
          >
            MACD
          </button>
        </div>

        <div className="tv-toolbar-right">
          <span className="tv-meta">
            {stock.data_as_of} · {stock.data_freshness.includes("delayed") ? "Delayed" : "EOD"}
            {stock.forecast ? ` · ${stock.forecast.selected_model}` : ""}
          </span>
          <button type="button" className="tv-icon-btn" title="Reset zoom" aria-label="Reset zoom" onClick={handleResetZoom}>
            <RotateCcw size={14} aria-hidden="true" />
          </button>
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

      {/* Main Workspace Row: Left Vertical Drawing Rail + Chart Canvas + Synchronized SVG Overlay */}
      <div className="tv-workspace-row">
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
              <Sparkles size={15} aria-hidden="true" />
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
                  <Sparkles size={12} aria-hidden="true" />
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

        <div className="tv-stage">
          <div
            ref={containerRef}
            className="tv-canvas-host"
            aria-label={`${stock.ticker} ${stock.timeframe} candlestick chart`}
          />

          {/* Synchronized Clipped SVG Drawing Overlay over Pane 0 */}
          <svg
            className="tv-draw-svg"
            width={plotBounds.width}
            height={plotBounds.height}
            style={{
              pointerEvents: activeTool === "cursor" ? "none" : "auto",
              cursor: activeTool === "cursor" ? "default" : "crosshair",
            }}
            onPointerDown={handleOverlayPointerDown}
            onPointerMove={handleOverlayPointerMove}
          >
            {autoDrawings.map((d) => renderDrawing(d, false, true))}
            {drawings.map((d) => renderDrawing(d, false, false))}
            {draftStart && activeTool !== "cursor" && renderDrawing({ id: "__draft__", type: activeTool, p1: draftStart, p2: draftCursor ?? draftStart }, true, false)}
          </svg>

          {activeTool !== "cursor" && (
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
            {hoverForecast ? (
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
                  <span className="tv-hud-label">Range</span>
                  <span className={`tv-hud-val mono ${barCls}`}>{rangePct !== null ? `${rangePct.toFixed(2)}%` : "—"}</span>
                </div>
                {showEma && (
                  <div className="tv-hud-row">
                    <span className="tv-hud-label">EMA(20)</span>
                    <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_20 }}>{fmtPrice(o.ema_20[idx])}</span>
                    <span className="tv-hud-label">EMA(50)</span>
                    <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_50 }}>{fmtPrice(o.ema_50[idx])}</span>
                    <span className="tv-hud-label">EMA(200)</span>
                    <span className="tv-hud-val mono" style={{ color: EMA_COLORS.ema_200 }}>{fmtPrice(o.ema_200[idx])}</span>
                    {o.rsi_14[idx] !== null && (
                      <>
                        <span className="tv-hud-label" style={{ marginLeft: 4 }}>RSI(14)</span>
                        <span className="tv-hud-val mono" style={{ color: theme === "dark" ? "#C084FC" : "#7C3AED" }}>
                          {o.rsi_14[idx]!.toFixed(1)}
                        </span>
                      </>
                    )}
                  </div>
                )}
                {(showSma || showBb || showVwap) && (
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
            <span className="tv-hud-label">AvgVol(20)</span>
            <span className="tv-hud-val mono" style={{ color: "#06B6D4" }}>{fmtCompact(o.avg_vol_20[idx])}</span>
            {o.rvol_20[idx] !== null && (
              <>
                <span className="tv-hud-label">RVOL</span>
                <span className="tv-hud-val mono">{o.rvol_20[idx]!.toFixed(2)}x</span>
              </>
            )}
          </div>

          {/* Optional Lower Pane Live HUD */}
          {lowerMode !== "off" && (
            <div className="tv-pane-hud" style={{ top: paneTops.momTop }} aria-hidden="true">
              {lowerMode === "rsi" && (
                <>
                  <span className="tv-hud-label">RSI(14)</span>
                  <span className="tv-hud-val mono" style={{ color: theme === "dark" ? "#C084FC" : "#7C3AED" }}>
                    {fmtPrice(o.rsi_14[idx])}
                  </span>
                </>
              )}
              {lowerMode === "macd" && (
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
              {lowerMode === "stoch_rsi" && (
                <>
                  <span className="tv-hud-label">Stoch RSI</span>
                  <span className="tv-hud-val mono" style={{ color: "#3B82F6" }}>%K {fmtPrice(o.stoch_rsi_k?.[idx])}</span>
                  <span className="tv-hud-val mono" style={{ color: "#F97316" }}>%D {fmtPrice(o.stoch_rsi_d?.[idx])}</span>
                </>
              )}
              {lowerMode === "adx" && (
                <>
                  <span className="tv-hud-label">ADX(14)</span>
                  <span className="tv-hud-val mono" style={{ color: "#F0B90B" }}>{fmtPrice(o.adx_14?.[idx])}</span>
                  <span className="tv-hud-val mono tv-hud-up">+DI {fmtPrice(o.plus_di_14?.[idx])}</span>
                  <span className="tv-hud-val mono tv-hud-down">-DI {fmtPrice(o.minus_di_14?.[idx])}</span>
                </>
              )}
              {lowerMode === "atr" && (
                <>
                  <span className="tv-hud-label">ATR(14)</span>
                  <span className="tv-hud-val mono" style={{ color: "#FB923C" }}>{fmtPrice(o.atr_14?.[idx])}</span>
                </>
              )}
              {lowerMode === "obv" && (
                <>
                  <span className="tv-hud-label">OBV</span>
                  <span className="tv-hud-val mono" style={{ color: "#38BDF8" }}>{fmtCompact(o.obv?.[idx])}</span>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
