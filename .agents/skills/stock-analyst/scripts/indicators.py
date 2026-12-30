"""Deterministic technical analysis engine, EMA suite, and chart pattern detectors.

Standardized Moving Average Rule (EXCLUSIVE DEFAULT):
- EMA 20: Close, Yellow #F0B90B
- EMA 50: Close, Pink #E83EAB
- EMA 200: Close, Purple #B084F5

No other moving averages are computed or plotted by default.
All indicators are strictly causal (zero look-ahead leakage).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from common import get_indicators_config

EMA_SPECS: tuple[tuple[str, int, str], ...] = (
    ("ema_20", 20, "#F0B90B"),
    ("ema_50", 50, "#E83EAB"),
    ("ema_200", 200, "#B084F5"),
)

SMA_SPECS: tuple[tuple[str, int, str], ...] = (
    ("sma_20", 20, "#06B6D4"),
    ("sma_50", 50, "#3B82F6"),
    ("sma_200", 200, "#475569"),
)


def compute_ema(close: pd.Series, period: int) -> pd.Series:
    return close.astype(float).ewm(span=period, adjust=False).mean()


def compute_sma(close: pd.Series, period: int) -> pd.Series:
    return close.astype(float).rolling(window=period, min_periods=period).mean()


def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's smoothed RSI."""
    c = close.astype(float)
    delta = c.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    # When avg_loss == 0 and avg_gain > 0 -> 100; both 0 -> 50
    both_zero = (avg_gain == 0) & (avg_loss == 0)
    only_gain = (avg_loss == 0) & (avg_gain > 0)
    rsi = rsi.where(~only_gain, 100.0).where(~both_zero, 50.0)
    return rsi


def compute_macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[pd.Series, pd.Series, pd.Series]:
    c = close.astype(float)
    ema_fast = c.ewm(span=fast, adjust=False).mean()
    ema_slow = c.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    hist = macd_line - signal_line
    return macd_line, signal_line, hist


def compute_stoch_rsi(
    close: pd.Series, rsi_period: int = 14, stoch_period: int = 14, smooth_k: int = 3, smooth_d: int = 3
) -> tuple[pd.Series, pd.Series]:
    rsi = compute_rsi(close, rsi_period)
    min_r = rsi.rolling(stoch_period).min()
    max_r = rsi.rolling(stoch_period).max()
    denom = (max_r - min_r).replace(0.0, np.nan)
    raw = ((rsi - min_r) / denom) * 100.0
    k = raw.rolling(smooth_k).mean()
    d = k.rolling(smooth_d).mean()
    return k, d


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    prev_close = df["Close"].astype(float).shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()


def compute_adx(df: pd.DataFrame, period: int = 14) -> tuple[pd.Series, pd.Series, pd.Series]:
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    atr = compute_atr(df, period).replace(0.0, np.nan)
    plus_di = 100.0 * plus_dm.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean() / atr
    minus_di = 100.0 * minus_dm.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean() / atr
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)
    adx = dx.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    return adx, plus_di, minus_di


def compute_bollinger_bands(close: pd.Series, period: int = 20, std_dev: float = 2.0) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    c = close.astype(float)
    mid = c.rolling(period).mean()
    std = c.rolling(period).std(ddof=0)
    upper = mid + std_dev * std
    lower = mid - std_dev * std
    bb_width = (upper - lower) / mid.replace(0.0, np.nan)
    return upper, mid, lower, bb_width


def compute_obv(close: pd.Series, volume: pd.Series) -> pd.Series:
    direction = np.sign(close.astype(float).diff().fillna(0.0))
    return (direction * volume.astype(float)).cumsum()


def compute_vwap(df: pd.DataFrame, window: int = 20) -> pd.Series:
    tp = (df["High"].astype(float) + df["Low"].astype(float) + df["Close"].astype(float)) / 3.0
    vol = df["Volume"].astype(float)
    tp_vol = (tp * vol).rolling(window, min_periods=1).sum()
    vol_sum = vol.rolling(window, min_periods=1).sum().replace(0.0, np.nan)
    return tp_vol / vol_sum


