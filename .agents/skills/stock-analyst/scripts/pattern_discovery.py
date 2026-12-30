"""Unsupervised Pre-Breakout Pattern Discovery (R3).

Compares PCA + 4 unsupervised clustering methods fit STRICTLY on chronological Train:
1. K-Means (k = 3..6)
2. Gaussian Mixture Models (BIC / Silhouette)
3. Hierarchical Agglomerative Clustering (Ward linkage)
4. HDBSCAN (density-based, detects natural clusters + noise points)

Validates clusters honestly using Silhouette, Davies-Bouldin, Calinski-Harabasz,
Temporal Stability (Adjusted Rand Index Train-projected vs Val-refit), and Chi-Square
test of forward rally rate differences. Does NOT force clusters when unsupported!
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy import stats
from sklearn.cluster import HDBSCAN, AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture
from sklearn.neighbors import NearestCentroid
from sklearn.preprocessing import RobustScaler

from common import REPORTS_DIR, ensure_runtime_dirs, get_logger
from prebreakout_features import CORE_12_FEATURES

logger = get_logger("stock_analyst.pattern_discovery")

CLUSTER_FEATURES: list[str] = [
    "pos_52w_range",
    "range_10d_vs_52w",
    "higher_lows_freq_20d",
    "ema_spread_pct",
    "dist_ema20_pct",
    "dist_ema50_pct",
    "rsi_14",
    "rsi_slope_5d",
    "vol_contraction_10_50",
    "up_down_vol_ratio_20d",
    "obv_slope_20d",
    "pct_from_52w_high",
    "mom_60d",
    "atr_contraction_10_50",
    "bb_width_pctile_120",
]


def _rally_chi2_p(labels: np.ndarray, y: np.ndarray) -> float | None:
    valid = (labels >= 0) & (~np.isnan(y))
    if np.sum(valid) < 50:
        return None
    lv = labels[valid]
    yv = y[valid].astype(int)
    uniq = np.unique(lv)
    if len(uniq) < 2:
        return None
    ct = pd.crosstab(lv, yv)
    if ct.shape[1] < 2:
        return None
    try:
        _, pval, _, _ = stats.chi2_contingency(ct)
        return round(float(pval), 6)
    except Exception:
        return None


def _safe_metrics(X: np.ndarray, labels: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    non_noise = labels >= 0
    noise_pct = float(np.mean(~non_noise) * 100.0)
    uniq = np.unique(labels[non_noise])
    if len(uniq) < 2 or np.sum(non_noise) < 50:
        return {
            "n_clusters": int(len(uniq)),
            "noise_pct": round(noise_pct, 2),
            "silhouette": None,
            "davies_bouldin": None,
            "calinski_harabasz": None,
            "chi2_rally_p": None,
        }
    # Sample silhouette if > 2500 rows for CPU speed
    idx = np.where(non_noise)[0]
    if len(idx) > 2500:
        rng = np.random.default_rng(42)
        idx = rng.choice(idx, size=2500, replace=False)
    Xs, ls = X[idx], labels[idx]
    return {
        "n_clusters": int(len(uniq)),
        "noise_pct": round(noise_pct, 2),
        "silhouette": round(float(silhouette_score(Xs, ls)), 4),
        "davies_bouldin": round(float(davies_bouldin_score(Xs, ls)), 4),
        "calinski_harabasz": round(float(calinski_harabasz_score(Xs, ls)), 1),
        "chi2_rally_p": _rally_chi2_p(labels, y),
    }


def _describe_cluster(profile: pd.Series) -> str:
    """Empirically describe a cluster centroid WITHOUT forcing unjustified labels."""
    pos52 = float(profile.get("pos_52w_range", 0.5))
    rng10 = float(profile.get("range_10d_vs_52w", 0.3))
    mom = float(profile.get("mom_60d", 0.0))
    rsi = float(profile.get("rsi_14", 50.0))
    vol_c = float(profile.get("vol_contraction_10_50", 1.0))

    if pos52 >= 0.72 and rng10 <= 0.25 and vol_c <= 0.96:
        return "Tight High-Range Compression"
    if mom >= 8.0 and rsi >= 58.0:
        return "Momentum / Trend Continuation"
    if pos52 <= 0.35 and mom < -2.0:
        return "Distressed / Lower Range"
    if rng10 <= 0.30 and 0.40 <= pos52 <= 0.72:
        return "Base Building / Mid-Range"
    return "Mixed / Transitional Behavior"


def run_pattern_discovery(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    target_col: str = "y_realized_20d_10",
    features: list[str] | None = None,
    output_dir: Path | None = None,
    save_artifacts: bool = True,
) -> dict[str, Any]:
    """Run PCA + KMeans / GMM / Hierarchical / HDBSCAN strictly Train -> Val."""
    feat_cols = [f for f in (features or CLUSTER_FEATURES) if f in train_df.columns]
    imputer = SimpleImputer(strategy="median")
    scaler = RobustScaler()

    X_tr_raw = imputer.fit_transform(train_df[feat_cols])
    X_tr = np.clip(scaler.fit_transform(X_tr_raw), -5.0, 5.0)
    y_tr = train_df[target_col].to_numpy(dtype=float) if target_col in train_df.columns else np.full(len(train_df), np.nan)

    X_va_raw = imputer.transform(val_df[feat_cols])
    X_va = np.clip(scaler.transform(X_va_raw), -5.0, 5.0)
    y_va = val_df[target_col].to_numpy(dtype=float) if target_col in val_df.columns else np.full(len(val_df), np.nan)

    # PCA fit strictly on Train
    n_pca = min(6, len(feat_cols))
    pca = PCA(n_components=n_pca, random_state=42)
    Z_tr = pca.fit_transform(X_tr)
    Z_va = pca.transform(X_va)
    pca_var = [round(float(x * 100.0), 2) for x in pca.explained_variance_ratio_]

    # Top loadings for PC1 & PC2
    loadings_pc1 = sorted(zip(feat_cols, pca.components_[0]), key=lambda kv: abs(kv[1]), reverse=True)[:5]
    loadings_pc2 = sorted(zip(feat_cols, pca.components_[1]), key=lambda kv: abs(kv[1]), reverse=True)[:5]

    method_rows: list[dict[str, Any]] = []
    best_kmeans = None
    best_km_sil = -1.0
    best_km_labels_tr = None
    best_km_labels_va = None

    # 1. K-Means sweep (k=3..6)
    for k in (3, 4, 5, 6):
        km = KMeans(n_clusters=k, n_init=15, random_state=42)
        ltr = km.fit_predict(Z_tr)
        lva_proj = km.predict(Z_va)
        km_va_refit = KMeans(n_clusters=k, n_init=15, random_state=42).fit_predict(Z_va)
        ari = round(float(adjusted_rand_score(lva_proj, km_va_refit)), 4)
        m_tr = _safe_metrics(Z_tr, ltr, y_tr)
        method_rows.append({"method": f"kmeans_k{k}", **m_tr, "val_temporal_ari": ari})
        if (m_tr["silhouette"] or -1.0) > best_km_sil:
            best_km_sil = m_tr["silhouette"] or -1.0
            best_kmeans = km
            best_km_labels_tr = ltr
            best_km_labels_va = lva_proj

    # 2. Gaussian Mixture Models (BIC selection k=3..6)
    best_gmm = None
    best_bic = float("inf")
    for k in (3, 4, 5, 6):
        gmm = GaussianMixture(n_components=k, covariance_type="full", random_state=42, n_init=3)
        ltr = gmm.fit_predict(Z_tr)
        bic = gmm.bic(Z_tr)
        lva_proj = gmm.predict(Z_va)
        gmm_va_refit = GaussianMixture(n_components=k, covariance_type="full", random_state=42, n_init=2).fit_predict(Z_va)
        ari = round(float(adjusted_rand_score(lva_proj, gmm_va_refit)), 4)
        m_tr = _safe_metrics(Z_tr, ltr, y_tr)
        method_rows.append({"method": f"gmm_k{k}", **m_tr, "val_temporal_ari": ari, "bic": round(float(bic), 1)})
        if bic < best_bic:
            best_bic = bic
            best_gmm = gmm

    # 3. Hierarchical Agglomerative (Ward) on capped train subsample for speed
    rng = np.random.default_rng(42)
    h_idx = rng.choice(len(Z_tr), size=min(len(Z_tr), 1800), replace=False)
    Z_h = Z_tr[h_idx]
    y_h = y_tr[h_idx]
    agg = AgglomerativeClustering(n_clusters=4, linkage="ward")
    lh_tr = agg.fit_predict(Z_h)
    nc = NearestCentroid().fit(Z_h, lh_tr)
    lh_va = nc.predict(Z_va)
    m_h = _safe_metrics(Z_h, lh_tr, y_h)
    method_rows.append({"method": "hierarchical_ward_k4", **m_h, "val_temporal_ari": None})

    # 4. HDBSCAN (density-based, natural cluster count + noise)
    hdb_idx = rng.choice(len(Z_tr), size=min(len(Z_tr), 2500), replace=False)
    Z_d = Z_tr[hdb_idx]
    y_d = y_tr[hdb_idx]
    hdb = HDBSCAN(min_cluster_size=max(30, len(Z_d) // 35), min_samples=10)
    ld_tr = hdb.fit_predict(Z_d)
    m_d = _safe_metrics(Z_d, ld_tr, y_d)
    method_rows.append({"method": "hdbscan_density", **m_d, "val_temporal_ari": None})

    # Characterize best K-Means clusters empirically on Train + out-of-sample Val rally rate
    cluster_profiles: list[dict[str, Any]] = []
    if best_kmeans is not None and best_km_labels_tr is not None:
        tr_work = train_df[feat_cols].copy()
        tr_work["_cluster"] = best_km_labels_tr
        tr_work["_y"] = y_tr
        va_work = val_df[feat_cols].copy()
        va_work["_cluster"] = best_km_labels_va
        va_work["_y"] = y_va
        va_ret = val_df["fwd_ret_20d"].to_numpy(dtype=float) if "fwd_ret_20d" in val_df.columns else np.full(len(val_df), np.nan)
        va_work["_fwd_ret"] = va_ret

        for cid in sorted(tr_work["_cluster"].unique()):
            sub_tr = tr_work[tr_work["_cluster"] == cid]
            sub_va = va_work[va_work["_cluster"] == cid]
            med_prof = sub_tr[feat_cols].median()
            lbl = _describe_cluster(med_prof)
            cluster_profiles.append(
                {
                    "cluster_id": int(cid),
                    "empirical_label": lbl,
                    "train_n": len(sub_tr),
                    "train_rally_rate_pct": round(float(sub_tr["_y"].dropna().mean() * 100.0), 2) if sub_tr["_y"].notna().any() else None,
                    "val_n": len(sub_va),
                    "val_rally_rate_pct": round(float(sub_va["_y"].dropna().mean() * 100.0), 2) if sub_va["_y"].notna().any() else None,
                    "val_avg_20d_ret_pct": round(float(sub_va["_fwd_ret"].dropna().mean() * 100.0), 2) if sub_va["_fwd_ret"].notna().any() else None,
                    "pos_52w_med": round(float(med_prof.get("pos_52w_range", np.nan)), 3),
                    "range_10d_med": round(float(med_prof.get("range_10d_vs_52w", np.nan)), 3),
                    "vol_contr_med": round(float(med_prof.get("vol_contraction_10_50", np.nan)), 3),
                    "rsi_med": round(float(med_prof.get("rsi_14", np.nan)), 1),
                    "mom_60d_med": round(float(med_prof.get("mom_60d", np.nan)), 2),
                }
            )

    best_sil = best_km_sil
    separation_verdict = (
        "Moderate/clear natural separation" if best_sil >= 0.25
        else ("Weak-to-moderate continuous manifold (clusters overlap; do NOT treat as hard discrete buckets)" if best_sil >= 0.12
              else "Weak separation — features form a continuous cloud rather than discrete clusters")
    )

    chart_paths = {}
    if save_artifacts and best_kmeans is not None:
        ensure_runtime_dirs()
        out_d = output_dir or (REPORTS_DIR / "research")
        chart_d = out_d / "charts"
        chart_d.mkdir(parents=True, exist_ok=True)

        # Save CSVs
        with (out_d / "CLUSTER_DISCOVERY_REPORT.csv").open("w", newline="", encoding="utf-8") as fh:
            if method_rows:
                keys = sorted({k for r in method_rows for k in r.keys()})
                w = csv.DictWriter(fh, fieldnames=keys)
                w.writeheader()
                w.writerows(method_rows)

        # Generate interactive PCA scatter + Cluster rally-rate bar chart
        s_idx = rng.choice(len(Z_tr), size=min(len(Z_tr), 1800), replace=False)
        fig = make_subplots(
            rows=1, cols=2, column_widths=[0.60, 0.40],
            subplot_titles=(
                f"PCA 2D Projection — Best K-Means (Silhouette={best_sil:.3f})",
                "Out-of-Sample Val Rally Rate by Cluster (20D / +10%)",
            ),
        )
        for cp in cluster_profiles:
            cid = cp["cluster_id"]
            mask = best_km_labels_tr[s_idx] == cid
            fig.add_trace(
                go.Scatter(
                    x=Z_tr[s_idx[mask], 0],
                    y=Z_tr[s_idx[mask], 1],
                    mode="markers",
                    marker=dict(size=4.5, opacity=0.65),
                    name=f"C{cid}: {cp['empirical_label']}",
                ),
                row=1, col=1,
            )
        fig.add_trace(
            go.Bar(
                x=[f"C{cp['cluster_id']}" for cp in cluster_profiles],
                y=[cp["val_rally_rate_pct"] or 0.0 for cp in cluster_profiles],
                text=[f"{cp['val_rally_rate_pct']}%" for cp in cluster_profiles],
                textposition="outside",
                marker_color="#2563EB",
                name="Val Rally Rate %",
                showlegend=False,
            ),
            row=1, col=2,
        )
        fig.update_layout(
            template="plotly_white",
            height=540,
            width=1200,
            title=dict(
                text=f"<b>Unsupervised Pre-Breakout Cluster Discovery</b>  <span style='font-size:11px;color:#475569'>{separation_verdict}</span>",
                x=0.02,
            ),
            legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5, font=dict(size=9.5)),
            margin=dict(l=50, r=40, t=75, b=115),
        )
        fig.update_xaxes(title_text=f"PC1 ({pca_var[0]:.1f}% var)", row=1, col=1)
        fig.update_yaxes(title_text=f"PC2 ({pca_var[1]:.1f}% var)", row=1, col=1)
        fig.update_yaxes(title_text="20D / +10% Rally Rate (%)", row=1, col=2)

        html_p = chart_d / "cluster_discovery.html"
        png_p = chart_d / "cluster_discovery.png"
        fig.write_html(str(html_p), include_plotlyjs="cdn")
        try:
            fig.write_image(str(png_p), width=1200, height=540, scale=1.5)
        except Exception as exc:
            logger.warning("Cluster PNG export fallback: %s", exc)
        chart_paths = {"html_path": str(html_p), "png_path": str(png_p)}

    return {
        "features_used": feat_cols,
        "pca_explained_variance_pct": pca_var,
        "pc1_top_loadings": [(k, round(float(v), 3)) for k, v in loadings_pc1],
        "pc2_top_loadings": [(k, round(float(v), 3)) for k, v in loadings_pc2],
        "separation_verdict": separation_verdict,
        "methods": method_rows,
        "cluster_profiles": cluster_profiles,
        "fitted_bundle": {"imputer": imputer, "scaler": scaler, "pca": pca, "kmeans": best_kmeans, "features": feat_cols},
        "charts": chart_paths,
    }
