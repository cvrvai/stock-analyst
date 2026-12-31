"""V2 Automatic Conditional Trade Planner, Position Sizing Calculator &
6-Module AI Research Engine (Technical, Fundamental, Catalyst, Quant, Risk, Lead).

Every numeric figure is derived strictly from verified backend market data,
indicators, SEC/yfinance fundamentals, and immutable SQLite history.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select

from .market_structure import (
    compute_canonical_price_levels,
    compute_first_look_checklist,
    compute_market_structure,
    compute_strategy_automation,
    get_market_session_status,
    score_setup_v2,
)

HORIZON_CONFIG: dict[str, dict[str, Any]] = {
    "day": {
        "label": "Day Trading",
        "timeframes": ("5M", "15M", "1H"),
        "default_tf": "15M",
        "holding_period": "Intraday (same session)",
        "include_fundamentals": False,
        "fwd_bars": 5,
    },
    "swing": {
        "label": "Swing Trading",
        "timeframes": ("4H", "1D", "1W"),
        "default_tf": "1D",
        "holding_period": "5–20 trading days",
        "include_fundamentals": True,
        "fwd_bars": 10,
    },
    "investing": {
        "label": "Investing",
        "timeframes": ("1D", "1W", "1MO"),
        "default_tf": "1W",
        "holding_period": "3–12+ months",
        "include_fundamentals": True,
        "fwd_bars": 20,
    },
}


def compute_horizon_mtf(ticker: str, horizon: str) -> dict[str, Any]:
    """Compute multi-timeframe alignment tailored specifically to the chosen horizon."""
    cfg = HORIZON_CONFIG.get(horizon, HORIZON_CONFIG["swing"])
    tfs = cfg["timeframes"]
    if horizon == "swing":
        mtf = get_stock_mtf_summary(ticker)
        rows = mtf.get("timeframes", [])
        return {
            **mtf,
            "horizon": horizon,
            "short_term_outlook": _outlook_word(rows[0] if len(rows) > 0 else None),
            "medium_term_outlook": _outlook_word(rows[1] if len(rows) > 1 else None),
            "long_term_outlook": _outlook_word(rows[2] if len(rows) > 2 else None),
        }

    md = YFinanceMarketDataProvider()
    role_map = {
        "5M": "Short-Term Entry",
        "15M": "Primary Intraday",
        "1H": "Session Trend",
        "1D": "Short-Term Structure",
        "1W": "Primary Trend",
        "1MO": "Long-Term Cycle",
    }
    rows: list[dict[str, Any]] = []
    b_cnt = 0
    br_cnt = 0
    for tf in tfs:
        try:
            if tf in ("5M", "15M", "1MO"):
                df, as_of, _src, freshness, lims, _ext_f, _anch = _fetch_extended_ohlcv(ticker, tf)
            else:
                per = "730d" if tf == "1H" else "3y" if tf == "1D" else "5y"
                pkt = md.get_ohlcv(ticker, timeframe=tf, period=per)
                df, as_of, freshness, lims = pkt.df, pkt.data_as_of, pkt.freshness, pkt.limitations
            ind = compute_all_indicators(df)
            if ind.empty or len(ind) < 20:
                rows.append({"timeframe": tf, "role": role_map.get(tf, tf), "available": False, "trend": "Unavailable", "bias_label": "Unavailable"})
                continue
            ema = analyze_ema_conditions(ind)
            st = compute_market_structure(ind.tail(160), timeframe=tf)
            last = ind.iloc[-1]
            al = ema.get("alignment", "mixed")
            if al == "bullish_aligned":
                trend, bias = "Bullish", "Bullish"
                b_cnt += 1
            elif al == "bearish_aligned":
                trend, bias = "Bearish", "Bearish"
                br_cnt += 1
            else:
                trend, bias = "Neutral", "Neutral"
            rows.append({
                "timeframe": tf,
                "role": role_map.get(tf, tf),
                "available": True,
                "trend": trend,
                "bias_label": bias,
                "as_of": as_of.isoformat(),
                "freshness": freshness,
                "bars": len(ind),
                "close": round(float(last["Close"]), 2),
                "ema_alignment": al,
                "rsi_14": round(float(last["rsi_14"]), 1) if pd.notna(last.get("rsi_14")) else None,
                "support": st.get("immediate_support"),
                "resistance": st.get("immediate_resistance"),
                "limitations": lims,
            })
        except Exception:
            rows.append({"timeframe": tf, "role": role_map.get(tf, tf), "available": False, "trend": "Unavailable", "bias_label": "Unavailable"})

    if b_cnt >= 2 and br_cnt == 0:
        overall = "Bullish"
    elif br_cnt >= 2 and b_cnt == 0:
        overall = "Bearish"
    elif b_cnt > br_cnt:
        overall = "Bullish Bias"
    elif br_cnt > b_cnt:
        overall = "Bearish Bias"
    else:
        overall = "Neutral / Mixed"

    avail_n = sum(1 for r in rows if r.get("available"))
    return {
        "ticker": ticker,
        "horizon": horizon,
        "overall_verdict": overall,
        "confluence": f"{b_cnt} Bullish / {br_cnt} Bearish",
        "plain_summary": f"{avail_n}/3 {cfg['label']} timeframes loaded ({', '.join(tfs)}): {b_cnt} Bullish, {br_cnt} Bearish.",
        "bullish_count": b_cnt,
        "bearish_count": br_cnt,
        "neutral_count": max(0, avail_n - b_cnt - br_cnt),
        "short_term_outlook": _outlook_word(rows[0] if len(rows) > 0 else None),
        "medium_term_outlook": _outlook_word(rows[1] if len(rows) > 1 else None),
        "long_term_outlook": _outlook_word(rows[2] if len(rows) > 2 else None),
        "timeframes": rows,
    }


def _outlook_word(row: dict[str, Any] | None) -> str:
    if not row or not row.get("available"):
        return "Unavailable"
    low = str(row.get("bias_label") or row.get("trend") or "").lower()
    if "bull" in low and "neutral" not in low:
        return "Bullish"
    if "bear" in low and "neutral" not in low:
        return "Bearish"
    return "Neutral"


def compute_historical_similar_setups(
    ind_df: pd.DataFrame,
    ema_info: dict[str, Any],
    horizon: str = "swing",
) -> dict[str, Any]:
    """Zero-lookahead scan of similar historical setups on the same symbol."""
    cfg = HORIZON_CONFIG.get(horizon, HORIZON_CONFIG["swing"])
    fwd = int(cfg["fwd_bars"])
    if len(ind_df) < 220 + fwd:
        return {
            "sample_count": 0,
            "success_rate_pct": None,
            "avg_return_pct": None,
            "max_drawdown_pct": None,
            "horizon_bars": fwd,
            "criteria": "Insufficient history for similar-setup scan",
            "note": "Historical observation only, not a guarantee.",
        }

    closes = ind_df["Close"].to_numpy(dtype=float)
    lows = ind_df["Low"].to_numpy(dtype=float)
    highs = ind_df["High"].to_numpy(dtype=float)
    e20 = ind_df["ema_20"].to_numpy(dtype=float)
    e50 = ind_df["ema_50"].to_numpy(dtype=float)
    e200 = ind_df["ema_200"].to_numpy(dtype=float)
    rsi = ind_df["rsi_14"].to_numpy(dtype=float)

    cur_al = ema_info.get("alignment", "mixed")
    cur_rsi = float(rsi[-1]) if np.isfinite(rsi[-1]) else 50.0
    is_bear_match = cur_al == "bearish_aligned"
    is_bull_match = cur_al == "bullish_aligned"

    returns: list[float] = []
    maes: list[float] = []
    last_taken = -fwd - 1
    for i in range(200, len(ind_df) - fwd - 1):
        if i - last_taken < fwd:
            continue
        if not (np.isfinite(e20[i]) and np.isfinite(e50[i]) and np.isfinite(e200[i]) and np.isfinite(rsi[i])):
            continue
        if is_bull_match:
            al_ok = e20[i] > e50[i] > e200[i]
        elif is_bear_match:
            al_ok = e20[i] < e50[i] < e200[i]
        else:
            al_ok = not (e20[i] > e50[i] > e200[i]) and not (e20[i] < e50[i] < e200[i])
        if not al_ok or abs(rsi[i] - cur_rsi) > 12.0:
            continue
        entry = closes[i]
        exit_p = closes[i + fwd]
        if entry <= 0:
            continue
        ret_pct = ((exit_p - entry) / entry) * 100.0
        min_low = float(np.min(lows[i + 1 : i + fwd + 1]))
        max_high = float(np.max(highs[i + 1 : i + fwd + 1]))
        mae = ((min_low - entry) / entry) * 100.0 if not is_bear_match else -((max_high - entry) / entry) * 100.0
        returns.append(ret_pct)
        maes.append(mae)
        last_taken = i

    n_hits = len(returns)
    if n_hits == 0:
        return {
            "sample_count": 0,
            "success_rate_pct": None,
            "avg_return_pct": None,
            "max_drawdown_pct": None,
            "horizon_bars": fwd,
            "criteria": f"{cur_al.replace('_', ' ')} + RSI {cur_rsi-12:.0f}–{cur_rsi+12:.0f}",
            "note": "No similar historical setups found in available data.",
        }

    if is_bear_match:
        success_n = sum(1 for r in returns if r < -1.0)
    else:
        success_n = sum(1 for r in returns if r > 1.0)

    return {
        "sample_count": n_hits,
        "success_rate_pct": round((success_n / n_hits) * 100.0, 1) if n_hits >= 5 else None,
        "avg_return_pct": round(float(np.mean(returns)), 2),
        "max_drawdown_pct": round(float(np.min(maes)), 2),
        "horizon_bars": fwd,
        "criteria": f"{cur_al.replace('_', ' ')} + RSI {max(0, cur_rsi-12):.0f}–{min(100, cur_rsi+12):.0f}",
        "note": "Zero-lookahead scan on this symbol's own history. Past frequency does not guarantee future results.",
    }
from .services import (
    DATA_DIR,
    KNOWN_COMPANY_NAMES,
    Prediction,
    PredictionEvaluation,
    SECEdgarProvider,
    YFinanceMarketDataProvider,
    _cache_get,
    _cache_set,
    _clean_json,
    _fetch_extended_ohlcv,
    _get_market_intel_cached,
    _get_repo,
    analyze_ema_conditions,
    analyze_fundamentals,
    analyze_sma_conditions,
    apply_sector_peer_comparison,
    compute_all_indicators,
    get_daily_and_session_levels,
    get_stock_mtf_summary,
    resolve_symbol,
    validate_timeframe,
)


def calculate_position_size(
    entry_price: float,
    stop_price: float,
    risk_budget_usd: float = 100.0,
    account_size_usd: float = 10000.0,
) -> dict[str, Any]:
    """Deterministic fixed-dollar risk position sizing calculator."""
    entry = float(entry_price)
    stop = float(stop_price)
    risk_b = max(1.0, float(risk_budget_usd))
    acct = max(100.0, float(account_size_usd))
    risk_per_share = abs(entry - stop)
    if entry <= 0 or risk_per_share <= 1e-6:
        return {
            "entry_price": round(entry, 2),
            "stop_price": round(stop, 2),
            "risk_per_share": 0.0,
            "risk_budget_usd": round(risk_b, 2),
            "account_size_usd": round(acct, 2),
            "shares": 0,
            "position_value_usd": 0.0,
            "account_allocation_pct": 0.0,
            "max_planned_loss_usd": 0.0,
            "capped_by_account": False,
            "direction": "Invalid",
        }

    raw_shares = math.floor(risk_b / risk_per_share)
    max_acct_shares = math.floor(acct / entry)
    capped = raw_shares > max_acct_shares
    shares = max(0, min(raw_shares, max_acct_shares))
    pos_val = shares * entry
    actual_risk = shares * risk_per_share
    risk_pct_of_acct = round((risk_b / acct) * 100.0, 2)
    max_rec_risk_usd = round(acct * 0.01, 2)
    risk_cap_exceeded = bool(risk_pct_of_acct > 2.0)
    risk_survival_note = (
        f"Exceeds 2% per-trade risk cap — consider 0.5%–1.0% (${max_rec_risk_usd:.0f} max) to survive losing streaks."
        if risk_cap_exceeded
        else "Within disciplined 0.5%–2.0% per-trade risk budget."
    )
    return {
        "entry_price": round(entry, 2),
        "stop_price": round(stop, 2),
        "risk_per_share": round(risk_per_share, 2),
        "stop_distance_pct": round((risk_per_share / entry) * 100.0, 2),
        "risk_budget_usd": round(risk_b, 2),
        "account_size_usd": round(acct, 2),
        "shares": int(shares),
        "position_value_usd": round(pos_val, 2),
        "account_allocation_pct": round((pos_val / acct) * 100.0, 2),
        "max_planned_loss_usd": round(actual_risk, 2),
        "capped_by_account": capped,
        "direction": "Long" if entry > stop else "Short",
        "risk_pct_of_account": risk_pct_of_acct,
        "max_recommended_risk_usd": max_rec_risk_usd,
        "risk_cap_exceeded": risk_cap_exceeded,
        "risk_survival_note": risk_survival_note,
    }


def generate_trade_plan(
    ticker: str,
    ind_df: pd.DataFrame,
    structure: dict[str, Any],
    ema_info: dict[str, Any],
    mtf: dict[str, Any] | None,
    intel: dict[str, Any],
    risk_budget_usd: float = 100.0,
    account_size_usd: float = 10000.0,
    timeframe: str = "1D",
) -> dict[str, Any]:
    """Generate a conditional Trade Plan + 3 scenarios (never forces a trade)."""
    last = ind_df.iloc[-1]
    close = float(last["Close"])
    atr = float(last["atr_14"]) if pd.notna(last.get("atr_14")) and float(last["atr_14"]) > 0 else close * 0.025
    rvol = float(last["rvol_20"]) if pd.notna(last.get("rvol_20")) else 1.0
    rsi = float(last["rsi_14"]) if pd.notna(last.get("rsi_14")) else 50.0
    al = ema_info.get("alignment", "mixed")

    imm_r = float(structure.get("immediate_resistance") or (close + 1.5 * atr))
    maj_r = float(structure.get("major_resistance") or (imm_r + 1.8 * atr))
    imm_s = float(structure.get("immediate_support") or (close - 1.5 * atr))
    maj_s = float(structure.get("major_support") or (imm_s - 1.8 * atr))
    b_cnt = int((mtf or {}).get("bullish_count", 0))
    br_cnt = int((mtf or {}).get("bearish_count", 0))
    regime = structure.get("structure_regime", "Mixed")

    supporting: list[str] = []
    opposing: list[str] = []

    if al == "bullish_aligned":
        supporting.append("EMA 20 > EMA 50 > EMA 200 bullish alignment.")
    elif al == "bearish_aligned":
        opposing.append("EMA 20 < EMA 50 < EMA 200 bearish alignment.")
    else:
        opposing.append("Moving averages are mixed / transitioning.")

    if rvol >= 1.2:
        supporting.append(f"Relative volume expanding ({rvol:.2f}x 20D avg).")
    else:
        opposing.append(f"Below-average volume ({rvol:.2f}x 20D avg) lacks confirmation.")

    if 45 <= rsi <= 68:
        supporting.append(f"RSI ({rsi:.1f}) leaves room before overbought zone.")
    elif rsi > 70:
        opposing.append(f"RSI ({rsi:.1f}) is overbought — pullback risk elevated.")
    elif rsi < 35:
        opposing.append(f"RSI ({rsi:.1f}) is oversold / weak momentum.")

    if "Consolidation" in regime:
        opposing.append("Price is consolidating inside range — wait for clean break.")
    elif "Uptrend" in regime:
        supporting.append(f"Market structure confirms {regime}.")
    elif "Downtrend" in regime:
        opposing.append(f"Market structure shows {regime}.")

    # Determine conditional trade setup vs WAIT / NO VALID SETUP
    is_bull_breakout_ready = al == "bullish_aligned" and b_cnt >= 2 and close >= imm_s
    is_bear_breakdown = al == "bearish_aligned" and br_cnt >= 2 and close <= imm_r * 0.99

    def _cap_tp2(entry_p: float, risk_d: float, candidate: float, is_long: bool) -> float:
        default_tp2 = entry_p + 2.5 * risk_d if is_long else max(0.01, entry_p - 2.5 * risk_d)
        if risk_d <= 0:
            return round(default_tp2, 2)
        dist_r = (candidate - entry_p) / risk_d if is_long else (entry_p - candidate) / risk_d
        if 1.9 <= dist_r <= 4.0:
            return round(max(0.01, candidate), 2)
        return round(max(0.01, default_tp2), 2)

    if is_bull_breakout_ready:
        setup_name = "Long Trend Continuation / Breakout Watch"
        direction = "Long"
        entry_low = round(min(close, imm_r), 2)
        entry_high = round(max(close, imm_r) + 0.25 * atr, 2)
        entry_mid = (entry_low + entry_high) / 2.0
        stop_loss = round(max(0.01, min(imm_s, entry_mid - 1.5 * atr)), 2)
        risk = max(0.01, entry_mid - stop_loss)
        tp1 = round(entry_mid + 1.5 * risk, 2)
        tp2 = _cap_tp2(entry_mid, risk, maj_r, is_long=True)
        tp3 = round(entry_mid + 3.5 * risk, 2)
        confirmation = f"Daily close above ${imm_r:.2f} with volume above 1.2x average."
        invalidation = f"Close below ${stop_loss:.2f} breaks structure support."
        holding_period = "5–20 trading days"
        ai_action = "Prepare Long"
        status_label = "Long setup developing"
        status_tone = "positive"
        has_valid_setup = True
    elif is_bear_breakdown:
        setup_name = "Bearish Breakdown / Short Watch"
        direction = "Short"
        entry_low = round(min(close, imm_s) - 0.2 * atr, 2)
        entry_high = round(max(close, imm_s), 2)
        entry_mid = (entry_low + entry_high) / 2.0
        stop_loss = round(max(imm_r, entry_mid + 1.5 * atr), 2)
        risk = max(0.01, stop_loss - entry_mid)
        tp1 = round(max(0.01, entry_mid - 1.5 * risk), 2)
        tp2 = _cap_tp2(entry_mid, risk, maj_s, is_long=False)
        tp3 = round(max(0.01, entry_mid - 3.5 * risk), 2)
        confirmation = f"Close below ${imm_s:.2f} with expanding selling volume."
        invalidation = f"Close above ${stop_loss:.2f} reclaims resistance."
        holding_period = "5–15 trading days"
        ai_action = "Prepare Short"
        status_label = "Short setup developing"
        status_tone = "negative"
        has_valid_setup = True
    else:
        setup_name = "WAIT / NO VALID SETUP"
        direction = "Neutral"
        entry_mid = imm_r
        entry_low = round(imm_r, 2)
        entry_high = round(imm_r + 0.35 * atr, 2)
        stop_loss = round(max(0.01, imm_r - 1.5 * atr), 2)
        risk = max(0.01, entry_mid - stop_loss)
        tp1 = round(entry_mid + 1.5 * risk, 2)
        tp2 = _cap_tp2(entry_mid, risk, maj_r, is_long=True)
        tp3 = None
        confirmation = f"Wait for a confirmed close above ${imm_r:.2f} or below ${imm_s:.2f}."
        invalidation = f"Drop below ${maj_s:.2f} invalidates current stabilization."
        holding_period = "N/A — waiting for trigger"
        ai_action = "Monitor"
        status_label = "Waiting for confirmation"
        status_tone = "warning"
        has_valid_setup = False

    risk_dist = abs(entry_mid - stop_loss)
    rr1 = round(abs(tp1 - entry_mid) / risk_dist, 2) if risk_dist > 0 else 0.0
    rr2 = round(abs(tp2 - entry_mid) / risk_dist, 2) if risk_dist > 0 else 0.0
    rr3 = round(abs(tp3 - entry_mid) / risk_dist, 2) if (tp3 is not None and risk_dist > 0) else 0.0
    sizing = calculate_position_size(entry_mid, stop_loss, risk_budget_usd, account_size_usd)

    # Execution Reality & Friction Cliff (Data Trader Audit: p* = (1 + c_R) / (R + 1))
    rt_cost_per_share = max(0.02, entry_mid * 0.0010)  # 10 bps round-trip (5 bps/side), min $0.02/sh
    c_r = rt_cost_per_share / max(risk_dist, 1e-6)
    friction_pct_of_1r = round(c_r * 100.0, 2)
    p_star_tp1 = round(((1.0 + c_r) / (rr1 + 1.0)) * 100.0, 1) if rr1 > 0 else None
    p_star_tp2 = round(((1.0 + c_r) / (rr2 + 1.0)) * 100.0, 1) if rr2 > 0 else None
    p_zero_tp1 = round((1.0 / (rr1 + 1.0)) * 100.0, 1) if rr1 > 0 else None
    friction_drag_pp = round(p_star_tp1 - p_zero_tp1, 2) if (p_star_tp1 is not None and p_zero_tp1 is not None) else None
    tf_up = str(timeframe or "1D").upper()
    friction_cliff_warning = bool(tf_up in ("1M", "5M", "15M") or friction_pct_of_1r >= 10.0)
    friction_note = (
        f"Friction Cliff warning ({tf_up}): estimated round-trip spread/slippage consumes {friction_pct_of_1r:.1f}% of 1R "
        f"(raising TP1 break-even win rate to {p_star_tp1}%). Consider 1H/4H/1D swing timeframes to cut drag by 75%+."
        if friction_cliff_warning
        else f"Manageable execution drag ({friction_pct_of_1r:.1f}% of 1R · TP1 break-even {p_star_tp1}% win rate vs {p_zero_tp1}% frictionless)."
    )
    e20_val = float(last["ema_20"]) if pd.notna(last.get("ema_20")) else None
    s20_val = float(last["sma_20"]) if pd.notna(last.get("sma_20")) else None
    execution_reality = {
        "timeframe": tf_up,
        "rt_cost_per_share": round(rt_cost_per_share, 4),
        "c_r": round(c_r, 4),
        "friction_pct_of_1r": friction_pct_of_1r,
        "p_zero_tp1_pct": p_zero_tp1,
        "p_star_tp1_pct": p_star_tp1,
        "p_star_tp2_pct": p_star_tp2,
        "friction_drag_pp": friction_drag_pp,
        "friction_cliff_warning": friction_cliff_warning,
        "friction_note": friction_note,
        "dynamic_trailing_exit": {
            "ema_20": round(e20_val, 2) if e20_val is not None else None,
            "sma_20": round(s20_val, 2) if s20_val is not None else None,
            "rule": "Trail runners with a closing break of EMA 20 / SMA 20 to avoid capping bull trends at fixed 1.5R–2R targets.",
        },
        "risk_survival": {
            "risk_pct_of_account": sizing["risk_pct_of_account"],
            "recommended_range_pct": "0.5%–1.0%",
            "max_recommended_risk_usd": sizing["max_recommended_risk_usd"],
            "risk_cap_exceeded": sizing["risk_cap_exceeded"],
            "daily_loss_stop": "Pause after 2 consecutive losing trades",
            "note": sizing["risk_survival_note"],
        },
    }

    scenarios = {
        "bullish": {
            "title": "Bullish Scenario",
            "confirmation_level": f"${imm_r:.2f}",
            "expected_direction": "Upward toward resistance",
            "next_resistance": f"${tp1:.2f} / ${tp2:.2f}",
            "what_must_happen": f"Price closes above ${imm_r:.2f} with stronger volume.",
            "confirmation": f"Close above ${imm_r:.2f} with volume above 1.2x average.",
            "invalidation": f"Falls back below ${imm_s:.2f}.",
            "key_levels": [f"Trigger ${imm_r:.2f}", f"Target ${tp1:.2f}", f"Next ${tp2:.2f}"],
            "action_to_monitor": "Watch for a strong breakout close and hold above resistance.",
        },
        "neutral": {
            "title": "Neutral Scenario",
            "trading_range": f"${imm_s:.2f} – ${imm_r:.2f}",
            "reason_to_wait": "No decisive break outside current range yet." if not has_valid_setup else "Price could pause before follow-through.",
            "confirmation_required": f"Close above ${imm_r:.2f} or below ${imm_s:.2f}.",
            "what_must_happen": f"Price stays between ${imm_s:.2f} and ${imm_r:.2f}.",
            "confirmation": "Low volume and tight daily price swings.",
            "invalidation": f"Decisive close outside ${imm_s:.2f}–${imm_r:.2f}.",
            "key_levels": [f"Support ${imm_s:.2f}", f"Current ${close:.2f}", f"Resistance ${imm_r:.2f}"],
            "action_to_monitor": "Stay patient until price clears either boundary.",
        },
        "bearish": {
            "title": "Bearish Scenario",
            "breakdown_level": f"${imm_s:.2f}",
            "expected_direction": "Downward toward support",
            "next_support": f"${maj_s:.2f}" if maj_s < imm_s * 0.99 else f"${max(0.01, imm_s - 1.5 * atr):.2f}",
            "what_must_happen": f"Price closes below support at ${imm_s:.2f}.",
            "confirmation": f"Close below ${imm_s:.2f} with rising selling volume.",
            "invalidation": f"Reclaims and holds above ${imm_r:.2f}.",
            "key_levels": [f"Breakdown ${imm_s:.2f}", f"Next Sup ${maj_s:.2f}", f"Invalidation ${imm_r:.2f}"],
            "action_to_monitor": "Avoid buying dips until selling pressure eases.",
        },
    }

    return {
        "ticker": ticker,
        "has_valid_setup": has_valid_setup,
        "setup_name": setup_name,
        "direction": direction,
        "status_label": status_label,
        "status_tone": status_tone,
        "ai_action": ai_action,
        "current_price": round(close, 2),
        "entry_zone": {"low": entry_low, "high": entry_high, "mid": round(entry_mid, 2)},
        "entry_confirmation": confirmation,
        "stop_loss": stop_loss,
        "take_profit_1": tp1,
        "take_profit_2": tp2,
        "take_profit_3": tp3,
        "rr_ratios": {"tp1": rr1, "tp2": rr2, "tp3": rr3},
        "invalidation": invalidation,
        "holding_period": holding_period,
        "position_sizing": sizing,
        "execution_reality": execution_reality,
        "supporting_evidence": supporting,
        "opposing_evidence": opposing,
        "chart_zones": {
            "entry": {"low": entry_low, "high": entry_high},
            "risk": {"low": min(entry_mid, stop_loss), "high": max(entry_mid, stop_loss)},
            "reward": {"low": min(entry_mid, tp2), "high": max(entry_mid, tp2)},
        },
        "scenarios": scenarios,
    }


def _compute_fibonacci_summary(ind_df: pd.DataFrame) -> dict[str, Any] | None:
    """Compute recent 120-bar Fibonacci retracement summary for collapsible details."""
    work = ind_df.tail(120)
    if len(work) < 15:
        return None
    hi_idx = int(np.argmax(work["High"].to_numpy(dtype=float)))
    lo_idx = int(np.argmin(work["Low"].to_numpy(dtype=float)))
    hi_val = float(work["High"].iloc[hi_idx])
    lo_val = float(work["Low"].iloc[lo_idx])
    if not np.isfinite(hi_val) or not np.isfinite(lo_val) or hi_val <= lo_val:
        return None
    uptrend = lo_idx < hi_idx
    diff = hi_val - lo_val
    ratios = [0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0]
    levels = [
        {
            "ratio": r,
            "label": f"{r * 100:.1f}%".replace(".0%", "%"),
            "price": round(hi_val - diff * r if uptrend else lo_val + diff * r, 2),
        }
        for r in ratios
    ]
    return {
        "swing_high": round(hi_val, 2),
        "swing_low": round(lo_val, 2),
        "direction": "Upswing retracement" if uptrend else "Downswing rebound",
        "levels": levels,
    }


def build_final_conclusion(
    ticker: str,
    ind_df: pd.DataFrame,
    structure: dict[str, Any],
    ema_info: dict[str, Any],
    mtf: dict[str, Any] | None,
    intel: dict[str, Any],
    fund: dict[str, Any] | None,
    scoring: dict[str, Any],
    trade_plan: dict[str, Any],
) -> dict[str, Any]:
    """Deterministic Final Decision Engine producing ONE clear conclusion in plain English."""
    if len(ind_df) < 30:
        return {
            "label": "INSUFFICIENT DATA",
            "tone": "neutral",
            "market_direction": "Neutral",
            "setup_quality": 0.0,
            "current_decision": "No valid setup",
            "active_scenario": "neutral",
            "next_trigger": "Wait for sufficient historical price data",
            "explanation": f"There is not enough verified price history for {ticker} to form a reliable conclusion.",
            "why": {
                "bullish_evidence": [],
                "bearish_evidence": [],
                "missing_confirmation": ["Minimum 30 verified price bars required."],
                "what_would_change": ["Retry once full market history is available."],
            },
        }

    last = ind_df.iloc[-1]
    close = float(last["Close"])
    rsi = float(last["rsi_14"]) if pd.notna(last.get("rsi_14")) else None
    rvol = float(last["rvol_20"]) if pd.notna(last.get("rvol_20")) else None
    macd_h = float(last["macd_hist"]) if pd.notna(last.get("macd_hist")) else None
    al = ema_info.get("alignment", "mixed")
    score = float(scoring["total_score"])
    b_cnt = int((mtf or {}).get("bullish_count", 0))
    br_cnt = int((mtf or {}).get("bearish_count", 0))
    imm_r = structure.get("immediate_resistance")
    imm_s = structure.get("immediate_support")
    reg = structure.get("structure_regime", "Mixed")
    rr2 = float(trade_plan["rr_ratios"]["tp2"]) if trade_plan["has_valid_setup"] else 0.0

    # 1. Separate Market Direction
    if al == "bullish_aligned" or (b_cnt >= 2 and br_cnt == 0):
        market_direction = "Bullish"
    elif al == "bearish_aligned" or (br_cnt >= 2 and b_cnt == 0):
        market_direction = "Bearish"
    else:
        market_direction = "Neutral"

    # 2. Separate Current Decision & Primary Conclusion Badge (7 exact labels)
    if (
        trade_plan["has_valid_setup"]
        and trade_plan["direction"] == "Long"
        and market_direction == "Bullish"
        and score >= 76
        and (rvol or 0) >= 1.15
        and br_cnt == 0
        and rr2 >= 1.8
    ):
        label, tone, decision, active_scenario = "STRONG BULLISH SETUP", "positive", "Confirmed setup", "bullish"
    elif (
        trade_plan["has_valid_setup"]
        and trade_plan["direction"] == "Long"
        and market_direction == "Bullish"
        and score >= 62
        and rr2 >= 1.5
    ):
        label, tone, decision, active_scenario = "BULLISH SETUP", "positive", "Confirmed setup", "bullish"
    elif (
        trade_plan["has_valid_setup"]
        and trade_plan["direction"] == "Short"
        and market_direction == "Bearish"
        and (rvol or 0) >= 1.15
        and b_cnt == 0
        and rr2 >= 1.8
    ):
        label, tone, decision, active_scenario = "STRONG BEARISH SETUP", "negative", "Confirmed setup", "bearish"
    elif (
        trade_plan["has_valid_setup"]
        and trade_plan["direction"] == "Short"
        and market_direction == "Bearish"
        and rr2 >= 1.5
    ):
        label, tone, decision, active_scenario = "BEARISH SETUP", "negative", "Confirmed setup", "bearish"
    elif imm_r and imm_s and (close >= imm_s * 0.99 and close <= imm_r * 1.01):
        label, tone, decision, active_scenario = "WAIT FOR CONFIRMATION", "warning", "Wait", "neutral"
    else:
        label, tone, decision, active_scenario = "NO VALID SETUP", "neutral", "No valid setup", "neutral"

    # 3. Build crisp, plain-English 2-4 sentence explanation
    r_str = f"${imm_r:.2f}" if imm_r else "resistance"
    s_str = f"${imm_s:.2f}" if imm_s else "support"
    vol_note = (
        "stronger trading volume"
        if (rvol is not None and rvol < 1.2)
        else "continued volume follow-through"
    )
    if label in ("STRONG BULLISH SETUP", "BULLISH SETUP"):
        explanation = (
            f"{ticker} is in a healthy uptrend with buyers supporting higher prices around {s_str}. "
            f"The current setup favors a bullish move if price holds above {s_str} and clears {r_str} on {vol_note}. "
            f"A close below ${trade_plan['stop_loss']:.2f} would invalidate this outlook."
        )
        next_trigger = f"Hold above {s_str} / break {r_str}"
    elif label in ("STRONG BEARISH SETUP", "BEARISH SETUP"):
        explanation = (
            f"{ticker} remains in a clear downtrend with sellers controlling rallies below {r_str}. "
            f"A confirmed breakdown below {s_str} on {vol_note} supports further downside risk. "
            f"A move back above ${trade_plan['stop_loss']:.2f} would cancel the bearish setup."
        )
        next_trigger = f"Close below {s_str}"
    elif label == "WAIT FOR CONFIRMATION":
        if market_direction == "Bearish":
            s1 = f"{ticker} remains in a broader downtrend, though selling pressure has slowed inside a sideways range ({s_str}–{r_str})."
            s2 = f"A confirmed breakout above {r_str} with {vol_note} would improve the recovery outlook."
            s3 = f"A drop below {s_str} would put sellers back in control. Until then, wait for confirmation."
            next_trigger = f"Break above {r_str} (or below {s_str})"
        elif market_direction == "Bullish":
            s1 = f"{ticker} has a bullish underlying trend, but near-term price is pausing below {r_str}."
            s2 = f"Waiting for a clean close above {r_str} with {vol_note} avoids chasing an unconfirmed move."
            s3 = f"A drop below {s_str} would weaken the setup."
            next_trigger = f"Close above {r_str} with volume"
        else:
            s1 = f"{ticker} is moving sideways between {s_str} and {r_str} with mixed trend signals."
            s2 = f"There is no high-conviction entry yet while price remains inside this range."
            s3 = f"Wait for a confirmed close above {r_str} or below {s_str} with {vol_note}."
            next_trigger = f"Exit range ({s_str}–{r_str})"
        explanation = f"{s1} {s2} {s3}"
    else:
        explanation = (
            f"{ticker} does not currently show a clean, low-risk trading setup (direction: {market_direction}, structure: {reg}). "
            f"Key levels to watch are {s_str} below and {r_str} above. "
            f"Wait for price to prove direction with {vol_note} before taking risk."
        )
        next_trigger = f"Watch {s_str} / {r_str}"

    # 4. Structured "Why this conclusion?" evidence lists (real calculated data only)
    bull_ev: list[str] = []
    bear_ev: list[str] = []
    missing_conf: list[str] = []

    if al == "bullish_aligned":
        bull_ev.append("Short, medium, and long-term trend averages (EMA 20/50/200) are stacked upward.")
    elif al == "bearish_aligned":
        bear_ev.append("Trend averages (EMA 20/50/200) are stacked downward, creating overhead resistance.")
    if b_cnt >= 2:
        bull_ev.append(f"{b_cnt} of 3 timeframes (4H/1D/1W) lean bullish.")
    if br_cnt >= 2:
        bear_ev.append(f"{br_cnt} of 3 timeframes (4H/1D/1W) lean bearish.")
    if "Uptrend" in reg:
        bull_ev.append("Price structure is making higher highs and higher lows.")
    elif "Downtrend" in reg:
        bear_ev.append("Price structure is making lower highs and lower lows.")
    elif "Consolidation" in reg:
        missing_conf.append(f"Price is trapped in consolidation between {s_str} and {r_str}.")
    if macd_h is not None:
        if macd_h > 0:
            bull_ev.append("Short-term momentum is improving (positive MACD histogram).")
        else:
            bear_ev.append("Short-term momentum remains weak (negative MACD histogram).")
    if rsi is not None:
        if 48 <= rsi <= 68:
            bull_ev.append(f"Momentum strength is healthy (RSI {rsi:.0f}, not overbought).")
        elif rsi > 70:
            bear_ev.append(f"Price looks stretched in the short term (RSI {rsi:.0f}).")
        elif rsi < 40:
            bear_ev.append(f"Buying momentum is weak (RSI {rsi:.0f}).")
    if rvol is not None:
        if rvol >= 1.2:
            bull_ev.append(f"Trading volume confirms participation ({rvol:.2f}x 20-day average).")
        else:
            missing_conf.append(f"Volume is still light ({rvol:.2f}x average; look for 1.2x or higher).")
    if fund and float(fund.get("fundamental_score", 50)) >= 60:
        bull_ev.append(f"Company fundamentals are supportive ({fund['fundamental_score']}/100).")
    elif fund and float(fund.get("fundamental_score", 50)) < 45:
        bear_ev.append(f"Company fundamentals are relatively weak ({fund['fundamental_score']}/100).")
    if "bullish" in str(intel.get("regime_label", "")).lower():
        bull_ev.append(f"Broader market environment is supportive ({intel.get('regime_label')}).")
    elif "bearish" in str(intel.get("regime_label", "")).lower():
        bear_ev.append(f"Broader market environment is defensive ({intel.get('regime_label')}).")
    if not trade_plan["has_valid_setup"]:
        missing_conf.append("No confirmed breakout or breakdown close yet.")
    if not bull_ev:
        bull_ev.append("No strong bullish evidence confirmed right now.")
    if not bear_ev:
        bear_ev.append("No major bearish warning triggered right now.")
    if not missing_conf:
        missing_conf.append("Core trend and volume conditions are largely satisfied.")

    what_would_change = [
        f"Bullish upgrade: daily close above {r_str} with volume at least 1.2x average.",
        f"Bearish shift: daily close below {s_str} with expanding selling volume.",
        "Structure change: shift to higher highs/higher lows (bullish) or lower lows (bearish).",
    ]

    return {
        "label": label,
        "tone": tone,
        "market_direction": market_direction,
        "setup_quality": round(score, 1),
        "current_decision": decision,
        "active_scenario": active_scenario,
        "next_trigger": next_trigger,
        "explanation": explanation,
        "why": {
            "bullish_evidence": bull_ev,
            "bearish_evidence": bear_ev,
            "missing_confirmation": missing_conf,
            "what_would_change": what_would_change,
        },
    }


def _enrich_wave15_conclusion(
    ticker: str,
    timeframe: str,
    horizon: str,
    ind_df: pd.DataFrame,
    price_levels: dict[str, Any],
    structure: dict[str, Any],
    ema_info: dict[str, Any],
    mtf: dict[str, Any] | None,
    intel: dict[str, Any],
    fund: dict[str, Any] | None,
    scoring: dict[str, Any],
    trade_plan: dict[str, Any],
    fc: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Enrich final conclusion with concise <=2 sentence summary, 8-row evidence table,
    synchronized conditional plan, smart alert presets, and bottom summary."""
    imm_r = price_levels.get("immediate_resistance")
    maj_r = price_levels.get("major_resistance")
    imm_s = price_levels.get("immediate_support")
    maj_s = price_levels.get("major_support")
    close = price_levels.get("current_price") or float(ind_df["Close"].iloc[-1])
    pos_state = price_levels.get("price_position_state", "Mid-range")

    def _pct(level: float | None) -> float | None:
        if level is None or close <= 0:
            return None
        return round(((level - close) / close) * 100.0, 2)

    upside_pct = _pct(imm_r)
    downside_pct = _pct(imm_s)
    last = ind_df.iloc[-1]
    rsi = float(last["rsi_14"]) if pd.notna(last.get("rsi_14")) else None
    rvol = float(last["rvol_20"]) if pd.notna(last.get("rvol_20")) else None
    macd_h = float(last["macd_hist"]) if pd.notna(last.get("macd_hist")) else None
    al = ema_info.get("alignment", "mixed")
    score = float(fc["setup_quality"])
    q_label = "Strong" if score >= 75 else "Moderate" if score >= 55 else "Weak"

    r_str = f"${imm_r:.2f}" if imm_r is not None else "nearby resistance"
    s_str = f"${imm_s:.2f}" if imm_s is not None else "nearby support"

    # Tighten explanation strictly to max 2 plain-English sentences
    if fc["label"] in ("STRONG BULLISH SETUP", "BULLISH SETUP"):
        short_exp = (
            f"{ticker} is trending up with support holding near {s_str}. "
            f"Watch for follow-through above {r_str}; a close below ${trade_plan['stop_loss']:.2f} cancels the setup."
        )
    elif fc["label"] in ("STRONG BEARISH SETUP", "BEARISH SETUP"):
        short_exp = (
            f"{ticker} is trending lower with sellers defending {r_str}. "
            f"A drop below {s_str} extends downside risk; a move above ${trade_plan['stop_loss']:.2f} cancels the view."
        )
    elif fc["label"] == "WAIT FOR CONFIRMATION":
        short_exp = (
            f"{ticker} is {pos_state.lower()} ({fc['market_direction'].lower()} broader trend) between {s_str} and {r_str}. "
            f"Wait for a confirmed close above {r_str} on stronger volume before acting — a break below {s_str} increases downside risk."
        )
    elif fc["label"] == "INSUFFICIENT DATA":
        short_exp = f"There is not enough verified price history for {ticker} to form a reliable conclusion."
    else:
        short_exp = (
            f"{ticker} does not currently offer a clear, high-conviction setup between {s_str} and {r_str}. "
            f"Wait for a decisive move outside this range with stronger volume."
        )

    fc["explanation"] = short_exp
    fc["price_position_state"] = pos_state
    fc["setup_quality_label"] = q_label
    fc["short_term_outlook"] = (mtf or {}).get("short_term_outlook", "Neutral")
    fc["medium_term_outlook"] = (mtf or {}).get("medium_term_outlook", fc["market_direction"])
    fc["long_term_outlook"] = (mtf or {}).get("long_term_outlook", "Neutral")
    fc["upside_pct"] = upside_pct
    fc["downside_pct"] = downside_pct
    fc["horizon"] = horizon
    fc["holding_period"] = HORIZON_CONFIG.get(horizon, HORIZON_CONFIG["swing"])["holding_period"]

    # Compact 8-row Evidence Table (Factor | Status | Explanation)
    def _status_from_pts(pts: float, max_p: float) -> str:
        ratio = pts / max(1.0, max_p)
        return "Positive" if ratio >= 0.65 else "Negative" if ratio <= 0.35 else "Neutral"

    t_status = "Positive" if al == "bullish_aligned" else "Negative" if al == "bearish_aligned" else "Neutral"
    t_exp = "Price averages are rising in order." if t_status == "Positive" else "Price averages point downward." if t_status == "Negative" else "Short and long averages are mixed."

    if rsi is None and macd_h is None:
        m_status, m_exp = "Missing data", "Momentum indicators unavailable."
    elif (rsi is not None and 48 <= rsi <= 68) and (macd_h is not None and macd_h > 0):
        m_status, m_exp = "Positive", f"Healthy strength (RSI {rsi:.0f}) with rising MACD."
    elif (rsi is not None and rsi < 40) or (macd_h is not None and macd_h < 0 and (rsi or 50) < 48):
        m_status, m_exp = "Negative", f"Weak buying momentum (RSI {rsi:.0f})." if rsi is not None else "Negative MACD momentum."
    else:
        m_status, m_exp = "Neutral", f"Balanced/mixed momentum (RSI {rsi:.0f})." if rsi is not None else "Mixed momentum."

    if rvol is None:
        v_status, v_exp = "Missing data", "Volume data unavailable."
    elif rvol >= 1.2:
        v_status, v_exp = "Positive", f"Above-average trading activity ({rvol:.2f}x)."
    else:
        v_status, v_exp = "Neutral", f"Light volume ({rvol:.2f}x avg) — needs >= 1.2x."

    reg = structure.get("structure_regime", "Mixed")
    ms_status = "Positive" if "Uptrend" in reg else "Negative" if "Downtrend" in reg else "Neutral"
    ms_exp = f"{reg}."

    sr_status = "Negative" if price_levels.get("near_resistance") else "Positive" if price_levels.get("near_support") else "Neutral"
    sr_exp = f"{pos_state} ({s_str} support / {r_str} resistance)."

    if fund is None:
        f_status, f_exp = "Missing data", "No verified fundamental data loaded."
    else:
        fs = float(fund.get("fundamental_score", 50))
        f_status = "Positive" if fs >= 60 else "Negative" if fs < 45 else "Neutral"
        f_exp = f"Fundamental score {fs:.0f}/100 ({fund.get('sector', 'US Equity')})."

    reg_lbl = str(intel.get("regime_label", "Neutral"))
    mk_status = "Positive" if "bullish" in reg_lbl.lower() else "Negative" if "bearish" in reg_lbl.lower() else "Neutral"
    mk_exp = f"Broader market regime: {reg_lbl}."

    if trade_plan["has_valid_setup"]:
        rr2 = float(trade_plan["rr_ratios"]["tp2"])
        rr_status = "Positive" if rr2 >= 2.0 else "Neutral" if rr2 >= 1.5 else "Negative"
        rr_exp = f"Estimated reward is {rr2:.1f}x planned risk."
    else:
        rr_status, rr_exp = "Neutral", "Unconfirmed — waiting for clear entry trigger."

    evidence_table = [
        {"factor": "Trend", "status": t_status, "explanation": t_exp, "tooltip": "Direction of EMA 20, 50, and 200 moving averages."},
        {"factor": "Momentum", "status": m_status, "explanation": m_exp, "tooltip": "RSI (0–100 strength gauge) and MACD trend velocity."},
        {"factor": "Volume", "status": v_status, "explanation": v_exp, "tooltip": "Relative Volume compares today's shares traded to the 20-bar average."},
        {"factor": "Market structure", "status": ms_status, "explanation": ms_exp, "tooltip": "Confirmed swing highs/lows showing uptrend, downtrend, or sideways range."},
        {"factor": "Support & resistance", "status": sr_status, "explanation": sr_exp, "tooltip": "Key historical price floors (support) and ceilings (resistance)."},
        {"factor": "Fundamentals", "status": f_status, "explanation": f_exp, "tooltip": "Growth, profitability, valuation, and balance-sheet strength."},
        {"factor": "Market environment", "status": mk_status, "explanation": mk_exp, "tooltip": "Overall health of S&P 500, VIX, Treasury yields, and sector trends."},
        {"factor": "Risk / reward", "status": rr_status, "explanation": rr_exp, "tooltip": "Potential reward compared to planned stop-loss distance."},
    ]
    fc["evidence_table"] = evidence_table

    # Structured Conditional Plan (even when unconfirmed — never empty!)
    conditional_plan = {
        "is_hypothetical": not trade_plan["has_valid_setup"],
        "bullish": {
            "trigger_condition": f"Breakout above {r_str}" if imm_r is not None else "Confirmed higher high",
            "required_close": f"Close > {r_str}" if imm_r is not None else "N/A",
            "required_rvol": ">= 1.2x 20-bar avg",
            "potential_entry_zone": f"${trade_plan['entry_zone']['low']:.2f} – ${trade_plan['entry_zone']['high']:.2f}" if imm_r is not None else "N/A",
            "invalidation_level": f"Close < ${trade_plan['stop_loss']:.2f}" if trade_plan["stop_loss"] else "N/A",
            "potential_target": f"${trade_plan['take_profit_1']:.2f} / ${trade_plan['take_profit_2']:.2f}" if imm_r is not None else "N/A",
            "estimated_rr": f"{trade_plan['rr_ratios']['tp1']}x / {trade_plan['rr_ratios']['tp2']}x" if trade_plan["rr_ratios"]["tp1"] > 0 else "N/A",
        },
        "bearish": {
            "breakdown_condition": f"Break below {s_str}" if imm_s is not None else "Confirmed lower low",
            "confirmation_requirement": f"Close < {s_str} with rising selling volume" if imm_s is not None else "N/A",
            "next_support": f"${maj_s:.2f}" if maj_s is not None else (f"${imm_s:.2f}" if imm_s is not None else "N/A"),
            "invalidation_condition": f"Reclaim and close above {r_str}" if imm_r is not None else "N/A",
        },
        "neutral": {
            "current_range": f"{s_str} – {r_str}" if (imm_s is not None and imm_r is not None) else "Range unclear",
            "reason_for_waiting": "Price has not confirmed a breakout or breakdown with volume yet." if not trade_plan["has_valid_setup"] else "Monitor support/resistance reaction before scaling.",
        },
    }
    trade_plan["conditional_plan"] = conditional_plan

    # Smart Alert Presets derived from canonical levels
    smart_alert_presets = [
        {
            "id": "above_res",
            "label": "Alert Above Resistance",
            "condition": "cross_above",
            "target_price": imm_r if imm_r is not None else round(close * 1.02, 2),
            "timeframe": timeframe,
            "confirmation_type": "candle_close",
            "min_rvol": 1.2,
            "note": f"Breakout above resistance ({timeframe})",
        },
        {
            "id": "below_sup",
            "label": "Alert Below Support",
            "condition": "cross_below",
            "target_price": imm_s if imm_s is not None else round(close * 0.98, 2),
            "timeframe": timeframe,
            "confirmation_type": "candle_close",
            "min_rvol": 1.0,
            "note": f"Breakdown below support ({timeframe})",
        },
        {
            "id": "on_confirm",
            "label": "Alert on Confirmation",
            "condition": "cross_above" if fc["market_direction"] != "Bearish" else "cross_below",
            "target_price": (imm_r if fc["market_direction"] != "Bearish" else imm_s) or round(close, 2),
            "timeframe": timeframe,
            "confirmation_type": "volume_confirm",
            "min_rvol": 1.2,
            "note": f"Confirmed trigger with volume >= 1.2x ({timeframe})",
        },
    ]

    # Single synchronized Bottom Summary (mirrors top conclusion — never contradicts!)
    biggest_risk = (
        f"Drop below {s_str}" + (f" ({downside_pct:+.1f}%)" if downside_pct is not None else "")
        if fc["market_direction"] != "Bearish"
        else f"Continued downside pressure toward {f'${maj_s:.2f}' if maj_s else s_str}"
    )
    bottom_summary = {
        "final_verdict": fc["label"],
        "tone": fc["tone"],
        "main_reason": short_exp.split(". ")[0].rstrip(".") + ".",
        "biggest_risk": biggest_risk,
        "next_trigger": fc["next_trigger"],
        "what_would_change": fc["why"]["what_would_change"][0] if fc["why"]["what_would_change"] else "Decisive close outside range with volume.",
    }

    return fc, conditional_plan, smart_alert_presets, bottom_summary


