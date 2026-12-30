/**
 * Drawing tools & Fibonacci retracement helpers for the TradingView-style
 * lightweight-charts overlay layer. Coordinates are stored in chart data space
 * (logical bar index + price) so drawings stay locked during pan, zoom, and resize.
 */

export type DrawingTool = "cursor" | "trendline" | "hline" | "ray" | "fib" | "measure";

export interface ChartPoint {
  logical: number;
  price: number;
}

export interface ChartDrawing {
  id: string;
  type: Exclude<DrawingTool, "cursor">;
  p1: ChartPoint;
  p2?: ChartPoint;
  color?: string;
  label?: string;
}

export interface AutoDrawPrefs {
  trendlines: boolean;
  srLines: boolean;
  fib: boolean;
  measure: boolean;
}

export const DEFAULT_AUTO_DRAW_PREFS: AutoDrawPrefs = {
  trendlines: false,
  srLines: false,
  fib: false,
  measure: false,
};

export interface FibLevelDef {
  ratio: number;
  label: string;
  color: string;
  fill?: string;
}

// Standard TradingView Fibonacci Retracement palette
export const FIB_LEVELS: FibLevelDef[] = [
  { ratio: 0, label: "0", color: "#787B86" },
  { ratio: 0.236, label: "0.236", color: "#F44336", fill: "rgba(244, 67, 54, 0.07)" },
  { ratio: 0.382, label: "0.382", color: "#FF9800", fill: "rgba(255, 152, 0, 0.07)" },
  { ratio: 0.5, label: "0.5", color: "#4CAF50", fill: "rgba(76, 175, 80, 0.08)" },
  { ratio: 0.618, label: "0.618", color: "#2196F3", fill: "rgba(33, 150, 243, 0.09)" },
  { ratio: 0.786, label: "0.786", color: "#00BCD4", fill: "rgba(0, 188, 212, 0.08)" },
  { ratio: 1, label: "1", color: "#787B86", fill: "rgba(120, 123, 134, 0.06)" },
];

const STORAGE_PREFIX = "stock-analyst-drawings-v1:";
const AUTO_PREFS_KEY = "stock-analyst-auto-draw-v1";

export function loadDrawings(chartKey: string): ChartDrawing[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_PREFIX + chartKey);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveDrawings(chartKey: string, drawings: ChartDrawing[]): void {
  try {
    if (drawings.length === 0) {
      window.localStorage.removeItem(STORAGE_PREFIX + chartKey);
    } else {
      window.localStorage.setItem(STORAGE_PREFIX + chartKey, JSON.stringify(drawings));
    }
  } catch {
    /* ignore storage quota issues */
  }
}

export function loadAutoDrawPrefs(): AutoDrawPrefs {
  try {
    const raw = window.localStorage.getItem(AUTO_PREFS_KEY);
    if (!raw) return { ...DEFAULT_AUTO_DRAW_PREFS };
    const p = JSON.parse(raw);
    return {
      trendlines: Boolean(p?.trendlines),
      srLines: Boolean(p?.srLines),
      fib: Boolean(p?.fib),
      measure: Boolean(p?.measure),
    };
  } catch {
    return { ...DEFAULT_AUTO_DRAW_PREFS };
  }
}

export function saveAutoDrawPrefs(prefs: AutoDrawPrefs): void {
  try {
    window.localStorage.setItem(AUTO_PREFS_KEY, JSON.stringify(prefs));
  } catch {
    /* ignore storage quota issues */
  }
}

interface Pivot {
  idx: number;
  price: number;
}

function getVisibleBounds(len: number, fromIdx: number, toIdx: number): { start: number; end: number } | null {
  const start = Math.max(0, Math.floor(fromIdx));
  const end = Math.min(len - 1, Math.ceil(toIdx));
  if (end - start < 6) return null;
  return { start, end };
}

