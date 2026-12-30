"""Causal Pre-Breakout Feature Engineering & 5-Stage Lifecycle Classifier.

Implements:
- All 12 core hypotheses from Mit Desai's article (treated as testable features, NOT hardcoded rules)
- Expanded strictly point-in-time features (ATR contraction, BBW squeeze, VCP tightness,
  RS vs SPY & sector ETF, liquidity, FRED macro, optional filed-date SEC XBRL)
- Standardized EMAs ONLY: EMA 20 (#F0B90B), EMA 50 (#E83EAB), EMA 200 (#B084F5)
- 5 distinct Breakout Lifecycle Stages (volume contraction in preparation; volume expansion
  reserved strictly for Breakout Confirmation)

STRICTLY CAUSAL: Every value at row `t` depends ONLY on observations <= `t`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from common import load_yaml_config
from indicators import compute_all_indicators

CORE_12_FEATURES: list[str] = [
    "pos_52w_range",
    "range_10d_vs_52w",
    "higher_lows_freq_20d",
    "low_slope_20d",
    "ema_alignment_code",
    "ema_spread_pct",
    "dist_ema20_pct",
    "dist_ema50_pct",
    "dist_ema200_pct",
    "ema20_slope_5d",
    "ema50_slope_10d",
    "ema200_slope_20d",
    "rsi_14",
    "rsi_avg_20d",
    "rsi_slope_5d",
    "rsi_accel_5d",
    "vol_contraction_10_50",
    "vol_contraction_5_20",
    "up_down_vol_ratio_20d",
    "obv_slope_20d",
    "obv_slope_60d",
    "pct_from_20d_high",
    "pct_from_52w_high",
    "mom_60d",
]

EXPANDED_FEATURES: list[str] = [
    "atr_contraction_10_50",
    "bb_width",
    "bb_width_pctile_120",
    "vcp_tightness_ratio",
    "rvol_20",
    "adx_14",
    "macd_hist_pct",
    "rs_spy_20d",
    "rs_spy_60d",
    "rs_spy_slope_20d",
    "rs_sector_20d",
    "rs_sector_60d",
    "log_dollar_vol_20d",
    "vix_level",
    "vix_slope_20d",
    "dgs10_level",
    "yield_curve_10y2y",
    "dff_level",
]

ALL_MODEL_FEATURES: list[str] = CORE_12_FEATURES + EXPANDED_FEATURES

MACRO_FEATURES: list[str] = [
    "vix_level",
    "vix_slope_20d",
    "dgs10_level",
    "yield_curve_10y2y",
    "dff_level",
]

NO_MACRO_MODEL_FEATURES: list[str] = [f for f in ALL_MODEL_FEATURES if f not in MACRO_FEATURES]

LIFECYCLE_STAGES = (
    "base_building",
    "pre_breakout_preparation",
    "breakout_awaiting_confirmation",
    "confirmed_breakout",
    "failed_breakout",
    "other",
)


def _rolling_linreg_slope(series: pd.Series, window: int) -> pd.Series:
    """Vectorized causal OLS slope over a rolling window."""
    x = np.arange(window, dtype=float)
    x_c = x - x.mean()
    denom = float(np.sum(x_c ** 2))
    arr = series.to_numpy(dtype=float)
    out = np.full(len(arr), np.nan, dtype=float)
    if len(arr) < window:
        return pd.Series(out, index=series.index)
    # Sliding window view (strictly causal: window ending at i uses [i-window+1 .. i])
    wins = np.lib.stride_tricks.sliding_window_view(arr, window_shape=window)
    # Handle NaNs cleanly
    valid = ~np.isnan(wins).any(axis=1)
    if np.any(valid):
        slopes = (wins[valid] @ x_c) / denom
        out[window - 1 :][valid] = slopes
    return pd.Series(out, index=series.index)


def _normalize_date_index(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    idx = pd.to_datetime(out.index)
    if idx.tz is not None:
        idx = idx.tz_convert("America/New_York").tz_localize(None)
    out.index = idx.normalize()
    return out[~out.index.duplicated(keep="last")].sort_index()


def compute_prebreakout_features(
    df_1d: pd.DataFrame,
    spy_df: pd.DataFrame | None = None,
    sector_etf_df: pd.DataFrame | None = None,
    macro_panel: pd.DataFrame | None = None,
    sec_pit_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Compute all 12 core + expanded strictly causal pre-breakout features."""
    work = _normalize_date_index(df_1d)
    ind = compute_all_indicators(work)

    c = ind["Close"].astype(float)
    h = ind["High"].astype(float)
    l = ind["Low"].astype(float)
    o = ind["Open"].astype(float)
    v = ind["Volume"].astype(float)

    feats = pd.DataFrame(index=ind.index)
    feats["Open"] = o
    feats["High"] = h
    feats["Low"] = l
    feats["Close"] = c
    feats["Volume"] = v
    feats["ema_20"] = ind["ema_20"]
    feats["ema_50"] = ind["ema_50"]
    feats["ema_200"] = ind["ema_200"]
    feats["atr_14"] = ind["atr_14"]
    feats["obv"] = ind["obv"]

    # 1. Position within 52-week trading range
    h252 = h.rolling(252, min_periods=120).max()
    l252 = l.rolling(252, min_periods=120).min()
    rng_252 = (h252 - l252).replace(0.0, np.nan)
    feats["pos_52w_range"] = ((c - l252) / rng_252).clip(0.0, 1.0)

    # 2. Recent 10-day range relative to 52-week range
    h10 = h.rolling(10, min_periods=5).max()
    l10 = l.rolling(10, min_periods=5).min()
    feats["range_10d_vs_52w"] = ((h10 - l10) / rng_252).clip(0.0, 1.5)

    # 3. Frequency of higher lows over previous 20 trading days + normalized low slope
    hl_flag = (l > l.shift(1)).astype(float)
    feats["higher_lows_freq_20d"] = hl_flag.rolling(20, min_periods=10).mean()
    feats["low_slope_20d"] = _rolling_linreg_slope(l, 20) / c.replace(0.0, np.nan) * 100.0

    # 4. EMA 20/50/200 alignment, spread, distances, and slopes
    e20, e50, e200 = ind["ema_20"], ind["ema_50"], ind["ema_200"]
    align = pd.Series(0.0, index=ind.index)
    align = align.where(~((e20 > e50) & (e50 > e200)), 1.0)
    align = align.where(~((e20 < e50) & (e50 < e200)), -1.0)
    feats["ema_alignment_code"] = align
    ema_max = pd.concat([e20, e50, e200], axis=1).max(axis=1)
    ema_min = pd.concat([e20, e50, e200], axis=1).min(axis=1)
    feats["ema_spread_pct"] = (ema_max - ema_min) / c.replace(0.0, np.nan) * 100.0
    feats["dist_ema20_pct"] = (c - e20) / e20.replace(0.0, np.nan) * 100.0
    feats["dist_ema50_pct"] = (c - e50) / e50.replace(0.0, np.nan) * 100.0
    feats["dist_ema200_pct"] = (c - e200) / e200.replace(0.0, np.nan) * 100.0
    feats["ema20_slope_5d"] = (e20 / e20.shift(5) - 1.0) * 100.0
    feats["ema50_slope_10d"] = (e50 / e50.shift(10) - 1.0) * 100.0
    feats["ema200_slope_20d"] = (e200 / e200.shift(20) - 1.0) * 100.0

    # 5, 6, 7. RSI(14), 20d avg RSI, RSI slope & acceleration
    rsi = ind["rsi_14"]
    feats["rsi_14"] = rsi
    feats["rsi_avg_20d"] = rsi.rolling(20, min_periods=10).mean()
    rsi_slope = _rolling_linreg_slope(rsi, 5)
    feats["rsi_slope_5d"] = rsi_slope
    feats["rsi_accel_5d"] = rsi_slope - rsi_slope.shift(5)

    # 8. Volume contraction relative to historical average volume
    v5 = v.rolling(5, min_periods=3).mean()
    v10 = v.rolling(10, min_periods=5).mean()
    v20 = v.rolling(20, min_periods=10).mean()
    v50 = v.rolling(50, min_periods=20).mean()
    feats["vol_contraction_10_50"] = (v10 / v50.replace(0.0, np.nan)).clip(0.0, 5.0)
    feats["vol_contraction_5_20"] = (v5 / v20.replace(0.0, np.nan)).clip(0.0, 5.0)

    # 9. Up-day vs down-day trading volume ratio (20d)
    up_vol = v.where(c > o, 0.0).rolling(20, min_periods=10).sum()
    dn_vol = v.where(c <= o, 0.0).rolling(20, min_periods=10).sum()
    feats["up_down_vol_ratio_20d"] = (up_vol / dn_vol.replace(0.0, np.nan)).clip(0.0, 10.0)

    # 10. Medium-term (20d) & long-term (60d) OBV slope NORMALIZED by 20d avg volume
    avg_v_norm = v20.replace(0.0, np.nan)
    feats["obv_slope_20d"] = (_rolling_linreg_slope(ind["obv"], 20) / avg_v_norm).clip(-5.0, 5.0)
    feats["obv_slope_60d"] = (_rolling_linreg_slope(ind["obv"], 60) / avg_v_norm).clip(-5.0, 5.0)

    # 11. % distance from recent 20d high & 52w high
    h20 = h.rolling(20, min_periods=10).max()
    feats["pct_from_20d_high"] = (c / h20.replace(0.0, np.nan) - 1.0) * 100.0
    feats["pct_from_52w_high"] = (c / h252.replace(0.0, np.nan) - 1.0) * 100.0

    # 12. 60-day price momentum
    feats["mom_60d"] = (c / c.shift(60) - 1.0) * 100.0

    # Expanded causal volatility / momentum / volume features
    atr10 = ind["atr_14"].rolling(10, min_periods=5).mean()
    atr50 = ind["atr_14"].rolling(50, min_periods=20).mean()
    feats["atr_contraction_10_50"] = (atr10 / atr50.replace(0.0, np.nan)).clip(0.0, 5.0)
    feats["bb_width"] = ind["bb_width"]
    feats["bb_width_pctile_120"] = ind["bb_width"].rolling(120, min_periods=40).rank(pct=True)

    # VCP tightness ratio: recent 15d range / prior 45d range
    rng_15 = (h.rolling(15).max() - l.rolling(15).min()) / c.replace(0.0, np.nan)
    rng_45_prior = (h.shift(15).rolling(45).max() - l.shift(15).rolling(45).min()) / c.shift(15).replace(0.0, np.nan)
    feats["vcp_tightness_ratio"] = (rng_15 / rng_45_prior.replace(0.0, np.nan)).clip(0.0, 4.0)

    feats["rvol_20"] = ind["rvol_20"].clip(0.0, 15.0)
    feats["adx_14"] = ind["adx_14"]
    feats["macd_hist_pct"] = ind["macd_hist"] / c.replace(0.0, np.nan) * 100.0
    feats["log_dollar_vol_20d"] = np.log1p((c * v).rolling(20, min_periods=10).mean().clip(lower=0.0))

    # Relative strength vs SPY
    if spy_df is not None and not spy_df.empty:
        spy_c = _normalize_date_index(spy_df)["Close"].astype(float).reindex(feats.index).ffill()
        feats["rs_spy_20d"] = (c.pct_change(20) - spy_c.pct_change(20)) * 100.0
        feats["rs_spy_60d"] = (c.pct_change(60) - spy_c.pct_change(60)) * 100.0
        rs_line = c / spy_c.replace(0.0, np.nan)
        feats["rs_spy_slope_20d"] = _rolling_linreg_slope(rs_line, 20) / rs_line.replace(0.0, np.nan) * 100.0
    else:
        feats["rs_spy_20d"] = np.nan
        feats["rs_spy_60d"] = np.nan
        feats["rs_spy_slope_20d"] = np.nan

    # Relative strength vs sector ETF
    if sector_etf_df is not None and not sector_etf_df.empty:
        sec_c = _normalize_date_index(sector_etf_df)["Close"].astype(float).reindex(feats.index).ffill()
        feats["rs_sector_20d"] = (c.pct_change(20) - sec_c.pct_change(20)) * 100.0
        feats["rs_sector_60d"] = (c.pct_change(60) - sec_c.pct_change(60)) * 100.0
    else:
        feats["rs_sector_20d"] = np.nan
        feats["rs_sector_60d"] = np.nan

    # Causal Macro Regime Panel (VIX, DGS10, 10Y-2Y spread, Fed Funds)
    if macro_panel is not None and not macro_panel.empty:
        mp = _normalize_date_index(macro_panel).reindex(feats.index).ffill()
        for col in ("vix_level", "vix_slope_20d", "dgs10_level", "yield_curve_10y2y", "dff_level"):
            feats[col] = mp[col] if col in mp.columns else np.nan
    else:
        for col in ("vix_level", "vix_slope_20d", "dgs10_level", "yield_curve_10y2y", "dff_level"):
            feats[col] = np.nan

    # Optional strictly point-in-time SEC EDGAR XBRL filings (filed <= t via backward merge_asof)
    if sec_pit_df is not None and not sec_pit_df.empty:
        left = feats.reset_index().rename(columns={feats.index.name or "index": "_dt"})
        left["_dt"] = pd.to_datetime(left["_dt"])
        right = sec_pit_df.copy()
        right["filed"] = pd.to_datetime(right["filed"])
        merged = pd.merge_asof(
            left.sort_values("_dt"),
            right.sort_values("filed"),
            left_on="_dt",
            right_on="filed",
            direction="backward",
        ).set_index("_dt")
        feats["sec_rev_growth_pit"] = merged["sec_rev_growth_pit"].values
        feats["sec_op_margin_pit"] = merged["sec_op_margin_pit"].values
    else:
        feats["sec_rev_growth_pit"] = np.nan
        feats["sec_op_margin_pit"] = np.nan

    # Prior 20d high strictly BEFORE bar t (for breakout detection without leakage)
    feats["prior_20d_high"] = h.shift(1).rolling(20, min_periods=10).max()
    feats["lifecycle_stage"] = classify_lifecycle_stage_series(feats)
    return feats.replace([np.inf, -np.inf], np.nan)


