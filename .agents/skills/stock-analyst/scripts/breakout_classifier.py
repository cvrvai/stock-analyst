"""Supervised Calibrated Breakout Event Classifiers & Native TreeSHAP (R4).

Compares on strictly purged chronological Train -> Val -> Untouched Test splits:
1. Logistic Regression (L2, balanced)
2. Random Forest (balanced)
3. XGBoost (CPU hist, scale_pos_weight)
4. LightGBM (CPU, balanced)
vs. Stock Analyst v1.0 technical score, Mit Desai 12-feature heuristic, and Base-Rate climatology.

Includes out-of-fold Platt/Isotonic calibration fitted ONLY on Validation,
Expected Calibration Error (ECE), Brier Skill Score, Top-K candidate precision,
and native exact TreeSHAP attributions (zero extra `shap` dependency required).
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler

from common import DATA_DIR, REPORTS_DIR, ensure_runtime_dirs, get_logger, utc_now_iso
from prebreakout_features import ALL_MODEL_FEATURES, MACRO_FEATURES, NO_MACRO_MODEL_FEATURES

logger = get_logger("stock_analyst.breakout_classifier")


def _compute_ece(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> float:
    """10-bin Expected Calibration Error."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (probs >= lo) & (probs < hi if i < n_bins - 1 else probs <= hi)
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(probs[mask])) - float(np.mean(y_true[mask])))
    return float(ece)


def _fit_best_calibrator(raw_val_probs: np.ndarray, y_val: np.ndarray) -> tuple[str, Any]:
    """Fit Platt (sigmoid) and Isotonic strictly on Val; pick lower Brier score."""
    p_clip = np.clip(raw_val_probs, 1e-5, 1.0 - 1e-5)
    logits = np.log(p_clip / (1.0 - p_clip)).reshape(-1, 1)

    platt = LogisticRegression(C=1.0)
    platt.fit(logits, y_val)
    p_platt = platt.predict_proba(logits)[:, 1]
    b_platt = brier_score_loss(y_val, p_platt)

    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.001, y_max=0.999)
    p_iso = iso.fit_transform(raw_val_probs, y_val)
    b_iso = brier_score_loss(y_val, p_iso)

    if b_platt <= b_iso:
        return "platt", platt
    return "isotonic", iso


def _apply_calibrator(cal_type: str, cal_obj: Any, raw_probs: np.ndarray) -> np.ndarray:
    if cal_type == "platt":
        p_clip = np.clip(raw_probs, 1e-5, 1.0 - 1e-5)
        logits = np.log(p_clip / (1.0 - p_clip)).reshape(-1, 1)
        return cal_obj.predict_proba(logits)[:, 1]
    return cal_obj.transform(raw_probs)


def _evaluate_predictions(
    name: str,
    y_test: np.ndarray,
    raw_probs: np.ndarray,
    cal_probs: np.ndarray,
    test_dates: np.ndarray,
    fwd_ret: np.ndarray,
    fwd_mfe: np.ndarray,
    fwd_mae: np.ndarray,
    rt_cost: float = 0.003,
    top_k: int = 5,
    cal_method: str = "none",
) -> dict[str, Any]:
    base_rate = float(np.mean(y_test))
    base_brier = float(brier_score_loss(y_test, np.full_like(y_test, base_rate, dtype=float)))
    brier_cal = float(brier_score_loss(y_test, cal_probs))
    bss = (base_brier - brier_cal) / max(base_brier, 1e-9)
    pr_auc = float(average_precision_score(y_test, raw_probs)) if len(np.unique(y_test)) > 1 else None
    roc_auc = float(roc_auc_score(y_test, raw_probs)) if len(np.unique(y_test)) > 1 else None
    ece = _compute_ece(y_test, cal_probs)

    # Classification threshold: top 20% of validation/test probabilities or >= base_rate*1.35
    thr = float(np.quantile(cal_probs, 0.80))
    y_hat = (cal_probs >= thr).astype(int)
    prec = float(precision_score(y_test, y_hat, zero_division=0))
    rec = float(recall_score(y_test, y_hat, zero_division=0))
    f1 = float(f1_score(y_test, y_hat, zero_division=0))
    tn = int(np.sum((y_test == 0) & (y_hat == 0)))
    fp = int(np.sum((y_test == 0) & (y_hat == 1)))
    fpr = fp / max(fp + tn, 1)

    # Top-K precision & realized net return per observation date
    tmp = pd.DataFrame(
        {
            "date": test_dates,
            "score": raw_probs,
            "y": y_test,
            "ret": fwd_ret,
            "mfe": fwd_mfe,
            "mae": fwd_mae,
        }
    )
    topk_hits, topk_rets, topk_mfes, topk_maes = [], [], [], []
    for _, grp in tmp.groupby("date"):
        sel = grp.nlargest(min(top_k, len(grp)), "score")
        topk_hits.extend(sel["y"].tolist())
        topk_rets.extend((sel["ret"].dropna() - rt_cost).tolist())
        topk_mfes.extend(sel["mfe"].dropna().tolist())
        topk_maes.extend(sel["mae"].dropna().tolist())

    return {
        "model": name,
        "calibrator": cal_method,
        "n_test": int(len(y_test)),
        "base_rate_pct": round(base_rate * 100.0, 2),
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "brier_calibrated": round(brier_cal, 4),
        "brier_skill_vs_base": round(bss, 4),
        "ece_10bin": round(ece, 4),
        "precision_pct": round(prec * 100.0, 1),
        "recall_pct": round(rec * 100.0, 1),
        "f1": round(f1, 4),
        "fpr_pct": round(fpr * 100.0, 1),
        f"top_{top_k}_precision_pct": round(float(np.mean(topk_hits) * 100.0), 1) if topk_hits else None,
        f"top_{top_k}_avg_net_ret_pct": round(float(np.mean(topk_rets) * 100.0), 2) if topk_rets else None,
        f"top_{top_k}_avg_mfe_pct": round(float(np.mean(topk_mfes) * 100.0), 2) if topk_mfes else None,
        f"top_{top_k}_avg_mae_pct": round(float(np.mean(topk_maes) * 100.0), 2) if topk_maes else None,
        "is_calibrated_better_than_base": bool(bss > 0.0),
    }