export function findVisiblePivots(
  highs: (number | null)[],
  lows: (number | null)[],
  fromIdx: number,
  toIdx: number
): { pivotHighs: Pivot[]; pivotLows: Pivot[]; minLow: number; maxHigh: number; start: number; end: number } {
  const bounds = getVisibleBounds(Math.min(highs.length, lows.length), fromIdx, toIdx);
  if (!bounds) {
    return { pivotHighs: [], pivotLows: [], minLow: 0, maxHigh: 0, start: 0, end: 0 };
  }
  const { start, end } = bounds;
  const count = end - start + 1;
  const w = count < 40 ? 2 : count <= 100 ? 3 : 4;

  let minLow = Infinity;
  let maxHigh = -Infinity;
  for (let i = start; i <= end; i++) {
    const h = highs[i];
    const l = lows[i];
    if (h !== null && h !== undefined && Number.isFinite(h) && h > maxHigh) maxHigh = h;
    if (l !== null && l !== undefined && Number.isFinite(l) && l < minLow) minLow = l;
  }

  const pivotHighs: Pivot[] = [];
  const pivotLows: Pivot[] = [];

  for (let i = start + w; i <= end - w; i++) {
    const h = highs[i];
    const l = lows[i];
    if (h !== null && h !== undefined && Number.isFinite(h)) {
      let isHigh = true;
      let strictlyGreater = false;
      for (let j = i - w; j <= i + w; j++) {
        if (j === i) continue;
        const nj = highs[j];
        if (nj === null || nj === undefined || !Number.isFinite(nj)) continue;
        if (nj > h) {
          isHigh = false;
          break;
        }
        if (h > nj) strictlyGreater = true;
      }
      if (isHigh && strictlyGreater) pivotHighs.push({ idx: i, price: h });
    }
    if (l !== null && l !== undefined && Number.isFinite(l)) {
      let isLow = true;
      let strictlyLess = false;
      for (let j = i - w; j <= i + w; j++) {
        if (j === i) continue;
        const nj = lows[j];
        if (nj === null || nj === undefined || !Number.isFinite(nj)) continue;
        if (nj < l) {
          isLow = false;
          break;
        }
        if (l < nj) strictlyLess = true;
      }
      if (isLow && strictlyLess) pivotLows.push({ idx: i, price: l });
    }
  }

  return {
    pivotHighs,
    pivotLows,
    minLow: Number.isFinite(minLow) ? minLow : 0,
    maxHigh: Number.isFinite(maxHigh) ? maxHigh : 0,
    start,
    end,
  };
}

/**
 * Detect dominant upper resistance & lower support trendlines projected across
 * the visible range using pivot pairs that minimize candle violations.
 */