def compute_mfi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Strictly causal Money Flow Index (MFI) — volume-weighted momentum oscillator."""
    tp = (df["High"].astype(float) + df["Low"].astype(float) + df["Close"].astype(float)) / 3.0
    vol = df["Volume"].astype(float).fillna(0.0)
    raw_mf = tp * vol
    delta_tp = tp.diff()
    pos_mf = raw_mf.where(delta_tp > 0, 0.0)
    neg_mf = raw_mf.where(delta_tp < 0, 0.0)
    pos_sum = pos_mf.rolling(period, min_periods=period).sum()
    neg_sum = neg_mf.rolling(period, min_periods=period).sum()
    mfr = pos_sum / neg_sum.replace(0.0, np.nan)
    mfi = 100.0 - (100.0 / (1.0 + mfr))
    both_zero = (pos_sum == 0) & (neg_sum == 0)
    only_pos = (neg_sum == 0) & (pos_sum > 0)
    only_neg = (pos_sum == 0) & (neg_sum > 0)
    mfi = mfi.where(~only_pos, 100.0).where(~only_neg, 0.0).where(~both_zero, 50.0)
    return mfi


def compute_volume_zscore(volume: pd.Series, window: int = 20) -> pd.Series:
    """Strictly causal volume Z-score against the prior `window` bars."""
    v = volume.astype(float)
    prior = v.shift(1)
    mu = prior.rolling(window, min_periods=5).mean()
    sd = prior.rolling(window, min_periods=5).std(ddof=0).replace(0.0, np.nan)
    return (v - mu) / sd


def compute_all_indicators(df: pd.DataFrame, cfg: dict[str, Any] | None = None) -> pd.DataFrame:
    """Compute standardized EMAs (20/50/200), momentum, volatility, and volume indicators."""
    if df.empty:
        return df.copy()
    cfg = cfg or get_indicators_config()
    out = df.copy()
    c = out["Close"].astype(float)
    v = out["Volume"].astype(float)

    # Standardized EMAs (primary moving averages)
    out["ema_20"] = compute_ema(c, 20)
    out["ema_50"] = compute_ema(c, 50)
    out["ema_200"] = compute_ema(c, 200)

    # Optional secondary SMAs (enabled by default in config, non-primary)
    if cfg.get("moving_averages", {}).get("smas_enabled", True):
        out["sma_20"] = compute_sma(c, 20)
        out["sma_50"] = compute_sma(c, 50)
        out["sma_200"] = compute_sma(c, 200)

    # Momentum
    rsi_p = int(cfg.get("momentum", {}).get("rsi", {}).get("period", 14))
    out["rsi_14"] = compute_rsi(c, rsi_p)

    mc = cfg.get("momentum", {}).get("macd", {})
    macd_l, macd_s, macd_h = compute_macd(
        c, int(mc.get("fast", 12)), int(mc.get("slow", 26)), int(mc.get("signal", 9))
    )
    out["macd"] = macd_l
    out["macd_signal"] = macd_s
    out["macd_hist"] = macd_h

    sr = cfg.get("momentum", {}).get("stoch_rsi", {})
    k, d = compute_stoch_rsi(
        c,
        int(sr.get("rsi_period", 14)),
        int(sr.get("stoch_period", 14)),
        int(sr.get("smooth_k", 3)),
        int(sr.get("smooth_d", 3)),
    )
    out["stoch_rsi_k"] = k
    out["stoch_rsi_d"] = d

    adx_p = int(cfg.get("momentum", {}).get("adx", {}).get("period", 14))
    adx, pdi, mdi = compute_adx(out, adx_p)
    out["adx_14"] = adx
    out["plus_di_14"] = pdi
    out["minus_di_14"] = mdi

    roc_p = int(cfg.get("momentum", {}).get("roc", {}).get("period", 12))
    out["roc_12"] = (c / c.shift(roc_p) - 1.0) * 100.0

    # Volatility
    atr_p = int(cfg.get("volatility", {}).get("atr", {}).get("period", 14))
    out["atr_14"] = compute_atr(out, atr_p)
    out["atr_pct"] = out["atr_14"] / c.replace(0.0, np.nan)

    bb_cfg = cfg.get("volatility", {}).get("bollinger_bands", {})
    bb_u, bb_m, bb_l, bb_w = compute_bollinger_bands(
        c, int(bb_cfg.get("period", 20)), float(bb_cfg.get("std_dev", 2.0))
    )
    out["bb_upper"] = bb_u
    out["bb_mid"] = bb_m
    out["bb_lower"] = bb_l
    out["bb_width"] = bb_w

    hv_cfg = cfg.get("volatility", {}).get("historical_volatility", {})
    hv_p = int(hv_cfg.get("period", 20))
    ann = float(hv_cfg.get("annualization_factor", 252))
    log_ret = np.log(c / c.shift(1))
    out["hist_vol_20"] = log_ret.rolling(hv_p).std(ddof=0) * np.sqrt(ann)

    # Volume
    rvol_lb = int(cfg.get("volume", {}).get("rvol", {}).get("lookback", 20))
    avg_vol = v.shift(1).rolling(rvol_lb, min_periods=5).mean()
    out["avg_vol_20"] = avg_vol
    out["rvol_20"] = v / avg_vol.replace(0.0, np.nan)
    out["vol_zscore_20"] = compute_volume_zscore(v, rvol_lb)
    out["mfi_14"] = compute_mfi(out, 14)
    out["obv"] = compute_obv(c, v)
    vwap_w = int(cfg.get("volume", {}).get("vwap", {}).get("rolling_window_daily", 20))
    out["vwap_20"] = compute_vwap(out, vwap_w)
    spike_thr = float(cfg.get("volume", {}).get("rvol", {}).get("spike_threshold", 2.0))
    out["volume_spike"] = out["rvol_20"] >= spike_thr

    return out


def compute_projected_indicators(historical_closes: pd.Series, forecast_closes: list[float] | np.ndarray) -> pd.DataFrame:
    """Strictly derive projected EMA 20/50/200, RSI(14), and MACD from historical + forecasted closes."""
    hist = historical_closes.astype(float).dropna().reset_index(drop=True)
    fcast = pd.Series([float(x) for x in forecast_closes], dtype=float)
    combined = pd.concat([hist, fcast], ignore_index=True)

    ema20 = compute_ema(combined, 20)
    ema50 = compute_ema(combined, 50)
    ema200 = compute_ema(combined, 200)
    sma20 = compute_sma(combined, 20)
    sma50 = compute_sma(combined, 50)
    sma200 = compute_sma(combined, 200)
    rsi14 = compute_rsi(combined, 14)
    macd_l, macd_s, macd_h = compute_macd(combined, 12, 26, 9)

    n = len(hist)
    return pd.DataFrame(
        {
            "step_day": np.arange(1, len(fcast) + 1),
            "close": fcast.values,
            "ema_20": ema20.iloc[n:].values,
            "ema_50": ema50.iloc[n:].values,
            "ema_200": ema200.iloc[n:].values,
            "sma_20": sma20.iloc[n:].values,
            "sma_50": sma50.iloc[n:].values,
            "sma_200": sma200.iloc[n:].values,
            "rsi_14": rsi14.iloc[n:].values,
            "macd": macd_l.iloc[n:].values,
            "macd_signal": macd_s.iloc[n:].values,
            "macd_hist": macd_h.iloc[n:].values,
        }
    )


def analyze_ema_conditions(ind_df: pd.DataFrame, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Analyze EMA 20/50/200 alignment, slopes, compression, crosses, distances, and pullbacks."""
    cfg = cfg or get_indicators_config()
    ec = cfg.get("ema_conditions", {})
    slope_lb = int(ec.get("slope_lookback_bars", 5))
    comp_thr = float(ec.get("compression_spread_pct_threshold", 0.035))
    exp_thr = float(ec.get("expansion_slope_pct_threshold", 0.008))
    pb_atr = float(ec.get("pullback_distance_atr_threshold", 0.75))
    cross_lb = int(ec.get("crossover_recent_bars", 15))

    last = ind_df.iloc[-1]
    c = float(last["Close"])
    e20, e50, e200 = float(last["ema_20"]), float(last["ema_50"]), float(last["ema_200"])
    atr = float(last["atr_14"]) if pd.notna(last["atr_14"]) and last["atr_14"] > 0 else c * 0.02

    if e20 > e50 > e200:
        alignment = "bullish_aligned"
    elif e20 < e50 < e200:
        alignment = "bearish_aligned"
    else:
        alignment = "mixed"

    spread_pct = (max(e20, e50, e200) - min(e20, e50, e200)) / max(c, 1e-9)
    compressed = spread_pct <= comp_thr

    def _slope(col: str) -> float:
        if len(ind_df) <= slope_lb:
            return 0.0
        prev = float(ind_df[col].iloc[-1 - slope_lb])
        return (float(ind_df[col].iloc[-1]) - prev) / prev if prev != 0 else 0.0

    s20, s50, s200 = _slope("ema_20"), _slope("ema_50"), _slope("ema_200")
    expanding = abs(s20) >= exp_thr and not compressed

    # Golden / Death cross detection on EMA 50 vs EMA 200
    diff_50_200 = ind_df["ema_50"] - ind_df["ema_200"]
    golden_bars_ago = None
    death_bars_ago = None
    look = min(cross_lb, len(ind_df) - 1)
    for k in range(1, look + 1):
        curr_d = float(diff_50_200.iloc[-k])
        prev_d = float(diff_50_200.iloc[-k - 1])
        if curr_d > 0 and prev_d <= 0 and golden_bars_ago is None:
            golden_bars_ago = k - 1
        if curr_d < 0 and prev_d >= 0 and death_bars_ago is None:
            death_bars_ago = k - 1

    # Pullback/retest to dynamic EMA 20 / EMA 50 support
    low = float(last["Low"])
    retest_ema20 = (abs(low - e20) <= pb_atr * atr) and (c >= e20) and (s20 > 0)
    retest_ema50 = (abs(low - e50) <= pb_atr * atr) and (c >= e50) and (s50 > 0)

    return {
        "ema_20": round(e20, 4),
        "ema_50": round(e50, 4),
        "ema_200": round(e200, 4),
        "alignment": alignment,
        "price_above_ema20": c > e20,
        "price_above_ema50": c > e50,
        "price_above_ema200": c > e200,
        "dist_ema20_pct": round((c - e20) / e20 * 100.0, 2),
        "dist_ema50_pct": round((c - e50) / e50 * 100.0, 2),
        "dist_ema200_pct": round((c - e200) / e200 * 100.0, 2),
        "dist_ema20_atr": round((c - e20) / atr, 2),
        "slope_ema20_pct": round(s20 * 100.0, 2),
        "slope_ema50_pct": round(s50 * 100.0, 2),
        "slope_ema200_pct": round(s200 * 100.0, 2),
        "spread_pct": round(spread_pct * 100.0, 2),
        "compression": bool(compressed),
        "expansion": bool(expanding),
        "golden_cross_recent": golden_bars_ago is not None,
        "golden_cross_bars_ago": golden_bars_ago,
        "death_cross_recent": death_bars_ago is not None,
        "death_cross_bars_ago": death_bars_ago,
        "pullback_retest_ema20": bool(retest_ema20),
        "pullback_retest_ema50": bool(retest_ema50),
    }


