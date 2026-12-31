/**
 * Deterministic Evidence Adapter
 *
 * Bridges existing quantitative analysis payloads + verified Gemini research
 * into structured, chart-anchored `AnalysisEvidence` items.
 * Never fabricates candle touches, historical reactions, or coordinates.
 */

import { fmtNum, fmtPct, fmtUsd } from "../api";
import type {
  AnalysisEvidence,
  GeminiLatestPayload,
  StockPayload,
  StockV2Analysis,
} from "../types";

function findLastFinite(arr: (number | null | undefined)[] | undefined): { idx: number; val: number } | null {
  if (!arr || !arr.length) return null;
  for (let i = arr.length - 1; i >= 0; i--) {
    const v = arr[i];
    if (v !== null && v !== undefined && Number.isFinite(v)) {
      return { idx: i, val: v };
    }
  }
  return null;
}

function findBoundaryTouches(
  highs: (number | null)[],
  lows: (number | null)[],
  startIdx: number,
  endIdx: number,
  level: number,
  side: "upper" | "lower",
  tolPct = 0.012
): number[] {
  const hits: number[] = [];
  let lastHit = -99;
  const lo = Math.max(0, startIdx);
  const hi = Math.min(highs.length - 1, endIdx);
  for (let i = lo; i <= hi; i++) {
    const val = side === "upper" ? highs[i] : lows[i];
    if (val === null || val === undefined || !Number.isFinite(val)) continue;
    const hit =
      side === "upper"
        ? val >= level * (1 - tolPct) && val <= level * (1 + tolPct * 1.3)
        : val <= level * (1 + tolPct) && val >= level * (1 - tolPct * 1.3);
    if (hit && i - lastHit >= 3) {
      hits.push(i);
      lastHit = i;
    }
  }
  return hits;
}

function idxFromDate(dates: string[], target: string | undefined): number | null {
  if (!target) return null;
  const prefix = target.slice(0, 10);
  const exact = dates.findIndex((d) => d.slice(0, 10) === prefix);
  return exact >= 0 ? exact : null;
}