export function computeVisibleAutoTrendlines(
  highs: (number | null)[],
  lows: (number | null)[],
  fromIdx: number,
  toIdx: number
): ChartDrawing[] {
  const { pivotHighs, pivotLows, minLow, maxHigh, start, end } = findVisiblePivots(highs, lows, fromIdx, toIdx);
  if (end - start < 10 || maxHigh <= minLow) return [];

  const priceRange = maxHigh - minLow;
  const out: ChartDrawing[] = [];
  const earlyCut = start + (end - start) * 0.72;
  const clampLo = minLow * 0.75;
  const clampHi = maxHigh * 1.25;

  // Resistance Trendline (swing highs)
  if (pivotHighs.length >= 2) {
    let bestScore = Infinity;
    let bestPair: { a: Pivot; endPrice: number } | null = null;
    for (let i = 0; i < pivotHighs.length - 1; i++) {
      const a = pivotHighs[i];
      if (a.idx > earlyCut) continue;
      for (let j = i + 1; j < pivotHighs.length; j++) {
        const b = pivotHighs[j];
        if (b.idx - a.idx < 5) continue;
        const slope = (b.price - a.price) / (b.idx - a.idx);
        const endPrice = a.price + slope * (end - a.idx);
        if (endPrice < clampLo || endPrice > clampHi) continue;

        let violations = 0;
        let distSum = 0;
        let checked = 0;
        for (let k = a.idx; k <= end; k++) {
          const hk = highs[k];
          if (hk === null || hk === undefined || !Number.isFinite(hk)) continue;
          const lineY = a.price + slope * (k - a.idx);
          const diff = hk - lineY;
          if (diff > priceRange * 0.015) violations += 1;
          distSum += Math.abs(diff) / priceRange;
          checked += 1;
        }
        const spanBonus = ((b.idx - a.idx) / (end - start)) * 0.4;
        const score = violations * 2.2 + (checked > 0 ? distSum / checked : 1) - spanBonus;
        if (score < bestScore) {
          bestScore = score;
          bestPair = { a, endPrice };
        }
      }
    }
    if (bestPair) {
      out.push({
        id: "__auto_tl_res__",
        type: "trendline",
        p1: { logical: bestPair.a.idx, price: Number(bestPair.a.price.toFixed(2)) },
        p2: { logical: end, price: Number(bestPair.endPrice.toFixed(2)) },
        color: "#F6465D",
        label: "Res TL",
      });
    }
  }

  // Support Trendline (swing lows)
  if (pivotLows.length >= 2) {
    let bestScore = Infinity;
    let bestPair: { a: Pivot; endPrice: number } | null = null;
    for (let i = 0; i < pivotLows.length - 1; i++) {
      const a = pivotLows[i];
      if (a.idx > earlyCut) continue;
      for (let j = i + 1; j < pivotLows.length; j++) {
        const b = pivotLows[j];
        if (b.idx - a.idx < 5) continue;
        const slope = (b.price - a.price) / (b.idx - a.idx);
        const endPrice = a.price + slope * (end - a.idx);
        if (endPrice < clampLo || endPrice > clampHi) continue;

        let violations = 0;
        let distSum = 0;
        let checked = 0;
        for (let k = a.idx; k <= end; k++) {
          const lk = lows[k];
          if (lk === null || lk === undefined || !Number.isFinite(lk)) continue;
          const lineY = a.price + slope * (k - a.idx);
          const diff = lineY - lk;
          if (diff > priceRange * 0.015) violations += 1;
          distSum += Math.abs(diff) / priceRange;
          checked += 1;
        }
        const spanBonus = ((b.idx - a.idx) / (end - start)) * 0.4;
        const score = violations * 2.2 + (checked > 0 ? distSum / checked : 1) - spanBonus;
        if (score < bestScore) {
          bestScore = score;
          bestPair = { a, endPrice };
        }
      }
    }
    if (bestPair) {
      out.push({
        id: "__auto_tl_sup__",
        type: "trendline",
        p1: { logical: bestPair.a.idx, price: Number(bestPair.a.price.toFixed(2)) },
        p2: { logical: end, price: Number(bestPair.endPrice.toFixed(2)) },
        color: "#0ECB81",
        label: "Sup TL",
      });
    }
  }

  return out;
}

/**
 * Cluster visible pivot highs/lows within a 1.6% price band to detect up to
 * 2 Resistance horizontal lines (R1/R2) above close and 2 Support lines (S1/S2) below.
 */
export function computeVisibleAutoSR(
  highs: (number | null)[],
  lows: (number | null)[],
  closes: (number | null)[],
  fromIdx: number,
  toIdx: number
): ChartDrawing[] {
  const { pivotHighs, pivotLows, start, end } = findVisiblePivots(highs, lows, fromIdx, toIdx);
  if (end - start < 8) return [];
  const lastClose = closes[end] ?? closes[closes.length - 1];
  if (lastClose === null || lastClose === undefined || !Number.isFinite(lastClose)) return [];

  const allPivots = [...pivotHighs, ...pivotLows].sort((a, b) => a.price - b.price);
  if (allPivots.length === 0) return [];

  interface Cluster {
    prices: number[];
    latestIdx: number;
    avg: number;
    score: number;
  }

  const clusters: Cluster[] = [];
  const tolPct = 0.016;
  for (const pv of allPivots) {
    const match = clusters.find((c) => Math.abs(pv.price - c.avg) / c.avg <= tolPct);
    if (match) {
      match.prices.push(pv.price);
      match.avg = match.prices.reduce((s, x) => s + x, 0) / match.prices.length;
      if (pv.idx > match.latestIdx) match.latestIdx = pv.idx;
    } else {
      clusters.push({ prices: [pv.price], latestIdx: pv.idx, avg: pv.price, score: 0 });
    }
  }

  const span = Math.max(1, end - start);
  for (const c of clusters) {
    const recency = (c.latestIdx - start) / span;
    c.score = c.prices.length * 1.5 + recency;
  }

  const resistances = clusters
    .filter((c) => c.avg > lastClose * 1.003)
    .sort((a, b) => b.score - a.score)
    .slice(0, 2)
    .sort((a, b) => a.avg - b.avg);

  const supports = clusters
    .filter((c) => c.avg < lastClose * 0.997)
    .sort((a, b) => b.score - a.score)
    .slice(0, 2)
    .sort((a, b) => b.avg - a.avg);

  const out: ChartDrawing[] = [];
  resistances.forEach((c, i) => {
    out.push({
      id: `__auto_sr_r${i + 1}__`,
      type: "hline",
      p1: { logical: c.latestIdx, price: Number(c.avg.toFixed(2)) },
      color: "#F6465D",
      label: `R${i + 1}`,
    });
  });
  supports.forEach((c, i) => {
    out.push({
      id: `__auto_sr_s${i + 1}__`,
      type: "hline",
      p1: { logical: c.latestIdx, price: Number(c.avg.toFixed(2)) },
      color: "#0ECB81",
      label: `S${i + 1}`,
    });
  });
  return out;
}

