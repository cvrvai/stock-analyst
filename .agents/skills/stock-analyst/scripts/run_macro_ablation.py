"""Macro-Feature Ablation Study for Engine B (Pre-Breakout Event Classifier).

Tests whether Engine B's out-of-sample lift on the untouched chronological test set
comes from genuine cross-sectional stock-selection signal (Price/Volume/Technical/Sector)
or from 2022–2026 interest-rate / VIX macro regime shifts.

Compares 5 feature subsets × 4 calibrated models (+ baselines) on BOTH:
  - Primary target:   20D / +10% realized (purge gap >= 20 trading days)
  - Secondary target: 10D / +5%  realized (purge gap >= 10 trading days)

Feature subsets:
  - F1_core12_only:               CORE_12_FEATURES (24 cols)
  - F2_price_vol_rs_no_macro:     ALL_MODEL_FEATURES minus macro (37 cols; no sector breadth, no macro)
  - F3_price_vol_sector_no_macro: F2 + normalized sector breadth (41 cols; ZERO macro features)
  - F4_full_with_macro:           F3 + VIX & FRED macro features (46 cols; identical to R4 full model)
  - F5_macro_only_control:        VIX & FRED macro features ONLY (5 cols; regime-timing control)

STRICTLY READ-ONLY on data/stock_analyst.db and existing R1–R5 artifacts.
Does NOT modify production weights, promote models, or activate automations.
"""

from __future__ import annotations

import csv
import sys
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import ConstantInputWarning, spearmanr
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from breakout_classifier import _apply_calibrator, _compute_ece, _fit_best_calibrator
from common import (
    CACHE_DIR,
    REPORTS_DIR,
    ensure_runtime_dirs,
    get_logger,
    load_yaml_config,
    utc_now_iso,
)
from event_dataset import (
    build_historical_event_dataset,
    build_macro_panel,
    purged_chronological_splits,
)
from market_data import (
    FredMacroProvider,
    YFinanceMarketDataProvider,
    get_sector_etf_map,
    resolve_universe,
)
from prebreakout_features import ALL_MODEL_FEATURES, CORE_12_FEATURES
from sector_intelligence import (
    compute_sector_rotation_panel,
    enrich_panel_with_sector_features,
)
from storage import PredictionRepository

logger = get_logger("stock_analyst.macro_ablation")

MACRO_FEATURES: list[str] = [
    "vix_level",
    "vix_slope_20d",
    "dgs10_level",
    "yield_curve_10y2y",
    "dff_level",
]
SECTOR_BREADTH_FEATURES: list[str] = [
    "sector_pct_prebreakout",
    "sector_delta_prebreakout_4w",
    "sector_pct_above_ema50",
    "sector_pct_pos_obv",
]
NO_MACRO_BASE_FEATURES: list[str] = [f for f in ALL_MODEL_FEATURES if f not in MACRO_FEATURES]

FEATURE_SUBSETS: dict[str, list[str]] = {
    "F1_core12_only": list(CORE_12_FEATURES),
    "F2_price_vol_rs_no_macro": list(NO_MACRO_BASE_FEATURES),
    "F3_price_vol_sector_no_macro": list(NO_MACRO_BASE_FEATURES) + list(SECTOR_BREADTH_FEATURES),
    "F4_full_with_macro": list(ALL_MODEL_FEATURES) + list(SECTOR_BREADTH_FEATURES),
    "F5_macro_only_control": list(MACRO_FEATURES),
}


def _load_cached_ohlcv(md: YFinanceMarketDataProvider, ticker: str, period: str = "5y") -> pd.DataFrame | None:
    """Prefer exact cached Parquet snapshot on disk to avoid network drift & latency."""
    p = md._cache_path(ticker, "1D", period)
    if p.exists():
        try:
            df = pd.read_parquet(p)
            if not df.empty:
                return df
        except Exception:
            pass
    try:
        pkt = md.get_ohlcv(ticker, timeframe="1D", period=period)
        return pkt.df if not pkt.df.empty else None
    except Exception:
        return None


def _load_cached_fred(macro_prov: FredMacroProvider, series_id: str, limit: int = 1500) -> pd.DataFrame:
    p = CACHE_DIR / f"fred_{series_id}.parquet"
    if p.exists():
        try:
            df = pd.read_parquet(p)
            if not df.empty:
                return df.tail(limit).reset_index(drop=True)
        except Exception:
            pass
    return macro_prov.get_series(series_id, limit=limit)


