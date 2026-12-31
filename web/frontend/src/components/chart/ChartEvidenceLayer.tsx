/**
 * Native coordinate-anchored SVG Evidence Overlay Layer.
 *
 * All coordinates resolve strictly through lightweight-charts' live
 * `logicalToCoordinate` / `priceToCoordinate` APIs on every zoom, pan & resize.
 * Clicking any chart annotation triggers reverse navigation back to the
 * matching explanation row below the chart.
 */

import type { IChartApi, ISeriesApi, Logical } from "lightweight-charts";
import { deoverlapYPositions } from "../chartDrawings";
import type { AnalysisEvidence, ScenarioKey, TradePlan } from "../../types";

interface Props {
  chart: IChartApi | null;
  candleSeries: ISeriesApi<"Candlestick"> | null;
  width: number;
  height: number;
  isDark: boolean;
  evidences: AnalysisEvidence[];
  hoveredId: string | null;
  lockedId: string | null;
  activeScenario: ScenarioKey | null;
  tradePlan: TradePlan | null;
  showPassiveAnchors: boolean;
  hidePassiveAnchors?: boolean;
  highs: (number | null)[];
  lows: (number | null)[];
  onSelectEvidence: (id: string) => void;
  overlayTick: number;
}

function fmtUsd(v: number): string {
  return `$${v.toFixed(2)}`;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

export function ChartEvidenceLayer({
  chart,
  candleSeries,
  width,
  height,
  isDark,
  evidences,
  hoveredId,
  lockedId,
  activeScenario,
  tradePlan,
  showPassiveAnchors,
  hidePassiveAnchors = false,
  highs,
  lows,
  onSelectEvidence,
}: Props) {
  if (!chart || !candleSeries || width < 80 || height < 80) return null;

  const ts = chart.timeScale();
  const cs = candleSeries;

  const toX = (idx: number): number | null => {
    const c = ts.logicalToCoordinate(idx as Logical);
    return c !== null && Number.isFinite(c) ? c : null;
  };
  const toY = (price: number): number | null => {
    const c = cs.priceToCoordinate(price);
    return c !== null && Number.isFinite(c) ? c : null;
  };

  const activeId = lockedId || hoveredId;
  const activeEv = activeId ? evidences.find((e) => e.id === activeId && e.chartAvailable) || null : null;
  const isLocked = Boolean(activeEv && activeEv.id === lockedId);

  const cAccent = isDark ? "#70A5F5" : "#2563EB";
  const cPos = isDark ? "#55BD91" : "#16805A";
  const cNeg = isDark ? "#F07878" : "#C64040";
  const cWarn = isDark ? "#DFB45D" : "#946200";
  const pillBg = isDark ? "#252525" : "#FFFFFF";
  const pillBorder = isDark ? "#404040" : "#D4D4D0";
  const pillText = isDark ? "#EDEDED" : "#252525";

  const rightSafeMargin = width < 560 ? 72 : 104;

  const renderPill = (
    x: number,
    y: number,
    text: string,
    accentColor: string,
    evId?: string,
    clickable = true
  ) => {
    const tw = Math.min(280, Math.max(66, text.length * 6.3 + 18));
    const px = clamp(x, 8, Math.max(8, width - tw - rightSafeMargin));
    const py = clamp(y, 26, Math.max(26, height - 22));
    return (
      <g
        style={{ pointerEvents: clickable && evId ? "all" : "none", cursor: clickable && evId ? "pointer" : "default" }}
        onClick={(e) => {
          if (clickable && evId) {
            e.stopPropagation();
            onSelectEvidence(evId);
          }
        }}
      >
        <rect
          x={px}
          y={py - 10}
          width={tw}
          height={20}
          rx={5}
          fill={pillBg}
          stroke={accentColor}
          strokeWidth={isLocked ? 1.3 : 1}
          fillOpacity={0.96}
        />
        <circle cx={px + 9} cy={py} r={2.6} fill={accentColor} />
        <text
          x={px + 16}
          y={py + 3.5}
          fontSize={10.5}
          fontWeight={500}
          fill={pillText}
          fontFamily="Inter, system-ui, sans-serif"
        >
          {text}
        </text>
      </g>
    );
  };

  // Scenario dashed overlay (hypothetical Neutral range only — Bullish/Bearish render as SetupBoxLayer!)
  const renderScenario = () => {
    if (activeScenario !== "neutral" || !tradePlan) return null;
    const cond = tradePlan.conditional_plan;
    const rng = cond?.neutral?.current_range || "";
    const parts = rng.match(/\$([\d.]+)/g);
    const lo = parts && parts[0] ? parseFloat(parts[0].replace("$", "")) : null;
    const hi = parts && parts[1] ? parseFloat(parts[1].replace("$", "")) : null;
    if (lo && hi) {
      const yHi = toY(hi);
      const yLo = toY(lo);
      if (yHi !== null && yLo !== null) {
        return (
          <g>
            <rect
              x={0}
              y={Math.min(yHi, yLo)}
              width={width}
              height={Math.max(4, Math.abs(yLo - yHi))}
              fill={cWarn}
              fillOpacity={0.07}
              stroke={cWarn}
              strokeWidth={1}
              strokeDasharray="5 4"
            />
            {renderPill(12, Math.min(yHi, yLo) - 12, `Range ${fmtUsd(lo)} – ${fmtUsd(hi)} (Conditional)`, cWarn, undefined, false)}
          </g>
        );
      }
    }
    return null;
  };

  // Active evidence overlay (hover preview OR click locked)
  const renderActive = () => {
    if (!activeEv) return null;
    const ref = activeEv.chartReferences;
    const op = isLocked ? 1 : 0.82;

    if (activeEv.category === "checklist" && ref.sessionLevels && ref.sessionLevels.length > 0) {
      const validLvls = ref.sessionLevels
        .map((lv) => ({ ...lv, y: toY(lv.price) }))
        .filter((lv) => lv.y !== null && Number.isFinite(lv.y!)) as {
          key: string;
          label: string;
          price: number;
          passed?: boolean;
          color?: string;
          y: number;
        }[];
      if (validLvls.length === 0) return null;
      const deoverlapped = deoverlapYPositions(
        validLvls.map((l) => ({ id: l.key, y: l.y - 11 })),
        22,
        24,
        Math.max(30, height - 24)
      );
      return (
        <g opacity={op}>
          {validLvls.map((lv, idx) => {
            const col = lv.color || (lv.passed ? cPos : cNeg);
            const pillY = deoverlapped.get(lv.key) ?? (lv.y - 11);
            return (
              <g key={lv.key}>
                <line
                  x1={0}
                  x2={width}
                  y1={lv.y}
                  y2={lv.y}
                  stroke={col}
                  strokeWidth={1.35}
                  strokeDasharray="5 3"
                />
                {renderPill(12 + (idx % 2) * 14, pillY, lv.label, col, activeEv.id)}
              </g>
            );
          })}
        </g>
      );
    }

    if (activeEv.category === "consolidation" || (ref.upperPrice !== undefined && ref.lowerPrice !== undefined)) {
      const yTop = ref.upperPrice !== undefined ? toY(ref.upperPrice) : null;
      const yBot = ref.lowerPrice !== undefined ? toY(ref.lowerPrice) : null;
      if (yTop === null || yBot === null) return null;
      const x1 = ref.startIdx !== undefined ? (toX(ref.startIdx) ?? 0) : 0;
      const x2 = ref.endIdx !== undefined ? (toX(ref.endIdx) ?? width) : width;
      const left = clamp(Math.min(x1, x2), 0, width);
      const right = clamp(Math.max(x1, x2), left + 12, width);
      const color = activeEv.source === "gemini" ? cAccent : cWarn;

      return (
        <g opacity={op}>
          <rect
            x={left}
            y={Math.min(yTop, yBot)}
            width={Math.max(8, right - left)}
            height={Math.max(4, Math.abs(yBot - yTop))}
            fill={color}
            fillOpacity={isDark ? 0.1 : 0.08}
            stroke={color}
            strokeWidth={isLocked ? 1.25 : 1}
            strokeDasharray={activeEv.source === "gemini" ? "5 4" : undefined}
          />
          <line x1={left} x2={width} y1={yTop} y2={yTop} stroke={cNeg} strokeWidth={1.1} strokeOpacity={0.7} />
          <line x1={left} x2={width} y1={yBot} y2={yBot} stroke={cPos} strokeWidth={1.1} strokeOpacity={0.7} />
          {(ref.candleIndices || []).map((ci) => {
            const cx = toX(ci);
            if (cx === null || cx < 0 || cx > width) return null;
            const hi = highs[ci];
            const lo = lows[ci];
            const nearTop = hi !== null && hi !== undefined && ref.upperPrice !== undefined && Math.abs(hi - ref.upperPrice) / ref.upperPrice < 0.02;
            const cy = nearTop && hi ? toY(hi) : lo ? toY(lo) : null;
            if (cy === null) return null;
            return (
              <circle
                key={`t-${ci}`}
                cx={cx}
                cy={cy}
                r={isLocked ? 4 : 3.2}
                fill={nearTop ? cNeg : cPos}
                stroke={pillBg}
                strokeWidth={1.2}
              />
            );
          })}
          {renderPill(left + 8, Math.min(yTop, yBot) - 12, ref.label || activeEv.title, color, activeEv.id)}
        </g>
      );
    }

    if (activeEv.category === "moving_average" || activeEv.category === "trend") {
      const swings = ref.swingPoints || [];
      const tl = ref.trendline;
      const p1 = tl ? { x: toX(tl.p1.idx), y: toY(tl.p1.price) } : null;
      const p2 = tl ? { x: toX(tl.p2.idx), y: toY(tl.p2.price) } : null;
      return (
        <g opacity={op}>
          {p1 && p2 && p1.x !== null && p1.y !== null && p2.x !== null && p2.y !== null && (
            <line
              x1={p1.x}
              y1={p1.y}
              x2={p2.x}
              y2={p2.y}
              stroke={cAccent}
              strokeWidth={1.6}
              strokeDasharray="4 3"
            />
          )}
          {swings.map((sw, i) => {
            const sx = toX(sw.idx);
            const sy = toY(sw.price);
            if (sx === null || sy === null || sx < 4 || sx > width - 8) return null;
            const col = sw.label === "HH" || sw.label === "HL" ? cPos : cNeg;
            return (
              <g key={`sw-${i}`}>
                <circle cx={sx} cy={sy} r={3.2} fill={col} stroke={pillBg} strokeWidth={1.1} />
                <text
                  x={sx}
                  y={sw.kind === "high" ? sy - 28 : sy + 32}
                  textAnchor="middle"
                  fontSize={9.5}
                  fontWeight={600}
                  fill={col}
                  fontFamily="Inter, system-ui, sans-serif"
                >
                  {sw.label}
                </text>
              </g>
            );
          })}
          {renderPill(12, 46, ref.label || "EMA 20 / 50 / 200", cAccent, activeEv.id)}
        </g>
      );
    }

    if (activeEv.category === "rsi" || activeEv.category === "macd") {
      const ci = ref.candleIndices?.[0];
      const cx = ci !== undefined ? toX(ci) : null;
      const cy = ref.price !== undefined ? toY(ref.price) : null;
      const col = activeEv.category === "rsi" ? "#B084F5" : cAccent;
      return (
        <g opacity={op}>
          {cx !== null && cx >= 0 && cx <= width && (
            <line x1={cx} x2={cx} y1={0} y2={height} stroke={col} strokeWidth={1.2} strokeDasharray="3 3" />
          )}
          {cx !== null && cy !== null && (
            <circle cx={cx} cy={cy} r={4.5} fill={col} stroke={pillBg} strokeWidth={1.5} />
          )}
          {renderPill(cx !== null ? cx - 95 : 12, 46, ref.label || activeEv.title, col, activeEv.id)}
        </g>
      );
    }

    if (activeEv.category === "volume") {
      const x1 = ref.startIdx !== undefined ? toX(ref.startIdx) : null;
      const x2 = ref.endIdx !== undefined ? toX(ref.endIdx) : null;
      const left = x1 !== null ? clamp(x1, 0, width) : Math.max(0, width - 160);
      const right = x2 !== null ? clamp(x2, left + 8, width) : width;
      return (
        <g opacity={op}>
          <rect
            x={left}
            y={0}
            width={Math.max(8, right - left)}
            height={height}
            fill={cAccent}
            fillOpacity={0.055}
            stroke={cAccent}
            strokeWidth={0.8}
            strokeOpacity={0.35}
            strokeDasharray="3 3"
          />
          {renderPill(left + 6, 46, ref.label || "20-bar volume window", cAccent, activeEv.id)}
        </g>
      );
    }

    if (activeEv.category === "breakout" || activeEv.category === "breakdown" || activeEv.category === "support" || activeEv.category === "resistance") {
      const isBull = activeEv.category === "breakout" || activeEv.category === "support";
      const mainCol = isBull ? cPos : cNeg;
      const isCond = activeEv.status === "conditional";
      const yMain = ref.price !== undefined ? toY(ref.price) : null;
      const yObj = ref.objectivePrice !== undefined ? toY(ref.objectivePrice) : null;
      const yInv = ref.invalidationPrice !== undefined ? toY(ref.invalidationPrice) : null;
      return (
        <g opacity={op}>
          {yMain !== null && (
            <>
              <line
                x1={0}
                x2={width}
                y1={yMain}
                y2={yMain}
                stroke={mainCol}
                strokeWidth={1.5}
                strokeDasharray={isCond ? "6 4" : undefined}
              />
              {renderPill(12, yMain - 12, ref.label || activeEv.title, mainCol, activeEv.id)}
            </>
          )}
          {yObj !== null && (
            <>
              <line x1={width * 0.45} x2={width} y1={yObj} y2={yObj} stroke={cPos} strokeWidth={1} strokeDasharray="4 4" opacity={0.8} />
              {(() => {
                const lbl = `Next ${fmtUsd(ref.objectivePrice!)}`;
                const tw = Math.min(280, Math.max(66, lbl.length * 6.3 + 18));
                return renderPill(width - tw - rightSafeMargin, yObj - 14, lbl, cPos, undefined, false);
              })()}
            </>
          )}
          {yInv !== null && (
            <>
              <line x1={width * 0.45} x2={width} y1={yInv} y2={yInv} stroke={cNeg} strokeWidth={1} strokeDasharray="3 4" opacity={0.75} />
              {(() => {
                const lbl = `Invalidation ${fmtUsd(ref.invalidationPrice!)}`;
                const tw = Math.min(280, Math.max(66, lbl.length * 6.3 + 18));
                return renderPill(width - tw - rightSafeMargin, yInv + 16, lbl, cNeg, undefined, false);
              })()}
            </>
          )}
          {(ref.candleIndices || []).map((ci) => {
            const cx = toX(ci);
            if (cx === null || cx < 0 || cx > width) return null;
            const val = activeEv.category === "breakdown" || activeEv.category === "support" ? lows[ci] : highs[ci];
            const cy = val !== null && val !== undefined ? toY(val) : null;
            if (cy === null) return null;
            return <circle key={`br-${ci}`} cx={cx} cy={cy} r={3.5} fill={mainCol} stroke={pillBg} strokeWidth={1.2} />;
          })}
        </g>
      );
    }

    if (activeEv.category === "fvg" && ref.upperPrice !== undefined && ref.lowerPrice !== undefined) {
      const yTop = toY(ref.upperPrice);
      const yBot = toY(ref.lowerPrice);
      if (yTop === null || yBot === null) return null;
      const x1 = ref.startIdx !== undefined ? (toX(ref.startIdx) ?? 0) : 0;
      const left = clamp(x1, 0, Math.max(0, width - 24));
      const isBull = (ref.label || "").toLowerCase().includes("bull");
      const col = isBull ? cPos : cNeg;
      return (
        <g opacity={op}>
          <rect
            x={left}
            y={Math.min(yTop, yBot)}
            width={Math.max(16, width - left)}
            height={Math.max(4, Math.abs(yBot - yTop))}
            fill={col}
            fillOpacity={isDark ? 0.14 : 0.1}
            stroke={col}
            strokeWidth={isLocked ? 1.25 : 1}
            strokeDasharray="4 3"
          />
          {renderPill(left + 6, Math.min(yTop, yBot) - 12, ref.label || activeEv.title, col, activeEv.id)}
        </g>
      );
    }

    if (activeEv.category === "divergence" && ref.divergenceLine) {
      const dl = ref.divergenceLine;
      const x1 = toX(dl.idx1);
      const y1 = toY(dl.price1);
      const x2 = toX(dl.idx2);
      const y2 = toY(dl.price2);
      if (x1 === null || y1 === null || x2 === null || y2 === null) return null;
      const col = dl.kind === "bullish" ? cPos : cNeg;
      return (
        <g opacity={op}>
          <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={col} strokeWidth={2} strokeDasharray="5 3" />
          <circle cx={x1} cy={y1} r={4} fill={col} stroke={pillBg} strokeWidth={1.3} />
          <circle cx={x2} cy={y2} r={4.5} fill={col} stroke={pillBg} strokeWidth={1.3} />
          {renderPill(Math.min(x1, x2), Math.min(y1, y2) - 16, ref.label || activeEv.title, col, activeEv.id)}
        </g>
      );
    }

    if (activeEv.category === "candlestick") {
      const x1 = ref.startIdx !== undefined ? toX(ref.startIdx) : null;
      const x2 = ref.endIdx !== undefined ? toX(ref.endIdx) : null;
      if (x1 === null || x2 === null) return null;
      const left = clamp(Math.min(x1, x2) - 6, 0, width);
      const right = clamp(Math.max(x1, x2) + 6, left + 16, width);
      return (
        <g opacity={op}>
          <rect
            x={left}
            y={height * 0.14}
            width={right - left}
            height={height * 0.72}
            fill={cAccent}
            fillOpacity={0.07}
            stroke={cAccent}
            strokeWidth={1.1}
            strokeDasharray="4 3"
          />
          {renderPill(left, height * 0.14 - 12, ref.label || "Pattern", cAccent, activeEv.id)}
        </g>
      );
    }

    return null;
  };

  // Subtle passive clickable anchors when no item is locked (supports Reverse Click: Chart -> Explanation!)
  const renderPassiveAnchors = () => {
    if (!showPassiveAnchors || hidePassiveAnchors || activeEv || activeScenario || width < 460) return null;
    const breakoutEv = evidences.find((e) => e.category === "breakout" && e.chartAvailable && e.chartReferences.price);
    const breakdownEv = evidences.find((e) => e.category === "breakdown" && e.chartAvailable && e.chartReferences.price);
    const anchors: { ev: AnalysisEvidence; price: number; color: string; label: string }[] = [];
    if (breakoutEv?.chartReferences.price) {
      anchors.push({
        ev: breakoutEv,
        price: breakoutEv.chartReferences.price,
        color: cNeg,
        label: `Resistance ${fmtUsd(breakoutEv.chartReferences.price)}`,
      });
    }
    if (breakdownEv?.chartReferences.price) {
      anchors.push({
        ev: breakdownEv,
        price: breakdownEv.chartReferences.price,
        color: cPos,
        label: `Support ${fmtUsd(breakdownEv.chartReferences.price)}`,
      });
    }
    return (
      <g>
        {anchors.map((a) => {
          const y = toY(a.price);
          if (y === null || y < 24 || y > height - 20) return null;
          const tw = a.label.length * 6.2 + 16;
          const px = Math.max(8, width - tw - rightSafeMargin);
          const py = clamp(y - 10, 26, height - 26);
          return (
            <g
              key={a.ev.id}
              style={{ pointerEvents: "all", cursor: "pointer" }}
              onClick={(e) => {
                e.stopPropagation();
                onSelectEvidence(a.ev.id);
              }}
            >
              <title>Click to inspect explanation</title>
              <rect
                x={px}
                y={py}
                width={tw}
                height={18}
                rx={4}
                fill={pillBg}
                stroke={pillBorder}
                strokeWidth={0.9}
                fillOpacity={0.9}
              />
              <circle cx={px + 8} cy={py + 9} r={2.3} fill={a.color} />
              <text
                x={px + 14}
                y={py + 12.5}
                fontSize={10}
                fontWeight={500}
                fill={pillText}
                fontFamily="Inter, system-ui, sans-serif"
              >
                {a.label}
              </text>
            </g>
          );
        })}
      </g>
    );
  };

  return (
    <g className="tv-evidence-layer">
      {renderPassiveAnchors()}
      {renderScenario()}
      {renderActive()}
    </g>
  );
}