/**
 * Compute Auto-Fibonacci anchor points from the visible swing high & swing low.
 * Chronological order is preserved (p1 is earlier bar, p2 is later bar).
 */
export function computeVisibleAutoFib(
  highs: (number | null)[],
  lows: (number | null)[],
  fromIdx: number,
  toIdx: number
): { p1: ChartPoint; p2: ChartPoint } | null {
  const start = Math.max(0, Math.floor(fromIdx));
  const end = Math.min(highs.length - 1, Math.ceil(toIdx));
  if (end - start < 5) return null;

  let hiIdx = -1;
  let hiVal = -Infinity;
  let loIdx = -1;
  let loVal = Infinity;
  for (let i = start; i <= end; i++) {
    const h = highs[i];
    const l = lows[i];
    if (h !== null && h !== undefined && Number.isFinite(h) && h > hiVal) {
      hiVal = h;
      hiIdx = i;
    }
    if (l !== null && l !== undefined && Number.isFinite(l) && l < loVal) {
      loVal = l;
      loIdx = i;
    }
  }
  if (hiIdx < 0 || loIdx < 0 || hiIdx === loIdx || hiVal <= loVal) return null;

  if (loIdx < hiIdx) {
    return {
      p1: { logical: loIdx, price: loVal },
      p2: { logical: hiIdx, price: hiVal },
    };
  }
  return {
    p1: { logical: hiIdx, price: hiVal },
    p2: { logical: loIdx, price: loVal },
  };
}

/**
 * Auto Swing Measure box spanning the dominant visible swing impulse.
 */
export function computeVisibleAutoMeasure(
  highs: (number | null)[],
  lows: (number | null)[],
  fromIdx: number,
  toIdx: number
): ChartDrawing | null {
  const impulse = computeVisibleAutoFib(highs, lows, fromIdx, toIdx);
  if (!impulse) return null;
  return {
    id: "__auto_measure__",
    type: "measure",
    p1: impulse.p1,
    p2: impulse.p2,
  };
}

/**
 * Resolve vertical overlaps among right-edge chart pill labels while preserving order.
 */
export function deoverlapYPositions<T extends { id: string; y: number }>(
  items: T[],
  minGap = 17,
  minY = 12,
  maxY = 600
): Map<string, number> {
  const sorted = [...items].sort((a, b) => a.y - b.y);
  const placed: { id: string; y: number }[] = [];
  for (const item of sorted) {
    let y = Math.max(minY, Math.min(maxY, item.y));
    if (placed.length > 0 && y - placed[placed.length - 1].y < minGap) {
      y = Math.min(maxY, placed[placed.length - 1].y + minGap);
    }
    placed.push({ id: item.id, y });
  }
  const out = new Map<string, number>();
  for (const p of placed) out.set(p.id, p.y);
  return out;
}