def _compute_cross_sectional_metrics(
    test_dates: np.ndarray,
    scores: np.ndarray,
    y_true: np.ndarray,
    fwd_ret: np.ndarray,
    rt_cost: float = 0.003,
    top_k: int = 5,
) -> dict[str, Any]:
    """Compute within-date cross-sectional Rank IC, ROC-AUC, and Top-K vs universe excess return.

    Macro-only features are constant across stocks on any date t, so they MUST score
    ~0 / undefined on within-date Rank IC and ~0.50 on within-date ROC-AUC.
    """
    tmp = pd.DataFrame(
        {
            "date": pd.to_datetime(test_dates),
            "score": scores,
            "y": y_true,
            "ret": fwd_ret,
        }
    )

    ics: list[float] = []
    aucs: list[float] = []
    topk_hits: list[float] = []
    topk_net_rets: list[float] = []
    univ_net_rets: list[float] = []
    topk_excess_rets: list[float] = []
    tie_dates = 0
    total_dates = 0

    for _, grp in tmp.groupby("date"):
        total_dates += 1
        g = grp.dropna(subset=["ret"])
        if len(g) < 10:
            continue

        # Detect constant predictions on date t (expected for macro-only control)
        is_const = bool(g["score"].nunique() <= 1 or np.nanstd(g["score"].to_numpy(dtype=float)) < 1e-12)
        if is_const:
            tie_dates += 1
            # Deterministic random-tie expectation for Top-K? Instead compute universe mean for tie fairness.
            # Report explicit tie flag rather than letting pandas pick alphabetical tickers!
            topk_hits.append(float(g["y"].mean()))
            u_net = float(g["ret"].mean() - rt_cost)
            topk_net_rets.append(u_net)
            univ_net_rets.append(u_net)
            topk_excess_rets.append(0.0)
            continue

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConstantInputWarning)
            ic, _ = spearmanr(g["score"].to_numpy(dtype=float), g["ret"].to_numpy(dtype=float))
        if np.isfinite(ic):
            ics.append(float(ic))

        y_vals = g["y"].to_numpy(dtype=int)
        if len(np.unique(y_vals)) > 1:
            aucs.append(float(roc_auc_score(y_vals, g["score"].to_numpy(dtype=float))))

        sel = g.nlargest(min(top_k, len(g)), "score")
        sel_ret_gross = float(sel["ret"].mean())
        univ_ret_gross = float(g["ret"].mean())
        topk_hits.append(float(sel["y"].mean()))
        topk_net_rets.append(sel_ret_gross - rt_cost)
        univ_net_rets.append(univ_ret_gross - rt_cost)
        topk_excess_rets.append(sel_ret_gross - univ_ret_gross)

    mean_ic = float(np.mean(ics)) if ics else None
    std_ic = float(np.std(ics, ddof=1)) if len(ics) > 1 else None
    ic_ir = (mean_ic / std_ic) if (mean_ic is not None and std_ic is not None and std_ic > 1e-9) else None
    ic_tstat = (ic_ir * np.sqrt(len(ics))) if ic_ir is not None else None
    pct_pos_ic = float(np.mean([x > 0 for x in ics]) * 100.0) if ics else None

    return {
        "n_test_dates": total_dates,
        "n_const_pred_dates": tie_dates,
        "n_ic_dates": len(ics),
        "within_date_mean_rank_ic": round(mean_ic, 4) if mean_ic is not None else None,
        "within_date_ic_std": round(std_ic, 4) if std_ic is not None else None,
        "within_date_ic_ir": round(ic_ir, 4) if ic_ir is not None else None,
        "within_date_ic_naive_t": round(float(ic_tstat), 2) if ic_tstat is not None else None,
        "within_date_pct_pos_ic": round(pct_pos_ic, 1) if pct_pos_ic is not None else None,
        "n_auc_dates": len(aucs),
        "within_date_mean_roc_auc": round(float(np.mean(aucs)), 4) if aucs else None,
        f"top_{top_k}_precision_pct": round(float(np.mean(topk_hits) * 100.0), 1) if topk_hits else None,
        f"top_{top_k}_avg_net_ret_pct": round(float(np.mean(topk_net_rets) * 100.0), 2) if topk_net_rets else None,
        "univ_avg_net_ret_pct": round(float(np.mean(univ_net_rets) * 100.0), 2) if univ_net_rets else None,
        f"top_{top_k}_excess_gross_pct": round(float(np.mean(topk_excess_rets) * 100.0), 2) if topk_excess_rets else None,
    }


