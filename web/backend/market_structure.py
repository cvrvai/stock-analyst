"""Deterministic, non-repainting Market Structure, Supply/Demand, Volume Profile
and V2 8-Factor Transparent Setup Scoring Engine.

All swing pivots use strictly backward-confirmed windows (pivot at bar `i`
is only confirmed once bar `i + lookback` closes) to prevent look-ahead
repainting.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

try:
    from indicators import (
        compute_heikin_ashi,
        detect_candlestick_patterns,
        detect_divergences,
        detect_fair_value_gaps,
    )
except Exception:  # pragma: no cover - safe standalone fallback
    compute_heikin_ashi = None
    detect_fair_value_gaps = None
    detect_divergences = None
    detect_candlestick_patterns = None

ET_TZ = ZoneInfo("America/New_York")
KH_TZ = ZoneInfo("Asia/Phnom_Penh")


def get_market_session_status(now_utc: datetime | None = None) -> dict[str, str]:
    """Return current US equity session status in America/New_York and Asia/Phnom_Penh."""
    now = now_utc or datetime.now(ET_TZ)
    et = now.astimezone(ET_TZ)
    kh = now.astimezone(KH_TZ)
    wd = et.weekday()  # 0=Mon..6=Sun
    mins = et.hour * 60 + et.minute

    if wd >= 5:
        session = "Closed (Weekend)"
        tone = "neutral"
    elif 4 * 60 <= mins < 9 * 60 + 30:
        session = "Pre-Market"
        tone = "warning"
    elif 9 * 60 + 30 <= mins < 16 * 60:
        session = "Regular Hours"
        tone = "positive"
    elif 16 * 60 <= mins < 20 * 60:
        session = "After-Hours"
        tone = "warning"
    else:
        session = "Closed (Overnight)"
        tone = "neutral"

    return {
        "session": session,
        "tone": tone,
        "et_time": et.strftime("%Y-%m-%d %H:%M ET"),
        "local_time": kh.strftime("%Y-%m-%d %H:%M ICT"),
        "timezone": "Asia/Phnom_Penh",
    }


def compute_volume_profile(df: pd.DataFrame, bins: int = 20) -> dict[str, Any]:
    """Price-binned Volume Profile across the visible DataFrame window."""
    if df.empty or "Volume" not in df.columns:
        return {"bins": [], "poc_price": None}
    work = df.tail(260)
    lo = float(work["Low"].min())
    hi = float(work["High"].max())
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        return {"bins": [], "poc_price": None}

    edges = np.linspace(lo, hi, bins + 1)
    vols = np.zeros(bins, dtype=float)
    tp = ((work["High"] + work["Low"] + work["Close"]) / 3.0).to_numpy(dtype=float)
    vv = work["Volume"].fillna(0.0).to_numpy(dtype=float)

    indices = np.clip(np.digitize(tp, edges) - 1, 0, bins - 1)
    for idx_b, vol_v in zip(indices, vv):
        if np.isfinite(vol_v):
            vols[idx_b] += vol_v

    max_v = float(vols.max()) if vols.size else 0.0
    poc_idx = int(np.argmax(vols)) if max_v > 0 else 0
    out_bins = []
    for i in range(bins):
        p_lo, p_hi = float(edges[i]), float(edges[i + 1])
        out_bins.append({
            "price_low": round(p_lo, 2),
            "price_high": round(p_hi, 2),
            "price_mid": round((p_lo + p_hi) / 2.0, 2),
            "volume": round(float(vols[i]), 0),
            "pct_of_max": round((float(vols[i]) / max_v) * 100.0, 1) if max_v > 0 else 0.0,
            "is_poc": i == poc_idx and max_v > 0,
        })
    poc_price = round((float(edges[poc_idx]) + float(edges[poc_idx + 1])) / 2.0, 2) if max_v > 0 else None
    return {"bins": out_bins, "poc_price": poc_price}


def _fmt_idx_date(idx_val: Any, intraday: bool) -> str:
    ts = pd.Timestamp(idx_val)
    if ts.tzinfo is not None and intraday:
        ts = ts.tz_convert(ET_TZ)
    return ts.strftime("%Y-%m-%d %H:%M" if intraday else "%Y-%m-%d")


def compute_market_structure(ind_df: pd.DataFrame, timeframe: str = "1D", lookback: int = 4) -> dict[str, Any]:
    """Compute strictly confirmed (non-repainting) market structure annotations."""
    if ind_df.empty or len(ind_df) < 15:
        return {
            "structure_regime": "Insufficient Data",
            "swings": [],
            "bos_choch": [],
            "supply_zones": [],
            "demand_zones": [],
            "consolidation_zone": None,
            "volume_spikes": [],
            "immediate_resistance": None,
            "major_resistance": None,
            "immediate_support": None,
            "major_support": None,
            "pdh": None,
            "pdl": None,
            "fair_value_gaps": [],
            "divergences": [],
            "candlestick_patterns": [],
        }

    intraday = timeframe.upper() in ("1M", "5M", "15M", "30M", "1H", "4H")
    n = len(ind_df)
    highs = ind_df["High"].to_numpy(dtype=float)
    lows = ind_df["Low"].to_numpy(dtype=float)
    opens = ind_df["Open"].to_numpy(dtype=float)
    closes = ind_df["Close"].to_numpy(dtype=float)
    dates = [_fmt_idx_date(x, intraday) for x in ind_df.index]
    last_close = float(closes[-1])

    # Previous completed bar High / Low (PDH / PDL for 1D)
    pdh = round(float(highs[-2]), 2) if n >= 2 else round(float(highs[-1]), 2)
    pdl = round(float(lows[-2]), 2) if n >= 2 else round(float(lows[-1]), 2)

    # 1. Confirmed backward-looking swing highs & lows (confirmed only after i + lookback)
    raw_pivots: list[dict[str, Any]] = []
    lb = max(2, min(lookback, max(2, n // 12)))
    for i in range(lb, n - lb):
        h = highs[i]
        l = lows[i]
        if np.isfinite(h) and h >= np.max(highs[i - lb : i + lb + 1]) and h > np.min(highs[i - lb : i + lb + 1]):
            raw_pivots.append({"idx": i, "date": dates[i], "kind": "high", "price": float(h)})
        elif np.isfinite(l) and l <= np.min(lows[i - lb : i + lb + 1]) and l < np.max(lows[i - lb : i + lb + 1]):
            raw_pivots.append({"idx": i, "date": dates[i], "kind": "low", "price": float(l)})

    # Label HH / LH / HL / LL sequentially
    last_h: float | None = None
    last_l: float | None = None
    swings: list[dict[str, Any]] = []
    for pv in raw_pivots:
        if pv["kind"] == "high":
            lbl = "HH" if (last_h is None or pv["price"] >= last_h) else "LH"
            last_h = pv["price"]
        else:
            lbl = "HL" if (last_l is None or pv["price"] >= last_l) else "LL"
            last_l = pv["price"]
        swings.append({
            "idx": pv["idx"],
            "date": pv["date"],
            "kind": pv["kind"],
            "label": lbl,
            "price": round(pv["price"], 2),
        })

    # 2. BOS (Break of Structure) & CHoCH (Change of Character)
    bos_choch: list[dict[str, Any]] = []
    trend_dir = 0  # +1 bullish, -1 bearish
    cur_sh: dict[str, Any] | None = None
    cur_sl: dict[str, Any] | None = None
    piv_by_confirm: dict[int, list[dict[str, Any]]] = {}
    for sw in swings:
        ci = sw["idx"] + lb
        if ci < n:
            piv_by_confirm.setdefault(ci, []).append(sw)

    for i in range(n):
        for sw in piv_by_confirm.get(i, []):
            if sw["kind"] == "high":
                cur_sh = sw
            else:
                cur_sl = sw
        cl = float(closes[i])
        if cur_sh and cl > cur_sh["price"] and i > cur_sh["idx"]:
            ev_type = "CHoCH" if trend_dir == -1 else "BOS"
            bos_choch.append({
                "idx": i,
                "date": dates[i],
                "type": ev_type,
                "direction": "bullish",
                "level": round(float(cur_sh["price"]), 2),
            })
            trend_dir = 1
            cur_sh = None
        elif cur_sl and cl < cur_sl["price"] and i > cur_sl["idx"]:
            ev_type = "CHoCH" if trend_dir == 1 else "BOS"
            bos_choch.append({
                "idx": i,
                "date": dates[i],
                "type": ev_type,
                "direction": "bearish",
                "level": round(float(cur_sl["price"]), 2),
            })
            trend_dir = -1
            cur_sl = None

    # 3. Consolidation detection (last 15 bars vs 60-bar range)
    consolidation_zone = None
    if n >= 30:
        w15 = ind_df.tail(15)
        w60 = ind_df.tail(min(60, n))
        r15 = float(w15["High"].max() - w15["Low"].min())
        r60 = float(w60["High"].max() - w60["Low"].min())
        if r60 > 0 and (r15 / r60) <= 0.36:
            consolidation_zone = {
                "start_date": dates[-15],
                "end_date": dates[-1],
                "top": round(float(w15["High"].max()), 2),
                "bottom": round(float(w15["Low"].min()), 2),
                "range_pct": round((r15 / max(0.01, last_close)) * 100.0, 2),
            }

    # Determine clean structure regime string
    recent_sw = swings[-4:]
    h_labels = [s["label"] for s in recent_sw if s["kind"] == "high"]
    l_labels = [s["label"] for s in recent_sw if s["kind"] == "low"]
    last_ev = bos_choch[-1] if bos_choch else None
    if consolidation_zone is not None:
        regime = "Consolidation"
    elif last_ev and last_ev["type"] == "CHoCH" and last_ev["idx"] >= n - 20:
        regime = f"Transition ({last_ev['direction'].title()} CHoCH)"
    elif h_labels and l_labels and h_labels[-1] == "HH" and l_labels[-1] == "HL":
        regime = "Uptrend (HH/HL)"
    elif h_labels and l_labels and h_labels[-1] == "LH" and l_labels[-1] == "LL":
        regime = "Downtrend (LH/LL)"
    else:
        regime = "Mixed / Range"

    # 4. Supply & Demand zones (displacement >= 1.5x ATR)
    atr_arr = ind_df["atr_14"].to_numpy(dtype=float) if "atr_14" in ind_df.columns else np.full(n, np.nan)
    supply_zones: list[dict[str, Any]] = []
    demand_zones: list[dict[str, Any]] = []
    scan_start = max(2, n - 180)
    for i in range(scan_start, n - 2):
        atr_i = atr_arr[i]
        if not np.isfinite(atr_i) or atr_i <= 0:
            continue
        move = closes[i + 1] - opens[i + 1]
        if move >= 1.5 * atr_i and closes[i] <= opens[i]:
            z_lo, z_hi = float(lows[i]), float(max(opens[i], closes[i]))
            if z_hi < last_close:
                demand_zones.append({
                    "kind": "demand",
                    "start_date": dates[i],
                    "bottom": round(z_lo, 2),
                    "top": round(z_hi, 2),
                    "strength": round(float(abs(move) / atr_i), 2),
                    "status": "active",
                })
        elif move <= -1.5 * atr_i and closes[i] >= opens[i]:
            z_lo, z_hi = float(min(opens[i], closes[i])), float(highs[i])
            if z_lo > last_close:
                supply_zones.append({
                    "kind": "supply",
                    "start_date": dates[i],
                    "bottom": round(z_lo, 2),
                    "top": round(z_hi, 2),
                    "strength": round(float(abs(move) / atr_i), 2),
                    "status": "active",
                })

    # Keep top 2 nearest Supply above price and top 2 nearest Demand below price
    supply_zones = sorted(supply_zones, key=lambda z: abs(z["bottom"] - last_close))[:2]
    demand_zones = sorted(demand_zones, key=lambda z: abs(last_close - z["top"]))[:2]

    # 5. Immediate & Major Support / Resistance levels
    res_candidates = sorted([s["price"] for s in swings[-24:] if s["kind"] == "high" and s["price"] > last_close * 1.002])
    sup_candidates = sorted([s["price"] for s in swings[-24:] if s["kind"] == "low" and s["price"] < last_close * 0.998], reverse=True)
    imm_res = res_candidates[0] if res_candidates else round(float(np.max(highs[-20:])), 2)
    maj_res = max(res_candidates) if res_candidates else round(float(np.max(highs[-120:])), 2)
    imm_sup = sup_candidates[0] if sup_candidates else round(float(np.min(lows[-20:])), 2)
    maj_sup = min(sup_candidates) if sup_candidates else round(float(np.min(lows[-120:])), 2)

    # 6. Recent volume spikes (RVOL >= 1.8)
    spikes: list[dict[str, Any]] = []
    if "rvol_20" in ind_df.columns:
        rvols = ind_df["rvol_20"].to_numpy(dtype=float)
        for i in range(max(0, n - 60), n):
            rv = rvols[i]
            if np.isfinite(rv) and rv >= 1.8:
                spikes.append({
                    "date": dates[i],
                    "rvol": round(float(rv), 2),
                    "price": round(float(closes[i]), 2),
                    "direction": "up" if closes[i] >= opens[i] else "down",
                })
        spikes = spikes[-5:]

    fvgs = detect_fair_value_gaps(ind_df) if detect_fair_value_gaps else []
    divergences = detect_divergences(ind_df) if detect_divergences else []
    candle_patterns = detect_candlestick_patterns(ind_df) if detect_candlestick_patterns else []

    return {
        "structure_regime": regime,
        "swings": swings[-18:],
        "bos_choch": bos_choch[-8:],
        "supply_zones": supply_zones,
        "demand_zones": demand_zones,
        "consolidation_zone": consolidation_zone,
        "volume_spikes": spikes,
        "immediate_resistance": round(float(imm_res), 2),
        "major_resistance": round(float(maj_res), 2),
        "immediate_support": round(float(imm_sup), 2),
        "major_support": round(float(maj_sup), 2),
        "pdh": pdh,
        "pdl": pdl,
        "fair_value_gaps": fvgs,
        "divergences": divergences,
        "candlestick_patterns": candle_patterns,
    }


def compute_canonical_price_levels(ind_df: pd.DataFrame, structure: dict[str, Any]) -> dict[str, Any]:
    """Single shared source of truth for upside/downside price levels and % distances.

    Calculates exact percentage distance = ((level - current) / current) * 100.
    Never fabricates missing price levels; omits duplicate levels within 0.4%.
    """
    if ind_df.empty:
        return {
            "current_price": None,
            "second_resistance": None,
            "major_resistance": None,
            "immediate_resistance": None,
            "immediate_support": None,
            "major_support": None,
            "second_support": None,
            "near_resistance": False,
            "near_support": False,
            "price_position_state": "Insufficient data",
            "ladder": [],
            "note": "Price distances show room to historical levels, not forecast returns.",
        }

    last = ind_df.iloc[-1]
    close = float(last["Close"])
    rsi = float(last["rsi_14"]) if pd.notna(last.get("rsi_14")) else None
    rvol = float(last["rvol_20"]) if pd.notna(last.get("rvol_20")) else None
    swings = structure.get("swings") or []
    regime = str(structure.get("structure_regime") or "")

    # Collect unique verified pivot highs above close and pivot lows below close
    def _dedup_prices(vals: list[float], ascending: bool) -> list[float]:
        ordered = sorted([round(float(v), 2) for v in vals if v is not None and np.isfinite(v)], reverse=not ascending)
        out: list[float] = []
        for p in ordered:
            if not out or abs(p - out[-1]) / max(0.01, out[-1]) >= 0.004:
                out.append(p)
        return out

    raw_res = [float(s["price"]) for s in swings if s.get("kind") == "high" and float(s["price"]) > close * 1.002]
    if structure.get("immediate_resistance"):
        raw_res.append(float(structure["immediate_resistance"]))
    if structure.get("major_resistance"):
        raw_res.append(float(structure["major_resistance"]))
    # Also include 120-bar high only if above close
    if len(ind_df) >= 20:
        hi120 = float(ind_df["High"].tail(120).max())
        if hi120 > close * 1.002:
            raw_res.append(hi120)
    res_list = _dedup_prices(raw_res, ascending=True)

    raw_sup = [float(s["price"]) for s in swings if s.get("kind") == "low" and float(s["price"]) < close * 0.998]
    if structure.get("immediate_support"):
        raw_sup.append(float(structure["immediate_support"]))
    if structure.get("major_support"):
        raw_sup.append(float(structure["major_support"]))
    if len(ind_df) >= 20:
        lo120 = float(ind_df["Low"].tail(120).min())
        if lo120 < close * 0.998:
            raw_sup.append(lo120)
    sup_list = _dedup_prices(raw_sup, ascending=False)

    imm_r = res_list[0] if len(res_list) >= 1 else None
    maj_r = res_list[1] if len(res_list) >= 2 else None
    sec_r = res_list[2] if len(res_list) >= 3 else None
    imm_s = sup_list[0] if len(sup_list) >= 1 else None
    maj_s = sup_list[1] if len(sup_list) >= 2 else None
    sec_s = sup_list[2] if len(sup_list) >= 3 else None

    def _dist(level: float | None) -> float | None:
        if level is None or close <= 0:
            return None
        return round(((level - close) / close) * 100.0, 2)

    imm_r_pct = _dist(imm_r)
    imm_s_pct = _dist(imm_s)
    near_res = bool(imm_r_pct is not None and 0 < imm_r_pct <= 2.5)
    near_sup = bool(imm_s_pct is not None and -2.5 <= imm_s_pct < 0)

    # Determine plain-English price position state
    bos_events = structure.get("bos_choch") or []
    recent_bos = bos_events[-1] if bos_events and bos_events[-1].get("idx", -99) >= len(ind_df) - 5 else None
    if recent_bos and recent_bos.get("direction") == "bullish" and (rvol or 0) >= 1.2:
        pos_state = "Breaking out"
    elif recent_bos and recent_bos.get("direction") == "bearish" and (rvol or 0) >= 1.2:
        pos_state = "Breaking down"
    elif rsi is not None and rsi >= 72:
        pos_state = "Potentially overextended"
    elif near_res:
        pos_state = "Near resistance"
    elif near_sup:
        pos_state = "Near support"
    elif "Consolidation" in regime:
        pos_state = "Inside consolidation"
    elif "CHoCH" in regime and "bullish" in regime.lower():
        pos_state = "Recovering from a downtrend"
    elif "Uptrend" in regime:
        pos_state = "Uptrend continuation"
    elif "Downtrend" in regime:
        pos_state = "Downtrend pressure"
    else:
        pos_state = "Mid-range"

    candidates = [
        ("second_resistance", "2nd Resistance", "resistance", sec_r),
        ("major_resistance", "Major Resistance", "resistance", maj_r),
        ("immediate_resistance", "Immediate Resistance", "resistance", imm_r),
        ("current_price", "Current Price", "current", round(close, 2)),
        ("immediate_support", "Immediate Support", "support", imm_s),
        ("major_support", "Major Support", "support", maj_s),
        ("second_support", "2nd Support", "support", sec_s),
    ]
    ladder = [
        {
            "id": cid,
            "label": lbl,
            "kind": kind,
            "price": price,
            "distance_pct": 0.0 if kind == "current" else _dist(price),
        }
        for cid, lbl, kind, price in candidates
        if price is not None
    ]

    return {
        "current_price": round(close, 2),
        "second_resistance": sec_r,
        "major_resistance": maj_r,
        "immediate_resistance": imm_r,
        "immediate_support": imm_s,
        "major_support": maj_s,
        "second_support": sec_s,
        "near_resistance": near_res,
        "near_support": near_sup,
        "price_position_state": pos_state,
        "ladder": ladder,
        "note": "Price distances show room to historical levels, not forecast returns.",
    }


def score_setup_v2(
    ind_df: pd.DataFrame,
    structure: dict[str, Any],
    ema_info: dict[str, Any],
    mtf: dict[str, Any] | None,
    intel: dict[str, Any],
    fund: dict[str, Any] | None,
    news: list[dict[str, Any]],
    rr_ratio: float | None = None,
) -> dict[str, Any]:
    """Transparent configurable V2 8-factor rubric (100 points total).

    Explicitly separates directional bias, setup quality score (0-100 heuristic,
    NOT a win probability), data quality, and historical validation status.
    """
    last = ind_df.iloc[-1]
    close = float(last["Close"])
    rsi = float(last["rsi_14"]) if pd.notna(last.get("rsi_14")) else None
    macd_hist = float(last["macd_hist"]) if pd.notna(last.get("macd_hist")) else None
    rvol = float(last["rvol_20"]) if pd.notna(last.get("rvol_20")) else None
    adx = float(last["adx_14"]) if pd.notna(last.get("adx_14")) else None

    al = ema_info.get("alignment", "mixed")
    components: list[dict[str, Any]] = []

    # 1. Trend Alignment (20)
    b_cnt = int((mtf or {}).get("bullish_count", 0))
    br_cnt = int((mtf or {}).get("bearish_count", 0))
    if al == "bullish_aligned":
        t_pts = 18.0 if b_cnt >= 2 else 14.0
        t_reason = f"EMA 20 > 50 > 200 ({b_cnt} bullish TFs)."
    elif al == "bearish_aligned":
        t_pts = 5.0 if br_cnt >= 2 else 8.0
        t_reason = f"EMA 20 < 50 < 200 ({br_cnt} bearish TFs) — headwind for longs."
    else:
        t_pts = 10.0 + (2.0 if b_cnt > br_cnt else 0.0)
        t_reason = f"Mixed EMA stack ({b_cnt} bullish / {br_cnt} bearish TFs)."
    components.append({"name": "Trend Alignment", "points": round(t_pts, 1), "max_points": 20, "reason": t_reason})

    # 2. Market Structure (15)
    reg = structure.get("structure_regime", "")
    if "Uptrend" in reg:
        s_pts, s_reason = 13.5, f"{reg} confirmed."
    elif "Bullish CHoCH" in reg:
        s_pts, s_reason = 11.5, f"{reg} signals early shift."
    elif "Consolidation" in reg:
        s_pts, s_reason = 8.5, "Consolidating — awaiting breakout confirmation."
    elif "Downtrend" in reg:
        s_pts, s_reason = 4.0, f"{reg} favors caution."
    else:
        s_pts, s_reason = 7.5, f"{reg or 'Mixed'} structure."
    components.append({"name": "Market Structure", "points": round(s_pts, 1), "max_points": 15, "reason": s_reason})

    # 3. Volume Confirmation (15)
    if rvol is None:
        v_pts, v_reason = 6.0, "Relative volume unavailable."
    elif rvol >= 1.5:
        v_pts, v_reason = 14.0, f"Strong expansion ({rvol:.2f}x 20D avg)."
    elif rvol >= 1.0:
        v_pts, v_reason = 10.0, f"Normal/healthy participation ({rvol:.2f}x)."
    else:
        v_pts, v_reason = 5.5, f"Light volume ({rvol:.2f}x) — weak confirmation."
    components.append({"name": "Volume Confirmation", "points": round(v_pts, 1), "max_points": 15, "reason": v_reason})

    # 4. Momentum (10)
    m_pts = 5.0
    if rsi is not None and 48 <= rsi <= 68:
        m_pts += 3.0
    elif rsi is not None and (rsi < 35 or rsi > 72):
        m_pts -= 1.0
    if macd_hist is not None:
        m_pts += 2.0 if macd_hist > 0 else -1.5
    if adx is not None and adx >= 22:
        m_pts += 0.5
    m_pts = max(0.0, min(10.0, m_pts))
    m_reason = f"RSI {rsi:.1f}" if rsi is not None else "RSI N/A"
    if macd_hist is not None:
        m_reason += f", MACD hist {macd_hist:+.2f}."
    components.append({"name": "Momentum", "points": round(m_pts, 1), "max_points": 10, "reason": m_reason})

    # 5. Technical Levels (10)
    imm_r = structure.get("immediate_resistance")
    imm_s = structure.get("immediate_support")
    if imm_r and imm_s and imm_r > imm_s and close > 0:
        dist_r = ((imm_r - close) / close) * 100.0
        dist_s = ((close - imm_s) / close) * 100.0
        if dist_r <= 2.5:
            l_pts, l_reason = 8.0, f"Testing resistance ${imm_r:.2f} ({dist_r:.1f}% away)."
        elif dist_s <= 3.0:
            l_pts, l_reason = 8.5, f"Near support ${imm_s:.2f} ({dist_s:.1f}% buffer)."
        else:
            l_pts, l_reason = 5.5, f"Mid-range between ${imm_s:.2f} and ${imm_r:.2f}."
    else:
        l_pts, l_reason = 5.0, "Unclear nearby range boundaries."
    components.append({"name": "Technical Levels", "points": round(l_pts, 1), "max_points": 10, "reason": l_reason})

    # 6. Risk / Reward (10)
    if rr_ratio is None:
        rr_pts, rr_reason = 4.0, "No directional entry/target active."
    elif rr_ratio >= 2.5:
        rr_pts, rr_reason = 9.5, f"Strong R:R ratio ({rr_ratio:.2f}x)."
    elif rr_ratio >= 1.8:
        rr_pts, rr_reason = 7.5, f"Acceptable R:R ({rr_ratio:.2f}x)."
    elif rr_ratio >= 1.2:
        rr_pts, rr_reason = 4.5, f"Tight R:R ({rr_ratio:.2f}x)."
    else:
        rr_pts, rr_reason = 2.0, f"Unfavorable R:R ({rr_ratio:.2f}x)."
    components.append({"name": "Risk / Reward", "points": round(rr_pts, 1), "max_points": 10, "reason": rr_reason})

    # 7. Market Conditions (10)
    reg_lbl = str(intel.get("regime_label", "Neutral")).lower()
    if "bullish" in reg_lbl and "risk-on" in reg_lbl:
        mc_pts, mc_reason = 9.0, f"Supportive macro tape ({intel.get('regime_label')})."
    elif "bearish" in reg_lbl or "risk-off" in reg_lbl:
        mc_pts, mc_reason = 3.5, f"Defensive/headwind tape ({intel.get('regime_label')})."
    else:
        mc_pts, mc_reason = 6.5, f"Mixed market backdrop ({intel.get('regime_label')})."
    components.append({"name": "Market Conditions", "points": round(mc_pts, 1), "max_points": 10, "reason": mc_reason})

    # 8. Catalyst Quality (10)
    news_n = len(news or [])
    f_score = float(fund.get("fundamental_score", 50.0)) if fund else 50.0
    c_pts = max(1.0, min(10.0, (f_score / 100.0) * 6.0 + min(4.0, news_n * 0.8)))
    c_reason = f"Fundamental score {f_score:.0f}/100 · {news_n} recent headline(s)."
    components.append({"name": "Catalyst Quality", "points": round(c_pts, 1), "max_points": 10, "reason": c_reason})

    total = round(sum(c["points"] for c in components), 1)
    if al == "bullish_aligned" and b_cnt >= br_cnt:
        bias = "Bullish"
    elif al == "bearish_aligned" and br_cnt >= b_cnt:
        bias = "Bearish"
    elif b_cnt > br_cnt:
        bias = "Neutral (Bullish Bias)"
    elif br_cnt > b_cnt:
        bias = "Neutral (Bearish Bias)"
    else:
        bias = "Neutral"

    if total >= 72 and bias.startswith("Bullish"):
        status, tone = "Confirmed Bullish Setup", "positive"
    elif total >= 58 and (rvol or 0) >= 1.0:
        status, tone = "Breakout / Trigger Watch", "warning"
    else:
        status, tone = "Waiting for confirmation", "warning"

    data_quality = "Good (OHLCV + Fund + News)" if (len(ind_df) >= 200 and fund and news_n > 0) else "Partial (check missing modules)"

    return {
        "total_score": total,
        "max_score": 100,
        "components": components,
        "directional_bias": bias,
        "setup_status": status,
        "setup_status_tone": tone,
        "data_quality": data_quality,
        "disclaimer": "Heuristic setup quality score (0-100), not a win probability.",
    }


def compute_strategy_automation(
    ind_df: pd.DataFrame,
    structure: dict[str, Any],
    ema_info: dict[str, Any] | None = None,
    patterns: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically score 6 chart strategy playbooks from verified signals.

    Unifies all implemented strategies (SMC/FVG/BOS/CHoCH/S&D, Breakout/Range/Volume,
    EMA Trend/Fib/VWAP, Divergence/RSI/MACD, Reversal/BB/StochRSI/Candles, Heikin Ashi Trend)
    so the chart and scheduled automations can automatically apply the best-fit setup.
    """
    if ind_df.empty or len(ind_df) < 15:
        return {
            "recommended_key": "smc",
            "recommended_name": "Smart Money (SMC)",
            "reason": "Insufficient bars to score strategies; defaulting to structure view.",
            "playbooks": [],
        }

    last = ind_df.iloc[-1]
    close = float(last["Close"]) if pd.notna(last.get("Close")) else 0.0
    rsi = float(last["rsi_14"]) if pd.notna(last.get("rsi_14")) else None
    adx = float(last["adx_14"]) if pd.notna(last.get("adx_14")) else None
    rvol = float(last["rvol_20"]) if pd.notna(last.get("rvol_20")) else None
    macd_h = float(last["macd_hist"]) if pd.notna(last.get("macd_hist")) else None
    bb_up = float(last["bb_upper"]) if pd.notna(last.get("bb_upper")) else None
    bb_lo = float(last["bb_lower"]) if pd.notna(last.get("bb_lower")) else None

    ema_info = ema_info or {}
    patterns = patterns or {}
    ema_al = str(ema_info.get("alignment") or "mixed")
    pat_names = [str(p) for p in (patterns.get("detected_pattern_names") or [])]

    fvgs = [g for g in (structure.get("fair_value_gaps") or []) if g.get("status") != "mitigated"]
    bos_choch = structure.get("bos_choch") or []
    choch_recent = [e for e in bos_choch[-4:] if e.get("type") == "CHoCH"]
    supplies = structure.get("supply_zones") or []
    demands = structure.get("demand_zones") or []
    swings = structure.get("swings") or []
    divs = structure.get("divergences") or []
    candles = structure.get("candlestick_patterns") or []
    cons = structure.get("consolidation_zone")
    spikes = structure.get("volume_spikes") or []
    imm_res = structure.get("immediate_resistance")
    imm_sup = structure.get("immediate_support")

    def _bias_from_dir(val: int) -> str:
        return "Bullish" if val > 0 else "Bearish" if val < 0 else "Neutral"

    # 1. Smart Money (SMC): FVG + BOS/CHoCH + Supply/Demand + Swings
    smc_sigs: list[str] = []
    smc_score = 18
    smc_dir = 0
    if fvgs:
        smc_sigs.append(f"{len(fvgs)} active FVG{'s' if len(fvgs) != 1 else ''}")
        smc_score += min(32, 16 + len(fvgs) * 6)
        smc_dir += 1 if fvgs[-1].get("kind") == "bullish" else -1
    if bos_choch:
        ev = bos_choch[-1]
        smc_sigs.append(f"Recent {ev.get('type')} ({ev.get('direction')})")
        smc_score += 24
        smc_dir += 1 if ev.get("direction") == "bullish" else -1
    if supplies or demands:
        smc_sigs.append(f"{len(supplies)} supply / {len(demands)} support zones")
        smc_score += 18
    if len(swings) >= 4:
        smc_sigs.append(f"Structure: {structure.get('structure_regime', 'Mixed')}")
        smc_score += 10

    # 2. Breakout & Range: Consolidation + RVOL/Spikes + Proximity to S/R + Breakout Patterns
    brk_sigs: list[str] = []
    brk_score = 15
    brk_dir = 0
    if cons:
        brk_sigs.append(f"Consolidation range {cons.get('range_pct')}%")
        brk_score += 28
    brk_pats = [p for p in pat_names if any(k in p.lower() for k in ("flag", "vcp", "triangle", "cup", "breakout", "consolid"))]
    if brk_pats:
        brk_sigs.append(brk_pats[0])
        brk_score += 25
        brk_dir += 1
    if imm_res and close > 0 and abs(imm_res - close) / close <= 0.04:
        brk_sigs.append(f"Near resistance (${imm_res:.2f})")
        brk_score += 18
        brk_dir += 1
    elif imm_sup and close > 0 and abs(close - imm_sup) / close <= 0.04:
        brk_sigs.append(f"Near support (${imm_sup:.2f})")
        brk_score += 16
        brk_dir -= 1
    if (rvol is not None and rvol >= 1.2) or spikes:
        brk_sigs.append(f"RVOL {rvol:.2f}x" if rvol is not None else f"{len(spikes)} volume spikes")
        brk_score += 18

    # 3. Trend Pullback & Fib: EMA alignment + ADX + Pullback/Retest + Swing range
    tf_sigs: list[str] = []
    tf_score = 14
    tf_dir = 0
    if ema_al in ("bullish_aligned", "bearish_aligned"):
        tf_sigs.append(ema_al.replace("_", " ").title())
        tf_score += 32
        tf_dir = 1 if ema_al == "bullish_aligned" else -1
    if adx is not None and adx >= 22:
        tf_sigs.append(f"ADX {adx:.1f} trend strength")
        tf_score += 22
    if ema_info.get("pullback_retest_ema20") or ema_info.get("pullback_retest_ema50"):
        tf_sigs.append("EMA pullback/retest active")
        tf_score += 22
    if len(swings) >= 2:
        tf_sigs.append("Swing Fib range available")
        tf_score += 10

    # 4. Momentum & Divergence: Verified RSI/MACD divergences + extreme RSI + candles
    div_sigs: list[str] = []
    div_score = 10
    div_dir = 0
    div_panel = "rsi"
    if divs:
        latest_div = divs[-1]
        div_sigs.append(f"{latest_div.get('kind', '').title()} {str(latest_div.get('indicator', 'rsi')).upper()} divergence")
        div_score += 46
        div_dir = 1 if latest_div.get("kind") == "bullish" else -1
        div_panel = str(latest_div.get("indicator") or "rsi")
    if rsi is not None and (rsi <= 35 or rsi >= 65):
        div_sigs.append(f"RSI(14) at {rsi:.1f}")
        div_score += 22
        if div_dir == 0:
            div_dir = 1 if rsi <= 35 else -1
    if candles:
        div_sigs.append(f"Recent {candles[-1].get('name')}")
        div_score += 14

    # 5. Reversal & Exhaustion: Double top/bottom + CHoCH + BB touch + reversal candles
    rev_sigs: list[str] = []
    rev_score = 10
    rev_dir = 0
    rev_pats = [p for p in pat_names if "double" in p.lower() or "head" in p.lower() or "reversal" in p.lower()]
    if rev_pats:
        rev_sigs.append(rev_pats[0])
        rev_score += 28
    if choch_recent:
        ev = choch_recent[-1]
        rev_sigs.append(f"CHoCH ({ev.get('direction')})")
        rev_score += 26
        rev_dir += 1 if ev.get("direction") == "bullish" else -1
    if bb_up and bb_lo and close > 0:
        if close <= bb_lo * 1.015:
            rev_sigs.append("Testing lower Bollinger Band")
            rev_score += 20
            rev_dir += 1
        elif close >= bb_up * 0.985:
            rev_sigs.append("Testing upper Bollinger Band")
            rev_score += 20
            rev_dir -= 1
    rev_candles = [c for c in candles if c.get("name") in ("Hammer", "Shooting Star", "Bullish Engulfing", "Bearish Engulfing")]
    if rev_candles:
        c = rev_candles[-1]
        rev_sigs.append(str(c.get("name")))
        rev_score += 18
        rev_dir += 1 if c.get("bias") == "bullish" else -1

    # 6. Heikin Ashi Trend: consecutive HA bars + EMA alignment + MACD hist
    ha_sigs: list[str] = []
    ha_score = 12
    ha_dir = 0
    ha_streak = 0
    ha_is_green = False
    if compute_heikin_ashi is not None:
        try:
            ha_df = compute_heikin_ashi(ind_df.tail(25))
            if len(ha_df) >= 3:
                ha_o = ha_df["Open"].to_numpy(dtype=float)
                ha_c = ha_df["Close"].to_numpy(dtype=float)
                ha_is_green = ha_c[-1] >= ha_o[-1]
                for idx in range(len(ha_df) - 1, -1, -1):
                    g = ha_c[idx] >= ha_o[idx]
                    if g == ha_is_green:
                        ha_streak += 1
                    else:
                        break
        except Exception:
            ha_streak = 0
    if ha_streak >= 3:
        ha_sigs.append(f"{ha_streak} {'bullish' if ha_is_green else 'bearish'} HA bars")
        ha_score += min(34, 14 + ha_streak * 4)
        ha_dir += 1 if ha_is_green else -1
    if macd_h is not None and abs(macd_h) > 0:
        ha_sigs.append(f"MACD hist {'+' if macd_h > 0 else ''}{macd_h:.3f}")
        ha_score += 18
        ha_dir += 1 if macd_h > 0 else -1
    if ema_al in ("bullish_aligned", "bearish_aligned"):
        ha_sigs.append("EMA stack supports trend")
        ha_score += 18

    playbooks = [
        {
            "key": "smc",
            "name": "Smart Money (SMC)",
            "short_name": "SMC",
            "signal_count": len(smc_sigs),
            "match_score": min(100, smc_score),
            "active": len(smc_sigs) >= 2,
            "bias": _bias_from_dir(smc_dir),
            "signals": smc_sigs[:3],
            "layers": ["EMA 20/50/200", "BOS/CHoCH", "FVG", "Supply/Support", "Setup Box"],
            "lower_panel": "off",
        },
        {
            "key": "breakout",
            "name": "Breakout & Range",
            "short_name": "Breakout",
            "signal_count": len(brk_sigs),
            "match_score": min(100, brk_score),
            "active": len(brk_sigs) >= 2,
            "bias": _bias_from_dir(brk_dir),
            "signals": brk_sigs[:3],
            "layers": ["EMA 20/50/200", "S/R", "Trendlines", "Vol Profile", "Setup Box"],
            "lower_panel": "off",
        },
        {
            "key": "trend_fib",
            "name": "Trend Pullback & Fib",
            "short_name": "Trend/Fib",
            "signal_count": len(tf_sigs),
            "match_score": min(100, tf_score),
            "active": len(tf_sigs) >= 2,
            "bias": _bias_from_dir(tf_dir),
            "signals": tf_sigs[:3],
            "layers": ["EMA 20/50/200", "Auto Fib", "VWAP", "Setup Box", "ADX"],
            "lower_panel": "adx",
        },
        {
            "key": "divergence",
            "name": "Momentum & Divergence",
            "short_name": "Divergence",
            "signal_count": len(div_sigs),
            "match_score": min(100, div_score),
            "active": len(div_sigs) >= 1 and bool(divs or (rsi is not None and (rsi <= 35 or rsi >= 65))),
            "bias": _bias_from_dir(div_dir),
            "signals": div_sigs[:3],
            "layers": ["EMA 20/50", "Candles", "Divergence", div_panel.upper()],
            "lower_panel": div_panel,
        },
        {
            "key": "reversal",
            "name": "Reversal & Exhaustion",
            "short_name": "Reversal",
            "signal_count": len(rev_sigs),
            "match_score": min(100, rev_score),
            "active": len(rev_sigs) >= 2,
            "bias": _bias_from_dir(rev_dir),
            "signals": rev_sigs[:3],
            "layers": ["Bollinger", "Candles", "S/R", "Setup Box", "Stoch RSI"],
            "lower_panel": "stoch_rsi",
        },
        {
            "key": "heikin_trend",
            "name": "Heikin Ashi Trend",
            "short_name": "HA Trend",
            "signal_count": len(ha_sigs),
            "match_score": min(100, ha_score),
            "active": ha_streak >= 3,
            "bias": _bias_from_dir(ha_dir),
            "signals": ha_sigs[:3],
            "layers": ["Heikin Ashi", "EMA 20/50/200", "Trendlines", "MACD"],
            "lower_panel": "macd",
        },
    ]

    best = max(playbooks, key=lambda p: (p["match_score"], p["signal_count"]))
    reason_parts = best["signals"][:2] if best["signals"] else ["Balanced default structure"]
    return {
        "recommended_key": best["key"],
        "recommended_name": best["name"],
        "reason": f"Best fit ({best['match_score']}/100): {' · '.join(reason_parts)}",
        "playbooks": playbooks,
    }
