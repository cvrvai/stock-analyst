"""End-to-end Pre-Breakout Pattern Discovery & Event Detection Runner (R1–R5).

Executes cleanly on CPU without altering production v1.0 scoring weights or
touching any existing Engine A immutable prediction records.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from breakout_classifier import train_and_evaluate_event_models
from charts import generate_prebreakout_pattern_chart
from common import (
    DATA_DIR,
    REPORTS_DIR,
    ensure_runtime_dirs,
    get_logger,
    get_sectors_config,
    load_yaml_config,
    utc_now_iso,
)
from event_dataset import (
    build_historical_event_dataset,
    build_macro_panel,
    compute_rally_matrix,
    purged_chronological_splits,
    summarize_rally_characteristics,
)
from indicators import compute_all_indicators
from market_data import (
    DataUnavailableError,
    FredMacroProvider,
    YFinanceMarketDataProvider,
    get_sector_etf_map,
    resolve_universe,
)
from pattern_discovery import run_pattern_discovery
from reporting import _md_to_html
from sector_intelligence import (
    compute_sector_rotation_panel,
    enrich_panel_with_sector_features,
    generate_sector_rotation_heatmap,
)
from storage import PredictionRepository

logger = get_logger("stock_analyst.research_pipeline")


def run_research_discovery(use_expanded_75: bool = True, persist_live_events: bool = True) -> dict[str, Any]:
    ensure_runtime_dirs()
    out_dir = REPORTS_DIR / "research"
    chart_dir = out_dir / "charts"
    out_dir.mkdir(parents=True, exist_ok=True)
    chart_dir.mkdir(parents=True, exist_ok=True)

    rcfg = load_yaml_config("research_discovery.yaml")
    md = YFinanceMarketDataProvider()
    macro_prov = FredMacroProvider()
    repo = PredictionRepository()
    mv, sv = repo.get_production_versions()

    # Load existing Engine A prediction integrity count BEFORE running R1-R5
    prior_engine_a = repo.query_prediction_history(prediction_origin="all")
    prior_count = len(prior_engine_a)

    # 1. Load 75-stock balanced 15-sector universe (or fallback cleanly to core_multi_sector)
    r75 = rcfg.get("research_75", {})
    sector_map: dict[str, str] = {}
    ticker_list: list[str] = []
    if use_expanded_75 and r75:
        for sec, tlist in r75.items():
            for t in tlist:
                ticker_list.append(str(t).upper())
                sector_map[str(t).upper()] = sec
    else:
        for entry in resolve_universe("core_multi_sector"):
            ticker_list.append(entry["ticker"])
            sector_map[entry["ticker"]] = entry["sector"]

    logger.info("R1: Downloading 5y OHLCV for %d stocks across 15 sectors (cached)...", len(ticker_list))
    price_map: dict[str, pd.DataFrame] = {}
    for tkr in ticker_list:
        try:
            pkt = md.get_ohlcv(tkr, timeframe="1D", period="5y")
            if len(pkt.df) >= 280:
                price_map[tkr] = pkt.df
        except DataUnavailableError:
            logger.debug("Skipping unavailable %s", tkr)
        except Exception as exc:
            logger.debug("Skipping %s (%s)", tkr, exc)

    if len(price_map) < 30:
        logger.warning("Fewer than 30 tickers loaded from research_75; falling back to core_multi_sector.")
        for entry in resolve_universe("core_multi_sector"):
            tkr = entry["ticker"]
            sector_map[tkr] = entry["sector"]
            if tkr not in price_map:
                try:
                    price_map[tkr] = md.get_ohlcv(tkr, "1D", "5y").df
                except Exception:
                    pass

    spy_df = md.get_ohlcv("SPY", "1D", "5y").df
    vix_df = md.get_ohlcv("^VIX", "1D", "5y").df

    sec_etf_tickers = get_sector_etf_map()
    sector_etf_map: dict[str, pd.DataFrame] = {}
    for sec_name, etf_sym in sec_etf_tickers.items():
        try:
            sector_etf_map[sec_name] = md.get_ohlcv(etf_sym, "1D", "5y").df
        except Exception:
            pass

    fred_map = {
        "dgs10_level": macro_prov.get_series("DGS10", limit=1500),
        "yield_curve_10y2y": macro_prov.get_series("T10Y2Y", limit=1500),
        "dff_level": macro_prov.get_series("DFF", limit=1500),
    }
    macro_panel = build_macro_panel(vix_df, fred_map)

    horizons = tuple(rcfg.get("horizons_days", [5, 10, 20, 40, 60]))
    thresholds = tuple(rcfg.get("return_thresholds", [0.05, 0.10, 0.15, 0.20]))
    stride = int(rcfg.get("sampling", {}).get("panel_stride_days", 5))
    stop_pct = float(rcfg.get("clean_breakout_stop_pct", -0.08))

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

    # 2. R2: Normalized Sector Rotation Intelligence
    logger.info("R2: Computing normalized sector rotation panel & heatmap...")
    sector_panel = compute_sector_rotation_panel(panel_df)
    panel_df = enrich_panel_with_sector_features(panel_df, sector_panel)
    hm_paths = generate_sector_rotation_heatmap(sector_panel, output_dir=chart_dir)

    # Historical rally matrix & feature characteristics
    rally_matrix = compute_rally_matrix(panel_df, horizons=horizons, thresholds=thresholds)
    with (out_dir / "HISTORICAL_RALLY_MATRIX.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rally_matrix[0].keys()))
        w.writeheader()
        w.writerows(rally_matrix)
    rally_chars = summarize_rally_characteristics(panel_df, horizon=20, threshold=0.10)

    # 3. Purged Chronological Splits (primary headline target: 20D / +10% realized)
    train_df, val_df, test_df = purged_chronological_splits(panel_df, horizon_days=20, train_frac=0.60, val_frac=0.20)
    logger.info("Purged splits (20D gap): train=%d, val=%d, test=%d", len(train_df), len(val_df), len(test_df))

    # 4. R3: Unsupervised Pattern Discovery
    logger.info("R3: Running PCA + KMeans / GMM / Hierarchical / HDBSCAN pattern discovery...")
    clust_res = run_pattern_discovery(train_df, val_df, target_col="y_realized_20d_10", output_dir=out_dir, save_artifacts=True)

    # 5. R4: Supervised Calibrated Event Classifiers + TreeSHAP (20D / +10% primary + 10D / +5% secondary)
    eb_cfg = rcfg.get("engine_b_candidate", {})
    include_macro = bool(eb_cfg.get("include_macro_features", False))
    extra_sec_feats = ["sector_pct_prebreakout", "sector_delta_prebreakout_4w", "sector_pct_above_ema50", "sector_pct_pos_obv"]
    logger.info("R4: Training calibrated classifiers + native TreeSHAP on 20D / +10%% (include_macro=%s)...", include_macro)
    clf_20 = train_and_evaluate_event_models(
        train_df, val_df, test_df,
        horizon_days=20, threshold=0.10, target_type="realized",
        extra_features=extra_sec_feats, include_macro=include_macro,
        output_dir=out_dir, save_artifacts=True,
    )

    tr10, va10, te10 = purged_chronological_splits(panel_df, horizon_days=10, train_frac=0.60, val_frac=0.20)
    logger.info("R4: Training secondary 10D / +5%% realized benchmark (include_macro=%s)...", include_macro)
    clf_10 = train_and_evaluate_event_models(
        tr10, va10, te10,
        horizon_days=10, threshold=0.05, target_type="realized",
        extra_features=extra_sec_feats, include_macro=include_macro,
        output_dir=out_dir, save_artifacts=False,
    )

    # 6. Case Study Charts: Real Successful Pre-Breakout vs Failed Pre-Breakout from untouched Test!
    prep_test = test_df[(test_df["lifecycle_stage"] == "pre_breakout_preparation") & test_df["fwd_ret_20d"].notna()].copy()
    if prep_test.empty:
        prep_test = test_df[test_df["article_12_score"] >= 8].dropna(subset=["fwd_ret_20d"]).copy()
    ex_succ_paths, ex_fail_paths = {}, {}
    succ_meta, fail_meta = None, None
    if not prep_test.empty:
        best_row = prep_test.sort_values("fwd_ret_20d", ascending=False).iloc[0]
        worst_row = prep_test.sort_values("fwd_ret_20d", ascending=True).iloc[0]
        succ_meta = best_row
        fail_meta = worst_row
        b_ind = compute_all_indicators(price_map[best_row["ticker"]])
        ex_succ_paths = generate_prebreakout_pattern_chart(
            best_row["ticker"], b_ind, best_row["date"],
            "Successful Pre-Breakout (Untouched Test)",
            float(best_row["fwd_ret_20d"] * 100.0),
            f"Stage={best_row['lifecycle_stage']} | pos52w={best_row['pos_52w_range']:.2f} | volContr={best_row['vol_contraction_10_50']:.2f} | RSI={best_row['rsi_14']:.1f}",
            output_dir=chart_dir, output_stem="example_successful_prebreakout",
        )
        w_ind = compute_all_indicators(price_map[worst_row["ticker"]])
        ex_fail_paths = generate_prebreakout_pattern_chart(
            worst_row["ticker"], w_ind, worst_row["date"],
            "Failed Pre-Breakout (Untouched Test)",
            float(worst_row["fwd_ret_20d"] * 100.0),
            f"Stage={worst_row['lifecycle_stage']} | pos52w={worst_row['pos_52w_range']:.2f} | volContr={worst_row['vol_contraction_10_50']:.2f} | RSI={worst_row['rsi_14']:.1f}",
            output_dir=chart_dir, output_stem="example_failed_prebreakout",
        )

    # 7. R5: Persist top 10 live_forward Engine B BreakoutEventPredictions (immuntably!)
    persisted_events = 0
    cand_path = DATA_DIR / "models" / "engine_b_candidate.joblib"
    if persist_live_events and cand_path.exists():
        bundle = joblib.load(cand_path)
        feat_cols = bundle["feature_columns"]
        imp = bundle["imputer"]
        mdl = bundle["model"]
        cal_t, cal_o = bundle["calibrator_type"], bundle["calibrator"]
        is_cal = bool(bundle["is_calibrated"])
        from breakout_classifier import _apply_calibrator

        # Register candidate model version cleanly (is_production=False!)
        eb_mv = repo.register_model_version(
            version_tag=bundle.get("version_tag", f"engine-b-r1.1.0-nomacro-{bundle['model_name']}"),
            model_family=bundle["model_name"],
            hyperparams={
                "target": bundle["target"],
                "calibrator": cal_t,
                "feature_profile": bundle.get("feature_profile", "F3_price_vol_sector_no_macro"),
                "include_macro": bool(bundle.get("include_macro", False)),
                "shadow_mode": True,
            },
            training_window="purged_chronological_60_20_20",
            cpu_compatible=True,
            is_production=False,
            approved_by=None,
            notes="Shadow Engine B No-Macro (F3) pre-breakout event classifier (awaiting user approval before production promotion).",
        )

        # Latest row per ticker across panel
        latest_df = panel_df.sort_values("date").groupby("ticker", as_index=False).tail(1).copy()
        X_live = imp.transform(latest_df[feat_cols])
        p_raw = mdl.predict_proba(X_live)[:, 1]
        p_cal = _apply_calibrator(cal_t, cal_o, p_raw)
        latest_df["raw_prob"] = p_raw
        latest_df["cal_prob"] = p_cal

        # Cluster assignment
        fb = clust_res["fitted_bundle"]
        if fb.get("kmeans") is not None:
            Xc = np.clip(fb["scaler"].transform(fb["imputer"].transform(latest_df[fb["features"]])), -5.0, 5.0)
            cids = fb["kmeans"].predict(fb["pca"].transform(Xc))
            cl_map = {cp["cluster_id"]: cp["empirical_label"] for cp in clust_res["cluster_profiles"]}
            latest_df["cluster_id"] = cids
            latest_df["cluster_label"] = [cl_map.get(int(c), "unknown") for c in cids]
        else:
            latest_df["cluster_id"] = None
            latest_df["cluster_label"] = "unassigned"

        top_live = latest_df.sort_values("cal_prob", ascending=False).head(10)
        for _, lr in top_live.iterrows():
            repo.create_event_prediction(
                {
                    "ticker": lr["ticker"],
                    "sector": lr["sector"],
                    "data_as_of": pd.to_datetime(lr["date"]).date(),
                    "horizon_days": 20,
                    "return_threshold_pct": 10.0,
                    "target_type": "realized",
                    "current_price": float(lr["Close"]),
                    "breakout_level": float(lr["prior_20d_high"]) if pd.notna(lr.get("prior_20d_high")) else None,
                    "raw_probability": round(float(lr["raw_prob"]), 4),
                    "calibrated_probability": round(float(lr["cal_prob"]), 4),
                    "is_calibrated": is_cal,
                    "lifecycle_stage": str(lr["lifecycle_stage"]),
                    "cluster_id": int(lr["cluster_id"]) if pd.notna(lr["cluster_id"]) else None,
                    "cluster_label": str(lr["cluster_label"]),
                    "top_shap_features": clf_20["top_shap"][:5],
                    "model_version_id": eb_mv.id,
                    "strategy_version_id": sv.id,
                    "selected_model": bundle["model_name"],
                    "prediction_origin": "live_forward",
                }
            )
            persisted_events += 1

    # Verify all prior Engine A predictions untouched & SHA-256 intact
    after_engine_a = repo.query_prediction_history(prediction_origin="all")
    sha_ok = sum(1 for r in after_engine_a if repo.verify_chart_integrity(r["prediction_id"])["valid"])

    # Build comprehensive Markdown & HTML Research Report
    lines = [
        "# Pre-Breakout Pattern Discovery & Predictive Event Detection Report (R1–R5)",
        "",
        f"> **Generated (UTC):** {utc_now_iso()[:19]} | **Universe:** `{len(price_map)}` US stocks across `15` sectors | **Panel Rows:** `{len(panel_df):,}` (stride `{stride}` trading days)",
        f"> **Purged Splits (20D):** Train `{len(train_df):,}` · Val `{len(val_df):,}` · Untouched Test `{len(test_df):,}` | **Prior Engine A Rows Untouched:** `{len(after_engine_a)}/{prior_count}` (`{sha_ok}/{len(after_engine_a)}` SHA-256 valid)",
        f"> **Feature Profile:** `{clf_20['feature_profile']}` (`include_macro={clf_20['include_macro']}`, `shadow_mode=True`, `is_production=False`)",
        "> **Governance:** Production `v1.0.0` weights (`25/20/15/15/10/10/5`) and Phase 12 automations remain **UNMODIFIED / NOT ACTIVATED**.",
        "",
        "## 1. Historical Rally Matrix (All 5 Horizons × 4 Thresholds)",
        "",
        "| Horizon | Threshold | n | Realized Base % | Clean (Stop-First) % | Prep Stage Hit % (n) | Confirmed Hit % (n) | Base Stage Hit % (n) | Failed Stage Hit % (n) |",
        "|---:|---:|---:|---:|---:|---|---|---|---|",
    ]
    for rm in rally_matrix:
        lines.append(
            f"| {rm['horizon_days']}D | +{rm['threshold_pct']}% | {rm['n_samples']:,} | {rm['realized_base_rate_pct']}% | {rm['clean_base_rate_pct']}% | "
            f"{rm['prep_stage_hit_pct']}% ({rm['prep_stage_n']}) | {rm['confirmed_stage_hit_pct']}% ({rm['confirmed_stage_n']}) | "
            f"{rm['base_stage_hit_pct']}% ({rm['base_stage_n']}) | {rm['failed_stage_hit_pct']}% ({rm['failed_stage_n']}) |"
        )

    lines.extend([
        "",
        "## 2. Historical Rally Characteristics (20D / +10% Realized — Top 15 Features by Effect Size)",
        "",
        "| Feature | Core 12? | Rally Median | Non-Rally Median | Hard Neg Median | Cohen's d | Mann-Whitney p |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    for rc in rally_chars[:15]:
        lines.append(
            f"| `{rc['feature']}` | {'Yes' if rc['is_core_12'] else 'No'} | {rc['rally_median']} | {rc['non_rally_median']} | "
            f"{rc['hard_neg_median'] if rc['hard_neg_median'] is not None else '—'} | {rc['cohen_d']} | {rc['mannwhitney_p']} |"
        )

    lines.extend([
        "",
        "## 3. Unsupervised Pattern Discovery (PCA + 4 Clustering Methods)",
        "",
        f"- **PCA Explained Variance (PC1–PC6):** `{clust_res['pca_explained_variance_pct']}`",
        f"- **PC1 Top Loadings:** `{clust_res['pc1_top_loadings']}`",
        f"- **Honest Separation Verdict:** **{clust_res['separation_verdict']}**",
        "",
        "| Method | Clusters | Noise % | Silhouette | Davies-Bouldin | Calinski-Harabasz | Val ARI | Rally Chi² p |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for mr in clust_res["methods"]:
        lines.append(
            f"| `{mr['method']}` | {mr['n_clusters']} | {mr['noise_pct']}% | {mr['silhouette']} | "
            f"{mr['davies_bouldin']} | {mr['calinski_harabasz']} | {mr['val_temporal_ari']} | {mr['chi2_rally_p']} |"
        )

    lines.extend([
        "",
        "### Best K-Means Empirical Clusters (Train Centroid → Out-of-Sample Val Rally Rate)",
        "",
        "| Cluster | Empirical Label | Train n | Train Rally % | Val n | Val Rally % | Val Avg 20D Ret % | pos52w | rng10d | volContr | RSI | mom60d |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for cp in clust_res["cluster_profiles"]:
        lines.append(
            f"| C{cp['cluster_id']} | {cp['empirical_label']} | {cp['train_n']} | {cp['train_rally_rate_pct']}% | "
            f"{cp['val_n']} | {cp['val_rally_rate_pct']}% | {cp['val_avg_20d_ret_pct']}% | "
            f"{cp['pos_52w_med']} | {cp['range_10d_med']} | {cp['vol_contr_med']} | {cp['rsi_med']} | {cp['mom_60d_med']}% |"
        )

    def _add_clf_table(title: str, res_dict: dict[str, Any]) -> None:
        lines.extend([
            "",
            f"## {title}",
            f"- **Target:** `{res_dict['target']}` | **Train:** `{res_dict['n_train']:,}` · **Val:** `{res_dict['n_val']:,}` · **Untouched Test:** `{res_dict['n_test']:,}` | **Features:** `{res_dict['feature_count']}`",
            "",
            "| Model | Calibrator | Base % | PR-AUC | ROC-AUC | Brier | Brier Skill | ECE | Prec % | Rec % | F1 | FPR % | Top-5 Prec % | Top-5 Net Ret % | Top-5 MFE / MAE | Cal > Base? |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|",
        ])
        for rr in res_dict["results"]:
            lines.append(
                f"| `{rr['model']}` | {rr['calibrator']} | {rr['base_rate_pct']}% | {rr['pr_auc']} | {rr['roc_auc']} | "
                f"{rr['brier_calibrated']} | {rr['brier_skill_vs_base']} | {rr['ece_10bin']} | "
                f"{rr['precision_pct']}% | {rr['recall_pct']}% | {rr['f1']} | {rr['fpr_pct']}% | "
                f"{rr['top_5_precision_pct']}% | {rr['top_5_avg_net_ret_pct']}% | +{rr['top_5_avg_mfe_pct']}% / {rr['top_5_avg_mae_pct']}% | {'Yes' if rr['is_calibrated_better_than_base'] else 'No'} |"
            )

    _add_clf_table("4. Engine B Model Comparison — Primary Target (20D / +10% Realized)", clf_20)
    _add_clf_table("5. Engine B Model Comparison — Secondary Target (10D / +5% Realized)", clf_10)

    lines.extend([
        "",
        "## 6. Top 15 Exact TreeSHAP Features (20D / +10% Target)",
        "",
        "| Rank | Feature | Mean |SHAP| | Mean Signed SHAP (Direction) |",
        "|---:|---|---:|---:|",
    ])
    for idx, sf in enumerate(clf_20["top_shap"], start=1):
        lines.append(f"| {idx} | `{sf['feature']}` | {sf['mean_abs_shap']} | {sf['mean_shap']:+.5f} |")

    lines.extend([
        "",
        "## 7. Historical Case Studies (Untouched Test Set)",
        f"- **Successful Pre-Breakout:** `{succ_meta['ticker']}` on `{pd.to_datetime(succ_meta['date']).date()}` (Fwd 20D: `{succ_meta['fwd_ret_20d']*100:+.2f}%`) — `charts/example_successful_prebreakout.png`" if succ_meta is not None else "- **Successful Pre-Breakout:** None available.",
        f"- **Failed Pre-Breakout:** `{fail_meta['ticker']}` on `{pd.to_datetime(fail_meta['date']).date()}` (Fwd 20D: `{fail_meta['fwd_ret_20d']*100:+.2f}%`) — `charts/example_failed_prebreakout.png`" if fail_meta is not None else "- **Failed Pre-Breakout:** None available.",
        "",
        "## 8. Generated Research Charts & Live Engine B Persistence",
        f"- `charts/cluster_discovery.html` / `.png`",
        f"- `charts/sector_rotation_heatmap.html` / `.png`",
        f"- `charts/calibration_reliability.html` / `.png`",
        f"- `charts/shap_feature_importance.html` / `.png`",
        f"- `charts/example_successful_prebreakout.html` / `.png`",
        f"- `charts/example_failed_prebreakout.html` / `.png`",
        f"- **Immutable Engine B `live_forward` Event Predictions Persisted:** `{persisted_events}` rows in `breakout_event_predictions` (strictly separate from Engine A `predictions`).",
        "- **Note on Sector Signals:** All technical OBV/up-down volume signals are classified strictly as *observed accumulation-like behavior*, distinct from verified SEC 13F / Form 4 institutional filings.",
    ])

    md_text = "\n".join(lines) + "\n"
    md_p = out_dir / "PREBREAKOUT_RESEARCH_REPORT.md"
    html_p = out_dir / "PREBREAKOUT_RESEARCH_REPORT.html"
    md_p.write_text(md_text, encoding="utf-8")
    html_p.write_text(_md_to_html(md_text, "Pre-Breakout Pattern Discovery & Event Detection Report"), encoding="utf-8")
    logger.info("R1-R5 Research Suite Complete! Saved %s", md_p)
    return {
        "n_stocks": len(price_map),
        "n_panel_rows": len(panel_df),
        "prior_engine_a_intact": f"{len(after_engine_a)}/{prior_count}",
        "sha_valid": f"{sha_ok}/{len(after_engine_a)}",
        "persisted_events": persisted_events,
        "report_md": str(md_p),
        "report_html": str(html_p),
        "charts": {
            "heatmap": hm_paths,
            "clusters": clust_res["charts"],
            "clf": clf_20["charts"],
            "succ_example": ex_succ_paths,
            "fail_example": ex_fail_paths,
        },
    }


if __name__ == "__main__":
    run_research_discovery()