def analyze_sma_conditions(ind_df: pd.DataFrame, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Analyze SMA 20/50/200 levels, alignment, and recent Golden/Death crosses."""
    cfg = cfg or get_indicators_config()
    cross_lb = int(cfg.get("ema_conditions", {}).get("crossover_recent_bars", 15))
    c_series = ind_df["Close"].astype(float)
    last_c = float(c_series.iloc[-1])

    s_cols: dict[str, pd.Series] = {}
    s_vals: dict[str, float | None] = {}
    for col, period, _ in SMA_SPECS:
        ser = ind_df[col].astype(float) if col in ind_df.columns else compute_sma(c_series, period)
        s_cols[col] = ser
        v = ser.iloc[-1]
        s_vals[col] = round(float(v), 4) if pd.notna(v) else None

    s20, s50, s200 = s_vals["sma_20"], s_vals["sma_50"], s_vals["sma_200"]
    if s20 is None or s50 is None or s200 is None:
        alignment = "insufficient_data"
    elif s20 > s50 > s200:
        alignment = "bullish_aligned"
    elif s20 < s50 < s200:
        alignment = "bearish_aligned"
    else:
        alignment = "mixed"

    golden_bars_ago = None
    death_bars_ago = None
    diff_50_200 = s_cols["sma_50"] - s_cols["sma_200"]
    look = min(cross_lb, len(ind_df) - 1)
    for k in range(1, look + 1):
        curr_d = diff_50_200.iloc[-k]
        prev_d = diff_50_200.iloc[-k - 1]
        if pd.isna(curr_d) or pd.isna(prev_d):
            continue
        if float(curr_d) > 0 and float(prev_d) <= 0 and golden_bars_ago is None:
            golden_bars_ago = k - 1
        if float(curr_d) < 0 and float(prev_d) >= 0 and death_bars_ago is None:
            death_bars_ago = k - 1

    return {
        "sma_20": s20,
        "sma_50": s50,
        "sma_200": s200,
        "sma_alignment": alignment,
        "price_above_sma20": (last_c > s20) if s20 is not None else None,
        "price_above_sma50": (last_c > s50) if s50 is not None else None,
        "price_above_sma200": (last_c > s200) if s200 is not None else None,
        "sma_golden_cross_recent": golden_bars_ago is not None,
        "sma_golden_cross_bars_ago": golden_bars_ago,
        "sma_death_cross_recent": death_bars_ago is not None,
        "sma_death_cross_bars_ago": death_bars_ago,
    }


@dataclass
class PatternDetection:
    name: str
    detected: bool
    confidence: float
    key_levels: dict[str, float] = field(default_factory=dict)
    criteria_met: list[str] = field(default_factory=list)


def _find_pivots(high: np.ndarray, low: np.ndarray, left: int = 4, right: int = 4) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    n = len(high)
    p_highs: list[tuple[int, float]] = []
    p_lows: list[tuple[int, float]] = []
    for i in range(left, n - right):
        win_h = high[i - left : i + right + 1]
        win_l = low[i - left : i + right + 1]
        if high[i] == np.max(win_h) and np.sum(win_h == high[i]) == 1:
            p_highs.append((i, float(high[i])))
        if low[i] == np.min(win_l) and np.sum(win_l == low[i]) == 1:
            p_lows.append((i, float(low[i])))
    return p_highs, p_lows


def _cluster_levels(levels: list[float], tol_pct: float = 0.02) -> list[dict[str, Any]]:
    if not levels:
        return []
    sorted_lv = sorted(levels)
    clusters: list[list[float]] = [[sorted_lv[0]]]
    for val in sorted_lv[1:]:
        ref = np.mean(clusters[-1])
        if abs(val - ref) / max(ref, 1e-9) <= tol_pct:
            clusters[-1].append(val)
        else:
            clusters.append([val])
    out = [{"level": round(float(np.mean(cl)), 4), "touches": len(cl)} for cl in clusters]
    out.sort(key=lambda x: (-x["touches"], x["level"]))
    return out


def _fit_trendline(pivots: list[tuple[int, float]], total_len: int) -> dict[str, Any] | None:
    if len(pivots) < 2:
        return None
    pts = pivots[-4:]
    xs = np.array([p[0] for p in pts], dtype=float)
    ys = np.array([p[1] for p in pts], dtype=float)
    if np.ptp(xs) == 0:
        return None
    slope, intercept = np.polyfit(xs, ys, 1)
    return {
        "x0": int(xs[0]),
        "y0": round(float(slope * xs[0] + intercept), 4),
        "x1": total_len - 1,
        "y1": round(float(slope * (total_len - 1) + intercept), 4),
        "slope_pct_per_bar": round(float(slope / max(np.mean(ys), 1e-9) * 100.0), 4),
    }


def detect_patterns(ind_df: pd.DataFrame, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run documented, testable price action and chart pattern detection."""
    cfg = cfg or get_indicators_config()
    pc = cfg.get("patterns", {})
    left = int(pc.get("pivot_left_bars", 4))
    right = int(pc.get("pivot_right_bars", 4))
    tol = float(pc.get("sr_cluster_tolerance_pct", 0.02))
    brk_rvol = float(pc.get("breakout_min_rvol", 1.2))
    fb_lb = int(pc.get("false_breakout_lookback", 3))
    cons_rng = float(pc.get("consolidation_max_range_pct", 0.08))
    cons_win = int(pc.get("consolidation_window", 20))

    tail = ind_df.tail(180).reset_index(drop=True)
    if len(tail) < 35:
        return {
            "structure": "insufficient_data",
            "support_levels": [],
            "resistance_levels": [],
            "nearest_support": None,
            "nearest_resistance": None,
            "upper_trendline": None,
            "lower_trendline": None,
            "patterns": [],
            "price_volume_divergence": "none",
        }

    high = tail["High"].to_numpy(dtype=float)
    low = tail["Low"].to_numpy(dtype=float)
    close = tail["Close"].to_numpy(dtype=float)
    rvol = tail["rvol_20"].fillna(1.0).to_numpy(dtype=float)
    obv = tail["obv"].to_numpy(dtype=float)
    last_close = float(close[-1])

    p_highs, p_lows = _find_pivots(high, low, left=left, right=right)
    res_clusters = _cluster_levels([v for _, v in p_highs], tol_pct=tol)
    sup_clusters = _cluster_levels([v for _, v in p_lows], tol_pct=tol)

    above_res = [r["level"] for r in res_clusters if r["level"] >= last_close * 0.995]
    below_sup = [s["level"] for s in sup_clusters if s["level"] <= last_close * 1.005]
    nearest_res = min(above_res) if above_res else float(np.max(high[-60:]))
    nearest_sup = max(below_sup) if below_sup else float(np.min(low[-60:]))

    upper_tl = _fit_trendline(p_highs, len(tail))
    lower_tl = _fit_trendline(p_lows, len(tail))

    # Market structure: HH/HL vs LH/LL
    structure = "mixed"
    if len(p_highs) >= 2 and len(p_lows) >= 2:
        hh = p_highs[-1][1] > p_highs[-2][1]
        hl = p_lows[-1][1] > p_lows[-2][1]
        lh = p_highs[-1][1] < p_highs[-2][1]
        ll = p_lows[-1][1] < p_lows[-2][1]
        if hh and hl:
            structure = "HH/HL (Bullish)"
        elif lh and ll:
            structure = "LH/LL (Bearish)"

    # Price-volume divergence (20-bar)
    div = "none"
    if len(tail) >= 25:
        if close[-1] >= np.max(close[-21:-1]) and obv[-1] < np.max(obv[-21:-1]):
            div = "bearish_divergence"
        elif close[-1] <= np.min(close[-21:-1]) and obv[-1] > np.min(obv[-21:-1]):
            div = "bullish_divergence"

    patterns: list[PatternDetection] = []

    # 1. Consolidation
    win_h = np.max(high[-cons_win:])
    win_l = np.min(low[-cons_win:])
    rng_pct = (win_h - win_l) / max(last_close, 1e-9)
    bb_pctile = float(ind_df["bb_width"].tail(120).rank(pct=True).iloc[-1]) if "bb_width" in ind_df else 0.5
    is_cons = rng_pct <= cons_rng or bb_pctile <= 0.25
    patterns.append(
        PatternDetection(
            name="consolidation",
            detected=bool(is_cons),
            confidence=round(0.8 if (rng_pct <= cons_rng and bb_pctile <= 0.25) else (0.6 if is_cons else 0.0), 2),
            key_levels={"box_high": round(float(win_h), 4), "box_low": round(float(win_l), 4)},
            criteria_met=[f"{cons_win}d range={rng_pct*100:.1f}%", f"BBW pctile={bb_pctile*100:.0f}%"],
        )
    )

    # 2. Breakout / Breakdown
    prior_res = float(np.max(high[-26:-1]))
    prior_sup = float(np.min(low[-26:-1]))
    is_breakout = last_close > prior_res and rvol[-1] >= brk_rvol
    is_breakdown = last_close < prior_sup and rvol[-1] >= brk_rvol
    patterns.append(
        PatternDetection(
            name="breakout",
            detected=bool(is_breakout),
            confidence=round(min(0.95, 0.65 + (rvol[-1] - brk_rvol) * 0.15), 2) if is_breakout else 0.0,
            key_levels={"resistance": round(prior_res, 4), "rvol": round(float(rvol[-1]), 2)},
            criteria_met=[f"Close {last_close:.2f} > 25d high {prior_res:.2f}", f"RVOL {rvol[-1]:.2f} >= {brk_rvol}"],
        )
    )
    patterns.append(
        PatternDetection(
            name="breakdown",
            detected=bool(is_breakdown),
            confidence=0.75 if is_breakdown else 0.0,
            key_levels={"support": round(prior_sup, 4), "rvol": round(float(rvol[-1]), 2)},
            criteria_met=[f"Close {last_close:.2f} < 25d low {prior_sup:.2f}", f"RVOL {rvol[-1]:.2f} >= {brk_rvol}"],
        )
    )

    # 3. False Breakout
    fb_window = close[-1 - fb_lb : -1]
    prior_ref = float(np.max(high[-30 : -1 - fb_lb])) if len(tail) > 35 else prior_res
    is_false_brk = bool(len(fb_window) > 0 and np.max(fb_window) > prior_ref and last_close < prior_ref)
    patterns.append(
        PatternDetection(
            name="false_breakout",
            detected=is_false_brk,
            confidence=0.7 if is_false_brk else 0.0,
            key_levels={"failed_level": round(prior_ref, 4)},
            criteria_met=[f"Prior {fb_lb}d close pierced {prior_ref:.2f} then fell back to {last_close:.2f}"],
        )
    )

    # 4. VCP (Volatility Contraction Pattern)
    vcp_detected = False
    vcp_criteria: list[str] = []
    if len(tail) >= 60:
        high_52w = float(np.max(high))
        near_high = last_close >= 0.85 * high_52w
        s1 = (np.max(high[-60:-40]) - np.min(low[-60:-40])) / np.max(high[-60:-40])
        s2 = (np.max(high[-40:-20]) - np.min(low[-40:-20])) / np.max(high[-40:-20])
        s3 = (np.max(high[-20:]) - np.min(low[-20:])) / np.max(high[-20:])
        v_early = float(np.mean(rvol[-60:-20]))
        v_late = float(np.mean(rvol[-15:]))
        vcp_detected = near_high and (s1 > s2 > s3) and (s3 < 0.12) and (v_late <= v_early * 1.05)
        vcp_criteria = [
            f"Near high: {last_close/high_52w*100:.1f}%",
            f"Contractions: {s1*100:.1f}% -> {s2*100:.1f}% -> {s3*100:.1f}%",
            f"Late RVOL {v_late:.2f} vs Early {v_early:.2f}",
        ]
    patterns.append(PatternDetection("vcp", bool(vcp_detected), 0.78 if vcp_detected else 0.0, {"pivot": round(float(nearest_res), 4)}, vcp_criteria))

    # 5. Bull Flag
    pole_bars = int(pc.get("bull_flag_pole_bars", 15))
    flag_bars = int(pc.get("bull_flag_flag_bars", 12))
    bf_detected = False
    bf_criteria: list[str] = []
    if len(tail) > pole_bars + flag_bars + 5:
        pole_start = close[-(pole_bars + flag_bars)]
        pole_end = np.max(high[-(flag_bars + 5) : -flag_bars + 1])
        pole_gain = (pole_end - pole_start) / max(pole_start, 1e-9)
        flag_low = np.min(low[-flag_bars:])
        flag_high = np.max(high[-flag_bars:])
        retrace = (pole_end - flag_low) / max(pole_end - pole_start, 1e-9)
        vol_dry = np.mean(rvol[-flag_bars:]) < np.mean(rvol[-(pole_bars + flag_bars) : -flag_bars])
        bf_detected = pole_gain >= float(pc.get("bull_flag_pole_min_pct", 0.10)) and (0.05 <= retrace <= 0.50) and bool(vol_dry)
        bf_criteria = [f"Pole={pole_gain*100:.1f}%", f"Retrace={retrace*100:.1f}%", f"Flag high={flag_high:.2f}"]
    patterns.append(PatternDetection("bull_flag", bool(bf_detected), 0.72 if bf_detected else 0.0, {}, bf_criteria))

    # 6. Cup and Handle
    ch_detected = False
    ch_criteria: list[str] = []
    if len(tail) >= 80:
        left_rim = float(np.max(high[-80:-55]))
        cup_low = float(np.min(low[-55:-15]))
        right_rim = float(np.max(high[-22:-7]))
        handle_low = float(np.min(low[-10:]))
        depth = (left_rim - cup_low) / max(left_rim, 1e-9)
        rim_match = abs(right_rim - left_rim) / max(left_rim, 1e-9) <= 0.08
        handle_depth = (right_rim - handle_low) / max(right_rim, 1e-9)
        ch_detected = (0.12 <= depth <= 0.38) and rim_match and (0.02 <= handle_depth <= 0.12)
        ch_criteria = [f"Cup depth={depth*100:.1f}%", f"Handle depth={handle_depth*100:.1f}%"]
    patterns.append(PatternDetection("cup_and_handle", bool(ch_detected), 0.72 if ch_detected else 0.0, {"rim": round(float(nearest_res), 4)}, ch_criteria))

    # 7. Ascending & Descending Triangles
    asc_tri = bool(
        upper_tl is not None
        and lower_tl is not None
        and abs(upper_tl["slope_pct_per_bar"]) <= 0.08
        and lower_tl["slope_pct_per_bar"] > 0.05
    )
    desc_tri = bool(
        upper_tl is not None
        and lower_tl is not None
        and abs(lower_tl["slope_pct_per_bar"]) <= 0.08
        and upper_tl["slope_pct_per_bar"] < -0.05
    )
    patterns.append(PatternDetection("ascending_triangle", asc_tri, 0.7 if asc_tri else 0.0, {"top": round(float(nearest_res), 4)}, ["Flat top + rising lows"]))
    patterns.append(PatternDetection("descending_triangle", desc_tri, 0.7 if desc_tri else 0.0, {"bottom": round(float(nearest_sup), 4)}, ["Flat bottom + falling highs"]))

    # 8. Double Top & Double Bottom
    dbl_tol = float(pc.get("double_pattern_tolerance_pct", 0.03))
    dt_det = False
    db_det = False
    dt_levels: dict[str, float] = {}
    db_levels: dict[str, float] = {}
    if len(p_highs) >= 2:
        (i1, h1), (i2, h2) = p_highs[-2], p_highs[-1]
        if (i2 - i1) >= 8 and abs(h1 - h2) / max((h1 + h2) / 2, 1e-9) <= dbl_tol:
            neckline = float(np.min(low[i1 : i2 + 1]))
            if last_close < (h1 + h2) / 2 * 0.99:
                dt_det = True
                dt_levels = {"peak": round((h1 + h2) / 2, 4), "neckline": round(neckline, 4)}
    if len(p_lows) >= 2:
        (i1, l1), (i2, l2) = p_lows[-2], p_lows[-1]
        if (i2 - i1) >= 8 and abs(l1 - l2) / max((l1 + l2) / 2, 1e-9) <= dbl_tol:
            neckline = float(np.max(high[i1 : i2 + 1]))
            if last_close > (l1 + l2) / 2 * 1.01:
                db_det = True
                db_levels = {"trough": round((l1 + l2) / 2, 4), "neckline": round(neckline, 4)}
    patterns.append(PatternDetection("double_top", dt_det, 0.68 if dt_det else 0.0, dt_levels, ["Two highs within 3%"]))
    patterns.append(PatternDetection("double_bottom", db_det, 0.68 if db_det else 0.0, db_levels, ["Two lows within 3%"]))

    return {
        "structure": structure,
        "support_levels": sup_clusters[:5],
        "resistance_levels": res_clusters[:5],
        "nearest_support": round(float(nearest_sup), 4),
        "nearest_resistance": round(float(nearest_res), 4),
        "upper_trendline": upper_tl,
        "lower_trendline": lower_tl,
        "patterns": patterns,
        "detected_pattern_names": [p.name for p in patterns if p.detected],
        "price_volume_divergence": div,
    }


def analyze_multi_timeframe(frames: dict[str, pd.DataFrame], limitations: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """Compare trend alignment across 1W, 1D (primary), 4H, and 1H timeframes."""
    summaries: dict[str, dict[str, Any]] = {}
    bullish_votes = 0
    bearish_votes = 0
    total_votes = 0

    for tf in ("1W", "1D", "4H", "1H"):
        raw = frames.get(tf)
        if raw is None or len(raw) < 30:
            summaries[tf] = {"available": False, "trend": "Unavailable", "bars": 0 if raw is None else len(raw)}
            continue
        ind = compute_all_indicators(raw)
        ema_info = analyze_ema_conditions(ind)
        last = ind.iloc[-1]
        rsi = float(last["rsi_14"]) if pd.notna(last["rsi_14"]) else 50.0
        macd_h = float(last["macd_hist"]) if pd.notna(last["macd_hist"]) else 0.0

        score = 0
        if ema_info["alignment"] == "bullish_aligned":
            score += 2
        elif ema_info["alignment"] == "bearish_aligned":
            score -= 2
        elif ema_info["price_above_ema20"] and ema_info["price_above_ema50"]:
            score += 1
        elif not ema_info["price_above_ema20"] and not ema_info["price_above_ema50"]:
            score -= 1
        if macd_h > 0:
            score += 1
        elif macd_h < 0:
            score -= 1

        if score >= 2:
            trend = "Bullish"
            bullish_votes += 1
        elif score <= -2:
            trend = "Bearish"
            bearish_votes += 1
        else:
            trend = "Neutral"
        total_votes += 1

        summaries[tf] = {
            "available": True,
            "bars": len(raw),
            "trend": trend,
            "ema_alignment": ema_info["alignment"],
            "rsi_14": round(rsi, 2),
            "macd_hist": round(macd_h, 4),
            "limitations": (limitations or {}).get(tf, []),
        }

    primary_trend = summaries.get("1D", {}).get("trend", "Unavailable")
    if total_votes == 0:
        confluence = "No data"
    elif bullish_votes == total_votes:
        confluence = "Strong Bullish Confluence"
    elif bearish_votes == total_votes:
        confluence = "Strong Bearish Confluence"
    elif bullish_votes > bearish_votes and primary_trend == "Bullish":
        confluence = "Supportive (Majority Bullish)"
    elif bearish_votes > bullish_votes and primary_trend == "Bearish":
        confluence = "Supportive (Majority Bearish)"
    else:
        confluence = "Mixed / Contradictory"

    return {
        "primary_timeframe": "1D",
        "primary_trend": primary_trend,
        "confluence": confluence,
        "bullish_count": bullish_votes,
        "bearish_count": bearish_votes,
        "available_count": total_votes,
        "timeframes": summaries,
    }


# ---------------------------------------------------------------------------
# Data Trader additions: Fair Value Gaps, Divergences, Candlestick Patterns & Heikin Ashi
# All detectors are strictly deterministic and backward-looking (non-repainting).
# ---------------------------------------------------------------------------

def detect_fair_value_gaps(
    ind_df: pd.DataFrame,
    lookback: int = 120,
    min_gap_pct: float = 0.0025,
    max_zones: int = 6,
) -> list[dict[str, Any]]:
    """Detect 3-candle Fair Value Gaps (FVG) and classify fill status.

    - Bullish FVG: Low[i+1] > High[i-1] (gap bottom = High[i-1], top = Low[i+1])
    - Bearish FVG: High[i+1] < Low[i-1] (gap bottom = High[i+1], top = Low[i-1])
    """
    if ind_df.empty or len(ind_df) < 5:
        return []
    n = len(ind_df)
    highs = ind_df["High"].to_numpy(dtype=float)
    lows = ind_df["Low"].to_numpy(dtype=float)
    closes = ind_df["Close"].to_numpy(dtype=float)
    idx_labels = [
        x.strftime("%Y-%m-%d %H:%M") if hasattr(x, "hour") and (x.hour or x.minute) else str(x)[:10]
        for x in ind_df.index
    ]

    start = max(1, n - lookback)
    zones: list[dict[str, Any]] = []
    for i in range(start, n - 1):
        c_mid = closes[i]
        if not np.isfinite(c_mid) or c_mid <= 0:
            continue
        bull_gap = lows[i + 1] - highs[i - 1]
        bear_gap = lows[i - 1] - highs[i + 1]

        if bull_gap > 0 and (bull_gap / c_mid) >= min_gap_pct:
            bottom, top = float(highs[i - 1]), float(lows[i + 1])
            status = "unfilled"
            for j in range(i + 2, n):
                if lows[j] <= bottom:
                    status = "mitigated"
                    break
                if lows[j] < top:
                    status = "partially_filled"
            zones.append({
                "kind": "bullish",
                "idx": int(i),
                "date": idx_labels[i],
                "bottom": round(bottom, 2),
                "top": round(top, 2),
                "gap_pct": round(float(bull_gap / c_mid * 100.0), 2),
                "status": status,
            })
        elif bear_gap > 0 and (bear_gap / c_mid) >= min_gap_pct:
            bottom, top = float(highs[i + 1]), float(lows[i - 1])
            status = "unfilled"
            for j in range(i + 2, n):
                if highs[j] >= top:
                    status = "mitigated"
                    break
                if highs[j] > bottom:
                    status = "partially_filled"
            zones.append({
                "kind": "bearish",
                "idx": int(i),
                "date": idx_labels[i],
                "bottom": round(bottom, 2),
                "top": round(top, 2),
                "gap_pct": round(float(bear_gap / c_mid * 100.0), 2),
                "status": status,
            })

    # Prioritize active (unfilled / partially_filled) gaps, then most recent
    zones.sort(key=lambda z: (0 if z["status"] == "unfilled" else (1 if z["status"] == "partially_filled" else 2), -z["idx"]))
    return sorted(zones[:max_zones], key=lambda z: z["idx"])


def detect_divergences(
    ind_df: pd.DataFrame,
    lookback: int = 90,
    pivot_lb: int = 3,
    max_signals: int = 4,
) -> list[dict[str, Any]]:
    """Detect non-repainting RSI(14) and MACD-hist swing divergences."""
    if ind_df.empty or len(ind_df) < max(20, pivot_lb * 4):
        return []
    n = len(ind_df)
    highs = ind_df["High"].to_numpy(dtype=float)
    lows = ind_df["Low"].to_numpy(dtype=float)
    rsi = ind_df["rsi_14"].to_numpy(dtype=float) if "rsi_14" in ind_df.columns else compute_rsi(ind_df["Close"].astype(float), 14).to_numpy(dtype=float)
    macd_h = ind_df["macd_hist"].to_numpy(dtype=float) if "macd_hist" in ind_df.columns else np.full(n, np.nan)
    idx_labels = [
        x.strftime("%Y-%m-%d %H:%M") if hasattr(x, "hour") and (x.hour or x.minute) else str(x)[:10]
        for x in ind_df.index
    ]

    p_highs: list[int] = []
    p_lows: list[int] = []
    start = max(pivot_lb, n - lookback)
    for i in range(start, n - pivot_lb):
        wh = highs[i - pivot_lb : i + pivot_lb + 1]
        wl = lows[i - pivot_lb : i + pivot_lb + 1]
        if np.isfinite(highs[i]) and highs[i] == np.max(wh) and np.sum(wh == highs[i]) == 1:
            p_highs.append(i)
        if np.isfinite(lows[i]) and lows[i] == np.min(wl) and np.sum(wl == lows[i]) == 1:
            p_lows.append(i)

    signals: list[dict[str, Any]] = []
    # Bullish divergences on consecutive swing lows
    for k in range(1, len(p_lows)):
        i1, i2 = p_lows[k - 1], p_lows[k]
        if i2 - i1 < 4:
            continue
        p1, p2 = float(lows[i1]), float(lows[i2])
        if p2 < p1 * 0.997:
            if np.isfinite(rsi[i1]) and np.isfinite(rsi[i2]) and rsi[i2] > rsi[i1] + 1.5:
                signals.append({
                    "kind": "bullish",
                    "indicator": "rsi",
                    "idx1": int(i1),
                    "idx2": int(i2),
                    "date1": idx_labels[i1],
                    "date2": idx_labels[i2],
                    "price1": round(p1, 2),
                    "price2": round(p2, 2),
                    "osc1": round(float(rsi[i1]), 1),
                    "osc2": round(float(rsi[i2]), 1),
                    "summary": f"Price lower low (${p1:.2f} → ${p2:.2f}) while RSI(14) rose ({rsi[i1]:.1f} → {rsi[i2]:.1f})",
                })
            elif np.isfinite(macd_h[i1]) and np.isfinite(macd_h[i2]) and macd_h[i1] < 0 and macd_h[i2] > macd_h[i1]:
                signals.append({
                    "kind": "bullish",
                    "indicator": "macd",
                    "idx1": int(i1),
                    "idx2": int(i2),
                    "date1": idx_labels[i1],
                    "date2": idx_labels[i2],
                    "price1": round(p1, 2),
                    "price2": round(p2, 2),
                    "osc1": round(float(macd_h[i1]), 3),
                    "osc2": round(float(macd_h[i2]), 3),
                    "summary": f"Price lower low (${p1:.2f} → ${p2:.2f}) while MACD histogram improved ({macd_h[i1]:.3f} → {macd_h[i2]:.3f})",
                })

    # Bearish divergences on consecutive swing highs
    for k in range(1, len(p_highs)):
        i1, i2 = p_highs[k - 1], p_highs[k]
        if i2 - i1 < 4:
            continue
        p1, p2 = float(highs[i1]), float(highs[i2])
        if p2 > p1 * 1.003:
            if np.isfinite(rsi[i1]) and np.isfinite(rsi[i2]) and rsi[i2] < rsi[i1] - 1.5:
                signals.append({
                    "kind": "bearish",
                    "indicator": "rsi",
                    "idx1": int(i1),
                    "idx2": int(i2),
                    "date1": idx_labels[i1],
                    "date2": idx_labels[i2],
                    "price1": round(p1, 2),
                    "price2": round(p2, 2),
                    "osc1": round(float(rsi[i1]), 1),
                    "osc2": round(float(rsi[i2]), 1),
                    "summary": f"Price higher high (${p1:.2f} → ${p2:.2f}) while RSI(14) fell ({rsi[i1]:.1f} → {rsi[i2]:.1f})",
                })
            elif np.isfinite(macd_h[i1]) and np.isfinite(macd_h[i2]) and macd_h[i1] > 0 and macd_h[i2] < macd_h[i1]:
                signals.append({
                    "kind": "bearish",
                    "indicator": "macd",
                    "idx1": int(i1),
                    "idx2": int(i2),
                    "date1": idx_labels[i1],
                    "date2": idx_labels[i2],
                    "price1": round(p1, 2),
                    "price2": round(p2, 2),
                    "osc1": round(float(macd_h[i1]), 3),
                    "osc2": round(float(macd_h[i2]), 3),
                    "summary": f"Price higher high (${p1:.2f} → ${p2:.2f}) while MACD histogram weakened ({macd_h[i1]:.3f} → {macd_h[i2]:.3f})",
                })

    signals.sort(key=lambda s: -s["idx2"])
    return sorted(signals[:max_signals], key=lambda s: s["idx2"])


def detect_candlestick_patterns(
    ind_df: pd.DataFrame,
    lookback: int = 40,
    max_signals: int = 6,
) -> list[dict[str, Any]]:
    """Rule-based candlestick patterns: Engulfing, Hammer, Shooting Star, Inside Bar."""
    if ind_df.empty or len(ind_df) < 12:
        return []
    n = len(ind_df)
    opens = ind_df["Open"].to_numpy(dtype=float)
    highs = ind_df["High"].to_numpy(dtype=float)
    lows = ind_df["Low"].to_numpy(dtype=float)
    closes = ind_df["Close"].to_numpy(dtype=float)
    atr = ind_df["atr_14"].to_numpy(dtype=float) if "atr_14" in ind_df.columns else np.full(n, np.nan)
    idx_labels = [
        x.strftime("%Y-%m-%d %H:%M") if hasattr(x, "hour") and (x.hour or x.minute) else str(x)[:10]
        for x in ind_df.index
    ]

    signals: list[dict[str, Any]] = []
    start = max(10, n - lookback)
    for i in range(start, n):
        o, h, l, c = opens[i], highs[i], lows[i], closes[i]
        po, ph, pl, pc = opens[i - 1], highs[i - 1], lows[i - 1], closes[i - 1]
        if not all(np.isfinite([o, h, l, c, po, ph, pl, pc])):
            continue
        rng = h - l
        if rng <= 0:
            continue
        body = abs(c - o)
        prev_body = abs(pc - po)
        upper_wick = h - max(o, c)
        lower_wick = min(o, c) - l
        atr_i = atr[i] if np.isfinite(atr[i]) and atr[i] > 0 else rng
        win_lo = float(np.min(lows[i - 10 : i + 1]))
        win_hi = float(np.max(highs[i - 10 : i + 1]))
        win_span = max(win_hi - win_lo, 1e-6)
        pos_in_range = (c - win_lo) / win_span

        # 1. Bullish / Bearish Engulfing
        if pc < po and c > o and o <= pc and c >= po and body >= 0.45 * atr_i and body > prev_body:
            signals.append({
                "name": "Bullish Engulfing",
                "bias": "bullish",
                "idx": int(i),
                "date": idx_labels[i],
                "price": round(float(l), 2),
                "description": "Bullish candle body engulfed prior red candle.",
            })
        elif pc > po and c < o and o >= pc and c <= po and body >= 0.45 * atr_i and body > prev_body:
            signals.append({
                "name": "Bearish Engulfing",
                "bias": "bearish",
                "idx": int(i),
                "date": idx_labels[i],
                "price": round(float(h), 2),
                "description": "Bearish candle body engulfed prior green candle.",
            })
        # 2. Hammer (bullish pin bar near lower 40% of 10-bar range)
        elif body > 0 and lower_wick >= 2.0 * body and upper_wick <= 0.4 * body and rng >= 0.6 * atr_i and pos_in_range <= 0.45:
            signals.append({
                "name": "Hammer",
                "bias": "bullish",
                "idx": int(i),
                "date": idx_labels[i],
                "price": round(float(l), 2),
                "description": "Long lower rejection wick near recent lows.",
            })
        # 3. Shooting Star (bearish pin bar near upper 40% of 10-bar range)
        elif body > 0 and upper_wick >= 2.0 * body and lower_wick <= 0.4 * body and rng >= 0.6 * atr_i and pos_in_range >= 0.55:
            signals.append({
                "name": "Shooting Star",
                "bias": "bearish",
                "idx": int(i),
                "date": idx_labels[i],
                "price": round(float(h), 2),
                "description": "Long upper rejection wick near recent highs.",
            })
        # 4. Inside Bar (volatility contraction after >= 0.7x ATR bar)
        elif h <= ph and l >= pl and (ph - pl) >= 0.7 * atr_i:
            signals.append({
                "name": "Inside Bar",
                "bias": "neutral",
                "idx": int(i),
                "date": idx_labels[i],
                "price": round(float(h), 2),
                "description": "Contained inside prior bar's high/low range (compression).",
            })

    return signals[-max_signals:]


def compute_heikin_ashi(df: pd.DataFrame) -> pd.DataFrame:
    """Compute standard Heikin Ashi OHLC dataframe while preserving index & Volume."""
    if df.empty:
        return df.copy()
    o = df["Open"].to_numpy(dtype=float)
    h = df["High"].to_numpy(dtype=float)
    l = df["Low"].to_numpy(dtype=float)
    c = df["Close"].to_numpy(dtype=float)
    ha_close = (o + h + l + c) / 4.0
    ha_open = np.empty_like(ha_close)
    ha_open[0] = (o[0] + c[0]) / 2.0
    for i in range(1, len(df)):
        ha_open[i] = (ha_open[i - 1] + ha_close[i - 1]) / 2.0
    ha_high = np.maximum.reduce([h, ha_open, ha_close])
    ha_low = np.minimum.reduce([l, ha_open, ha_close])
    out = df.copy()
    out["Open"] = ha_open
    out["High"] = ha_high
    out["Low"] = ha_low
    out["Close"] = ha_close
    return out
