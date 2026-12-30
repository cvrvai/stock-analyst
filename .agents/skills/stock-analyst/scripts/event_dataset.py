"""Historical Rally Event Dataset builder, purged chronological splits, and hypothesis tests."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from common import get_logger
from prebreakout_features import ALL_MODEL_FEATURES, CORE_12_FEATURES, compute_prebreakout_features

logger = get_logger("stock_analyst.event_dataset")

DEFAULT_HORIZONS = (5, 10, 20, 40, 60)
DEFAULT_THRESHOLDS = (0.05, 0.10, 0.15, 0.20)


def _compute_forward_labels(
    df: pd.DataFrame,
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
    thresholds: tuple[float, ...] = DEFAULT_THRESHOLDS,
    stop_pct: float = -0.08,
) -> pd.DataFrame:
    """Attach strictly causal forward labels (entry at Open[t+1] — zero look-ahead!)."""
    n = len(df)
    opens = df["Open"].to_numpy(dtype=float)
    highs = df["High"].to_numpy(dtype=float)
    lows = df["Low"].to_numpy(dtype=float)
    closes = df["Close"].to_numpy(dtype=float)

    labels = pd.DataFrame(index=df.index)
    for h in horizons:
        fwd_ret = np.full(n, np.nan, dtype=float)
        fwd_mfe = np.full(n, np.nan, dtype=float)
        fwd_mae = np.full(n, np.nan, dtype=float)
        hit_pos_before_stop = {t: np.full(n, np.nan, dtype=float) for t in thresholds}

        for i in range(n - h - 1):
            entry = opens[i + 1]
            if entry <= 0 or np.isnan(entry):
                continue
            end_i = i + 1 + h
            win_h = highs[i + 1 : end_i]
            win_l = lows[i + 1 : end_i]
            fwd_ret[i] = closes[i + h] / entry - 1.0
            fwd_mfe[i] = np.max(win_h) / entry - 1.0
            fwd_mae[i] = np.min(win_l) / entry - 1.0

            stop_px = entry * (1.0 + stop_pct)
            stop_hits = np.where(win_l <= stop_px)[0]
            first_stop = int(stop_hits[0]) if len(stop_hits) else 999999
            for thr in thresholds:
                tgt_px = entry * (1.0 + thr)
                tgt_hits = np.where(win_h >= tgt_px)[0]
                first_tgt = int(tgt_hits[0]) if len(tgt_hits) else 999999
                # Clean breakout: hit +thr BEFORE breaching stop
                hit_pos_before_stop[thr][i] = 1.0 if (first_tgt < first_stop) else 0.0

        labels[f"fwd_ret_{h}d"] = fwd_ret
        labels[f"fwd_mfe_{h}d"] = fwd_mfe
        labels[f"fwd_mae_{h}d"] = fwd_mae
        for thr in thresholds:
            t_tag = int(round(thr * 100))
            labels[f"y_realized_{h}d_{t_tag}"] = np.where(
                np.isnan(fwd_ret), np.nan, (fwd_ret >= thr).astype(float)
            )
            labels[f"y_clean_{h}d_{t_tag}"] = hit_pos_before_stop[thr]

    return labels


def _compute_stock_analyst_v1_proxy(feats: pd.DataFrame) -> pd.Series:
    """Strictly causal technical-score proxy matching Stock Analyst v1.0 logic for A/B comparison."""
    score = pd.Series(40.0, index=feats.index)
    score += np.where(feats["ema_alignment_code"] == 1.0, 22.0, np.where(feats["dist_ema200_pct"] > 0, 8.0, 0.0))
    score += np.where(feats["pct_from_20d_high"] >= -2.0, 14.0, 0.0)
    score += np.where(feats["rvol_20"] >= 1.15, 10.0, 0.0)
    score += np.where(feats["macd_hist_pct"] > 0, 8.0, 0.0)
    score += np.where(feats["rsi_14"].between(48.0, 72.0), 6.0, 0.0)
    # Anti-FOMO penalty (> 2.2 ATR approx dist_ema20_pct > 6%)
    score -= np.where(feats["dist_ema20_pct"] > 6.5, 12.0, 0.0)
    return score.clip(0.0, 100.0)


def _compute_article_12_heuristic_score(feats: pd.DataFrame) -> pd.Series:
    """Test Mit Desai's 12-feature hypothesis bundle as a simple transparent rule count (0..12)."""
    s = pd.Series(0.0, index=feats.index)
    s += (feats["pos_52w_range"] >= 0.70).astype(float)
    s += (feats["range_10d_vs_52w"] <= 0.25).astype(float)
    s += (feats["higher_lows_freq_20d"] >= 0.45).astype(float)
    s += (feats["ema_alignment_code"] >= 1.0).astype(float)
    s += (feats["rsi_14"].between(45.0, 68.0)).astype(float)
    s += (feats["rsi_avg_20d"].between(45.0, 65.0)).astype(float)
    s += (feats["rsi_slope_5d"] > 0.0).astype(float)
    s += (feats["vol_contraction_10_50"] <= 0.90).astype(float)
    s += (feats["up_down_vol_ratio_20d"] >= 1.05).astype(float)
    s += (feats["obv_slope_20d"] > 0.0).astype(float)
    s += (feats["pct_from_52w_high"] >= -15.0).astype(float)
    s += (feats["mom_60d"] > 0.0).astype(float)
    return s