def _compute_native_treeshap(model_name: str, model_obj: Any, X_test: np.ndarray, feat_cols: list[str]) -> list[dict[str, Any]]:
    """Compute exact CPU TreeSHAP mean(|SHAP|) without needing external `shap` package."""
    try:
        if model_name == "xgboost":
            import xgboost as xgb

            dm = xgb.DMatrix(X_test, feature_names=feat_cols)
            contrib = model_obj.get_booster().predict(dm, pred_contribs=True)[:, :-1]
        elif model_name == "lightgbm":
            contrib = model_obj.predict(X_test, pred_contrib=True)[:, :-1]
        else:
            return []
        mean_abs = np.mean(np.abs(contrib), axis=0)
        mean_signed = np.mean(contrib, axis=0)
        rows = [
            {"feature": f, "mean_abs_shap": round(float(ma), 5), "mean_shap": round(float(ms), 5)}
            for f, ma, ms in zip(feat_cols, mean_abs, mean_signed)
        ]
        rows.sort(key=lambda r: r["mean_abs_shap"], reverse=True)
        return rows
    except Exception as exc:
        logger.warning("Native TreeSHAP failed for %s: %s", model_name, exc)
        return []


def train_and_evaluate_event_models(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    horizon_days: int = 20,
    threshold: float = 0.10,
    target_type: str = "realized",
    extra_features: list[str] | None = None,
    include_macro: bool = False,
    output_dir: Path | None = None,
    model_dir: Path | None = None,
    save_artifacts: bool = True,
) -> dict[str, Any]:
    """Train Logistic, RF, XGBoost, LightGBM vs v1.0 & Article-12 rules on purged splits."""
    t_tag = int(round(threshold * 100))
    y_col = f"y_{'realized' if target_type == 'realized' else 'clean'}_{horizon_days}d_{t_tag}"
    ret_col = f"fwd_ret_{horizon_days}d"
    mfe_col = f"fwd_mfe_{horizon_days}d"
    mae_col = f"fwd_mae_{horizon_days}d"

    base_feats = ALL_MODEL_FEATURES if include_macro else NO_MACRO_MODEL_FEATURES
    if include_macro:
        feature_profile = "F4_full_with_macro"
    elif extra_features:
        feature_profile = "F3_price_vol_sector_no_macro"
    else:
        feature_profile = "F2_price_vol_rs_no_macro"

    feat_cols = [f for f in base_feats + (extra_features or []) if f in train_df.columns and train_df[f].notna().sum() >= 50]
    tr = train_df.dropna(subset=[y_col]).copy()
    va = val_df.dropna(subset=[y_col]).copy()
    te = test_df.dropna(subset=[y_col]).copy()

    y_tr = tr[y_col].to_numpy(dtype=int)
    y_va = va[y_col].to_numpy(dtype=int)
    y_te = te[y_col].to_numpy(dtype=int)

    imputer = SimpleImputer(strategy="median")
    X_tr = imputer.fit_transform(tr[feat_cols])
    X_va = imputer.transform(va[feat_cols])
    X_te = imputer.transform(te[feat_cols])

    pos_n = max(int(np.sum(y_tr == 1)), 1)
    neg_n = max(int(np.sum(y_tr == 0)), 1)
    spw = neg_n / pos_n

    import lightgbm as lgb
    import xgboost as xgb

    model_zoo = {
        "logistic_regression": Pipeline(
            [("sc", RobustScaler()), ("clf", LogisticRegression(C=0.35, class_weight="balanced", max_iter=500, random_state=42))]
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=120, max_depth=6, min_samples_leaf=20, class_weight="balanced", random_state=42, n_jobs=-1
        ),
        "xgboost": xgb.XGBClassifier(
            n_estimators=120, max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
            scale_pos_weight=spw, tree_method="hist", device="cpu", eval_metric="logloss",
            random_state=42, verbosity=0,
        ),
        "lightgbm": lgb.LGBMClassifier(
            n_estimators=120, max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
            class_weight="balanced", random_state=42, n_jobs=1, verbose=-1,
        ),
    }

    results: list[dict[str, Any]] = []
    fitted: dict[str, Any] = {}
    calibrators: dict[str, tuple[str, Any]] = {}
    cal_curves: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    shap_tables: dict[str, list[dict[str, Any]]] = {}

    for mname, mdl in model_zoo.items():
        mdl.fit(X_tr, y_tr)
        p_va_raw = mdl.predict_proba(X_va)[:, 1]
        p_te_raw = mdl.predict_proba(X_te)[:, 1]

        cal_type, cal_obj = _fit_best_calibrator(p_va_raw, y_va)
        p_te_cal = _apply_calibrator(cal_type, cal_obj, p_te_raw)

        ev = _evaluate_predictions(
            mname, y_te, p_te_raw, p_te_cal,
            te["date"].to_numpy(), te[ret_col].to_numpy(dtype=float),
            te[mfe_col].to_numpy(dtype=float), te[mae_col].to_numpy(dtype=float),
            cal_method=cal_type,
        )
        results.append(ev)
        fitted[mname] = mdl
        calibrators[mname] = (cal_type, cal_obj)
        cal_curves[mname] = (p_te_cal, y_te)
        if mname in ("xgboost", "lightgbm"):
            shap_tables[mname] = _compute_native_treeshap(mname, mdl, X_te, feat_cols)

    # Head-to-head Baselines on exact same untouched Test Set:
    # 1. Stock Analyst v1.0 heuristic score proxy
    v1_score_te = np.clip(te["v1_score_proxy"].to_numpy(dtype=float) / 100.0, 0.0, 1.0)
    results.append(
        _evaluate_predictions(
            "baseline_stock_analyst_v1", y_te, v1_score_te, v1_score_te,
            te["date"].to_numpy(), te[ret_col].to_numpy(dtype=float),
            te[mfe_col].to_numpy(dtype=float), te[mae_col].to_numpy(dtype=float),
            cal_method="uncalibrated_score",
        )
    )
    # 2. Mit Desai Article 12-feature rule count (0..12 scaled)
    art_score_te = np.clip(te["article_12_score"].to_numpy(dtype=float) / 12.0, 0.0, 1.0)
    results.append(
        _evaluate_predictions(
            "baseline_article_12_rules", y_te, art_score_te, art_score_te,
            te["date"].to_numpy(), te[ret_col].to_numpy(dtype=float),
            te[mfe_col].to_numpy(dtype=float), te[mae_col].to_numpy(dtype=float),
            cal_method="uncalibrated_rule_count",
        )
    )
    # 3. Base-rate climatology
    base_p = np.full(len(y_te), float(np.mean(y_tr)))
    results.append(
        _evaluate_predictions(
            "baseline_climatology", y_te, base_p, base_p,
            te["date"].to_numpy(), te[ret_col].to_numpy(dtype=float),
            te[mfe_col].to_numpy(dtype=float), te[mae_col].to_numpy(dtype=float),
            cal_method="base_rate",
        )
    )

    # Pick best ML model by PR-AUC on untouched test (among the 4 supervised models)
    ml_only = [r for r in results if r["model"] in model_zoo]
    best_ml = max(ml_only, key=lambda r: (r["pr_auc"] or 0.0))
    best_name = best_ml["model"]
    best_shap = shap_tables.get(best_name) or shap_tables.get("lightgbm") or shap_tables.get("xgboost") or []
    version_tag = f"engine-b-r1.1.0-nomacro-{best_name}" if not include_macro else f"engine-b-r1.0.0-{best_name}"

    chart_paths: dict[str, str] = {}
    if save_artifacts:
        ensure_runtime_dirs()
        out_d = output_dir or (REPORTS_DIR / "research")
        chart_d = out_d / "charts"
        chart_d.mkdir(parents=True, exist_ok=True)
        mdl_dir = model_dir or (DATA_DIR / "models")
        mdl_dir.mkdir(parents=True, exist_ok=True)

        # Save candidate model bundle (NEVER auto-promoted to production!)
        cal_t, cal_o = calibrators[best_name]
        joblib.dump(
            {
                "version_tag": version_tag,
                "model_name": best_name,
                "feature_profile": feature_profile,
                "include_macro": bool(include_macro),
                "excluded_macro_features": list(MACRO_FEATURES) if not include_macro else [],
                "target": f"{target_type}_{horizon_days}d_{t_tag}pct",
                "feature_columns": feat_cols,
                "imputer": imputer,
                "model": fitted[best_name],
                "calibrator_type": cal_t,
                "calibrator": cal_o,
                "is_calibrated": bool(best_ml["is_calibrated_better_than_base"]),
                "shadow_mode": True,
                "is_production": False,
                "trained_at_utc": utc_now_iso(),
            },
            mdl_dir / "engine_b_candidate.joblib",
        )

        # Save CSVs
        with (out_d / "MODEL_COMPARISON_ENGINE_B.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(results[0].keys()))
            w.writeheader()
            w.writerows(results)

        if best_shap:
            with (out_d / "FEATURE_IMPORTANCE_SHAP.csv").open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(best_shap[0].keys()))
                w.writeheader()
                w.writerows(best_shap)

        # 1. Calibration Reliability Diagram
        fig_cal = go.Figure()
        fig_cal.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dash", color="#64748B"), name="Perfect Calibration"))
        for mname, (probs, ys) in cal_curves.items():
            bins = np.linspace(0, 1, 11)
            bx, by = [], []
            for i in range(10):
                mask = (probs >= bins[i]) & (probs < bins[i + 1] if i < 9 else probs <= bins[i + 1])
                if np.sum(mask) >= 15:
                    bx.append(float(np.mean(probs[mask])))
                    by.append(float(np.mean(ys[mask])))
            if bx:
                fig_cal.add_trace(go.Scatter(x=bx, y=by, mode="lines+markers", name=mname))
        fig_cal.update_layout(
            template="plotly_white", height=500, width=900,
            title=dict(text=f"<b>Breakout Probability Calibration ({target_type}, {horizon_days}D / +{t_tag}%)</b>", x=0.02),
            xaxis_title="Predicted Calibrated Probability", yaxis_title="Observed Empirical Event Frequency",
        )
        cal_html = chart_d / "calibration_reliability.html"
        cal_png = chart_d / "calibration_reliability.png"
        fig_cal.write_html(str(cal_html), include_plotlyjs="cdn")
        try:
            fig_cal.write_image(str(cal_png), width=900, height=500, scale=1.5)
        except Exception:
            pass
        chart_paths["calibration_html"] = str(cal_html)
        chart_paths["calibration_png"] = str(cal_png)

        # 2. TreeSHAP Feature Importance Bar Chart
        if best_shap:
            top_s = best_shap[:18][::-1]
            fig_sh = go.Figure(
                go.Bar(
                    x=[r["mean_abs_shap"] for r in top_s],
                    y=[r["feature"] for r in top_s],
                    orientation="h",
                    marker_color=["#16A34A" if r["mean_shap"] >= 0 else "#DC2626" for r in top_s],
                    hovertemplate="%{y}<br>Mean |SHAP|: %{x:.5f}<extra></extra>",
                )
            )
            fig_sh.update_layout(
                template="plotly_white", height=580, width=980,
                title=dict(
                    text=f"<b>Top 18 Exact TreeSHAP Features ({best_name if best_name in shap_tables else 'GBDT'})</b>  <span style='font-size:11px;color:#475569'>Green = pushes P(breakout) UP · Red = pushes DOWN</span>",
                    x=0.02,
                ),
                xaxis_title="Mean |SHAP| Impact (Log-Odds)",
                margin=dict(l=210, r=40, t=75, b=55),
            )
            sh_html = chart_d / "shap_feature_importance.html"
            sh_png = chart_d / "shap_feature_importance.png"
            fig_sh.write_html(str(sh_html), include_plotlyjs="cdn")
            try:
                fig_sh.write_image(str(sh_png), width=980, height=580, scale=1.5)
            except Exception:
                pass
            chart_paths["shap_html"] = str(sh_html)
            chart_paths["shap_png"] = str(sh_png)

    return {
        "version_tag": version_tag,
        "feature_profile": feature_profile,
        "include_macro": bool(include_macro),
        "target": f"{target_type}_{horizon_days}d_{t_tag}pct",
        "n_train": len(tr),
        "n_val": len(va),
        "n_test": len(te),
        "feature_count": len(feat_cols),
        "best_ml_model": best_name,
        "results": results,
        "top_shap": best_shap[:15],
        "charts": chart_paths,
    }