export function buildAnalysisEvidence(
  stock: StockPayload | null,
  v2: StockV2Analysis | null,
  geminiLatest: GeminiLatestPayload | null,
  timeframe: string
): AnalysisEvidence[] {
  if (!stock || !stock.ohlcv || stock.ohlcv.close.length < 10) {
    return [];
  }

  const symbol = stock.ticker;
  const asOf = stock.data_as_of || v2?.data_as_of || "";
  const o = stock.ohlcv;
  const len = o.close.length;
  const lastIdx = len - 1;
  const lastClose = findLastFinite(o.close)?.val ?? v2?.current_price ?? 0;

  // Strict freshness/alignment gate: only attach chart coordinates when ticker,
  // timeframe, and minimum history match.
  const aligned =
    stock.timeframe === timeframe &&
    len >= 20 &&
    (!v2 || v2.ticker.toUpperCase() === symbol.toUpperCase());

  const levels = v2?.price_levels || null;
  const st = v2?.structure || stock.structure || null;
  const tp = v2?.trade_plan || null;
  const cond = tp?.conditional_plan || null;

  const out: AnalysisEvidence[] = [];
  let seq = 1;
  const nextOrder = () => String(seq++).padStart(2, "0");

  // =========================================================================
  // OPTION A — FULL TOP-DOWN PROFESSIONAL ORDER:
  // 01 First-Look 5-Gate Checklist -> 02 Higher-TF Trend & 200D SMA ->
  // 03 Key Levels & Structure -> 04 Volume & Money Flow ->
  // 05 Active Chart Strategy (auto-applied on chart) -> 06+ Momentum / Triggers / Patterns / Gemini
  // =========================================================================

  // 01 — First-Look 5-Gate Checklist (Humbled Trader Scanner A + Scanner B)
  const fl = stock.first_look_checklist || v2?.first_look_checklist || null;
  const sl = stock.session_levels || v2?.session_levels || null;
  if (fl && fl.gates && fl.gates.length > 0) {
    const lvls = fl.levels;
    const sessionLines: { key: string; label: string; price: number; passed?: boolean; color?: string }[] = [];
    if (lvls.sma_200_daily !== null && Number.isFinite(lvls.sma_200_daily)) {
      const g2 = fl.gates.find((g) => g.id === "above_200d_sma");
      sessionLines.push({
        key: "sma200d",
        label: `200D SMA ${fmtUsd(lvls.sma_200_daily)}`,
        price: lvls.sma_200_daily,
        passed: g2?.passed,
        color: "#3B82F6",
      });
    }
    if (lvls.pdh !== null && Number.isFinite(lvls.pdh)) {
      const g3 = fl.gates.find((g) => g.id === "above_pdh");
      sessionLines.push({
        key: "pdh",
        label: `PDH ${fmtUsd(lvls.pdh)}`,
        price: lvls.pdh,
        passed: g3?.passed,
      });
    }
    if (lvls.pmh !== null && Number.isFinite(lvls.pmh)) {
      const g4 = fl.gates.find((g) => g.id === "above_pmh");
      sessionLines.push({
        key: "pmh",
        label: `PMH ${fmtUsd(lvls.pmh)}`,
        price: lvls.pmh,
        passed: g4?.passed,
        color: "#06B6D4",
      });
    }
    if (lvls.hod !== null && Number.isFinite(lvls.hod)) {
      const g5 = fl.gates.find((g) => g.id === "above_hod");
      sessionLines.push({
        key: "hod",
        label: `HOD ${fmtUsd(lvls.hod)}`,
        price: lvls.hod,
        passed: g5?.passed,
      });
    }

    const gapStr = fl.scanner_a.gap_pct !== null ? fmtPct(fl.scanner_a.gap_pct, true) : "—";
    const rvolStr = fl.scanner_a.rvol !== null ? `${fl.scanner_a.rvol.toFixed(2)}x` : "—";
    const inPlayStr = fl.scanner_a.in_play ? "In Play (Gap >= 3% & RVOL >= 2x)" : `Gap ${gapStr} · Daily RVOL ${rvolStr}`;

    out.push({
      id: `${symbol}:${timeframe}:first_look_checklist`,
      orderLabel: nextOrder(),
      title: `First-look checklist (${fl.passed_count}/${fl.total_gates} gates passed)`,
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "checklist",
      observation: `${fl.verdict} (${fl.evaluation_mode}). Scanner A context: ${inPlayStr}${fl.scanner_a.catalyst_count > 0 ? ` · ${fl.scanner_a.catalyst_count} recent headline${fl.scanner_a.catalyst_count === 1 ? "" : "s"}` : ""}.`,
      evidence: fl.gates.map((g) => `${g.short_label}: ${g.value}`).join(" · "),
      interpretation:
        fl.price_gates_passed === 4
          ? "Stock clears the 200D SMA macro trend gate, yesterday's high (PDH), premarket high (PMH), and today's HOD — qualifying for trend-join continuation once inside the 10:00–15:30 ET window."
          : fl.gates.find((g) => g.id === "above_200d_sma")?.status === "fail"
          ? "Macro trend gate fails (yesterday's close sits below the 200-day SMA), so trend-following breakout rules filter out long entries until macro structure recovers."
          : "One or more intraday breakout levels (PDH, PMH, or HOD) remain overhead — wait for confirmed clearance on volume rather than pre-empting the breakout.",
      invalidation:
        lvls.pdh !== null
          ? `For longs, failing back below PDH (${fmtUsd(lvls.pdh)})${lvls.pmh ? ` or PMH (${fmtUsd(lvls.pmh)})` : ""} invalidates intraday breakout momentum.`
          : undefined,
      calculation:
        "Evaluates Humbled Trader's 5 systematic gates: (1) America/New_York 10:00–15:30 ET window, (2) Yesterday Daily Close > Daily 200D SMA, (3) Price > Yesterday True Daily High (PDH), (4) Price > Today's Premarket High (04:00–09:29 ET via extended-hours feed), and (5) Price at or breaking Today's regular-session HOD.",
      actionLabel: sessionLines.length > 0 ? "Show session levels on chart" : undefined,
      status: fl.price_gates_passed >= 3 ? "observed" : "conditional",
      chartAvailable: aligned && sessionLines.length > 0,
      chartReferences: {
        sessionLevels: sessionLines,
        label: `Gates ${fl.passed_count}/5 · PDH ${fmtUsd(lvls.pdh)} · PMH ${fmtUsd(lvls.pmh)}`,
      },
      checklistGates: fl.gates,
    });
  }

  // 02 — Higher-timeframe trend & Moving Averages (EMA 20 / 50 / 200 + Daily 200D SMA)
  const e20 = findLastFinite(o.ema_20);
  const e50 = findLastFinite(o.ema_50);
  const e200 = findLastFinite(o.ema_200);
  const dailySma200 = sl?.sma_200_daily ?? stock.sma_info?.sma_200 ?? null;
  if (e20 && e50 && e200) {
    const d20 = ((lastClose - e20.val) / e20.val) * 100;
    const d50 = ((lastClose - e50.val) / e50.val) * 100;
    const d200 = ((lastClose - e200.val) / e200.val) * 100;
    const align = stock.ema_info?.alignment || "mixed";
    const swings = (st?.swings || []).slice(-6).map((sw) => ({
      idx: sw.idx,
      price: sw.price,
      label: sw.label,
      kind: sw.kind,
    }));
    const sameHighs = swings.filter((s) => s.kind === "high");
    const sameLows = swings.filter((s) => s.kind === "low");
    const trendPts =
      align.includes("bear") && sameHighs.length >= 2
        ? { p1: sameHighs[sameHighs.length - 2], p2: sameHighs[sameHighs.length - 1] }
        : align.includes("bull") && sameLows.length >= 2
        ? { p1: sameLows[sameLows.length - 2], p2: sameLows[sameLows.length - 1] }
        : undefined;

    const sma200Note =
      dailySma200 !== null && Number.isFinite(dailySma200)
        ? ` (${lastClose > dailySma200 ? "above" : "below"} 200D SMA ${fmtUsd(dailySma200)})`
        : "";
    const obs =
      align === "bearish_aligned"
        ? `Trend remains bearish — price trades below declining EMA 20, EMA 50, and EMA 200${sma200Note}.`
        : align === "bullish_aligned"
        ? `Trend remains bullish — price holds above aligned EMA 20, EMA 50, and EMA 200${sma200Note}.`
        : `Moving averages are mixed (${lastClose >= e20.val ? "above" : "below"} EMA 20, ${lastClose >= e200.val ? "above" : "below"} EMA 200)${sma200Note}.`;

    out.push({
      id: `${symbol}:${timeframe}:ema_trend`,
      orderLabel: nextOrder(),
      title: "Higher-timeframe trend & 200D SMA",
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "moving_average",
      observation: obs,
      evidence: `EMA 20: ${fmtUsd(e20.val)} (${fmtPct(d20, true)}) · EMA 50: ${fmtUsd(e50.val)} (${fmtPct(d50, true)}) · EMA 200: ${fmtUsd(e200.val)} (${fmtPct(d200, true)})${dailySma200 !== null ? ` · Daily 200D SMA: ${fmtUsd(dailySma200)}` : ""}.`,
      interpretation:
        align === "bearish_aligned"
          ? "Moving-average resistance sits overhead, so rallies into EMA 20/50 historically encounter supply until reclaimed on volume."
          : align === "bullish_aligned"
          ? "Aligned rising averages tend to act as dynamic support during controlled pullbacks."
          : "Conflicting average slopes point to a transition or choppy regime rather than a clean directional trend.",
      invalidation:
        align === "bearish_aligned"
          ? `Reclaiming and holding above EMA 50 (${fmtUsd(e50.val)}) would begin shifting trend structure.`
          : `Losing EMA 50 (${fmtUsd(e50.val)}) on closing basis would weaken the current trend thesis.`,
      calculation: "Exponential moving averages computed from Close using periods 20 (yellow), 50 (pink), and 200 (purple), paired with Daily 200D SMA macro reference.",
      actionLabel: "Show moving averages",
      status: "interpreted",
      chartAvailable: aligned,
      chartReferences: {
        indicator: "ema",
        price: e20.val,
        swingPoints: swings,
        trendline: trendPts
          ? {
              p1: { idx: trendPts.p1.idx, price: trendPts.p1.price },
              p2: { idx: trendPts.p2.idx, price: trendPts.p2.price },
            }
          : undefined,
        label: `EMA 20 ${fmtUsd(e20.val)} · 50 ${fmtUsd(e50.val)} · 200 ${fmtUsd(e200.val)}`,
      },
    });
  }

  // 03 — Key levels & market structure / Consolidation
  const immRes = levels?.immediate_resistance ?? st?.immediate_resistance ?? stock.levels.resistance;
  const immSup = levels?.immediate_support ?? st?.immediate_support ?? stock.levels.support;
  if (immRes !== null && immSup !== null && immRes > immSup) {
    const cz = st?.consolidation_zone;
    const rawStart = cz ? idxFromDate(o.dates, cz.start_date) : null;
    const startIdx = rawStart !== null ? Math.max(0, rawStart) : Math.max(0, len - 32);
    const upperTouches = findBoundaryTouches(o.high, o.low, startIdx, lastIdx, immRes, "upper");
    const lowerTouches = findBoundaryTouches(o.high, o.low, startIdx, lastIdx, immSup, "lower");
    const widthPct = immSup > 0 ? ((immRes - immSup) / immSup) * 100 : 0;
    const allTouches = [...upperTouches, ...lowerTouches].sort((a, b) => a - b);
    const inRange = lastClose >= immSup && lastClose <= immRes;
    const pdhExtra = sl?.pdh ? ` (PDH ${fmtUsd(sl.pdh)}${sl.pmh ? ` · PMH ${fmtUsd(sl.pmh)}` : ""})` : "";

    out.push({
      id: `${symbol}:${timeframe}:consolidation`,
      orderLabel: nextOrder(),
      title: "Key levels & market structure",
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "consolidation",
      observation: inRange
        ? `Price (${fmtUsd(lastClose)}) is trading inside a range between ${fmtUsd(immSup)} support and ${fmtUsd(immRes)} resistance${pdhExtra}.`
        : `Key structure spans ${fmtUsd(immSup)} support to ${fmtUsd(immRes)} resistance (range width ${widthPct.toFixed(1)}%)${pdhExtra}.`,
      evidence: `Identified boundaries: ${fmtUsd(immSup)} support (${lowerTouches.length} verified test${lowerTouches.length === 1 ? "" : "s"}) and ${fmtUsd(immRes)} resistance (${upperTouches.length} verified test${upperTouches.length === 1 ? "" : "s"}) over the last ${lastIdx - startIdx + 1} ${timeframe} bars. Structure: ${st?.structure_regime || "Mixed"}.`,
      interpretation: inRange
        ? "Price remains bounded by verified supply above and demand below, consistent with undecided direction until a close clears either boundary."
        : "Price is pressing near or outside a verified structural boundary, warranting close monitoring for follow-through or rejection.",
      invalidation: `A confirmed ${timeframe} close above ${fmtUsd(immRes)} or below ${fmtUsd(immSup)} would invalidate the current consolidation range.`,
      calculation: "Boundaries derived from non-repainting backward-confirmed pivot highs/lows. Boundary tests count actual bar highs/lows within ±1.2%, spaced ≥3 bars apart.",
      actionLabel: "Show consolidation zone",
      status: "observed",
      chartAvailable: aligned,
      chartReferences: {
        startIdx,
        endIdx: lastIdx,
        startTime: o.timestamps?.[startIdx],
        endTime: o.timestamps?.[lastIdx],
        upperPrice: immRes,
        lowerPrice: immSup,
        candleIndices: allTouches,
        label: `Range ${fmtUsd(immSup)}–${fmtUsd(immRes)} (${widthPct.toFixed(1)}%)`,
      },
    });
  }

  // 04 — Volume & money flow (RVOL + MFI 14 + Vol Z-Score)
  const vol = findLastFinite(o.volume);
  const avgVol = findLastFinite(o.avg_vol_20);
  const rvol = findLastFinite(o.rvol_20);
  const mfiLast = findLastFinite(o.mfi_14);
  const volZLast = findLastFinite(o.vol_zscore_20);
  if (vol && avgVol && rvol) {
    const startIdx = Math.max(0, lastIdx - 19);
    const volText =
      rvol.val >= 1.5
        ? `elevated participation (${rvol.val.toFixed(2)}x average)`
        : rvol.val < 0.85
        ? `below-average participation (${rvol.val.toFixed(2)}x average)`
        : `normal participation (${rvol.val.toFixed(2)}x average)`;
    const mfiNote = mfiLast
      ? `, while volume-weighted MFI(14) is ${mfiLast.val.toFixed(1)} (${mfiLast.val >= 52 ? "net inflow" : mfiLast.val <= 48 ? "net outflow" : "neutral flow"})`
      : "";
    const fmtM = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(2)}M` : `${(n / 1e3).toFixed(1)}K`);

    out.push({
      id: `${symbol}:${timeframe}:volume`,
      orderLabel: nextOrder(),
      title: "Volume & money flow",
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "volume",
      observation: `Trading volume shows ${volText}${mfiNote}.`,
      evidence: `Latest bar volume ${fmtM(vol.val)} vs 20-bar average ${fmtM(avgVol.val)} (${rvol.val.toFixed(2)}x RVOL${volZLast ? ` · Vol Z ${volZLast.val >= 0 ? "+" : ""}${volZLast.val.toFixed(2)}` : ""}${mfiLast ? ` · MFI(14) ${mfiLast.val.toFixed(1)}` : ""}).`,
      interpretation:
        rvol.val >= 1.25
          ? "Expanded participation lends stronger conviction to directional moves."
          : "Weak relative volume means pushes or bounces still need RVOL >= 1.2x–2.0x to confirm institutional follow-through.",
      invalidation: "An expansion to RVOL ≥ 1.20x accompanying a range break would change the participation picture.",
      calculation: "RVOL = latest bar volume ÷ 20-bar prior SMA; MFI(14) = typical-price volume-weighted momentum; Vol Z = prior-window causal Z-score.",
      actionLabel: "Inspect volume",
      status: "observed",
      chartAvailable: aligned,
      chartReferences: {
        indicator: "volume",
        startIdx,
        endIdx: lastIdx,
        candleIndices: [lastIdx],
        label: `RVOL ${rvol.val.toFixed(2)}x${mfiLast ? ` · MFI ${mfiLast.val.toFixed(1)}` : ""}`,
      },
    });
  }

  // 05 — Active Chart Strategy (auto-applied on chart above + inline playbook switcher)
  const sa = stock.strategy_automation || v2?.strategy_automation || null;
  if (sa && sa.playbooks && sa.playbooks.length > 0) {
    const sorted = [...sa.playbooks].sort(
      (a, b) =>
        (a.evidence_tier ?? 2) - (b.evidence_tier ?? 2) ||
        b.match_score - a.match_score ||
        b.signal_count - a.signal_count
    );
    const best = sorted.find((p) => p.key === sa.recommended_key) || sorted.find((p) => p.auto_eligible !== false) || sorted[0];
    const runnerUp = sorted.find((p) => p.key !== best.key && p.auto_eligible !== false) || null;
    const invLevel =
      best.bias === "Bearish"
        ? levels?.immediate_resistance ?? st?.immediate_resistance ?? stock.levels.resistance
        : levels?.immediate_support ?? st?.immediate_support ?? stock.levels.support;
    const topSignals = best.signals.length > 0 ? best.signals.join(", ") : "balanced structure signals";
    const orthNote = sa.orthogonal_factors ? ` 3-factor check: ${sa.orthogonal_factors.agreement}.` : "";
    const obsSecond = runnerUp
      ? ` Runner-up is ${runnerUp.name} (${runnerUp.match_score}/100, T${runnerUp.evidence_tier ?? 2}).`
      : "";

    out.push({
      id: `${symbol}:${timeframe}:strategy_first`,
      orderLabel: nextOrder(),
      title: `Active chart strategy: ${best.name}`,
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "strategy",
      observation: `${best.name} (${best.tier_label || "Tier 2"}) ranks #1 among auto-eligible playbooks (${best.match_score}/100 · ${best.bias}) driven by ${topSignals}.${orthNote}${obsSecond} Weigh this setup against the 5-gate checklist (Row 01) and macro trend (Row 02).`,
      evidence: sorted
        .slice(0, 5)
        .map((p) => `[T${p.evidence_tier ?? 2}] ${p.name} ${p.match_score}/100 (${p.signal_count} sig)`)
        .join(" · "),
      interpretation: `Automatically displayed on chart: ${best.layers.join(", ")} (exit model: ${best.exit_style || "Structure"}). Select any strategy chip below to switch overlays; Tier 3 playbooks are manual/visual-only with OHLC execution.`,
      invalidation:
        invLevel !== null && invLevel !== undefined
          ? `A confirmed ${timeframe} close ${best.bias === "Bearish" ? "above" : "below"} ${fmtUsd(invLevel)} shifts the active bias.`
          : undefined,
      calculation:
        "Evidence-tiered 7-playbook engine scoring 3 orthogonal dimensions (Higher-TF Regime × Volatility State × Liquidity/Flow via MFI(14) + Vol Z-Score + RVOL + VWAP) to avoid stacking collinear oscillators. Auto strictly selects Tier 1/2 playbooks only.",
      actionLabel: `Show ${best.name} on chart`,
      status: "interpreted",
      chartAvailable: aligned,
      chartReferences: {
        label: `${best.name} (${best.match_score}/100 · T${best.evidence_tier ?? 2})`,
      },
      strategyPlaybooks: sorted,
      recommendedStrategyKey: best.key,
      orthogonal_factors: sa.orthogonal_factors ?? null,
    });
  }

  // 06 — Momentum: RSI (14)
  const rsi = findLastFinite(o.rsi_14);
  if (rsi) {
    const zone =
      rsi.val >= 70
        ? "overbought territory (≥70)"
        : rsi.val <= 30
        ? "oversold territory (≤30)"
        : "neutral momentum (30–70)";
    const divInfo = stock.patterns?.price_volume_divergence;
    const hasDiv = Boolean(divInfo?.detected);
    out.push({
      id: `${symbol}:${timeframe}:rsi`,
      orderLabel: nextOrder(),
      title: "Momentum (RSI 14)",
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "rsi",
      observation: `RSI (14) is ${rsi.val.toFixed(1)}, indicating ${zone}.`,
      evidence: `Latest ${timeframe} candle (${o.dates[rsi.idx]?.slice(0, 16) || asOf}) closed at ${fmtUsd(o.close[rsi.idx])} with RSI(14) = ${rsi.val.toFixed(1)}.${hasDiv ? ` Verified divergence: ${divInfo.type || "detected"}.` : " No verified price-volume divergence."}`,
      interpretation:
        rsi.val >= 70
          ? "Short-term momentum is stretched; chasing breakouts carries higher pullback risk."
          : rsi.val <= 30
          ? "Selling pressure is stretched, though oversold conditions can persist inside strong downtrends."
          : "Momentum is neither overbought nor oversold, leaving room for a directional move once price resolves structure.",
      invalidation:
        rsi.val >= 50
          ? "A drop below 40 would signal weakening momentum."
          : "A sustained push above 55–60 would confirm strengthening bullish momentum.",
      calculation: "Wilder 14-period Relative Strength Index computed deterministically from session Close prices.",
      actionLabel: "Inspect RSI",
      status: "observed",
      chartAvailable: aligned,
      chartReferences: {
        indicator: "rsi",
        price: o.close[rsi.idx] ?? lastClose,
        candleIndices: [rsi.idx],
        candleTimes: o.timestamps?.[rsi.idx] ? [o.timestamps[rsi.idx]] : undefined,
        label: `RSI(14) ${rsi.val.toFixed(1)}`,
      },
    });
  }

  // 05 — Conditional breakout trigger (above resistance)
  if (immRes !== null) {
    const resTouches = findBoundaryTouches(o.high, o.low, Math.max(0, len - 60), lastIdx, immRes, "upper");
    const reqRvol = cond?.bullish?.required_rvol || "≥ 1.2x avg";
    const invPrice = tp?.has_valid_setup ? tp.stop_loss : immSup ?? undefined;
    out.push({
      id: `${symbol}:${timeframe}:breakout`,
      orderLabel: nextOrder(),
      title: "Upside confirmation",
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "breakout",
      observation: `A close above ${fmtUsd(immRes)} with ${reqRvol} volume would satisfy the breakout condition.`,
      evidence: `Nearest verified resistance sits at ${fmtUsd(immRes)} (${fmtPct(((immRes - lastClose) / lastClose) * 100, true)} from current price)${resTouches.length ? `, tested ${resTouches.length} time${resTouches.length === 1 ? "" : "s"} in the last 60 bars` : ""}.`,
      interpretation: "A close without volume confirmation risks becoming a false breakout back into the range.",
      invalidation: invPrice ? `Failure to hold above ${fmtUsd(immRes)} or a break below ${fmtUsd(invPrice)} cancels the bullish confirmation.` : undefined,
      calculation: "Trigger anchored to nearest verified swing resistance; confirmation requires closing price plus relative volume threshold.",
      actionLabel: "Show confirmation conditions",
      status: "conditional",
      chartAvailable: aligned,
      chartReferences: {
        price: immRes,
        objectivePrice: tp?.has_valid_setup ? tp.take_profit_1 : undefined,
        invalidationPrice: invPrice,
        candleIndices: resTouches,
        label: `Trigger > ${fmtUsd(immRes)} (${reqRvol})`,
      },
    });
  }

  // 06 — Conditional breakdown / invalidation (below support)
  if (immSup !== null) {
    const supTouches = findBoundaryTouches(o.high, o.low, Math.max(0, len - 60), lastIdx, immSup, "lower");
    const majSup = levels?.major_support ?? st?.major_support ?? null;
    out.push({
      id: `${symbol}:${timeframe}:breakdown`,
      orderLabel: nextOrder(),
      title: "Support & invalidation",
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "breakdown",
      observation: `A close below ${fmtUsd(immSup)} would invalidate the current support floor.`,
      evidence: `Immediate support at ${fmtUsd(immSup)} (${fmtPct(((immSup - lastClose) / lastClose) * 100, true)} away)${majSup && majSup < immSup ? `, next major support at ${fmtUsd(majSup)}` : ""}${supTouches.length ? `, with ${supTouches.length} prior reaction${supTouches.length === 1 ? "" : "s"}` : ""}.`,
      interpretation: "Losing verified demand on rising sell volume typically accelerates downside discovery toward lower pivots.",
      invalidation: `Holding above ${fmtUsd(immSup)} and reclaiming ${fmtUsd(immRes)} negates the breakdown risk.`,
      calculation: "Support derived from non-repainting backward-confirmed pivot lows across visible price history.",
      actionLabel: "Show invalidation level",
      status: "conditional",
      chartAvailable: aligned,
      chartReferences: {
        price: immSup,
        objectivePrice: majSup && majSup < immSup ? majSup : undefined,
        invalidationPrice: immRes ?? undefined,
        candleIndices: supTouches,
        label: `Invalidation < ${fmtUsd(immSup)}`,
      },
    });
  }

  // 07 — MACD reading
  const macd = findLastFinite(o.macd);
  const macdSig = findLastFinite(o.macd_signal);
  const macdHist = findLastFinite(o.macd_hist);
  if (macd && macdSig && macdHist) {
    out.push({
      id: `${symbol}:${timeframe}:macd`,
      orderLabel: nextOrder(),
      title: "MACD momentum",
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "macd",
      observation: `MACD histogram is ${macdHist.val >= 0 ? "positive" : "negative"} (${fmtNum(macdHist.val, 3)}), showing ${macdHist.val >= 0 ? "improving" : "softening"} momentum relative to the signal line.`,
      evidence: `MACD(12,26,9): line ${fmtNum(macd.val, 3)}, signal ${fmtNum(macdSig.val, 3)}, histogram ${fmtNum(macdHist.val, 3)}.`,
      interpretation: macd.val < 0 && macdHist.val > 0
        ? "Histogram turning positive below zero often signals stabilizing downside pressure rather than an already-confirmed uptrend."
        : macd.val > 0 && macdHist.val > 0
        ? "Positive line and histogram reflect upward momentum continuation."
        : "Negative histogram confirms momentum remains skewed downward.",
      invalidation: macdHist.val >= 0 ? "Histogram flipping back below zero resumes bearish momentum." : "Histogram crossing above zero signals momentum stabilization.",
      calculation: "Standard MACD (EMA 12 − EMA 26), 9-period EMA signal line, histogram = MACD − Signal.",
      actionLabel: "Inspect MACD",
      status: "observed",
      chartAvailable: aligned,
      chartReferences: {
        indicator: "macd",
        price: o.close[macdHist.idx] ?? lastClose,
        candleIndices: [macdHist.idx],
        label: `MACD Hist ${fmtNum(macdHist.val, 3)}`,
      },
    });
  }

  // 08 — Detected candlestick / chart pattern (ONLY when actually detected!)
  const patNames = stock.patterns?.detected_pattern_names || [];
  if (patNames.length > 0) {
    const startIdx = Math.max(0, lastIdx - 12);
    out.push({
      id: `${symbol}:${timeframe}:pattern`,
      orderLabel: nextOrder(),
      title: "Detected pattern",
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "candlestick",
      observation: `Pattern engine flagged: ${patNames.join(", ")}.`,
      evidence: `Identified across recent ${timeframe} bars ending ${o.dates[lastIdx]?.slice(0, 10) || asOf}. Treat as developing until confirmed by closing price and volume.`,
      interpretation: "Patterns reflect historical geometry and should be weighed alongside broader trend and volume.",
      invalidation: immSup ? `Close below ${fmtUsd(immSup)} invalidates bullish structure.` : undefined,
      actionLabel: "Highlight pattern bars",
      status: "interpreted",
      chartAvailable: aligned,
      chartReferences: {
        startIdx,
        endIdx: lastIdx,
        candleIndices: [startIdx, lastIdx],
        label: patNames[0],
      },
    });
  }

  // Fair Value Gaps (FVG) from verified 3-candle imbalances
  const activeFvg = (st?.fair_value_gaps || []).find((g) => g.status !== "mitigated") || st?.fair_value_gaps?.[0];
  if (aligned && activeFvg) {
    out.push({
      id: `${symbol}:${timeframe}:fvg`,
      orderLabel: nextOrder(),
      title: `${activeFvg.kind === "bullish" ? "Bullish" : "Bearish"} Fair Value Gap`,
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "fvg",
      observation: `${activeFvg.status === "unfilled" ? "Unfilled" : activeFvg.status === "partially_filled" ? "Partially filled" : "Mitigated"} ${activeFvg.kind} FVG between ${fmtUsd(activeFvg.bottom)} and ${fmtUsd(activeFvg.top)} (${activeFvg.gap_pct}% width) formed around ${activeFvg.date}.`,
      evidence: `3-candle price imbalance where ${activeFvg.kind === "bullish" ? "bar[i+1] low stayed above bar[i-1] high" : "bar[i+1] high stayed below bar[i-1] low"}.`,
      interpretation:
        activeFvg.status === "mitigated"
          ? "Gap has already been filled; monitor for fresh structure."
          : `Unfilled imbalances often act as ${activeFvg.kind === "bullish" ? "support / demand" : "resistance / supply"} magnets if price retests the zone.`,
      invalidation: `Decisive close ${activeFvg.kind === "bullish" ? `below ${fmtUsd(activeFvg.bottom)}` : `above ${fmtUsd(activeFvg.top)}`} mitigates the FVG.`,
      calculation: "Bullish FVG: Low[i+1] > High[i-1]; Bearish FVG: High[i+1] < Low[i-1]; minimum gap width 0.25% of close.",
      actionLabel: "Show FVG zone",
      status: activeFvg.status === "mitigated" ? "interpreted" : "observed",
      chartAvailable: true,
      chartReferences: {
        startIdx: activeFvg.idx,
        endIdx: lastIdx,
        upperPrice: activeFvg.top,
        lowerPrice: activeFvg.bottom,
        label: `${activeFvg.kind === "bullish" ? "Bull" : "Bear"} FVG ${fmtUsd(activeFvg.bottom)}–${fmtUsd(activeFvg.top)}`,
      },
    });
  }

  // RSI / MACD Divergences from backward-confirmed swing pivots
  const latestDiv = st?.divergences?.length ? st.divergences[st.divergences.length - 1] : null;
  if (aligned && latestDiv) {
    out.push({
      id: `${symbol}:${timeframe}:divergence`,
      orderLabel: nextOrder(),
      title: `${latestDiv.kind === "bullish" ? "Bullish" : "Bearish"} ${latestDiv.indicator.toUpperCase()} divergence`,
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "divergence",
      observation: `${latestDiv.summary} (${latestDiv.date1} to ${latestDiv.date2}).`,
      evidence: `Confirmed pivot ${latestDiv.kind === "bullish" ? "lows" : "highs"}: ${fmtUsd(latestDiv.price1)} (${latestDiv.osc1}) vs ${fmtUsd(latestDiv.price2)} (${latestDiv.osc2}).`,
      interpretation: `Momentum disagreed with price direction, which can warn of ${latestDiv.kind === "bullish" ? "easing downside pressure" : "fading upside momentum"} — confirmation still requires structure break.`,
      invalidation: `Price breaking back beyond ${fmtUsd(latestDiv.price2)} with confirming ${latestDiv.indicator.toUpperCase()} momentum.`,
      calculation: "Compares backward-confirmed swing pivots (pivot_lb=3) in price vs RSI(14) or MACD histogram.",
      actionLabel: `Inspect ${latestDiv.indicator.toUpperCase()} divergence`,
      status: "interpreted",
      chartAvailable: true,
      chartReferences: {
        startIdx: latestDiv.idx1,
        endIdx: latestDiv.idx2,
        indicator: latestDiv.indicator,
        divergenceLine: {
          idx1: latestDiv.idx1,
          price1: latestDiv.price1,
          idx2: latestDiv.idx2,
          price2: latestDiv.price2,
          indicator: latestDiv.indicator,
          kind: latestDiv.kind,
        },
        label: `${latestDiv.kind === "bullish" ? "Bull" : "Bear"} ${latestDiv.indicator.toUpperCase()} Div`,
      },
    });
  }

  // Latest rule-based Candlestick Pattern (Engulfing, Hammer, Shooting Star, Inside Bar)
  const latestCandle = st?.candlestick_patterns?.length
    ? st.candlestick_patterns[st.candlestick_patterns.length - 1]
    : null;
  if (aligned && latestCandle && !patNames.length) {
    out.push({
      id: `${symbol}:${timeframe}:candle_pattern`,
      orderLabel: nextOrder(),
      title: `Candlestick: ${latestCandle.name}`,
      symbol,
      timeframe,
      asOf,
      source: "quantitative",
      category: "candlestick",
      observation: `${latestCandle.name} (${latestCandle.bias}) detected on ${latestCandle.date}: ${latestCandle.description}`,
      evidence: `Anchored at ${fmtUsd(latestCandle.price)} on bar ${latestCandle.date}.`,
      interpretation: "Single- or two-bar candlestick signals carry more weight near major support, resistance, or FVG zones.",
      invalidation: `Close beyond the pattern bar's opposite extreme.`,
      calculation: "ATR-normalized body/wick rules (Engulfing, Hammer, Shooting Star, Inside Bar).",
      actionLabel: "Show candle pattern",
      status: "observed",
      chartAvailable: true,
      chartReferences: {
        startIdx: Math.max(0, latestCandle.idx - 2),
        endIdx: Math.min(lastIdx, latestCandle.idx + 1),
        candleIndices: [latestCandle.idx],
        price: latestCandle.price,
        label: latestCandle.name,
      },
    });
  }

  // Append genuine Gemini interpretation rows when available (clearly separated & never faked onto candles!)
  if (geminiLatest?.has_research && geminiLatest.report) {
    const rep = geminiLatest.report;
    const sources = (rep.data_sources || []).map((s) => ({
      name: s.name,
      url: s.url || undefined,
      detail: s.detail || undefined,
    }));

    out.push({
      id: `${symbol}:${timeframe}:gemini_thesis`,
      orderLabel: nextOrder(),
      title: `Gemini thesis (${rep.market_direction})`,
      symbol,
      timeframe,
      asOf: rep.market_data_as_of,
      source: "gemini",
      category: "trend",
      observation: rep.summary,
      evidence: `Key Gemini levels: Support ${fmtUsd(rep.key_support)} · Resistance ${fmtUsd(rep.key_resistance)} · Target ${fmtUsd(rep.target_price)} · Invalidation ${fmtUsd(rep.invalidation_price)}. Quant vs Gemini agreement: ${geminiLatest.comparison?.agreement_status || rep.agreement_status}.`,
      interpretation: rep.main_opportunity || "Qualitative synthesis weighing technicals, fundamentals, and catalysts together.",
      invalidation: rep.what_would_change || rep.biggest_risk || undefined,
      actionLabel: rep.key_support && rep.key_resistance ? "Show Gemini levels" : undefined,
      status: "interpreted",
      chartAvailable: Boolean(aligned && rep.key_support && rep.key_resistance),
      chartReferences:
        aligned && rep.key_support && rep.key_resistance
          ? {
              upperPrice: rep.key_resistance,
              lowerPrice: rep.key_support,
              startIdx: Math.max(0, lastIdx - 30),
              endIdx: lastIdx,
              label: `Gemini ${fmtUsd(rep.key_support)}–${fmtUsd(rep.key_resistance)}`,
            }
          : {},
      sourceReferences: sources,
    });

    if (rep.fundamental_outlook || rep.news_catalysts) {
      out.push({
        id: `${symbol}:${timeframe}:gemini_fundamentals`,
        orderLabel: nextOrder(),
        title: "Fundamentals & catalysts (Gemini)",
        symbol,
        timeframe,
        asOf: rep.market_data_as_of,
        source: "gemini",
        category: "trend",
        observation: rep.fundamental_outlook || rep.news_catalysts,
        evidence: rep.news_catalysts && rep.fundamental_outlook ? rep.news_catalysts : `Verified against ${sources.length} cited source${sources.length === 1 ? "" : "s"}.`,
        interpretation: rep.biggest_risk || "Fundamental and event catalysts can override short-term technical signals.",
        invalidation: undefined,
        status: "interpreted",
        // Fundamental & news claims strictly link to verified sources, NOT unrelated candles!
        chartAvailable: false,
        chartReferences: {},
        sourceReferences: sources,
      });
    }
  }

  return out;
}