def build_macro_panel(vix_df: pd.DataFrame | None, fred_map: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Merge VIX and public FRED macro series into one strictly causal daily DataFrame."""
    pieces: list[pd.Series] = []
    if vix_df is not None and not vix_df.empty:
        vx = vix_df.copy()
        idx = pd.to_datetime(vx.index)
        if idx.tz is not None:
            idx = idx.tz_convert("America/New_York").tz_localize(None)
        vx.index = idx.normalize()
        vx_c = vx["Close"].astype(float).rename("vix_level")
        pieces.append(vx_c)
        pieces.append((vx_c.pct_change(20) * 100.0).rename("vix_slope_20d"))

    for col_name, df_f in fred_map.items():
        if df_f is None or df_f.empty:
            continue
        tmp = df_f.copy()
        tmp["date"] = pd.to_datetime(tmp["date"]).dt.normalize()
        s = tmp.drop_duplicates("date", keep="last").set_index("date")["value"].astype(float).rename(col_name)
        pieces.append(s)

    if not pieces:
        return pd.DataFrame()
    panel = pd.concat(pieces, axis=1).sort_index().ffill()
    return panel


def build_historical_event_dataset(
    price_map: dict[str, pd.DataFrame],
    sector_map: dict[str, str],
    spy_df: pd.DataFrame | None = None,
    sector_etf_map: dict[str, pd.DataFrame] | None = None,
    macro_panel: pd.DataFrame | None = None,
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
    thresholds: tuple[float, ...] = DEFAULT_THRESHOLDS,
    sample_stride: int = 5,
    stop_pct: float = -0.08,
) -> pd.DataFrame:
    """Build pooled multi-sector historical research panel containing events & negative controls."""
    frames: list[pd.DataFrame] = []
    for ticker, raw_df in price_map.items():
        if raw_df is None or len(raw_df) < 280:
            continue
        sec_name = sector_map.get(ticker, "Unknown")
        sec_etf = (sector_etf_map or {}).get(sec_name)
        feats = compute_prebreakout_features(
            raw_df, spy_df=spy_df, sector_etf_df=sec_etf, macro_panel=macro_panel
        )
        labels = _compute_forward_labels(feats, horizons=horizons, thresholds=thresholds, stop_pct=stop_pct)
        merged = pd.concat([feats, labels], axis=1)
        merged["v1_score_proxy"] = _compute_stock_analyst_v1_proxy(feats)
        merged["article_12_score"] = _compute_article_12_heuristic_score(feats)
        merged["ticker"] = ticker
        merged["sector"] = sec_name
        merged["date"] = merged.index

        # Drop warmup rows before EMA 200 / 52w range stabilizes
        merged = merged.iloc[252:].copy()
        if sample_stride > 1:
            merged = merged.iloc[::sample_stride].copy()

        # Tag negative-control archetype for 20D / +10% diagnostics
        if "fwd_ret_20d" in merged.columns:
            neg_type = pd.Series("positive_or_other", index=merged.index, dtype=object)
            neg_mask = merged["fwd_ret_20d"] < 0.10
            neg_type = neg_type.mask(neg_mask & (merged["lifecycle_stage"] == "failed_breakout"), "failed_breakout")
            neg_type = neg_type.mask(neg_mask & (merged["fwd_ret_20d"].between(-0.04, 0.04)), "sideways_coil")
            neg_type = neg_type.mask(neg_mask & (merged["fwd_ret_20d"] < -0.04), "declining_stock")
            # Hard negative: looked strongly pre-breakout (article score >= 8) yet did NOT rally 10%!
            neg_type = neg_type.mask(neg_mask & (merged["article_12_score"] >= 8), "hard_negative_did_not_rally")
            merged["control_archetype"] = neg_type

        frames.append(merged.reset_index(drop=True))

    if not frames:
        return pd.DataFrame()
    panel = pd.concat(frames, ignore_index=True)
    panel["date"] = pd.to_datetime(panel["date"])
    panel = panel.sort_values(["date", "ticker"]).reset_index(drop=True)
    logger.info(
        "Built historical event dataset: %d rows across %d tickers (%s -> %s)",
        len(panel),
        panel["ticker"].nunique(),
        panel["date"].min().date(),
        panel["date"].max().date(),
    )
    return panel


def purged_chronological_splits(
    panel_df: pd.DataFrame,
    horizon_days: int,
    train_frac: float = 0.60,
    val_frac: float = 0.20,
    purge_gap_trading_days: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Chronological Train / Val / Untouched Test split with explicit purge gap >= horizon_days.

    Prevents overlapping forward-return labels from leaking across split boundaries.
    """
    uniq_dates = sorted(panel_df["date"].dropna().unique())
    if len(uniq_dates) < 10:
        raise ValueError("Insufficient distinct dates for purged chronological splits.")
    n_d = len(uniq_dates)
    t_end_idx = int(n_d * train_frac)
    v_end_idx = int(n_d * (train_frac + val_frac))

    train_cut_date = pd.Timestamp(uniq_dates[t_end_idx])
    val_cut_date = pd.Timestamp(uniq_dates[v_end_idx])

    gap_days = max(int(purge_gap_trading_days or horizon_days), int(horizon_days))
    # Convert trading days to calendar buffer (~1.5x weekends/holidays)
    cal_gap = pd.Timedelta(days=int(np.ceil(gap_days * 1.55)) + 2)

    train_df = panel_df[panel_df["date"] <= (train_cut_date - cal_gap)].copy()
    val_df = panel_df[(panel_df["date"] > train_cut_date) & (panel_df["date"] <= (val_cut_date - cal_gap))].copy()
    test_df = panel_df[panel_df["date"] > val_cut_date].copy()
    return train_df, val_df, test_df


def compute_rally_matrix(
    panel_df: pd.DataFrame,
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
    thresholds: tuple[float, ...] = DEFAULT_THRESHOLDS,
) -> list[dict[str, Any]]:
    """Compute base-rate event frequency and lifecycle-stage hit rates across all (h, tau)."""
    rows: list[dict[str, Any]] = []
    for h in horizons:
        for thr in thresholds:
            t_tag = int(round(thr * 100))
            col_r = f"y_realized_{h}d_{t_tag}"
            col_c = f"y_clean_{h}d_{t_tag}"
            sub = panel_df.dropna(subset=[col_r])
            if sub.empty:
                continue
            prep = sub[sub["lifecycle_stage"] == "pre_breakout_preparation"]
            conf = sub[sub["lifecycle_stage"] == "confirmed_breakout"]
            base = sub[sub["lifecycle_stage"] == "base_building"]
            fail = sub[sub["lifecycle_stage"] == "failed_breakout"]
            rows.append(
                {
                    "horizon_days": h,
                    "threshold_pct": t_tag,
                    "n_samples": len(sub),
                    "realized_base_rate_pct": round(float(sub[col_r].mean() * 100.0), 2),
                    "clean_base_rate_pct": round(float(sub[col_c].dropna().mean() * 100.0), 2),
                    "prep_stage_n": len(prep),
                    "prep_stage_hit_pct": round(float(prep[col_r].mean() * 100.0), 2) if len(prep) else None,
                    "confirmed_stage_n": len(conf),
                    "confirmed_stage_hit_pct": round(float(conf[col_r].mean() * 100.0), 2) if len(conf) else None,
                    "base_stage_n": len(base),
                    "base_stage_hit_pct": round(float(base[col_r].mean() * 100.0), 2) if len(base) else None,
                    "failed_stage_n": len(fail),
                    "failed_stage_hit_pct": round(float(fail[col_r].mean() * 100.0), 2) if len(fail) else None,
                }
            )
    return rows


def summarize_rally_characteristics(
    panel_df: pd.DataFrame,
    horizon: int = 20,
    threshold: float = 0.10,
) -> list[dict[str, Any]]:
    """Compare feature medians of Rally Events vs Non-Rally Controls & Hard Negatives (Mann-Whitney U)."""
    t_tag = int(round(threshold * 100))
    y_col = f"y_realized_{horizon}d_{t_tag}"
    sub = panel_df.dropna(subset=[y_col]).copy()
    pos = sub[sub[y_col] == 1.0]
    neg = sub[sub[y_col] == 0.0]
    hard_neg = sub[sub.get("control_archetype", pd.Series("", index=sub.index)) == "hard_negative_did_not_rally"]

    out: list[dict[str, Any]] = []
    for f in ALL_MODEL_FEATURES:
        if f not in sub.columns:
            continue
        pv = pos[f].dropna()
        nv = neg[f].dropna()
        hn = hard_neg[f].dropna()
        if len(pv) < 20 or len(nv) < 20:
            continue
        try:
            _, pval = stats.mannwhitneyu(pv, nv, alternative="two-sided")
        except Exception:
            pval = np.nan
        # Standardized mean difference (effect size)
        pooled_sd = float(np.sqrt(0.5 * (pv.var() + nv.var())))
        cohen_d = (float(pv.mean()) - float(nv.mean())) / pooled_sd if pooled_sd > 1e-12 else 0.0
        out.append(
            {
                "feature": f,
                "is_core_12": f in CORE_12_FEATURES,
                "rally_median": round(float(pv.median()), 4),
                "non_rally_median": round(float(nv.median()), 4),
                "hard_neg_median": round(float(hn.median()), 4) if len(hn) >= 10 else None,
                "cohen_d": round(cohen_d, 4),
                "mannwhitney_p": round(float(pval), 6) if pd.notna(pval) else None,
            }
        )
    out.sort(key=lambda r: abs(r["cohen_d"]), reverse=True)
    return out
