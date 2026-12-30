/**
 * TradingView-style Position Risk/Reward Box + Structural Supply/Support Zones.
 *
 * Replaces parabolic dashed forecast curves with clean translucent Risk/Reward
 * rectangles anchored strictly to the right of the latest candlestick, gold
 * dashed target extensions, and de-overlapped callout labels — driven solely by
 * verified backend levels (`tradePlan`, `canonicalLevels`, `structure`, and
 * optional `forecast` 20D range fallback).
 */

import type { IChartApi, ISeriesApi, Logical } from "lightweight-charts";
import { deoverlapYPositions } from "../chartDrawings";
import type {
  PriceLevelsPayload,
  ScenarioKey,
  StockPayload,
  StructurePayload,
  TradePlan,
} from "../../types";

export interface TargetLine {
  label: string;
  price: number;
  startIdx: number;
  color: string;
  isPrimary?: boolean;
}

export interface ComputedSetupBox {
  direction: "bullish" | "bearish";
  entryPrice: number;
  stopPrice: number;
  tp1: number;
  tp2: number | null;
  tp3: number | null;
  entryLabel: string;
  stopLabel: string;
  tp1Label: string;
  targets: TargetLine[];
  isConditional: boolean;
}

function fmtPrice(v: number): string {
  return `$${v.toFixed(2)}`;
}

