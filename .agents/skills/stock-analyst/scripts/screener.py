"""Configurable 0–100 stock screening, ranking, and Stoic anti-FOMO discipline engine.

Separates composite `breakout_score` (ranking heuristic) from calibrated
`breakout_probability` (only populated when validated out-of-sample).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from common import get_screening_config
from indicators import analyze_sma_conditions


def _score_technical(ema_info: dict[str, Any], last: pd.Series, mtf: dict[str, Any] | None) -> tuple[float, list[str], list[str]]:
    pts = 45.0
    sup: list[str] = []
    con: list[str] = []

    al = ema_info["alignment"]
    if al == "bullish_aligned":
        pts += 25
        sup.append("EMA 20 > EMA 50 > EMA 200 (bullish alignment)")
    elif al == "bearish_aligned":
        pts -= 25
        con.append("EMA 20 < EMA 50 < EMA 200 (bearish alignment)")
    else:
        if ema_info["price_above_ema200"]:
            pts += 8
            sup.append("Price above EMA 200")
        else:
            pts -= 10
            con.append("Price below EMA 200")

    if ema_info["golden_cross_recent"]:
        pts += 8
        sup.append(f"Recent Golden Cross ({ema_info['golden_cross_bars_ago']}d ago)")
    if ema_info["death_cross_recent"]:
        pts -= 10
        con.append(f"Recent Death Cross ({ema_info['death_cross_bars_ago']}d ago)")

    if ema_info["slope_ema20_pct"] > 0.3 and ema_info["slope_ema50_pct"] > 0:
        pts += 7
    elif ema_info["slope_ema20_pct"] < -0.5:
        pts -= 6

    rsi = float(last["rsi_14"]) if pd.notna(last["rsi_14"]) else 50.0
    if 48 <= rsi <= 68:
        pts += 8
        sup.append(f"Constructive RSI momentum ({rsi:.1f})")
    elif rsi > 75:
        pts -= 6
        con.append(f"Overbought RSI ({rsi:.1f})")
    elif rsi < 35:
        pts -= 6
        con.append(f"Weak RSI momentum ({rsi:.1f})")

    macd_h = float(last["macd_hist"]) if pd.notna(last["macd_hist"]) else 0.0
    if macd_h > 0:
        pts += 5
        sup.append("Positive MACD histogram")
    else:
        pts -= 4
        con.append("Negative MACD histogram")

    adx = float(last["adx_14"]) if pd.notna(last["adx_14"]) else 18.0
    pdi = float(last["plus_di_14"]) if pd.notna(last["plus_di_14"]) else 20.0
    mdi = float(last["minus_di_14"]) if pd.notna(last["minus_di_14"]) else 20.0
    if adx >= 22 and pdi > mdi:
        pts += 6
        sup.append(f"Trending ADX ({adx:.1f}) with +DI > -DI")
    elif adx >= 25 and mdi > pdi:
        pts -= 8
        con.append(f"Downtrend ADX ({adx:.1f}) with -DI > +DI")

    if mtf:
        if "Strong Bullish" in mtf.get("confluence", ""):
            pts += 8
            sup.append(f"Multi-timeframe confluence: {mtf['confluence']}")
        elif "Bearish" in mtf.get("confluence", ""):
            pts -= 8
            con.append(f"Multi-timeframe headwind: {mtf['confluence']}")
        elif "Mixed" in mtf.get("confluence", ""):
            con.append("Mixed multi-timeframe alignment")

    return float(np.clip(pts, 0.0, 100.0)), sup, con


def _score_breakout(ema_info: dict[str, Any], pat: dict[str, Any], close: float) -> tuple[float, list[str], list[str]]:
    pts = 35.0
    sup: list[str] = []
    con: list[str] = []

    detected = set(pat.get("detected_pattern_names", []))
    bullish_pats = {"vcp": 22, "cup_and_handle": 18, "bull_flag": 18, "ascending_triangle": 16, "double_bottom": 14, "breakout": 20}
    bearish_pats = {"breakdown": -20, "false_breakout": -16, "descending_triangle": -14, "double_top": -14}

    for name, bonus in bullish_pats.items():
        if name in detected:
            pts += bonus
            sup.append(f"Detected pattern: {name.replace('_', ' ').title()}")
    for name, pen in bearish_pats.items():
        if name in detected:
            pts += pen
            con.append(f"Bearish/caution pattern: {name.replace('_', ' ').title()}")

    if ema_info["compression"]:
        pts += 12
        sup.append(f"EMA compression ({ema_info['spread_pct']:.1f}% spread) — potential expansion setup")
    if "consolidation" in detected:
        pts += 10
        sup.append("Tight price consolidation")
    if ema_info["pullback_retest_ema20"] or ema_info["pullback_retest_ema50"]:
        pts += 8
        sup.append("Constructive pullback/retest to dynamic EMA support")

    res = pat.get("nearest_resistance")
    if res and res > close:
        dist_pct = (res - close) / close * 100.0
        if dist_pct <= 4.0:
            pts += 10
            sup.append(f"Near breakout resistance ${res:.2f} ({dist_pct:.1f}% away)")
        elif dist_pct > 15.0:
            pts -= 5
            con.append(f"Far below resistance ${res:.2f} ({dist_pct:.1f}% away)")

    return float(np.clip(pts, 0.0, 100.0)), sup, con


def _score_volume(ind_df: pd.DataFrame, pat: dict[str, Any]) -> tuple[float, list[str], list[str]]:
    pts = 50.0
    sup: list[str] = []
    con: list[str] = []

    rvol = float(ind_df["rvol_20"].iloc[-1]) if pd.notna(ind_df["rvol_20"].iloc[-1]) else 1.0
    if rvol >= 1.5:
        pts += 22
        sup.append(f"Strong volume expansion (RVOL {rvol:.2f}x)")
    elif rvol >= 1.15:
        pts += 12
        sup.append(f"Above-average volume (RVOL {rvol:.2f}x)")
    elif rvol < 0.7:
        pts -= 8
        con.append(f"Light participation (RVOL {rvol:.2f}x)")

    if len(ind_df) >= 21:
        obv_now = float(ind_df["obv"].iloc[-1])
        obv_prev = float(ind_df["obv"].iloc[-21])
        if obv_now > obv_prev:
            pts += 14
            sup.append("Rising 20-day OBV (accumulation)")
        else:
            pts -= 10
            con.append("Falling 20-day OBV (distribution)")

    div = pat.get("price_volume_divergence", "none")
    if div == "bullish_divergence":
        pts += 12
        sup.append("Bullish price-OBV divergence")
    elif div == "bearish_divergence":
        pts -= 15
        con.append("Bearish price-OBV divergence")

    return float(np.clip(pts, 0.0, 100.0)), sup, con


def _score_sentiment(news: list[dict[str, Any]], fund: dict[str, Any]) -> tuple[float, list[str], list[str]]:
    pts = 50.0
    sup: list[str] = []
    con: list[str] = []

    pos_kw = ("beat", "upgrade", "surge", "record", "growth", "raise", "approval", "launch", "buyback", "outperform")
    neg_kw = ("miss", "downgrade", "cut", "lawsuit", "recall", "probe", "warning", "drop", "layoff", "plunge")

    confirmed_catalysts: list[str] = []
    for item in news[:8]:
        t = item.get("title", "").lower()
        if item.get("classification") == "Confirmed Event":
            confirmed_catalysts.append(item["title"])
        if any(k in t for k in pos_kw):
            pts += 5
        if any(k in t for k in neg_kw):
            pts -= 6

    rec = str(fund.get("recommendation_key", "none")).lower()
    if rec in ("strong_buy", "buy"):
        pts += 10
        sup.append(f"Analyst consensus: {rec.replace('_', ' ').title()}")
    elif rec in ("sell", "strong_sell", "underperform"):
        pts -= 10
        con.append(f"Analyst consensus caution: {rec.replace('_', ' ').title()}")

    if confirmed_catalysts:
        sup.append(f"Confirmed catalyst news: {confirmed_catalysts[0][:90]}")

    return float(np.clip(pts, 0.0, 100.0)), sup, con


def classify_setup_category(
    close: float,
    nearest_res: float,
    rvol_20: float,
    detected_patterns: set[str],
    ema_info: dict[str, Any],
    score: float,
    rr_ratio: float,
    failed_filters: list[str],
    cfg: dict[str, Any],
) -> tuple[str, str]:
    """Classify a stock into one of the 6 explicit setup categories.

    Returns (slug, human_label). Weak-volume stocks (RVOL < min_rvol) can NEVER
    be classified as Confirmed breakout.
    """
    if failed_filters:
        return "no_qualifying_setup", "No qualifying setup"

    sel = cfg.get("selection_thresholds", {})
    sc_cfg = cfg.get("setup_categories", {})
    rm_cfg = cfg.get("risk_management", {})

    min_qual = float(sel.get("min_qualifying_score", 58.0))
    early_min = float(sc_cfg.get("early_watchlist_min_score", 52.0))
    min_rvol = float(sc_cfg.get("breakout_confirm_min_rvol", 1.25))
    prep_dist = float(sc_cfg.get("breakout_prep_max_dist_res_pct", 4.5))
    min_rr = float(rm_cfg.get("min_risk_to_reward", 1.5))
    req_rr = bool(sc_cfg.get("require_min_rr_for_breakout", True))

    if "false_breakout" in detected_patterns or "breakdown" in detected_patterns:
        return "failed_breakout", "Failed breakout"

    above_res = close > nearest_res * 1.001 or ("breakout" in detected_patterns)
    dist_res_pct = (nearest_res - close) / max(close, 1e-9) * 100.0 if nearest_res > 0 else 999.0
    rr_ok = (rr_ratio >= min_rr) if req_rr else True

    if above_res:
        if rvol_20 >= min_rvol and score >= min_qual and rr_ok:
            return "confirmed_breakout", "Confirmed breakout"
        if rvol_20 < min_rvol:
            return "breakout_awaiting_confirmation", "Breakout awaiting confirmation"
        return "early_watchlist_candidate", "Early watchlist candidate"

    prep_patterns = {"vcp", "consolidation", "cup_and_handle", "bull_flag", "ascending_triangle", "double_bottom"}
    has_prep = bool(detected_patterns & prep_patterns) or ema_info.get("compression", False)
    if (
        score >= min_qual
        and dist_res_pct <= prep_dist
        and has_prep
        and ema_info.get("price_above_ema50", False)
        and rr_ok
    ):
        return "breakout_preparation", "Breakout preparation"

    if score >= early_min and (ema_info.get("price_above_ema200", False) or has_prep):
        return "early_watchlist_candidate", "Early watchlist candidate"

    return "no_qualifying_setup", "No qualifying setup"


def score_stock(
    ticker: str,
    ind_df: pd.DataFrame,
    ema_info: dict[str, Any],
    patterns: dict[str, Any],
    fund: dict[str, Any],
    sector_score: float,
    news: list[dict[str, Any]] | None = None,
    mtf: dict[str, Any] | None = None,
    market_regime: str = "Sideways",
    cfg: dict[str, Any] | None = None,
    calibrated_breakout_prob: float | None = None,
) -> dict[str, Any]:
    """Score a single stock 0–100 using configurable weights and Stoic discipline guards."""
    cfg = cfg or get_screening_config()
    weights = cfg.get("weights", {})
    liq = cfg.get("liquidity_filters", {})
    fomo = cfg.get("anti_fomo_guards", {})
    rm = cfg.get("risk_management", {})

    last = ind_df.iloc[-1]
    close = float(last["Close"])
    atr = float(last["atr_14"]) if pd.notna(last["atr_14"]) and last["atr_14"] > 0 else close * 0.02
    atr_pct = atr / max(close, 1e-9)
    avg_vol_20 = float(ind_df["Volume"].tail(20).mean())
    avg_dollar_vol_20 = float((ind_df["Close"] * ind_df["Volume"]).tail(20).mean())
    mcap = fund.get("market_cap")
    rsi = float(last["rsi_14"]) if pd.notna(last["rsi_14"]) else 50.0
    daily_ret_pct = (
        (float(ind_df["Close"].iloc[-1]) / float(ind_df["Close"].iloc[-2]) - 1.0) * 100.0
        if len(ind_df) >= 2
        else 0.0
    )

    # Liquidity & market-cap filters
    failed_filters: list[str] = []
    if close < float(liq.get("min_price", 5.0)):
        failed_filters.append(f"Price ${close:.2f} < min ${liq['min_price']}")
    if mcap is not None and mcap < float(liq.get("min_market_cap_usd", 1e9)):
        failed_filters.append(f"Market cap ${mcap/1e9:.2f}B < min ${liq['min_market_cap_usd']/1e9:.2f}B")
    if avg_vol_20 < float(liq.get("min_avg_volume_20d", 300000)):
        failed_filters.append(f"Avg volume {avg_vol_20:,.0f} < min {liq['min_avg_volume_20d']:,}")
    if avg_dollar_vol_20 < float(liq.get("min_avg_dollar_volume_20d", 1e7)):
        failed_filters.append(f"Avg dollar vol ${avg_dollar_vol_20/1e6:.1f}M < min ${liq['min_avg_dollar_volume_20d']/1e6:.1f}M")

    # Component scores
    tech_s, tech_sup, tech_con = _score_technical(ema_info, last, mtf)
    brk_s, brk_sup, brk_con = _score_breakout(ema_info, patterns, close)
    vol_s, vol_sup, vol_con = _score_volume(ind_df, patterns)
    fund_s = float(fund.get("fundamental_score", 50.0))
    sent_s, sent_sup, sent_con = _score_sentiment(news or [], fund)

    # Setup levels: entry zone, target zone, invalidation, risk-to-reward
    # Cap structural invalidation distance by max_stop_atr_multiplier so distant pivots
    # do not yield incoherent Low-Risk labels with sub-1.0 R:R.
    nearest_res = patterns.get("nearest_resistance") or (close + 1.5 * atr)
    nearest_sup = patterns.get("nearest_support") or (close - 2.0 * atr)
    stop_mult = float(rm.get("default_stop_atr_multiplier", 1.8))
    max_stop_mult = float(rm.get("max_stop_atr_multiplier", 2.5))
    tgt_mult = float(rm.get("default_target_atr_multiplier", 3.5))

    structural_stop = nearest_sup * 0.985
    default_stop = close - stop_mult * atr
    max_allowed_stop = close - max_stop_mult * atr
    # Pick tightest reasonable stop between structural support and max ATR cap
    invalidation = max(min(structural_stop, default_stop), max_allowed_stop)
    invalidation = min(invalidation, close * 0.985)
    invalidation = max(invalidation, close * 0.70)
    stop_distance_pct = (close - invalidation) / max(close, 1e-9) * 100.0

    entry_low = round(max(close - 0.5 * atr, invalidation * 1.015), 2)
    entry_high = round(max(close * 1.005, min(nearest_res * 1.01, close + 0.75 * atr)), 2)
    target_low = round(max(nearest_res, close + 2.0 * atr), 2)
    target_high = round(close + tgt_mult * atr, 2)
    risk_ps = max(close - invalidation, 0.01)
    reward_ps = max((target_low + target_high) / 2.0 - close, 0.0)
    rr_ratio = round(reward_ps / risk_ps, 2)

    # Risk score (5% weight) — coherent with BOTH volatility (ATR%), stop distance %, AND earnings risk
    low_atr = float(rm.get("low_risk_max_atr_pct", 0.025))
    med_atr = float(rm.get("medium_risk_max_atr_pct", 0.045))
    low_stop = float(rm.get("low_risk_max_stop_pct", 5.5))
    med_stop = float(rm.get("medium_risk_max_stop_pct", 9.5))

    risk_pts = 65.0
    if atr_pct <= low_atr and stop_distance_pct <= low_stop and not fund.get("earnings_risk"):
        risk_level = "Low"
        risk_pts += 20
    elif atr_pct <= med_atr and stop_distance_pct <= med_stop:
        risk_level = "Medium"
    else:
        risk_level = "High"
        risk_pts -= 20
    if rr_ratio >= float(rm.get("min_risk_to_reward", 1.5)):
        risk_pts += 12
    else:
        risk_pts -= 12
    if fund.get("earnings_risk"):
        risk_pts -= 15
    risk_s = float(np.clip(risk_pts, 0.0, 100.0))

    # Weighted sum
    w_total = sum(float(weights.get(k, 0)) for k in (
        "technical_strength", "breakout_readiness", "volume_confirmation",
        "fundamental_strength", "market_sentiment_catalysts", "sector_strength", "risk_assessment"
    )) or 100.0
    raw_score = (
        tech_s * float(weights.get("technical_strength", 25))
        + brk_s * float(weights.get("breakout_readiness", 20))
        + vol_s * float(weights.get("volume_confirmation", 15))
        + fund_s * float(weights.get("fundamental_strength", 15))
        + sent_s * float(weights.get("market_sentiment_catalysts", 10))
        + float(sector_score) * float(weights.get("sector_strength", 10))
        + risk_s * float(weights.get("risk_assessment", 5))
    ) / w_total

    # Stoic Anti-FOMO penalties
    penalties: list[str] = []
    penalty_pts = 0.0
    if rsi > float(fomo.get("rsi_hard_warning", 78.0)):
        penalty_pts += 10.0
        penalties.append(f"Severe overextension RSI={rsi:.1f} (-10 pts anti-FOMO)")
    elif rsi > float(fomo.get("max_rsi_no_penalty", 72.0)):
        penalty_pts += 4.0
        penalties.append(f"Extended RSI={rsi:.1f} (-4 pts anti-FOMO)")

    if ema_info["dist_ema20_atr"] > float(fomo.get("max_atr_above_ema20_no_penalty", 2.0)):
        p = float(fomo.get("max_atr_above_ema20_penalty_points", 12.0))
        penalty_pts += p
        penalties.append(f"Price {ema_info['dist_ema20_atr']:.2f} ATR above EMA 20 (-{p:.0f} pts anti-FOMO)")

    if daily_ret_pct >= float(fomo.get("unexplained_spike_daily_pct", 8.0)):
        p = float(fomo.get("unexplained_spike_penalty_points", 8.0))
        penalty_pts += p
        penalties.append(f"Large single-day spike +{daily_ret_pct:.1f}% (-{p:.0f} pts chase guard)")

    if fund.get("earnings_risk"):
        p = float(fomo.get("earnings_risk_penalty_points", 5.0))
        penalty_pts += p
        penalties.append(f"Earnings within {fund.get('days_to_earnings')}d (-{p:.0f} pts event risk)")

    final_score = round(float(np.clip(raw_score - penalty_pts, 0.0, 100.0)), 1)
    min_score = float(cfg.get("selection_thresholds", {}).get("min_qualifying_score", 58.0))
    rvol_val = float(last["rvol_20"]) if pd.notna(last["rvol_20"]) else 1.0
    setup_slug, setup_label = classify_setup_category(
        close=close,
        nearest_res=float(nearest_res),
        rvol_20=rvol_val,
        detected_patterns=set(patterns.get("detected_pattern_names", [])),
        ema_info=ema_info,
        score=final_score,
        rr_ratio=rr_ratio,
        failed_filters=failed_filters,
        cfg=cfg,
    )
    qualified = (len(failed_filters) == 0) and (final_score >= min_score) and (setup_slug not in ("failed_breakout", "no_qualifying_setup"))

    if ema_info["alignment"] == "bullish_aligned" or (ema_info["price_above_ema50"] and ema_info["price_above_ema200"]):
        trend_label = "Bullish"
    elif ema_info["alignment"] == "bearish_aligned":
        trend_label = "Bearish"
    else:
        trend_label = "Neutral"

    supporting = tech_sup + brk_sup + vol_sup + fund.get("supports_setup", []) + sent_sup
    contradicting = tech_con + brk_con + vol_con + fund.get("contradicts_setup", []) + sent_con + penalties

    # Catalyst summary
    catalyst = "None confirmed"
    if fund.get("next_earnings_date"):
        catalyst = f"Earnings ({fund['next_earnings_date']})"
    elif news:
        confirmed = [n["title"] for n in news if n.get("classification") == "Confirmed Event"]
        catalyst = confirmed[0][:80] if confirmed else news[0]["title"][:80]

    # Strong company vs strong trading setup distinction
    company_vs_setup = "Strong company & constructive setup" if (fund_s >= 60 and tech_s >= 60) else (
        "Strong company, weaker/unready chart setup" if (fund_s >= 60 and tech_s < 55) else (
            "Constructive chart setup, softer fundamentals" if (fund_s < 50 and tech_s >= 60) else "Mixed company & chart profile"
        )
    )

    return {
        "ticker": ticker.upper(),
        "company_name": fund.get("company_name", ticker.upper()),
        "sector": fund.get("sector", "Unknown"),
        "current_price": round(close, 2),
        "ema_20": round(ema_info["ema_20"], 2),
        "ema_50": round(ema_info["ema_50"], 2),
        "ema_200": round(ema_info["ema_200"], 2),
        **(lambda _sma: {
            "sma_20": round(_sma["sma_20"], 2) if _sma["sma_20"] is not None else None,
            "sma_50": round(_sma["sma_50"], 2) if _sma["sma_50"] is not None else None,
            "sma_200": round(_sma["sma_200"], 2) if _sma["sma_200"] is not None else None,
            "sma_alignment": _sma["sma_alignment"],
        })(analyze_sma_conditions(ind_df)),
        "rsi_14": round(rsi, 2),
        "rvol_20": round(float(last["rvol_20"]) if pd.notna(last["rvol_20"]) else 1.0, 2),
        "atr_14": round(atr, 2),
        "atr_pct": round(atr_pct * 100.0, 2),
        "trend": trend_label,
        "breakout_score": final_score,
        "raw_score": round(raw_score, 1),
        "penalty_points": round(penalty_pts, 1),
        "breakout_probability": calibrated_breakout_prob,  # None unless calibrated
        "breakout_level": round(float(nearest_res), 2),
        "entry_zone_low": entry_low,
        "entry_zone_high": entry_high,
        "target_zone_low": target_low,
        "target_zone_high": target_high,
        "invalidation_level": round(invalidation, 2),
        "stop_distance_pct": round(stop_distance_pct, 2),
        "risk_to_reward": rr_ratio,
        "risk_level": risk_level,
        "setup_category": setup_slug,
        "setup_category_label": setup_label,
        "catalyst": catalyst,
        "company_vs_setup": company_vs_setup,
        "qualified": qualified,
        "failed_filters": failed_filters,
        "component_scores": {
            "technical_strength": round(tech_s, 1),
            "breakout_readiness": round(brk_s, 1),
            "volume_confirmation": round(vol_s, 1),
            "fundamental_strength": round(fund_s, 1),
            "market_sentiment_catalysts": round(sent_s, 1),
            "sector_strength": round(float(sector_score), 1),
            "risk_assessment": round(risk_s, 1),
        },
        "supporting_conditions": supporting[:8],
        "contradicting_conditions": contradicting[:8],
        "invalidation_conditions": [
            f"Daily close below ${invalidation:.2f} (below support/ATR stop buffer)",
            f"Breakdown below EMA 50 (${ema_info['ema_50']:.2f}) on elevated volume",
            "Broad market shift to Bearish / Risk-off regime",
        ],
        "market_regime_impact": f"Evaluated under regime: {market_regime}",
        "detected_patterns": patterns.get("detected_pattern_names", []),
        "ema_alignment": ema_info["alignment"],
    }


def rank_watchlist(scored_stocks: list[dict[str, Any]], cfg: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Select up to 10 qualifying setups with sector-diversity caps and transparent filter summary."""
    cfg = cfg or get_screening_config()
    sel_cfg = cfg.get("selection_thresholds", {})
    max_size = int(sel_cfg.get("max_watchlist_size", 10))
    max_per_sec = int(sel_cfg.get("max_per_sector", 3))
    min_score = float(sel_cfg.get("min_qualifying_score", 58.0))

    qualifying = [s for s in scored_stocks if s["qualified"]]
    qualifying.sort(key=lambda x: x["breakout_score"], reverse=True)

    selected: list[dict[str, Any]] = []
    sec_counts: dict[str, int] = {}
    for item in qualifying:
        if len(selected) >= max_size:
            break
        sec = item.get("sector", "Unknown")
        if sec_counts.get(sec, 0) >= max_per_sec:
            continue
        selected.append(item)
        sec_counts[sec] = sec_counts.get(sec, 0) + 1

    explanation = {
        "strategy_version": cfg.get("strategy_version", "v1.0.0"),
        "total_scanned": len(scored_stocks),
        "passed_liquidity_filters": sum(1 for s in scored_stocks if not s["failed_filters"]),
        "qualifying_above_threshold": len(qualifying),
        "selected_count": len(selected),
        "min_qualifying_score": min_score,
        "max_watchlist_size": max_size,
        "max_per_sector": max_per_sec,
        "weights": cfg.get("weights", {}),
        "liquidity_filters": cfg.get("liquidity_filters", {}),
        "zero_setup_notice": (
            "No stocks met all liquidity and Stoic discipline thresholds; watchlist intentionally left empty."
            if len(selected) == 0
            else None
        ),
    }
    return selected, explanation
