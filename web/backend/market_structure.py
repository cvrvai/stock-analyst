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
        "is_after_10am_window": bool(wd < 5 and (10 * 60 <= mins < 15 * 60 + 30)),
        "is_opening_chop": bool(wd < 5 and (9 * 60 + 30 <= mins < 10 * 60)),
        "is_regular_hours": bool(wd < 5 and (9 * 60 + 30 <= mins < 16 * 60)),
    }


def compute_first_look_checklist(
    current_price: float | None,
    session_levels: dict[str, Any] | None,
    catalyst_count: int = 0,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate Humbled Trader's 5-Gate First-Look Checklist + Scanner A 'In Play' context.

    Gates:
      1. Strategy runs after 10:00 AM ET (10:00–15:30 ET active window; honest Standby when closed)
      2. Yesterday's close > 200D SMA (Macro institutional uptrend gate)
      3. Price > yesterday's daily high (PDH)
      4. Price > today's premarket high (PMH, from extended-hours 04:00–09:29 ET)
      5. Price >= today's HOD (at or breaking intraday High of Day)
    """
    now = now_utc or datetime.now(ET_TZ)
    et = now.astimezone(ET_TZ)
    kh = now.astimezone(KH_TZ)
    wd = et.weekday()
    mins = et.hour * 60 + et.minute
    sl = session_levels or {}

    px = float(current_price) if (current_price is not None and np.isfinite(current_price)) else None
    prev_close = sl.get("prev_day_close")
    sma_200 = sl.get("sma_200_daily")
    pdh = sl.get("pdh")
    pdl = sl.get("pdl")
    pmh = sl.get("pmh")
    hod = sl.get("hod")
    prior_hod = sl.get("prior_hod")
    gap_pct = sl.get("gap_pct")
    rvol = sl.get("rvol_daily")

    # Gate 1: Time window (10:00 AM – 3:30 PM ET)
    if wd < 5 and (10 * 60 <= mins < 15 * 60 + 30):
        g1_status = "pass"
        g1_val = f"{et.strftime('%H:%M')} ET (Active 10:00–15:30 ET)"
    elif wd < 5 and (9 * 60 + 30 <= mins < 10 * 60):
        g1_status = "wait"
        g1_val = f"{et.strftime('%H:%M')} ET (9:30–10:00 open chop — wait)"
    else:
        g1_status = "standby"
        g1_val = f"Standby · {et.strftime('%H:%M')} ET / {kh.strftime('%H:%M')} ICT (Window 10:00–15:30 ET)"

    # Gate 2: Yesterday's close > 200D SMA
    if prev_close is not None and sma_200 is not None:
        g2_ok = float(prev_close) > float(sma_200)
        g2_status = "pass" if g2_ok else "fail"
        g2_val = f"${float(prev_close):.2f} {'>' if g2_ok else '<='} ${float(sma_200):.2f}"
    else:
        g2_status = "na"
        g2_val = "200D SMA unavailable"

    # Gate 3: Price > Yesterday's Daily High (PDH)
    if px is not None and pdh is not None:
        g3_ok = px > float(pdh)
        g3_status = "pass" if g3_ok else "fail"
        g3_val = f"${px:.2f} {'>' if g3_ok else '<='} PDH ${float(pdh):.2f}"
    else:
        g3_status = "na"
        g3_val = "PDH unavailable"

    # Gate 4: Price > Today's Premarket High (PMH)
    if px is not None and pmh is not None:
        g4_ok = px > float(pmh)
        g4_status = "pass" if g4_ok else "fail"
        g4_val = f"${px:.2f} {'>' if g4_ok else '<='} PMH ${float(pmh):.2f}"
    else:
        g4_status = "na"
        g4_val = "No premarket high recorded"

    # Gate 5: Price >= Today's HOD (breaking prior intraday HOD or within 0.15% of session peak)
    if px is not None and hod is not None and float(hod) > 0:
        ref_hod = float(prior_hod) if (prior_hod is not None and float(prior_hod) > 0) else float(hod)
        g5_ok = (px > ref_hod) or (px >= float(hod) * 0.9985)
        g5_status = "pass" if g5_ok else "fail"
        dist_hod = ((px - float(hod)) / float(hod)) * 100.0
        g5_val = f"${px:.2f} vs HOD ${float(hod):.2f} ({dist_hod:+.2f}%)"
    else:
        g5_status = "na"
        g5_val = "HOD unavailable"

    gates = [
        {
            "id": "after_10am_et",
            "short_label": "After 10 AM ET",
            "rule": "Strategy runs 10:00–15:30 ET",
            "status": g1_status,
            "passed": g1_status == "pass",
            "value": g1_val,
        },
        {
            "id": "above_200d_sma",
            "short_label": "> 200D SMA",
            "rule": "Yesterday's close > 200D SMA",
            "status": g2_status,
            "passed": g2_status == "pass",
            "value": g2_val,
            "level": sma_200,
        },
        {
            "id": "above_pdh",
            "short_label": f"> PDH {f'${float(pdh):.2f}' if pdh is not None else ''}".strip(),
            "rule": "Price > yesterday's daily high",
            "status": g3_status,
            "passed": g3_status == "pass",
            "value": g3_val,
            "level": pdh,
        },
        {
            "id": "above_pmh",
            "short_label": f"> PMH {f'${float(pmh):.2f}' if pmh is not None else '(N/A)'}".strip(),
            "rule": "Price > today's premarket high",
            "status": g4_status,
            "passed": g4_status == "pass",
            "value": g4_val,
            "level": pmh,
        },
        {
            "id": "above_hod",
            "short_label": f">= HOD {f'${float(hod):.2f}' if hod is not None else ''}".strip(),
            "rule": "Price at or breaking today's HOD",
            "status": g5_status,
            "passed": g5_status == "pass",
            "value": g5_val,
            "level": hod,
        },
    ]

    passed_count = sum(1 for g in gates if g["passed"])
    price_gates_passed = sum(1 for g in gates[1:] if g["passed"])
    is_live_rth = bool(wd < 5 and (9 * 60 + 30 <= mins < 16 * 60))
    in_play = bool(
        (gap_pct is not None and abs(float(gap_pct)) >= 3.0)
        and (rvol is not None and float(rvol) >= 2.0)
    )

    if price_gates_passed == 4 and g1_status == "pass":
        verdict = "All 5 Trend-Join Gates Passed"
    elif price_gates_passed == 4:
        verdict = "4/4 Price Gates Passed (Awaiting 10:00 AM ET Window)"
    elif g2_status == "fail":
        verdict = f"{passed_count}/5 Gates Passed — Fails 200D SMA Macro Trend Gate"
    else:
        verdict = f"{passed_count}/5 Gates Passed — Below Intraday Breakout Levels"

    return {
        "passed_count": passed_count,
        "price_gates_passed": price_gates_passed,
        "total_gates": 5,
        "verdict": verdict,
        "evaluation_mode": "Live RTH Session" if is_live_rth else "Last Session Replay (Market Closed)",
        "et_time": et.strftime("%Y-%m-%d %H:%M ET"),
        "ict_time": kh.strftime("%Y-%m-%d %H:%M ICT"),
        "scanner_a": {
            "in_play": in_play,
            "gap_pct": gap_pct,
            "rvol": rvol,
            "catalyst_count": int(catalyst_count),
        },
        "levels": {
            "pdh": pdh,
            "pdl": pdl,
            "pmh": pmh,
            "pml": sl.get("pml"),
            "hod": hod,
            "lod": sl.get("lod"),
            "prev_day_close": prev_close,
            "sma_200_daily": sma_200,
        },
        "gates": gates,
    }


def _bin_volume_profile(
    work: pd.DataFrame, n_bins: int
) -> tuple[np.ndarray, np.ndarray, int, float | None, float | None, float | None]:
    """Compute price-binned volume histogram, POC, and 70% Value Area (VAH/VAL)."""
    lo = float(work["Low"].min())
    hi = float(work["High"].max())
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo or n_bins < 1:
        return np.array([]), np.array([]), 0, None, None, None

    edges = np.linspace(lo, hi, n_bins + 1)
    vols = np.zeros(n_bins, dtype=float)
    tp = ((work["High"] + work["Low"] + work["Close"]) / 3.0).to_numpy(dtype=float)
    vv = work["Volume"].fillna(0.0).to_numpy(dtype=float)
    indices = np.clip(np.digitize(tp, edges) - 1, 0, n_bins - 1)
    for idx_b, vol_v in zip(indices, vv):
        if np.isfinite(vol_v) and vol_v > 0:
            vols[idx_b] += vol_v

    total_v = float(vols.sum())
    if total_v <= 0:
        return edges, vols, 0, None, None, None

    poc_idx = int(np.argmax(vols))
    poc_price = round((float(edges[poc_idx]) + float(edges[poc_idx + 1])) / 2.0, 2)

    # Expand outward from POC picking the larger neighboring bin until 70% of volume is covered
    target_v = 0.70 * total_v
    lo_i = poc_idx
    hi_i = poc_idx
    cum_v = float(vols[poc_idx])
    while cum_v < target_v and (lo_i > 0 or hi_i < n_bins - 1):
        left_v = float(vols[lo_i - 1]) if lo_i > 0 else -1.0
        right_v = float(vols[hi_i + 1]) if hi_i < n_bins - 1 else -1.0
        if right_v >= left_v and hi_i < n_bins - 1:
            hi_i += 1
            cum_v += float(vols[hi_i])
        elif lo_i > 0:
            lo_i -= 1
            cum_v += float(vols[lo_i])
        else:
            break

    val = round(float(edges[lo_i]), 2)
    vah = round(float(edges[hi_i + 1]), 2)
    return edges, vols, poc_idx, poc_price, vah, val


def compute_volume_profile(df: pd.DataFrame, bins: int = 24, timeframe: str = "1D") -> dict[str, Any]:
    """Contextual AMT Volume Profile (VAH / VAL / POC) + 50/60/70 row-count stability check."""
    empty_res: dict[str, Any] = {
        "bins": [],
        "poc_price": None,
        "vah": None,
        "val": None,
        "session_anchor": "visible_window",
        "anchor_date": None,
        "poc_50": None,
        "poc_60": None,
        "poc_70": None,
        "poc_drift_pct": None,
        "poc_stable": None,
        "stability_note": "Insufficient bars for volume profile stability check.",
        "overnight_gap_pct": None,
        "large_gap_warning": False,
        "gap_note": None,
    }
    if df.empty or "Volume" not in df.columns:
        return empty_res

    work = df.tail(260)
    intraday = timeframe.upper() in ("1M", "5M", "15M", "30M", "1H", "4H")
    anchor_df = work
    session_anchor = "visible_window"
    anchor_date: str | None = None
    overnight_gap_pct: float | None = None

    if intraday and len(work) >= 8:
        try:
            idx_ts = pd.to_datetime(work.index)
            if idx_ts.tz is not None:
                idx_et = idx_ts.tz_convert(ET_TZ)
            else:
                idx_et = idx_ts
            date_strs = idx_et.strftime("%Y-%m-%d").to_numpy()
            uniq_dates = list(dict.fromkeys(date_strs))
            if len(uniq_dates) >= 2:
                prev_d = uniq_dates[-2]
                curr_d = uniq_dates[-1]
                prev_mask = date_strs == prev_d
                curr_mask = date_strs == curr_d
                prev_slice = work.iloc[prev_mask]
                curr_slice = work.iloc[curr_mask]
                if len(prev_slice) >= 4:
                    anchor_df = prev_slice
                    session_anchor = "prior_session"
                    anchor_date = str(prev_d)
                if len(prev_slice) >= 1 and len(curr_slice) >= 1:
                    prev_close = float(prev_slice["Close"].iloc[-1])
                    curr_open = float(curr_slice["Open"].iloc[0])
                    if np.isfinite(prev_close) and prev_close > 0 and np.isfinite(curr_open):
                        overnight_gap_pct = round(((curr_open - prev_close) / prev_close) * 100.0, 2)
        except Exception:
            pass
    elif len(work) >= 2:
        prev_close = float(work["Close"].iloc[-2])
        curr_open = float(work["Open"].iloc[-1])
        if np.isfinite(prev_close) and prev_close > 0 and np.isfinite(curr_open):
            overnight_gap_pct = round(((curr_open - prev_close) / prev_close) * 100.0, 2)

    edges, vols, poc_idx, poc_price, vah, val = _bin_volume_profile(anchor_df, bins)
    if poc_price is None or edges.size == 0:
        return empty_res

    max_v = float(vols.max()) if vols.size else 0.0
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

    # 50 / 60 / 70 row-count stability check ("The 60-Row Trap" guard)
    _, _, _, poc_50, _, _ = _bin_volume_profile(anchor_df, 50)
    _, _, _, poc_60, _, _ = _bin_volume_profile(anchor_df, 60)
    _, _, _, poc_70, _, _ = _bin_volume_profile(anchor_df, 70)
    poc_vals = [p for p in (poc_50, poc_60, poc_70) if p is not None and np.isfinite(p)]
    poc_drift_pct: float | None = None
    poc_stable: bool | None = None
    stability_note = "Insufficient data for 50/60/70 stability check."
    if len(poc_vals) == 3 and (poc_60 or 0) > 0:
        poc_drift_pct = round(((max(poc_vals) - min(poc_vals)) / max(float(poc_60), 1e-6)) * 100.0, 2)
        poc_stable = bool(poc_drift_pct <= 1.0)
        stability_note = (
            f"Stable POC across 50/60/70 rows (drift {poc_drift_pct:.2f}%)"
            if poc_stable
            else f"Fragile POC: shifts {poc_drift_pct:.2f}% across 50/60/70 rows — avoid relying on a single-row POC"
        )

    large_gap_warning = bool(overnight_gap_pct is not None and abs(overnight_gap_pct) >= 2.0)
    gap_note = (
        f"Large overnight gap ({overnight_gap_pct:+.2f}%) — prior-session AMT value area may be displaced."
        if large_gap_warning and overnight_gap_pct is not None
        else None
    )

    return {
        "bins": out_bins,
        "poc_price": poc_price,
        "vah": vah,
        "val": val,
        "session_anchor": session_anchor,
        "anchor_date": anchor_date,
        "poc_50": poc_50,
        "poc_60": poc_60,
        "poc_70": poc_70,
        "poc_drift_pct": poc_drift_pct,
        "poc_stable": poc_stable,
        "stability_note": stability_note,
        "overnight_gap_pct": overnight_gap_pct,
        "large_gap_warning": large_gap_warning,
        "gap_note": gap_note,
    }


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
    """Deterministically score 7 evidence-tiered chart strategy playbooks.

    Evaluates 3 orthogonal dimensions (Higher-TF Regime x Volatility State x
    Liquidity/Volume Flow) to avoid stacking collinear oscillators (RSI/Stoch/MACD).
    Restricts Auto (Best Fit) strictly to Tier 1 / Tier 2 (`auto_eligible=True`)
    playbooks so Tier 3 visual-only tools (Reversal/Candles, Heikin Ashi Trend)
    are never automatically selected for execution framing.
    """
    if ind_df.empty or len(ind_df) < 15:
        return {
            "recommended_key": "smc",
            "recommended_name": "Smart Money (SMC)",
            "reason": "Insufficient bars to score strategies; defaulting to Tier 2 structure view.",
            "orthogonal_factors": None,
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
    mfi = float(last["mfi_14"]) if pd.notna(last.get("mfi_14")) else None
    vol_z = float(last["vol_zscore_20"]) if pd.notna(last.get("vol_zscore_20")) else None
    atr_pct = float(last["atr_pct"]) * 100.0 if pd.notna(last.get("atr_pct")) else None
    vwap_20 = float(last["vwap_20"]) if pd.notna(last.get("vwap_20")) else None
    ema_20 = float(last["ema_20"]) if pd.notna(last.get("ema_20")) else None
    ema_50 = float(last["ema_50"]) if pd.notna(last.get("ema_50")) else None
    ema_200 = float(last["ema_200"]) if pd.notna(last.get("ema_200")) else None

    bbw_pctile: float | None = None
    if "bb_width" in ind_df.columns:
        bbw_ser = ind_df["bb_width"].dropna().tail(120)
        if len(bbw_ser) >= 20:
            bbw_pctile = round(float(bbw_ser.rank(pct=True).iloc[-1] * 100.0), 1)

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

    # --- 3 Orthogonal Factor Assessment (Regime x Volatility x Liquidity/Flow) ---
    struct_regime = str(structure.get("structure_regime") or "Mixed")
    if ema_al == "bullish_aligned" or (ema_50 and ema_200 and close > ema_50 > ema_200):
        reg_dir = "Bullish"
        reg_confirmed = "Downtrend" not in struct_regime
    elif ema_al == "bearish_aligned" or (ema_50 and ema_200 and close < ema_50 < ema_200):
        reg_dir = "Bearish"
        reg_confirmed = "Uptrend" not in struct_regime
    else:
        reg_dir = "Neutral"
        reg_confirmed = False
    reg_summary = f"{reg_dir} EMA 50/200 stack · {struct_regime}"

    if bbw_pctile is not None and bbw_pctile <= 25.0:
        vol_state = "Squeeze"
        vol_confirmed = True
    elif bbw_pctile is not None and bbw_pctile >= 75.0:
        vol_state = "Expanded"
        vol_confirmed = False
    else:
        vol_state = "Normal"
        vol_confirmed = bbw_pctile is not None and bbw_pctile <= 45.0
    vol_parts = []
    if bbw_pctile is not None:
        vol_parts.append(f"BBW pctile {bbw_pctile:.0f}%")
    if atr_pct is not None:
        vol_parts.append(f"ATR {atr_pct:.2f}%")
    vol_summary = f"{vol_state}" + (f" ({' · '.join(vol_parts)})" if vol_parts else "")

    above_vwap = bool(close >= vwap_20) if (vwap_20 is not None and close > 0) else None
    if (mfi is not None and mfi >= 52.0) and (above_vwap is not False):
        flow_dir = "Accumulation"
        flow_confirmed = bool((rvol is not None and rvol >= 1.0) or (vol_z is not None and vol_z >= 0.0) or mfi >= 56.0)
    elif (mfi is not None and mfi <= 48.0) and (above_vwap is not True):
        flow_dir = "Distribution"
        flow_confirmed = bool((rvol is not None and rvol >= 1.0) or (vol_z is not None and vol_z >= 0.0) or mfi <= 44.0)
    else:
        flow_dir = "Neutral"
        flow_confirmed = False
    flow_parts = []
    if mfi is not None:
        flow_parts.append(f"MFI {mfi:.1f}")
    if vol_z is not None:
        flow_parts.append(f"VolZ {vol_z:+.2f}")
    if rvol is not None:
        flow_parts.append(f"RVOL {rvol:.2f}x")
    if above_vwap is not None:
        flow_parts.append("above VWAP" if above_vwap else "below VWAP")
    flow_summary = f"{flow_dir}" + (f" ({' · '.join(flow_parts)})" if flow_parts else "")

    indep_count = int(reg_confirmed) + int(vol_confirmed) + int(flow_confirmed)
    dir_conflict = (
        (reg_dir == "Bullish" and flow_dir == "Distribution")
        or (reg_dir == "Bearish" and flow_dir == "Accumulation")
    )
    if dir_conflict:
        agreement_lbl = f"{indep_count}/3 Divergent (Regime vs Flow)"
    else:
        agreement_lbl = (
            "3/3 Aligned" if indep_count == 3 else
            "2/3 Partial" if indep_count == 2 else
            "1/3 Weak" if indep_count == 1 else
            "0/3 Unconfirmed"
        )
    orthogonal_factors = {
        "regime": {
            "label": "Higher-TF Regime",
            "direction": reg_dir,
            "confirmed": bool(reg_confirmed),
            "summary": reg_summary,
        },
        "volatility": {
            "label": "Volatility State",
            "state": vol_state,
            "bbw_pctile": bbw_pctile,
            "atr_pct": round(atr_pct, 2) if atr_pct is not None else None,
            "confirmed": bool(vol_confirmed),
            "summary": vol_summary,
        },
        "liquidity_flow": {
            "label": "Liquidity & Flow",
            "direction": flow_dir,
            "mfi_14": round(mfi, 1) if mfi is not None else None,
            "vol_zscore_20": round(vol_z, 2) if vol_z is not None else None,
            "rvol_20": round(rvol, 2) if rvol is not None else None,
            "above_vwap": above_vwap,
            "confirmed": bool(flow_confirmed),
            "summary": flow_summary,
        },
        "independent_count": indep_count,
        "agreement": agreement_lbl,
        "collinearity_note": "Scores 3 independent dimensions (Regime x Volatility x Volume Flow) instead of stacking collinear oscillators (RSI/Stoch/MACD share ~86% variance).",
    }

    def _bias_from_dir(val: int) -> str:
        return "Bullish" if val > 0 else "Bearish" if val < 0 else "Neutral"

    def _ordinal(val: float) -> str:
        n_int = int(round(val))
        if 11 <= (n_int % 100) <= 13:
            sfx = "th"
        else:
            sfx = {1: "st", 2: "nd", 3: "rd"}.get(n_int % 10, "th")
        return f"{n_int}{sfx}"

    # 1. Volatility Squeeze (Tier 1): BBW Squeeze + MFI(14) + Vol Z-Score + Dynamic 20-MA Trail
    sq_sigs: list[str] = []
    sq_score = 12
    sq_dir = 0
    if bbw_pctile is not None and bbw_pctile <= 25.0:
        sq_sigs.append(f"BBW squeeze ({_ordinal(bbw_pctile)} pctile)")
        sq_score += 34
    elif bbw_pctile is not None and bbw_pctile <= 40.0:
        sq_sigs.append(f"BBW contracting ({_ordinal(bbw_pctile)} pctile)")
        sq_score += 18
    if mfi is not None:
        if mfi >= 52.0:
            sq_sigs.append(f"MFI(14) {mfi:.1f} inflow")
            sq_score += 22
            sq_dir += 1
        elif mfi <= 48.0:
            sq_sigs.append(f"MFI(14) {mfi:.1f} outflow")
            sq_score += 22
            sq_dir -= 1
    if (vol_z is not None and vol_z >= 1.0) or (rvol is not None and rvol >= 1.2):
        sq_sigs.append(f"Volume impulse (Z {vol_z:+.2f})" if vol_z is not None else f"RVOL {rvol:.2f}x")
        sq_score += 18
    elif bbw_pctile is not None and bbw_pctile <= 30.0 and rvol is not None and rvol <= 0.85:
        sq_sigs.append(f"Tight dry-volume coil ({rvol:.2f}x)")
        sq_score += 18
    if ema_al in ("bullish_aligned", "bearish_aligned") and ema_20 is not None:
        sq_sigs.append(f"EMA 20 trail ${ema_20:.2f}")
        sq_score += 16
        if sq_dir == 0:
            sq_dir = 1 if ema_al == "bullish_aligned" else -1

    # 2. Breakout & Range (Tier 1): Consolidation + RVOL/Spikes + Proximity to S/R + Breakout Patterns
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

    # 3. Smart Money (SMC) (Tier 2): FVG + BOS/CHoCH + Supply/Demand + Swings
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
        smc_sigs.append(f"Structure: {struct_regime}")
        smc_score += 10

    # 4. Trend Pullback & Fib (Tier 2): EMA alignment + ADX + Pullback/Retest + Swing range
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

    # 5. Momentum & Divergence (Tier 2): Verified RSI/MACD divergences + extreme RSI + candles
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

    # 6. Reversal & Exhaustion (Tier 3 — Visual Only, excluded from Auto)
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

    # 7. Heikin Ashi Trend (Tier 3 — Visual Only, NEVER auto-selected or used for fills)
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
            "key": "squeeze",
            "name": "Volatility Squeeze",
            "short_name": "Squeeze",
            "evidence_tier": 1,
            "tier_label": "Tier 1 · Institutional",
            "auto_eligible": True,
            "exit_style": "Dynamic 20-MA trail",
            "signal_count": len(sq_sigs),
            "match_score": min(100, sq_score),
            "active": len(sq_sigs) >= 2 and (bbw_pctile is not None and bbw_pctile <= 40.0),
            "bias": _bias_from_dir(sq_dir),
            "signals": sq_sigs[:3],
            "layers": ["Bollinger", "EMA 20/50/200", "Setup Box", "MFI (14)"],
            "lower_panel": "mfi",
        },
        {
            "key": "breakout",
            "name": "Breakout & Range",
            "short_name": "Breakout",
            "evidence_tier": 1,
            "tier_label": "Tier 1 · Institutional",
            "auto_eligible": True,
            "exit_style": "Structure + 20-MA trail",
            "signal_count": len(brk_sigs),
            "match_score": min(100, brk_score),
            "active": len(brk_sigs) >= 2,
            "bias": _bias_from_dir(brk_dir),
            "signals": brk_sigs[:3],
            "layers": ["EMA 20/50/200", "Trendlines", "Setup Box"],
            "lower_panel": "off",
        },
        {
            "key": "smc",
            "name": "Smart Money (SMC)",
            "short_name": "SMC",
            "evidence_tier": 2,
            "tier_label": "Tier 2 · Regime-Dependent",
            "auto_eligible": True,
            "exit_style": "Zone + Structure",
            "signal_count": len(smc_sigs),
            "match_score": min(100, smc_score),
            "active": len(smc_sigs) >= 2,
            "bias": _bias_from_dir(smc_dir),
            "signals": smc_sigs[:3],
            "layers": ["EMA 20/50/200", "BOS/CHoCH", "FVG", "Supply/Support", "Setup Box"],
            "lower_panel": "off",
        },
        {
            "key": "trend_fib",
            "name": "Trend Pullback & Fib",
            "short_name": "Trend/Fib",
            "evidence_tier": 2,
            "tier_label": "Tier 2 · Regime-Dependent",
            "auto_eligible": True,
            "exit_style": "20-MA / Swing trail",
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
            "evidence_tier": 2,
            "tier_label": "Tier 2 · Regime-Dependent",
            "auto_eligible": True,
            "exit_style": "Structure confirmation",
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
            "evidence_tier": 3,
            "tier_label": "Tier 3 · Visual Only",
            "auto_eligible": False,
            "exit_style": "Manual · OHLC confirmation",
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
            "evidence_tier": 3,
            "tier_label": "Tier 3 · Visual Only",
            "auto_eligible": False,
            "exit_style": "Visual only · Execute on OHLC",
            "signal_count": len(ha_sigs),
            "match_score": min(100, ha_score),
            "active": ha_streak >= 3,
            "bias": _bias_from_dir(ha_dir),
            "signals": ha_sigs[:3],
            "layers": ["Heikin Ashi", "EMA 20/50/200", "Trendlines", "MACD"],
            "lower_panel": "macd",
        },
    ]

    # Restrict Auto (Best Fit) strictly to Tier 1 / Tier 2 playbooks (never Tier 3 visual-only)
    eligible = [p for p in playbooks if p["auto_eligible"]]
    best = max(eligible, key=lambda p: (p["match_score"], p["signal_count"], -p["evidence_tier"]))
    reason_parts = best["signals"][:2] if best["signals"] else ["Balanced default structure"]
    return {
        "recommended_key": best["key"],
        "recommended_name": best["name"],
        "reason": f"Best fit ({best['tier_label']} · {best['match_score']}/100): {' · '.join(reason_parts)}",
        "orthogonal_factors": orthogonal_factors,
        "playbooks": playbooks,
    }