def classify_lifecycle_stage_series(feats: pd.DataFrame, cfg: dict[str, Any] | None = None) -> pd.Series:
    """Differentiate the 5 breakout lifecycle stages WITHOUT requiring RVOL>=1.25 during prep."""
    if cfg is None:
        try:
            cfg = load_yaml_config("research_discovery.yaml").get("lifecycle_stages", {})
        except Exception:
            cfg = {}
    prep_pos = float(cfg.get("prep_min_pos_52w", 0.65))
    prep_rng = float(cfg.get("prep_max_range_10d_vs_52w", 0.28))
    prep_vol = float(cfg.get("prep_max_vol_contraction_10_50", 0.92))
    prep_hl = float(cfg.get("prep_min_higher_lows_20d", 0.45))
    conf_rvol = float(cfg.get("confirm_min_rvol_20", 1.25))

    c = feats["Close"]
    e50 = feats["ema_50"]
    e200 = feats["ema_200"]
    rvol = feats["rvol_20"].fillna(1.0)
    prior_h = feats["prior_20d_high"] if "prior_20d_high" in feats.columns else feats["High"].shift(1).rolling(20, min_periods=10).max()

    broke_above = c > prior_h
    broke_recently = broke_above.shift(1).rolling(3, min_periods=1).max().fillna(0).astype(bool)

    failed = (broke_recently & (c < prior_h)) | ((c < e50) & (rvol >= 1.35) & (feats["dist_ema50_pct"] < -1.5))
    confirmed = broke_above & (rvol >= conf_rvol)
    awaiting = broke_above & (rvol < conf_rvol)

    # Pre-breakout preparation: tight compression + DECLINING/QUIET volume + upper range (NO high RVOL needed!)
    prep = (
        (~broke_above)
        & (feats["pos_52w_range"] >= prep_pos)
        & ((feats["range_10d_vs_52w"] <= prep_rng) | (feats["bb_width_pctile_120"] <= 0.30))
        & (feats["vol_contraction_10_50"] <= prep_vol)
        & (feats["higher_lows_freq_20d"] >= prep_hl)
        & (c >= e50 * 0.98)
    )

    # Base building: stabilizing near/above EMA 200 with moderating volatility and non-negative OBV trend
    base = (
        (~broke_above)
        & (~prep)
        & (c >= e200 * 0.96)
        & (feats["pos_52w_range"].between(0.35, 0.78))
        & (feats["obv_slope_20d"] >= -0.05)
        & (feats["vol_contraction_10_50"] <= 1.05)
    )

    stage = pd.Series("other", index=feats.index, dtype=object)
    stage = stage.mask(base, "base_building")
    stage = stage.mask(prep, "pre_breakout_preparation")
    stage = stage.mask(awaiting, "breakout_awaiting_confirmation")
    stage = stage.mask(confirmed, "confirmed_breakout")
    stage = stage.mask(failed, "failed_breakout")
    return stage