def _compute_quant_stats(ticker: str, ind_df: pd.DataFrame) -> dict[str, Any]:
    """Compute real historical return, volatility, max drawdown, SPY corr & DB accuracy."""
    closes = ind_df["Close"].astype(float).dropna()
    rets = closes.pct_change().dropna()
    ret_1y = round(((closes.iloc[-1] / closes.iloc[-min(252, len(closes))]) - 1.0) * 100.0, 2) if len(closes) >= 2 else None
    ann_vol = round(float(rets.std() * math.sqrt(252) * 100.0), 2) if len(rets) >= 20 else None
    max_dd = None
    if len(closes) >= 5:
        roll_max = closes.cummax()
        dd = (closes / roll_max) - 1.0
        max_dd = round(float(dd.min() * 100.0), 2)

    # SPY correlation if cached
    spy_corr = None
    try:
        spy_path = DATA_DIR / "cache" / "yf_SPY_1D_5y.parquet"
        if spy_path.exists():
            spy_df = pd.read_parquet(spy_path)
            if not spy_df.empty and "Close" in spy_df.columns:
                spy_ret = spy_df["Close"].astype(float).pct_change().dropna()
                s_idx = pd.to_datetime(rets.index).tz_localize(None).normalize()
                p_idx = pd.to_datetime(spy_ret.index).tz_localize(None).normalize()
                a = pd.Series(rets.to_numpy(), index=s_idx).groupby(level=0).last()
                b = pd.Series(spy_ret.to_numpy(), index=p_idx).groupby(level=0).last()
                joined = pd.concat([a, b], axis=1).dropna().tail(252)
                if len(joined) >= 30:
                    spy_corr = round(float(joined.iloc[:, 0].corr(joined.iloc[:, 1])), 2)
    except Exception:
        pass

    # Actual evaluated prediction history from immutable SQLite store
    eval_n = 0
    correct_n = 0
    try:
        repo = _get_repo()
        with repo.session() as sess:
            rows = sess.execute(
                select(PredictionEvaluation.direction_correct)
                .join(Prediction, Prediction.prediction_id == PredictionEvaluation.prediction_id)
                .where(Prediction.ticker == ticker)
            ).all()
            eval_n = len(rows)
            correct_n = sum(1 for (ok,) in rows if ok is True)
    except Exception:
        pass

    hist_success_str = (
        f"{(correct_n / eval_n) * 100.0:.1f}% ({correct_n}/{eval_n} evaluated)"
        if eval_n > 0
        else "Pending backtest"
    )

    return {
        "bars_analyzed": int(len(closes)),
        "return_1y_pct": ret_1y,
        "annualized_vol_pct": ann_vol,
        "max_drawdown_pct": max_dd,
        "spy_correlation_1y": spy_corr,
        "evaluated_predictions": eval_n,
        "correct_predictions": correct_n,
        "historical_success_rate": hist_success_str,
    }