def _evaluate_subset_model(
    subset_name: str,
    target_label: str,
    model_name: str,
    cal_method: str,
    n_features: int,
    y_test: np.ndarray,
    raw_probs: np.ndarray,
    cal_probs: np.ndarray,
    test_dates: np.ndarray,
    fwd_ret: np.ndarray,
    rt_cost: float = 0.003,
    top_k: int = 5,
) -> dict[str, Any]:
    base_rate = float(np.mean(y_test))
    base_brier = float(brier_score_loss(y_test, np.full_like(y_test, base_rate, dtype=float)))
    brier_cal = float(brier_score_loss(y_test, cal_probs))
    bss = (base_brier - brier_cal) / max(base_brier, 1e-9)
    pr_auc = float(average_precision_score(y_test, raw_probs)) if len(np.unique(y_test)) > 1 else None
    roc_auc = float(roc_auc_score(y_test, raw_probs)) if len(np.unique(y_test)) > 1 else None
    ece = _compute_ece(y_test, cal_probs)

    xs = _compute_cross_sectional_metrics(
        test_dates=test_dates,
        scores=raw_probs,
        y_true=y_test,
        fwd_ret=fwd_ret,
        rt_cost=rt_cost,
        top_k=top_k,
    )

    row: dict[str, Any] = {
        "target": target_label,
        "feature_subset": subset_name,
        "n_features": n_features,
        "model": model_name,
        "calibrator": cal_method,
        "n_test": int(len(y_test)),
        "base_rate_pct": round(base_rate * 100.0, 2),
        "pooled_pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
        "pooled_roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "brier_calibrated": round(brier_cal, 4),
        "brier_skill_vs_base": round(bss, 4),
        "ece_10bin": round(ece, 4),
    }
    row.update(xs)
    return row


def _build_model_zoo(spw: float) -> dict[str, Any]:
    import lightgbm as lgb
    import xgboost as xgb

    return {
        "logistic_regression": Pipeline(
            [("sc", RobustScaler()), ("clf", LogisticRegression(C=0.35, class_weight="balanced", max_iter=500, random_state=42))]
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=120, max_depth=6, min_samples_leaf=20, class_weight="balanced", random_state=42, n_jobs=-1
        ),
        "xgboost": xgb.XGBClassifier(
            n_estimators=120,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            scale_pos_weight=spw,
            tree_method="hist",
            device="cpu",
            eval_metric="logloss",
            random_state=42,
            verbosity=0,
        ),
        "lightgbm": lgb.LGBMClassifier(
            n_estimators=120,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            class_weight="balanced",
            random_state=42,
            n_jobs=1,
            verbose=-1,
        ),
    }