function fmtShortDate(iso: string | undefined): string {
  if (!iso || iso.length < 10) return "";
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const m = parseInt(iso.slice(5, 7), 10);
  const d = parseInt(iso.slice(8, 10), 10);
  if (!m || !d || m < 1 || m > 12) return "";
  return `${months[m - 1]} ${d}`;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function findSwingMatch(
  structure: StructurePayload | null | undefined,
  targetPrice: number,
  kind: "high" | "low",
  lastIdx: number
): { idx: number; dateLabel: string } {
  const fallbackIdx = Math.max(0, lastIdx - 32);
  if (!structure?.swings?.length) return { idx: fallbackIdx, dateLabel: "" };
  let best: { idx: number; dateLabel: string; dist: number } | null = null;
  for (const sw of structure.swings) {
    if (sw.kind !== kind) continue;
    const dist = Math.abs(sw.price - targetPrice) / Math.max(1e-6, targetPrice);
    if (dist <= 0.025 && (!best || dist < best.dist)) {
      best = { idx: sw.idx, dateLabel: fmtShortDate(sw.date), dist };
    }
  }
  return best ? { idx: best.idx, dateLabel: best.dateLabel } : { idx: fallbackIdx, dateLabel: "" };
}

function matchDateIdx(dates: string[], targetDate: string | undefined, fallback: number): number {
  if (!targetDate || !dates.length) return fallback;
  const prefix = targetDate.slice(0, 10);
  const exact = dates.findIndex((d) => d.slice(0, 10) === prefix);
  if (exact >= 0) return exact;
  // Find first bar on or after start_date
  const after = dates.findIndex((d) => d.slice(0, 10) >= prefix);
  return after >= 0 ? after : fallback;
}

export function computeSetupBoxLevels(args: {
  dates: string[];
  ema50Last?: number | null;
  tradePlan: TradePlan | null;
  structure?: StructurePayload | null;
  canonicalLevels?: PriceLevelsPayload | null;
  forecast?: StockPayload["forecast"] | null;
  activeScenario: ScenarioKey | null;
}): ComputedSetupBox | null {
  const { dates, ema50Last, tradePlan, structure, canonicalLevels, forecast, activeScenario } = args;
  if (!dates.length) return null;
  const lastIdx = dates.length - 1;
  const curPrice = canonicalLevels?.current_price ?? tradePlan?.current_price ?? null;
  const isBearish =
    activeScenario === "bearish" ||
    (!activeScenario && Boolean(tradePlan?.has_valid_setup && tradePlan.direction.toLowerCase() === "short"));

  const fc20 = forecast?.horizon_summaries?.["20"];

  if (isBearish) {
    const entryPrice =
      canonicalLevels?.immediate_support ??
      (tradePlan?.has_valid_setup ? tradePlan.entry_zone.mid : curPrice);
    const stopPrice =
      canonicalLevels?.immediate_resistance ??
      tradePlan?.stop_loss ??
      (entryPrice ? Number((entryPrice * 1.05).toFixed(2)) : null);
    if (!entryPrice || !stopPrice || stopPrice <= entryPrice) return null;

    let tp1: number | null =
      canonicalLevels?.major_support && canonicalLevels.major_support < entryPrice * 0.995
        ? canonicalLevels.major_support
        : canonicalLevels?.second_support && canonicalLevels.second_support < entryPrice * 0.995
        ? canonicalLevels.second_support
        : fc20?.predicted_low && fc20.predicted_low < entryPrice * 0.995
        ? fc20.predicted_low
        : null;
    let tp1Source = tp1 && tp1 === fc20?.predicted_low ? "20D lower" : "TP1";

    if (!tp1) {
      // Honest risk-multiple reference fallback only when no lower support exists
      const risk = stopPrice - entryPrice;
      tp1 = Number(Math.max(0.01, entryPrice - risk).toFixed(2));
      tp1Source = "1R target";
    }

    const tp2 =
      canonicalLevels?.second_support && canonicalLevels.second_support < tp1 * 0.985
        ? canonicalLevels.second_support
        : null;

    const targets: TargetLine[] = [];
    if (tp2) {
      const m = findSwingMatch(structure, tp2, "low", lastIdx);
      const extra = m.dateLabel ? `, ${m.dateLabel} low` : "";
      targets.push({ label: `TP2 ${fmtPrice(tp2)}${extra}`, price: tp2, startIdx: m.idx, color: "#F0B90B" });
    }

    return {
      direction: "bearish",
      entryPrice,
      stopPrice,
      tp1,
      tp2,
      tp3: null,
      entryLabel: tradePlan?.has_valid_setup
        ? `Short entry ${fmtPrice(entryPrice)}`
        : `Entry: daily close below ${fmtPrice(entryPrice)}`,
      stopLabel: `Invalidation: close above ${fmtPrice(stopPrice)}`,
      tp1Label: `${tp1Source} ${fmtPrice(tp1)}`,
      targets,
      isConditional: !tradePlan?.has_valid_setup,
    };
  }

  // Bullish setup box (default or activeScenario === "bullish")
  const entryPrice = tradePlan?.has_valid_setup
    ? tradePlan.entry_zone.mid
    : canonicalLevels?.immediate_resistance ?? tradePlan?.entry_zone?.low ?? curPrice;
  const rawStop =
    tradePlan?.stop_loss && entryPrice && tradePlan.stop_loss < entryPrice * 0.995
      ? tradePlan.stop_loss
      : canonicalLevels?.immediate_support && entryPrice && canonicalLevels.immediate_support < entryPrice * 0.995
      ? canonicalLevels.immediate_support
      : canonicalLevels?.major_support && entryPrice && canonicalLevels.major_support < entryPrice * 0.995
      ? canonicalLevels.major_support
      : null;

  if (!entryPrice || !rawStop || rawStop >= entryPrice) return null;
  const stopPrice = rawStop;

  let tp1: number;
  let tp1Label = "";
  const fc20High = fc20?.predicted_high ?? null;
  if (tradePlan?.take_profit_1 && tradePlan.take_profit_1 > entryPrice * 1.005) {
    tp1 = tradePlan.take_profit_1;
    tp1Label =
      tradePlan.has_valid_setup && tradePlan.rr_ratios?.tp1
        ? `TP1 ${fmtPrice(tp1)} (${tradePlan.rr_ratios.tp1.toFixed(1)}R)`
        : `TP1 ${fmtPrice(tp1)}`;
  } else if (canonicalLevels?.major_resistance && canonicalLevels.major_resistance > entryPrice * 1.005) {
    tp1 = canonicalLevels.major_resistance;
    tp1Label = `TP1 ${fmtPrice(tp1)}`;
  } else if (fc20High !== null && fc20High > entryPrice * 1.005) {
    tp1 = fc20High;
    tp1Label = `20D upper ${fmtPrice(tp1)}`;
  } else {
    const risk = entryPrice - stopPrice;
    tp1 = Number((entryPrice + risk * 1.5).toFixed(2));
    tp1Label = `TP1 ${fmtPrice(tp1)}`;
  }

  let tp2: number | null = null;
  if (tradePlan?.take_profit_2 && tradePlan.take_profit_2 > tp1 * 1.01) {
    tp2 = tradePlan.take_profit_2;
  } else if (canonicalLevels?.second_resistance && canonicalLevels.second_resistance > tp1 * 1.01) {
    tp2 = canonicalLevels.second_resistance;
  }

  let tp3: number | null = null;
  if (tradePlan?.take_profit_3 && tp2 && tradePlan.take_profit_3 > tp2 * 1.01) {
    tp3 = tradePlan.take_profit_3;
  }

  const targets: TargetLine[] = [];
  if (tp2) {
    const m = findSwingMatch(structure, tp2, "high", lastIdx);
    const notes: string[] = [];
    if (m.dateLabel) notes.push(`${m.dateLabel} high`);
    if (ema50Last && Math.abs(ema50Last - tp2) / tp2 <= 0.018) notes.push("EMA 50");
    targets.push({
      label: `TP2 ${fmtPrice(tp2)}${notes.length ? `, ${notes.join(" + ")}` : ""}`,
      price: tp2,
      startIdx: m.idx,
      color: "#F0B90B",
    });
  }
  if (tp3) {
    const m = findSwingMatch(structure, tp3, "high", lastIdx);
    const notes: string[] = [];
    if (m.dateLabel) notes.push(`${m.dateLabel} high`);
    if (ema50Last && Math.abs(ema50Last - tp3) / tp3 <= 0.018) notes.push("EMA 50");
    targets.push({
      label: `TP3 ${fmtPrice(tp3)}${notes.length ? `, ${notes.join(" + ")}` : ""}`,
      price: tp3,
      startIdx: m.idx,
      color: "#F0B90B",
    });
  }

  const entryLabel = tradePlan?.has_valid_setup
    ? `Entry ${fmtPrice(tradePlan.entry_zone.low)}–${fmtPrice(tradePlan.entry_zone.high)}`
    : `Entry: daily close above ${fmtPrice(entryPrice)}`;

  return {
    direction: "bullish",
    entryPrice,
    stopPrice,
    tp1,
    tp2,
    tp3,
    entryLabel,
    stopLabel: `Invalidation: close below ${fmtPrice(stopPrice)}`,
    tp1Label,
    targets,
    isConditional: !tradePlan?.has_valid_setup,
  };
}

interface Props {
  chart: IChartApi | null;
  candleSeries: ISeriesApi<"Candlestick"> | null;
  width: number;
  height: number;
  isDark: boolean;
  dates: string[];
  ema50Last?: number | null;
  tradePlan: TradePlan | null;
  structure?: StructurePayload | null;
  canonicalLevels?: PriceLevelsPayload | null;
  forecast?: StockPayload["forecast"] | null;
  showBox: boolean;
  showZones: boolean;
  activeScenario: ScenarioKey | null;
  overlayTick: number;
}

export function SetupBoxLayer({
  chart,
  candleSeries,
  width,
  height,
  isDark,
  dates,
  ema50Last,
  tradePlan,
  structure,
  canonicalLevels,
  forecast,
  showBox,
  showZones,
  activeScenario,
}: Props) {
  if (!chart || !candleSeries || width < 80 || height < 80 || !dates.length) return null;
  const wantBox = showBox || activeScenario === "bullish" || activeScenario === "bearish";
  if (!wantBox && !showZones) return null;

  const ts = chart.timeScale();
  const cs = candleSeries;
  const lastIdx = dates.length - 1;

  const toX = (idx: number): number | null => {
    const c = ts.logicalToCoordinate(idx as Logical);
    return c !== null && Number.isFinite(c) ? c : null;
  };
  const toY = (price: number): number | null => {
    const c = cs.priceToCoordinate(price);
    return c !== null && Number.isFinite(c) ? c : null;
  };

  // Compute exact pixel X coordinates anchored to real integer bars (lastIdx, lastIdx - 1)
  // so future box geometry never collapses to x=0/null in lightweight-charts v5.
  const xLast = toX(lastIdx);
  const xPrev = lastIdx > 0 ? toX(lastIdx - 1) : null;
  const xPrev5 = lastIdx > 5 ? toX(lastIdx - 5) : null;
  const barStep =
    xLast !== null && xPrev5 !== null && xLast > xPrev5
      ? (xLast - xPrev5) / 5
      : xLast !== null && xPrev !== null && xLast > xPrev
      ? xLast - xPrev
      : Math.max(4, width / 90);

  const boxSpanBars = width < 560 ? 5.5 : width < 960 ? 7.5 : 9.5;
  const anchorRight = xLast !== null ? xLast : width * 0.6;
  const xLeft = clamp(anchorRight + barStep * 1.4, 24, Math.max(24, width - 58));
  const xRight = clamp(xLeft + barStep * boxSpanBars, xLeft + 44, width - 8);
  const boxW = Math.max(40, xRight - xLeft);
  const hasRightLabelRoom = width >= 620 && width - xRight >= 150;

  const cGold = isDark ? "#F0B90B" : "#B45309";
  const cEntryInk = isDark ? "#EDEDED" : "#252525";
  const cStopInk = isDark ? "#F07878" : "#C64040";
  const cSupplyStroke = isDark ? "rgba(240, 120, 120, 0.55)" : "rgba(198, 64, 64, 0.55)";
  const cSupplyFill = isDark ? "rgba(198, 64, 64, 0.14)" : "rgba(198, 64, 64, 0.09)";
  const cSupplyText = isDark ? "#F3B0B0" : "#991B1B";
  const cDemandStroke = isDark ? "rgba(45, 212, 191, 0.50)" : "rgba(15, 118, 110, 0.48)";
  const cDemandFill = isDark ? "rgba(20, 160, 133, 0.12)" : "rgba(22, 128, 90, 0.08)";
  const cDemandText = isDark ? "#5EEAD4" : "#0F766E";
  const rewardFill = isDark ? "rgba(16, 158, 112, 0.17)" : "rgba(22, 128, 90, 0.12)";
  const rewardBorder = isDark ? "rgba(45, 212, 191, 0.28)" : "rgba(22, 128, 90, 0.30)";
  const riskFill = isDark ? "rgba(198, 64, 64, 0.20)" : "rgba(198, 64, 64, 0.12)";
  const riskBorder = isDark ? "rgba(240, 120, 120, 0.32)" : "rgba(198, 64, 64, 0.32)";

  // 1. Structural Supply & Support Zones
  const renderZones = () => {
    if (!showZones || !structure) return null;
    const supplies = (structure?.supply_zones || []).slice(0, 2);
    const demands = (structure?.demand_zones || []).slice(0, 2);
    const zoneRight = wantBox ? xRight : clamp(anchorRight + barStep * 3, 24, width - 8);

    const drawZone = (
      z: { start_date: string; bottom: number; top: number },
      kind: "supply" | "demand",
      idxKey: number
    ) => {
      const yTop = toY(z.top);
      const yBot = toY(z.bottom);
      if (yTop === null || yBot === null) return null;
      const top = Math.min(yTop, yBot);
      const bot = Math.max(yTop, yBot);
      if (bot < -20 || top > height + 20) return null;

      const sIdx = matchDateIdx(dates, z.start_date, Math.max(0, lastIdx - 30));
      const rawStart = toX(sIdx);
      const zLeft = clamp(rawStart ?? 0, 0, Math.max(0, zoneRight - 24));
      const zWidth = Math.max(24, zoneRight - zLeft);
      const zHeight = Math.max(4, bot - top);
      const isSupply = kind === "supply";
      const label = `${isSupply ? "Supply" : "Support"} ${fmtPrice(z.bottom)}–${fmtPrice(z.top)}`;
      const inside = zHeight >= 18;
      const textY = inside ? top + zHeight / 2 + 3.5 : bot + 13;

      return (
        <g key={`sz-${kind}-${idxKey}`}>
          <rect
            x={zLeft}
            y={clamp(top, 0, height)}
            width={zWidth}
            height={Math.min(zHeight, height)}
            fill={isSupply ? cSupplyFill : cDemandFill}
            stroke={isSupply ? cSupplyStroke : cDemandStroke}
            strokeWidth={1}
          />
          {zWidth > 95 && (
            <text
              x={clamp(zLeft + zWidth - 10, 60, width - 10)}
              y={clamp(textY, 16, height - 6)}
              textAnchor="end"
              fontSize={10}
              fontWeight={600}
              fill={isSupply ? cSupplyText : cDemandText}
              fontFamily="Inter, system-ui, sans-serif"
            >
              {label}
            </text>
          )}
        </g>
      );
    };

    return (
      <g className="tv-struct-zones">
        {supplies.map((z, i) => drawZone(z, "supply", i))}
        {demands.map((z, i) => drawZone(z, "demand", i))}
      </g>
    );
  };

  // 2. TradingView-style Position Risk / Reward Box + Gold Dashed Targets
  const renderBox = () => {
    if (!wantBox) return null;
    const model = computeSetupBoxLevels({
      dates,
      ema50Last,
      tradePlan,
      structure,
      canonicalLevels,
      forecast,
      activeScenario,
    });
    if (!model) return null;

    const yEntryRaw = toY(model.entryPrice);
    const yStopRaw = toY(model.stopPrice);
    const yTp1Raw = toY(model.tp1);
    if (yEntryRaw === null || yStopRaw === null || yTp1Raw === null) return null;

    const yEntry = clamp(yEntryRaw, 10, height - 10);
    const yStop = clamp(yStopRaw, 6, height - 6);
    const yTp1 = clamp(yTp1Raw, 6, height - 6);

    // Extend Reward box to TP2 if TP2 sits cleanly inside the visible vertical range
    const tp2Raw = model.tp2 !== null ? toY(model.tp2) : null;
    const tp2OnScreen = tp2Raw !== null && tp2Raw >= 12 && tp2Raw <= height - 12;
    const yRewardEdge = tp2OnScreen ? tp2Raw! : yTp1;
    const tp2OffScreenNote =
      model.tp2 !== null && !tp2OnScreen
        ? `${model.direction === "bullish" ? "↑" : "↓"} TP2 ${fmtPrice(model.tp2)}`
        : null;

    const rewTop = Math.min(yEntry, yRewardEdge);
    const rewH = Math.max(4, Math.abs(yRewardEdge - yEntry));
    const riskTop = Math.min(yEntry, yStop);
    const riskH = Math.max(4, Math.abs(yStop - yEntry));

    // De-overlapped right-side callouts (desktop/tablet) OR compact inside-box labels (mobile)
    const calloutItems = [
      {
        id: "tp1",
        y: yTp1,
        text: hasRightLabelRoom
          ? `${model.tp1Label}${tp2OffScreenNote ? ` · ${tp2OffScreenNote}` : ""}`
          : model.tp1Label.replace(/\s*\(.*\)/, ""),
        color: cGold,
      },
      {
        id: "entry",
        y: yEntry,
        text: hasRightLabelRoom ? model.entryLabel : `Entry ${fmtPrice(model.entryPrice)}`,
        color: cEntryInk,
      },
      {
        id: "stop",
        y: yStop,
        text: hasRightLabelRoom ? model.stopLabel : `Inv ${fmtPrice(model.stopPrice)}`,
        color: cStopInk,
      },
    ];
    const placedY = deoverlapYPositions(calloutItems, hasRightLabelRoom ? 20 : 15, 16, height - 12);

    return (
      <g className="tv-setup-box">
        {/* Gold dashed target extension lines (TP2 / TP3) */}
        {model.targets.map((t, ti) => {
          const yt = toY(t.price);
          if (yt === null || yt < 10 || yt > height - 10) return null;
          const xStart = clamp(toX(t.startIdx) ?? 0, 0, Math.max(0, xRight - 40));
          return (
            <g key={`tgt-${ti}`}>
              <line
                x1={xStart}
                x2={xRight}
                y1={yt}
                y2={yt}
                stroke={cGold}
                strokeWidth={1.3}
                strokeDasharray="6 5"
                strokeOpacity={0.9}
              />
              {width >= 480 && (
                <text
                  x={Math.max(8, xLeft - 8)}
                  y={yt - 6}
                  textAnchor="end"
                  fontSize={10.5}
                  fontWeight={600}
                  fill={cGold}
                  fontFamily="Inter, system-ui, sans-serif"
                >
                  {t.label}
                </text>
              )}
            </g>
          );
        })}

        {/* Green Reward Rectangle */}
        <rect
          x={xLeft}
          y={rewTop}
          width={boxW}
          height={rewH}
          fill={rewardFill}
          stroke={rewardBorder}
          strokeWidth={1}
        />

        {/* Red Risk Rectangle */}
        <rect
          x={xLeft}
          y={riskTop}
          width={boxW}
          height={riskH}
          fill={riskFill}
          stroke={riskBorder}
          strokeWidth={1}
        />

        {/* Crisp horizontal Entry divider */}
        <line
          x1={xLeft}
          x2={xRight}
          y1={yEntry}
          y2={yEntry}
          stroke={isDark ? "rgba(237, 237, 237, 0.58)" : "rgba(37, 37, 37, 0.50)"}
          strokeWidth={1.25}
        />

        {/* Callout labels (right of box on wide screens, compact inside box on mobile) */}
        {calloutItems.map((c) => {
          const ly = placedY.get(c.id) ?? c.y;
          if (hasRightLabelRoom) {
            return (
              <text
                key={c.id}
                x={xRight + 10}
                y={ly + 3.5}
                fontSize={11}
                fontWeight={600}
                fill={c.color}
                fontFamily="Inter, system-ui, sans-serif"
              >
                {c.text}
              </text>
            );
          }
          return (
            <text
              key={c.id}
              x={xLeft + 5}
              y={ly + 3.5}
              fontSize={9.5}
              fontWeight={600}
              fill={c.color}
              fontFamily="Inter, system-ui, sans-serif"
            >
              {c.text}
            </text>
          );
        })}
      </g>
    );
  };

  return (
    <g className="tv-setup-box-layer" style={{ pointerEvents: "none" }}>
      {renderZones()}
      {renderBox()}
    </g>
  );
}