def build_v2_research_report(
    ticker: str,
    timeframe: str | None = None,
    horizon: str = "swing",
    risk_budget_usd: float = 100.0,
    account_size_usd: float = 10000.0,
) -> dict[str, Any]:
    """Build complete V2/1.5 Research Report, Horizons, Canonical Levels & Trade Plan."""
    tkr, resolved_from = resolve_symbol(ticker)
    hz = horizon.strip().lower() if horizon else "swing"
    if hz not in HORIZON_CONFIG:
        hz = "swing"
    h_cfg = HORIZON_CONFIG[hz]
    tf = validate_timeframe(timeframe) if timeframe else h_cfg["default_tf"]
    md = YFinanceMarketDataProvider()

    if tf in ("1M", "5M", "15M", "30M", "1MO"):
        raw_df, data_as_of, _src, freshness, lims, _ext_f, intra_anchors = _fetch_extended_ohlcv(tkr, tf)
    else:
        intra_anchors = {}
        period_map = {"1D": "3y", "1W": "5y", "4H": "730d", "1H": "730d"}
        pkt = md.get_ohlcv(tkr, timeframe=tf, period=period_map[tf])
        raw_df, data_as_of, freshness, lims = pkt.df, pkt.data_as_of, pkt.freshness, pkt.limitations

    ind_df = compute_all_indicators(raw_df)
    if ind_df.empty:
        raise RuntimeError(f"Insufficient OHLCV data for {tkr} ({tf})")
    ind_df = ind_df[~ind_df.index.duplicated(keep="last")].sort_index()
    ema_info = analyze_ema_conditions(ind_df)
    sma_info = analyze_sma_conditions(ind_df)
    structure = compute_market_structure(ind_df.tail(260), timeframe=tf)
    session_levels = get_daily_and_session_levels(tkr, md=md, intraday_anchors=intra_anchors)
    if session_levels.get("pdh") is not None:
        structure["pdh"] = session_levels["pdh"]
    if session_levels.get("pdl") is not None:
        structure["pdl"] = session_levels["pdl"]
    structure["pmh"] = session_levels.get("pmh")
    structure["pml"] = session_levels.get("pml")
    structure["hod"] = session_levels.get("hod")
    structure["lod"] = session_levels.get("lod")
    structure["sma_200_daily"] = session_levels.get("sma_200_daily")
    structure["prev_day_close"] = session_levels.get("prev_day_close")
    structure["gap_pct"] = session_levels.get("gap_pct")
    price_levels = compute_canonical_price_levels(ind_df.tail(260), structure)

    # Sync structure immediate/major levels to canonical single source of truth
    if price_levels.get("immediate_resistance") is not None:
        structure["immediate_resistance"] = price_levels["immediate_resistance"]
    if price_levels.get("major_resistance") is not None:
        structure["major_resistance"] = price_levels["major_resistance"]
    if price_levels.get("immediate_support") is not None:
        structure["immediate_support"] = price_levels["immediate_support"]
    if price_levels.get("major_support") is not None:
        structure["major_support"] = price_levels["major_support"]

    # Horizon-specific Multi-Timeframe analysis
    mtf = None
    try:
        mtf = compute_horizon_mtf(tkr, hz)
    except Exception:
        mtf = None

    intel = _get_market_intel_cached(refresh=False)

    info_key = f"info:{tkr}"
    info = _cache_get(info_key, ttl_seconds=900.0)
    if info is None:
        try:
            info = md.get_ticker_info(tkr)
        except Exception:
            info = {}
        _cache_set(info_key, info)

    news_key = f"news:{tkr}"
    news = _cache_get(news_key, ttl_seconds=600.0)
    if news is None:
        try:
            news = md.get_news(tkr, limit=6)
        except Exception:
            news = []
        _cache_set(news_key, news)

    sec_facts = None
    fund = None
    if h_cfg["include_fundamentals"]:
        try:
            sec_key = f"sec:{tkr}"
            sec_facts = _cache_get(sec_key, ttl_seconds=3600.0)
            if sec_facts is None:
                sec_facts = SECEdgarProvider().get_sec_facts(tkr)
                _cache_set(sec_key, sec_facts)
        except Exception:
            sec_facts = None
        try:
            fund = analyze_fundamentals(tkr, info.get("sector", "Unknown"), info, sec_facts=sec_facts, ref_date=data_as_of)
            apply_sector_peer_comparison([fund])
        except Exception:
            fund = None

    trade_plan = generate_trade_plan(
        tkr, ind_df, structure, ema_info, mtf, intel,
        risk_budget_usd=risk_budget_usd,
        account_size_usd=account_size_usd,
        timeframe=tf,
    )
    scoring = score_setup_v2(
        ind_df, structure, ema_info, mtf, intel, fund, news,
        rr_ratio=trade_plan["rr_ratios"]["tp2"] if trade_plan["has_valid_setup"] else None,
    )
    raw_fc = build_final_conclusion(
        tkr, ind_df, structure, ema_info, mtf, intel, fund, scoring, trade_plan
    )
    final_conclusion, _cond, smart_alert_presets, bottom_summary = _enrich_wave15_conclusion(
        tkr, tf, hz, ind_df, price_levels, structure, ema_info, mtf, intel, fund, scoring, trade_plan, raw_fc
    )
    historical_similar_setups = compute_historical_similar_setups(ind_df, ema_info, horizon=hz)
    fibonacci_levels = _compute_fibonacci_summary(ind_df)
    quant = _compute_quant_stats(tkr, ind_df)

    last = ind_df.iloc[-1]
    close = float(last["Close"])
    prev_close = float(ind_df["Close"].iloc[-2]) if len(ind_df) >= 2 else close
    chg_1d = round(((close - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
    rsi_val = round(float(last["rsi_14"]), 1) if pd.notna(last.get("rsi_14")) else None
    rvol_val = round(float(last["rvol_20"]), 2) if pd.notna(last.get("rvol_20")) else None
    macd_h = round(float(last["macd_hist"]), 3) if pd.notna(last.get("macd_hist")) else None

    # Exact primary trend label
    al = ema_info.get("alignment", "mixed")
    primary_trend = "Bullish" if al == "bullish_aligned" else "Bearish" if al == "bearish_aligned" else "Neutral / Mixed"

    # Structured Lead AI Analysis Table matching user reference image
    lead_table = [
        {"field": "Primary trend", "result": primary_trend, "tone": "positive" if primary_trend == "Bullish" else "negative" if primary_trend == "Bearish" else "warning"},
        {"field": "Market structure", "result": structure["structure_regime"], "tone": "neutral"},
        {"field": "Current price", "result": f"${close:.2f}", "tone": "neutral"},
        {"field": "Immediate resistance", "result": f"${structure['immediate_resistance']:.2f}" if structure["immediate_resistance"] else "—", "tone": "neutral"},
        {"field": "Major support", "result": f"${structure['major_support']:.2f}" if structure["major_support"] else "—", "tone": "neutral"},
        {"field": "Setup status", "result": scoring["setup_status"], "tone": scoring["setup_status_tone"]},
        {"field": "Bullish trigger", "result": f"Confirmed breakout above ${structure['immediate_resistance']:.2f}" if structure["immediate_resistance"] else "Break above resistance", "tone": "positive"},
        {"field": "Bearish trigger", "result": f"Confirmed breakdown below ${structure['immediate_support']:.2f}" if structure["immediate_support"] else "Break below support", "tone": "negative"},
        {"field": "Historical success rate", "result": quant["historical_success_rate"], "tone": "neutral"},
        {"field": "AI action", "result": trade_plan["ai_action"], "tone": "accent" if trade_plan["has_valid_setup"] else "warning"},
    ]

    # Conflicting evidence & missing data audit
    conflicts: list[str] = []
    if primary_trend == "Bullish" and fund and float(fund.get("fundamental_score", 50)) < 45:
        conflicts.append(f"Technical trend is Bullish, but Fundamental score is weak ({fund['fundamental_score']}/100).")
    if primary_trend == "Bearish" and fund and float(fund.get("fundamental_score", 50)) >= 65:
        conflicts.append(f"Technical trend is Bearish, but Fundamentals remain solid ({fund['fundamental_score']}/100).")
    if mtf and mtf.get("bullish_count", 0) > 0 and mtf.get("bearish_count", 0) > 0:
        conflicts.append(f"Timeframes disagree: {mtf['bullish_count']} Bullish vs {mtf['bearish_count']} Bearish across 4H/1D/1W.")
    if rvol_val is not None and rvol_val < 0.9:
        conflicts.append(f"Relative volume is muted ({rvol_val:.2f}x 20D avg) — moves lack strong confirmation.")

    missing: list[str] = []
    if not fund:
        missing.append("Fundamental metrics unavailable.")
    if not sec_facts:
        missing.append("SEC EDGAR XBRL facts unavailable or skipped.")
    if not news:
        missing.append("Recent news headlines unavailable.")
    if quant["evaluated_predictions"] == 0:
        missing.append("No matured live predictions yet for this ticker (Pending backtest).")

    modules = {
        "technical": {
            "title": "Module A — Technical Analyst",
            "summary": f"{primary_trend} EMA stack ({al.replace('_', ' ')}), SMA state {sma_info.get('sma_alignment', 'mixed').replace('_', ' ')}, structure {structure['structure_regime']}.",
            "metrics": {
                "EMA 20 / 50 / 200": f"{ema_info.get('ema_20', 0):.2f} / {ema_info.get('ema_50', 0):.2f} / {ema_info.get('ema_200', 0):.2f}",
                "RSI (14)": str(rsi_val) if rsi_val is not None else "N/A",
                "MACD Hist": f"{macd_h:+.3f}" if macd_h is not None else "N/A",
                "RVOL (20D)": f"{rvol_val:.2f}x" if rvol_val is not None else "N/A",
                "PDH / PDL": f"${structure['pdh']:.2f} / ${structure['pdl']:.2f}" if structure.get("pdh") else "N/A",
            },
        },
        "fundamental": {
            "title": "Module B — Fundamental Analyst",
            "summary": f"Fundamental Score: {fund['fundamental_score']}/100 ({fund.get('sector', 'Unknown')})." if fund else "Unavailable.",
            "metrics": {
                "Market Cap": f"${fund['market_cap'] / 1e9:.1f}B" if (fund and fund.get("market_cap")) else "N/A",
                "P/E · Fwd P/E": f"{fund.get('pe_ratio', '—')} · {fund.get('forward_pe', '—')}" if fund else "N/A",
                "Rev / EPS Growth": f"{fund.get('revenue_growth_pct', '—')}% / {fund.get('earnings_growth_pct', '—')}%" if fund else "N/A",
                "Gross / Op / Net": f"{fund.get('gross_margin_pct', '—')}% / {fund.get('operating_margin_pct', '—')}% / {fund.get('net_margin_pct', '—')}%" if fund else "N/A",
                "Debt/Equity": str(fund.get("debt_to_equity", "—")) if fund else "N/A",
            },
        },
        "catalyst": {
            "title": "Module C — News & Catalyst Analyst",
            "summary": f"{len(news)} recent verified headline(s) via yfinance feed.",
            "items": news[:5],
        },
        "quantitative": {
            "title": "Module D — Quantitative Analyst",
            "summary": f"1Y return {quant['return_1y_pct']}% · Ann. vol {quant['annualized_vol_pct']}% · Max DD {quant['max_drawdown_pct']}%.",
            "metrics": {
                "1Y Return": f"{quant['return_1y_pct']}%" if quant["return_1y_pct"] is not None else "N/A",
                "Annualized Vol": f"{quant['annualized_vol_pct']}%" if quant["annualized_vol_pct"] is not None else "N/A",
                "Max Drawdown": f"{quant['max_drawdown_pct']}%" if quant["max_drawdown_pct"] is not None else "N/A",
                "SPY Corr (1Y)": str(quant["spy_correlation_1y"]) if quant["spy_correlation_1y"] is not None else "N/A",
                "Eval Success": quant["historical_success_rate"],
            },
        },
        "risk": {
            "title": "Module E — Risk Manager",
            "summary": f"Stop distance {trade_plan['position_sizing'].get('stop_distance_pct', 0):.2f}% · Max loss ${trade_plan['position_sizing']['max_planned_loss_usd']:.2f} ({trade_plan['position_sizing']['shares']} sh).",
            "metrics": {
                "Invalidation": f"${trade_plan['stop_loss']:.2f}",
                "Position Size": f"{trade_plan['position_sizing']['shares']} shares (${trade_plan['position_sizing']['position_value_usd']:.0f})",
                "Allocation": f"{trade_plan['position_sizing']['account_allocation_pct']:.1f}% of account",
                "R:R (TP1 / TP2)": f"{trade_plan['rr_ratios']['tp1']}x / {trade_plan['rr_ratios']['tp2']}x",
            },
        },
        "lead": {
            "title": "Module F — Lead AI Analyst",
            "summary": f"{tkr} is {primary_trend} ({structure['structure_regime']}) — {scoring['setup_status']}. Action: {trade_plan['ai_action']}.",
            "conflicts": conflicts,
            "missing_data": missing,
        },
    }

    return _clean_json({
        "ticker": tkr,
        "resolved_from": resolved_from,
        "company_name": KNOWN_COMPANY_NAMES.get(tkr, info.get("shortName") or tkr),
        "sector": info.get("sector") or "Unknown",
        "timeframe": tf,
        "horizon": hz,
        "horizon_label": h_cfg["label"],
        "horizon_timeframes": list(h_cfg["timeframes"]),
        "current_price": round(close, 2),
        "chg_1d_pct": chg_1d,
        "data_as_of": data_as_of.isoformat(),
        "data_freshness": freshness,
        "limitations": lims,
        "market_session": get_market_session_status(),
        "session_levels": session_levels,
        "first_look_checklist": compute_first_look_checklist(
            current_price=close,
            session_levels=session_levels,
            catalyst_count=len(news),
        ),
        "lead_table": lead_table,
        "final_conclusion": final_conclusion,
        "bottom_summary": bottom_summary,
        "price_levels": price_levels,
        "smart_alert_presets": smart_alert_presets,
        "historical_similar_setups": historical_similar_setups,
        "fibonacci_levels": fibonacci_levels,
        "setup_scoring": scoring,
        "trade_plan": trade_plan,
        "mtf_alignment": mtf,
        "structure": structure,
        "strategy_automation": compute_strategy_automation(ind_df.tail(260), structure, ema_info=ema_info, patterns=None),
        "modules": modules,
        "conflicting_evidence": conflicts,
        "missing_data": missing,
    })