def _compute_half_split_stability(
    dates: np.ndarray,
    scores: np.ndarray,
    y_true: np.ndarray,
    fwd_ret: np.ndarray,
) -> dict[str, Any]:
    """Compare first half vs second half of untouched test window for regime drift check."""
    dt = pd.to_datetime(dates)
    uniq = sorted(dt.unique())
    mid = uniq[len(uniq) // 2]
    m1 = dt < mid
    m2 = dt >= mid
    r1 = _compute_cross_sectional_metrics(dates[m1], scores[m1], y_true[m1], fwd_ret[m1])
    r2 = _compute_cross_sectional_metrics(dates[m2], scores[m2], y_true[m2], fwd_ret[m2])
    return {
        "h1_dates": f"{pd.Timestamp(uniq[0]).date()}..{pd.Timestamp(uniq[len(uniq)//2 - 1]).date()}",
        "h1_base_rate_pct": round(float(np.mean(y_true[m1]) * 100.0), 2),
        "h1_rank_ic": r1["within_date_mean_rank_ic"],
        "h1_xs_auc": r1["within_date_mean_roc_auc"],
        "h1_top5_excess_pct": r1["top_5_excess_gross_pct"],
        "h2_dates": f"{pd.Timestamp(mid).date()}..{pd.Timestamp(uniq[-1]).date()}",
        "h2_base_rate_pct": round(float(np.mean(y_true[m2]) * 100.0), 2),
        "h2_rank_ic": r2["within_date_mean_rank_ic"],
        "h2_xs_auc": r2["within_date_mean_roc_auc"],
        "h2_top5_excess_pct": r2["top_5_excess_gross_pct"],
    }


def run_ablation() -> dict[str, Any]:
    ensure_runtime_dirs()
    out_dir = REPORTS_DIR / "research"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Read-only DB integrity check BEFORE
    repo = PredictionRepository()
    ea_before = repo.query_prediction_history(prediction_origin="all")
    ea_before_n = len(ea_before)
    sha_before_ok = sum(1 for r in ea_before if repo.verify_chart_integrity(r["prediction_id"])["valid"])

    rcfg = load_yaml_config("research_discovery.yaml")
    md = YFinanceMarketDataProvider()
    macro_prov = FredMacroProvider()

    # Load exact 75-stock / 15-sector universe from cache
    r75 = rcfg.get("research_75", {})
    sector_map: dict[str, str] = {}
    ticker_list: list[str] = []
    if r75:
        for sec, tlist in r75.items():
            for t in tlist:
                tu = str(t).upper()
                ticker_list.append(tu)
                sector_map[tu] = sec
    else:
        for entry in resolve_universe("core_multi_sector"):
            ticker_list.append(entry["ticker"])
            sector_map[entry["ticker"]] = entry["sector"]

    price_map: dict[str, pd.DataFrame] = {}
    cache_hits = 0
    for tkr in ticker_list:
        p = md._cache_path(tkr, "1D", "5y")
        if p.exists():
            cache_hits += 1
        df = _load_cached_ohlcv(md, tkr, period="5y")
        if df is not None and len(df) >= 280:
            price_map[tkr] = df

    spy_df = _load_cached_ohlcv(md, "SPY", period="5y")
    vix_df = _load_cached_ohlcv(md, "^VIX", period="5y")
    sector_etf_map: dict[str, pd.DataFrame] = {}
    for sec_name, etf_sym in get_sector_etf_map().items():
        df_e = _load_cached_ohlcv(md, etf_sym, period="5y")
        if df_e is not None:
            sector_etf_map[sec_name] = df_e

    fred_map = {
        "dgs10_level": _load_cached_fred(macro_prov, "DGS10", limit=1500),
        "yield_curve_10y2y": _load_cached_fred(macro_prov, "T10Y2Y", limit=1500),
        "dff_level": _load_cached_fred(macro_prov, "DFF", limit=1500),
    }
    macro_panel = build_macro_panel(vix_df, fred_map)

    horizons = tuple(rcfg.get("horizons_days", [5, 10, 20, 40, 60]))
    thresholds = tuple(rcfg.get("return_thresholds", [0.05, 0.10, 0.15, 0.20]))
    stride = int(rcfg.get("sampling", {}).get("panel_stride_days", 5))
    stop_pct = float(rcfg.get("clean_breakout_stop_pct", -0.08))

    logger.info("Loaded %d/%d cached stock Parquet files. Building causal panel...", cache_hits, len(ticker_list))
    panel_df = build_historical_event_dataset(
        price_map=price_map,
        sector_map=sector_map,
        spy_df=spy_df,
        sector_etf_map=sector_etf_map,
        macro_panel=macro_panel,
        horizons=horizons,
        thresholds=thresholds,
        sample_stride=stride,
        stop_pct=stop_pct,
    )
    sector_panel = compute_sector_rotation_panel(panel_df)
    panel_df = enrich_panel_with_sector_features(panel_df, sector_panel)

    targets = [
        {"horizon": 20, "threshold": 0.10, "label": "20D_+10pct_realized"},
        {"horizon": 10, "threshold": 0.05, "label": "10D_+5pct_realized"},
    ]

    all_rows: list[dict[str, Any]] = []
    stability_rows: list[dict[str, Any]] = []
    split_meta: dict[str, dict[str, Any]] = {}

    for tgt in targets:
        h = tgt["horizon"]
        thr = tgt["threshold"]
        t_tag = int(round(thr * 100))
        t_label = tgt["label"]
        y_col = f"y_realized_{h}d_{t_tag}"
        ret_col = f"fwd_ret_{h}d"

        tr_raw, va_raw, te_raw = purged_chronological_splits(panel_df, horizon_days=h, train_frac=0.60, val_frac=0.20)
        tr = tr_raw.dropna(subset=[y_col]).copy()
        va = va_raw.dropna(subset=[y_col]).copy()
        te = te_raw.dropna(subset=[y_col]).copy()

        split_meta[t_label] = {
            "train_range": f"{tr['date'].min().date()}..{tr['date'].max().date()}",
            "val_range": f"{va['date'].min().date()}..{va['date'].max().date()}",
            "test_range": f"{te['date'].min().date()}..{te['date'].max().date()}",
            "n_train": len(tr),
            "n_val": len(va),
            "n_test": len(te),
            "train_base_pct": round(float(tr[y_col].mean() * 100.0), 2),
            "val_base_pct": round(float(va[y_col].mean() * 100.0), 2),
            "test_base_pct": round(float(te[y_col].mean() * 100.0), 2),
        }

        y_tr = tr[y_col].to_numpy(dtype=int)
        y_va = va[y_col].to_numpy(dtype=int)
        y_te = te[y_col].to_numpy(dtype=int)
        te_dates = te["date"].to_numpy()
        te_ret = te[ret_col].to_numpy(dtype=float)

        pos_n = max(int(np.sum(y_tr == 1)), 1)
        neg_n = max(int(np.sum(y_tr == 0)), 1)
        spw = neg_n / pos_n

        logger.info("Target %s: train=%d (%.1f%%), val=%d (%.1f%%), test=%d (%.1f%%)",
                    t_label, len(tr), tr[y_col].mean() * 100, len(va), va[y_col].mean() * 100, len(te), te[y_col].mean() * 100)

        for subset_name, raw_cols in FEATURE_SUBSETS.items():
            feat_cols = [f for f in raw_cols if f in tr.columns and tr[f].notna().sum() >= 50]
            imputer = SimpleImputer(strategy="median")
            X_tr = imputer.fit_transform(tr[feat_cols])
            X_va = imputer.transform(va[feat_cols])
            X_te = imputer.transform(te[feat_cols])

            zoo = _build_model_zoo(spw)
            for mname, mdl in zoo.items():
                mdl.fit(X_tr, y_tr)
                p_va_raw = mdl.predict_proba(X_va)[:, 1]
                p_te_raw = mdl.predict_proba(X_te)[:, 1]
                cal_t, cal_o = _fit_best_calibrator(p_va_raw, y_va)
                p_te_cal = _apply_calibrator(cal_t, cal_o, p_te_raw)

                row = _evaluate_subset_model(
                    subset_name=subset_name,
                    target_label=t_label,
                    model_name=mname,
                    cal_method=cal_t,
                    n_features=len(feat_cols),
                    y_test=y_te,
                    raw_probs=p_te_raw,
                    cal_probs=p_te_cal,
                    test_dates=te_dates,
                    fwd_ret=te_ret,
                )
                all_rows.append(row)

                # Record test half-split stability for F3, F4, F5 on logistic_regression & lightgbm
                if subset_name in ("F2_price_vol_rs_no_macro", "F3_price_vol_sector_no_macro", "F4_full_with_macro", "F5_macro_only_control") and mname in ("logistic_regression", "lightgbm", "random_forest"):
                    st = _compute_half_split_stability(te_dates, p_te_raw, y_te, te_ret)
                    st.update({"target": t_label, "feature_subset": subset_name, "model": mname})
                    stability_rows.append(st)

        # Reference Baselines on exact same untouched Test Set
        v1_s = np.clip(te["v1_score_proxy"].to_numpy(dtype=float) / 100.0, 0.0, 1.0)
        all_rows.append(
            _evaluate_subset_model(
                "REF_baseline", t_label, "baseline_stock_analyst_v1", "uncalibrated_score", 6,
                y_te, v1_s, v1_s, te_dates, te_ret
            )
        )
        art_s = np.clip(te["article_12_score"].to_numpy(dtype=float) / 12.0, 0.0, 1.0)
        all_rows.append(
            _evaluate_subset_model(
                "REF_baseline", t_label, "baseline_article_12_rules", "uncalibrated_rule_count", 12,
                y_te, art_s, art_s, te_dates, te_ret
            )
        )
        base_p = np.full(len(y_te), float(np.mean(y_tr)))
        all_rows.append(
            _evaluate_subset_model(
                "REF_baseline", t_label, "baseline_climatology", "base_rate", 0,
                y_te, base_p, base_p, te_dates, te_ret
            )
        )

    # Read-only DB integrity check AFTER
    ea_after = repo.query_prediction_history(prediction_origin="all")
    sha_after_ok = sum(1 for r in ea_after if repo.verify_chart_integrity(r["prediction_id"])["valid"])

    # Save CSV
    csv_path = out_dir / "MACRO_ABLATION_REPORT.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(all_rows[0].keys()))
        w.writeheader()
        w.writerows(all_rows)

    # Compute subset-level summary (mean across the 4 models + best model)
    summary_lines: list[str] = []
    df_all = pd.DataFrame(all_rows)
    verdicts: dict[str, str] = {}

    for tgt in targets:
        t_label = tgt["label"]
        sm = split_meta[t_label]
        sub = df_all[(df_all["target"] == t_label) & (df_all["feature_subset"] != "REF_baseline")].copy()
        refs = df_all[(df_all["target"] == t_label) & (df_all["feature_subset"] == "REF_baseline")].copy()

        # Compare F3 (no macro) vs F4 (with macro) vs F5 (macro only)
        f3 = sub[sub["feature_subset"] == "F3_price_vol_sector_no_macro"]
        f4 = sub[sub["feature_subset"] == "F4_full_with_macro"]
        f5 = sub[sub["feature_subset"] == "F5_macro_only_control"]
        f3_ic = float(f3["within_date_mean_rank_ic"].dropna().mean()) if f3["within_date_mean_rank_ic"].notna().any() else 0.0
        f4_ic = float(f4["within_date_mean_rank_ic"].dropna().mean()) if f4["within_date_mean_rank_ic"].notna().any() else 0.0
        f3_pr = float(f3["pooled_pr_auc"].mean())
        f4_pr = float(f4["pooled_pr_auc"].mean())
        f5_pr = float(f5["pooled_pr_auc"].mean())
        f3_auc = float(f3["within_date_mean_roc_auc"].dropna().mean()) if f3["within_date_mean_roc_auc"].notna().any() else 0.5
        f4_auc = float(f4["within_date_mean_roc_auc"].dropna().mean()) if f4["within_date_mean_roc_auc"].notna().any() else 0.5
        f3_ex = float(f3["top_5_excess_gross_pct"].mean())
        f4_ex = float(f4["top_5_excess_gross_pct"].mean())

        verdicts[t_label] = (
            f"F3 (No-Macro) mean PR-AUC={f3_pr:.4f}, XS-AUC={f3_auc:.4f}, RankIC={f3_ic:+.4f}, Top5-Excess={f3_ex:+.2f}% | "
            f"F4 (+Macro) mean PR-AUC={f4_pr:.4f}, XS-AUC={f4_auc:.4f}, RankIC={f4_ic:+.4f}, Top5-Excess={f4_ex:+.2f}% | "
            f"F5 (Macro-Only) mean PR-AUC={f5_pr:.4f} (const-pred dates={int(f5['n_const_pred_dates'].iloc[0])}/{int(f5['n_test_dates'].iloc[0])})"
        )

        summary_lines.extend([
            f"## Target: `{t_label}`",
            "",
            f"- **Train:** `{sm['train_range']}` (`n={sm['n_train']:,}`, base rate `{sm['train_base_pct']}%`)",
            f"- **Val (Calibration):** `{sm['val_range']}` (`n={sm['n_val']:,}`, base rate `{sm['val_base_pct']}%`)",
            f"- **Untouched Test:** `{sm['test_range']}` (`n={sm['n_test']:,}`, base rate `{sm['test_base_pct']}%`)",
            f"- **Headline Delta (`F4 - F3`):** PR-AUC `{f4_pr - f3_pr:+.4f}` · XS-AUC `{f4_auc - f3_auc:+.4f}` · Rank IC `{f4_ic - f3_ic:+.4f}` · Top-5 Excess `{f4_ex - f3_ex:+.2f}%`",
            "",
            "### Subset Averages (Mean Across 4 ML Models)",
            "",
            "| Feature Subset | # Feats | Mean Pooled PR-AUC | Mean Pooled ROC-AUC | Mean BSS | Mean ECE | Mean XS Rank IC | Mean XS ROC-AUC | Mean Top-5 Prec % | Mean Top-5 Net % | Mean Top-5 Excess % |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for sname in FEATURE_SUBSETS:
            g = sub[sub["feature_subset"] == sname]
            mic = f"{g['within_date_mean_rank_ic'].dropna().mean():+.4f}" if g["within_date_mean_rank_ic"].notna().any() else "N/A (const)"
            mauc = f"{g['within_date_mean_roc_auc'].dropna().mean():.4f}" if g["within_date_mean_roc_auc"].notna().any() else "N/A (const)"
            summary_lines.append(
                f"| `{sname}` | {int(g['n_features'].iloc[0])} | {g['pooled_pr_auc'].mean():.4f} | {g['pooled_roc_auc'].mean():.4f} | "
                f"{g['brier_skill_vs_base'].mean():+.4f} | {g['ece_10bin'].mean():.4f} | {mic} | {mauc} | "
                f"{g['top_5_precision_pct'].mean():.1f}% | {g['top_5_avg_net_ret_pct'].mean():+.2f}% | {g['top_5_excess_gross_pct'].mean():+.2f}% |"
            )

        summary_lines.extend([
            "",
            "### Full Per-Model Matrix",
            "",
            "| Subset | Model | Cal | Pooled PR-AUC | Pooled ROC-AUC | BSS | ECE | XS Rank IC (t*) | % Pos IC | XS ROC-AUC | Top-5 Prec % | Top-5 Net % | Univ Net % | Top-5 Excess % |",
            "|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|",
        ])
        for _, r in pd.concat([sub, refs], ignore_index=True).iterrows():
            ic_str = f"{r['within_date_mean_rank_ic']:+.4f} ({r['within_date_ic_naive_t']:+.1f})" if pd.notna(r["within_date_mean_rank_ic"]) else f"N/A ({int(r['n_const_pred_dates'])} const)"
            pos_str = f"{r['within_date_pct_pos_ic']:.1f}%" if pd.notna(r["within_date_pct_pos_ic"]) else "—"
            xauc_str = f"{r['within_date_mean_roc_auc']:.4f}" if pd.notna(r["within_date_mean_roc_auc"]) else "—"
            summary_lines.append(
                f"| `{r['feature_subset']}` | `{r['model']}` | {r['calibrator']} | {r['pooled_pr_auc']:.4f} | {r['pooled_roc_auc']:.4f} | "
                f"{r['brier_skill_vs_base']:+.4f} | {r['ece_10bin']:.4f} | {ic_str} | {pos_str} | {xauc_str} | "
                f"{r['top_5_precision_pct']:.1f}% | {r['top_5_avg_net_ret_pct']:+.2f}% | {r['univ_avg_net_ret_pct']:+.2f}% | {r['top_5_excess_gross_pct']:+.2f}% |"
            )

        # Half-split test stability table
        st_sub = [x for x in stability_rows if x["target"] == t_label]
        summary_lines.extend([
            "",
            "### Test-Window Temporal Stability (First Half vs Second Half)",
            "",
            "| Subset | Model | H1 Base % | H1 Rank IC | H1 XS-AUC | H1 Top-5 Excess | H2 Base % | H2 Rank IC | H2 XS-AUC | H2 Top-5 Excess |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for st in st_sub:
            h1_ic = f"{st['h1_rank_ic']:+.4f}" if st["h1_rank_ic"] is not None else "N/A"
            h2_ic = f"{st['h2_rank_ic']:+.4f}" if st["h2_rank_ic"] is not None else "N/A"
            h1_auc = f"{st['h1_xs_auc']:.4f}" if st["h1_xs_auc"] is not None else "N/A"
            h2_auc = f"{st['h2_xs_auc']:.4f}" if st["h2_xs_auc"] is not None else "N/A"
            summary_lines.append(
                f"| `{st['feature_subset']}` | `{st['model']}` | {st['h1_base_rate_pct']}% | {h1_ic} | {h1_auc} | {st['h1_top5_excess_pct']:+.2f}% | "
                f"{st['h2_base_rate_pct']}% | {h2_ic} | {h2_auc} | {st['h2_top5_excess_pct']:+.2f}% |"
            )
        summary_lines.append("")

    md_lines = [
        "# Engine B Macro-Feature Ablation Report",
        "",
        f"> **Generated (UTC):** {utc_now_iso()[:19]} | **Universe:** `{len(price_map)}` US stocks / `15` sectors | **Panel Rows:** `{len(panel_df):,}` (stride `{stride}` trading days, `{cache_hits}/{len(ticker_list)}` loaded from Parquet cache)",
        f"> **Engine A DB Integrity (Read-Only Check):** `{ea_before_n} -> {len(ea_after)}` rows (`{sha_before_ok} -> {sha_after_ok}` SHA-256 chart hashes valid)",
        "> **Governance:** Production `v1.0.0` scoring weights (`25/20/15/15/10/10/5`) untouched; candidate model NOT promoted; Phase 12 automations NOT created/activated.",
        "",
        "## Why This Ablation Exists",
        "",
        "In R4, exact TreeSHAP ranked macro regime features (`dgs10_level`, `dff_level`, `yield_curve_10y2y`, `vix_slope_20d`, `vix_level`) among the top 10 features. Because those 5 macro series are identical across every stock on any given date `t`, a model could achieve strong *pooled* PR-AUC / ROC-AUC simply by timing broad 2022–2026 market/rate regimes rather than genuinely ranking which individual stocks will outperform cross-sectionally.",
        "",
        "This ablation isolates stock-selection skill using **within-date cross-sectional metrics** (`Rank IC`, `Within-Date ROC-AUC`, and `Top-5 Excess Gross Return vs Same-Date Universe`), alongside pooled metrics (`PR-AUC`, `ROC-AUC`, `Brier Skill`, `ECE`).",
        "",
        "*(Caveat: `t*` is a naive date-level t-statistic assuming independent dates; overlapping 10D/20D forward-return horizons create autocorrelation, so treat `t*` as directional evidence rather than a strict p-value.)*",
        "",
        "### Feature Subsets Tested",
        "",
        f"- **`F1_core12_only`** ({len(FEATURE_SUBSETS['F1_core12_only'])} cols): Mit Desai core 12 feature group only.",
        f"- **`F2_price_vol_rs_no_macro`** ({len(FEATURE_SUBSETS['F2_price_vol_rs_no_macro'])} cols): Core 12 + volatility/liquidity + RS vs SPY/Sector ETF (NO sector breadth, NO macro).",
        f"- **`F3_price_vol_sector_no_macro`** ({len(FEATURE_SUBSETS['F3_price_vol_sector_no_macro'])} cols): `F2` + 4 normalized sector breadth features (ZERO macro features).",
        f"- **`F4_full_with_macro`** ({len(FEATURE_SUBSETS['F4_full_with_macro'])} cols): `F3` + 5 VIX/FRED macro features (exact R4 model feature set).",
        f"- **`F5_macro_only_control`** ({len(FEATURE_SUBSETS['F5_macro_only_control'])} cols): 5 macro features ONLY (pure regime-timing control; must have zero within-date ranking ability).",
        "",
        "### Quick Verdict Summary",
        "",
    ]
    for k, v in verdicts.items():
        md_lines.append(f"- **`{k}`:** {v}")
    md_lines.append("")
    md_lines.extend(summary_lines)
    md_lines.extend([
        "## Methodological Limitations",
        "- **Survivorship bias:** `research_75` consists of surviving US large/mid-cap tickers from 2021–2026; delisted failures are excluded.",
        "- **Single macro cycle:** 5 years of daily history spans one tightening/easing cycle (2022–2026), making macro-level thresholds especially prone to regime overfitting.",
        "- **Sector breadth overlap:** Normalized sector breadth (`sector_pct_above_ema50`, etc.) varies across the 15 sectors on date `t` (genuine cross-sector signal) and also fluctuates with broad market regime.",
        "- **Free data:** Adjusted EOD Yahoo Finance OHLCV + FRED public CSV; no point-in-time historical EPS/rev revisions or verified 13F institutional flows included here.",
        "- **Overlapping return labels:** `stride=5` with `10D`/`20D` horizons means adjacent test dates overlap; naive `t*` overstates statistical significance.",
    ])

    md_path = out_dir / "MACRO_ABLATION_REPORT.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    logger.info("Saved %s and %s", csv_path, md_path)

    return {
        "csv_path": str(csv_path),
        "md_path": str(md_path),
        "n_stocks": len(price_map),
        "cache_hits": cache_hits,
        "n_panel_rows": len(panel_df),
        "engine_a_integrity": f"{ea_before_n}->{len(ea_after)} (SHA {sha_before_ok}->{sha_after_ok})",
        "verdicts": verdicts,
    }


if __name__ == "__main__":
    res = run_ablation()
    print("=== MACRO ABLATION COMPLETE ===")
    for k, v in res.items():
        print(f"{k}: {v}")
