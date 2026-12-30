# Pre-Breakout Pattern Discovery & Predictive Event Detection Report (R1–R5)

> **Generated (UTC):** 2026-12-30T00:51:28 | **Universe:** `75` US stocks across `15` sectors | **Panel Rows:** `15,075` (stride `5` trading days)
> **Purged Splits (20D):** Train `8,700` · Val `2,625` · Untouched Test `3,000` | **Prior Engine A Rows Untouched:** `56/56` (`56/56` SHA-256 valid)
> **Feature Profile:** `F3_price_vol_sector_no_macro` (`include_macro=False`, `shadow_mode=True`, `is_production=False`)
> **Governance:** Production `v1.0.0` weights (`25/20/15/15/10/10/5`) and Phase 12 automations remain **UNMODIFIED / NOT ACTIVATED**.

## 1. Historical Rally Matrix (All 5 Horizons × 4 Thresholds)

| Horizon | Threshold | n | Realized Base % | Clean (Stop-First) % | Prep Stage Hit % (n) | Confirmed Hit % (n) | Base Stage Hit % (n) | Failed Stage Hit % (n) |
|---:|---:|---:|---:|---:|---|---|---|---|
| 5D | +5% | 15,000 | 8.59% | 15.9% | 7.28% (1991) | 9.13% (460) | 8.28% (1353) | 8.88% (2726) |
| 5D | +10% | 15,000 | 1.39% | 2.51% | 1.0% (1991) | 1.74% (460) | 1.63% (1353) | 1.5% (2726) |
| 5D | +15% | 15,000 | 0.28% | 0.52% | 0.15% (1991) | 0.43% (460) | 0.15% (1353) | 0.37% (2726) |
| 5D | +20% | 15,000 | 0.1% | 0.16% | 0.0% (1991) | 0.43% (460) | 0.07% (1353) | 0.18% (2726) |
| 10D | +5% | 14,925 | 17.74% | 31.81% | 16.03% (1990) | 21.44% (457) | 17.72% (1343) | 17.19% (2693) |
| 10D | +10% | 14,925 | 4.44% | 8.23% | 4.17% (1990) | 6.13% (457) | 3.87% (1343) | 4.75% (2693) |
| 10D | +15% | 14,925 | 1.27% | 2.33% | 1.16% (1990) | 2.63% (457) | 1.27% (1343) | 1.3% (2693) |
| 10D | +20% | 14,925 | 0.41% | 0.72% | 0.3% (1990) | 1.31% (457) | 0.3% (1343) | 0.41% (2693) |
| 20D | +5% | 14,775 | 28.05% | 48.64% | 26.58% (1979) | 30.04% (456) | 26.3% (1323) | 30.4% (2671) |
| 20D | +10% | 14,775 | 11.55% | 20.05% | 10.86% (1979) | 13.38% (456) | 10.05% (1323) | 13.37% (2671) |
| 20D | +15% | 14,775 | 4.25% | 7.82% | 4.14% (1979) | 6.58% (456) | 3.85% (1323) | 5.24% (2671) |
| 20D | +20% | 14,775 | 1.78% | 3.08% | 1.41% (1979) | 3.07% (456) | 1.51% (1323) | 2.1% (2671) |
| 40D | +5% | 14,475 | 37.26% | 61.24% | 35.64% (1967) | 38.19% (453) | 36.07% (1292) | 38.57% (2598) |
| 40D | +10% | 14,475 | 21.66% | 35.27% | 20.59% (1967) | 19.87% (453) | 20.67% (1292) | 23.17% (2598) |
| 40D | +15% | 14,475 | 11.62% | 19.01% | 10.63% (1967) | 11.48% (453) | 10.29% (1292) | 12.59% (2598) |
| 40D | +20% | 14,475 | 6.47% | 10.38% | 6.25% (1967) | 6.84% (453) | 5.11% (1292) | 7.39% (2598) |
| 60D | +5% | 14,175 | 43.25% | 65.45% | 40.0% (1935) | 45.15% (423) | 44.49% (1270) | 42.63% (2536) |
| 60D | +10% | 14,175 | 29.02% | 43.83% | 26.82% (1935) | 30.02% (423) | 30.24% (1270) | 28.79% (2536) |
| 60D | +15% | 14,175 | 17.76% | 27.36% | 15.76% (1935) | 19.62% (423) | 19.21% (1270) | 18.26% (2536) |
| 60D | +20% | 14,175 | 10.75% | 16.51% | 9.61% (1935) | 11.11% (423) | 10.0% (1270) | 11.51% (2536) |

## 2. Historical Rally Characteristics (20D / +10% Realized — Top 15 Features by Effect Size)

| Feature | Core 12? | Rally Median | Non-Rally Median | Hard Neg Median | Cohen's d | Mann-Whitney p |
|---|---|---:|---:|---:|---:|---:|
| `pct_from_52w_high` | Yes | -13.4955 | -9.2145 | -4.3471 | -0.4084 | 0.0 |
| `bb_width` | No | 0.1169 | 0.0922 | 0.0876 | 0.389 | 0.0 |
| `log_dollar_vol_20d` | No | 20.7807 | 20.5357 | 20.5842 | 0.3117 | 0.0 |
| `ema_spread_pct` | Yes | 7.6136 | 6.189 | 7.8449 | 0.3017 | 0.0 |
| `pct_from_20d_high` | Yes | -4.7474 | -3.6913 | -2.1739 | -0.2635 | 0.0 |
| `pos_52w_range` | Yes | 0.6181 | 0.6898 | 0.8636 | -0.2118 | 0.0 |
| `obv_slope_60d` | Yes | 0.0005 | 0.036 | 0.1034 | -0.1833 | 0.0 |
| `ema_alignment_code` | Yes | 0.0 | 1.0 | 1.0 | -0.1827 | 0.0 |
| `yield_curve_10y2y` | No | 0.32 | 0.17 | 0.1 | 0.1706 | 0.0 |
| `vix_level` | No | 16.64 | 16.56 | 16.27 | 0.1683 | 4.3e-05 |
| `rsi_avg_20d` | Yes | 50.5096 | 52.3969 | 58.0319 | -0.1599 | 0.0 |
| `dff_level` | No | 4.33 | 4.33 | 4.58 | -0.1412 | 0.0 |
| `dgs10_level` | No | 4.29 | 4.26 | 4.25 | 0.1356 | 1e-06 |
| `obv_slope_20d` | Yes | -0.0025 | 0.0349 | 0.1487 | -0.1313 | 1e-06 |
| `higher_lows_freq_20d` | Yes | 0.55 | 0.55 | 0.6 | -0.1103 | 6e-05 |

## 3. Unsupervised Pattern Discovery (PCA + 4 Clustering Methods)

- **PCA Explained Variance (PC1–PC6):** `[37.88, 15.95, 9.99, 8.12, 6.99, 4.27]`
- **PC1 Top Loadings:** `[('dist_ema50_pct', 0.425), ('dist_ema20_pct', 0.416), ('rsi_14', 0.347), ('mom_60d', 0.346), ('up_down_vol_ratio_20d', 0.319)]`
- **Honest Separation Verdict:** **Weak-to-moderate continuous manifold (clusters overlap; do NOT treat as hard discrete buckets)**

| Method | Clusters | Noise % | Silhouette | Davies-Bouldin | Calinski-Harabasz | Val ARI | Rally Chi² p |
|---|---:|---:|---:|---:|---:|---:|---:|
| `kmeans_k3` | 3 | 0.0% | 0.1944 | 1.5403 | 839.2 | 0.6658 | 0.0 |
| `kmeans_k4` | 4 | 0.0% | 0.1606 | 1.7004 | 687.8 | 0.3831 | 0.0 |
| `kmeans_k5` | 5 | 0.0% | 0.1648 | 1.6427 | 614.1 | 0.2222 | 0.0 |
| `kmeans_k6` | 6 | 0.0% | 0.1603 | 1.6348 | 554.4 | 0.2391 | 0.0 |
| `gmm_k3` | 3 | 0.0% | 0.1371 | 2.3122 | 449.5 | 0.7544 | 0.0 |
| `gmm_k4` | 4 | 0.0% | 0.1212 | 1.9124 | 461.2 | 0.5094 | 0.0 |
| `gmm_k5` | 5 | 0.0% | 0.1145 | 1.8965 | 418.1 | 0.3234 | 0.0 |
| `gmm_k6` | 6 | 0.0% | 0.1059 | 1.9603 | 407.1 | 0.4615 | 0.0 |
| `hierarchical_ward_k4` | 4 | 0.0% | 0.1482 | 1.7177 | 386.9 | None | 0.011996 |
| `hdbscan_density` | 0 | 100.0% | None | None | None | None | None |

### Best K-Means Empirical Clusters (Train Centroid → Out-of-Sample Val Rally Rate)

| Cluster | Empirical Label | Train n | Train Rally % | Val n | Val Rally % | Val Avg 20D Ret % | pos52w | rng10d | volContr | RSI | mom60d |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C0 | Base Building / Mid-Range | 3985 | 9.51% | 1346 | 11.29% | 1.94% | 0.68 | 0.169 | 0.923 | 51.3 | 2.26% |
| C1 | Momentum / Trend Continuation | 2616 | 9.02% | 771 | 15.05% | 2.26% | 0.922 | 0.202 | 0.989 | 65.7 | 13.92% |
| C2 | Mixed / Transitional Behavior | 2099 | 14.82% | 508 | 12.6% | 1.46% | 0.373 | 0.248 | 1.115 | 37.6 | -7.31% |

## 4. Engine B Model Comparison — Primary Target (20D / +10% Realized)
- **Target:** `realized_20d_10pct` | **Train:** `8,700` · **Val:** `2,625` · **Untouched Test:** `2,700` | **Features:** `41`

| Model | Calibrator | Base % | PR-AUC | ROC-AUC | Brier | Brier Skill | ECE | Prec % | Rec % | F1 | FPR % | Top-5 Prec % | Top-5 Net Ret % | Top-5 MFE / MAE | Cal > Base? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `logistic_regression` | isotonic | 13.81% | 0.2359 | 0.6582 | 0.1166 | 0.0203 | 0.0073 | 22.1% | 56.3% | 0.3172 | 31.8% | 28.3% | 2.92% | +13.68% / -9.7% | Yes |
| `random_forest` | isotonic | 13.81% | 0.2154 | 0.646 | 0.116 | 0.0257 | 0.0124 | 17.8% | 76.4% | 0.2892 | 56.4% | 27.8% | 3.3% | +12.37% / -8.74% | Yes |
| `xgboost` | isotonic | 13.81% | 0.2124 | 0.6162 | 0.1165 | 0.0215 | 0.0095 | 18.8% | 48.5% | 0.2706 | 33.7% | 26.7% | 2.63% | +12.02% / -9.0% | Yes |
| `lightgbm` | isotonic | 13.81% | 0.2009 | 0.6197 | 0.1177 | 0.0118 | 0.0153 | 18.9% | 48.8% | 0.2727 | 33.5% | 22.8% | 2.22% | +12.1% / -8.89% | Yes |
| `baseline_stock_analyst_v1` | uncalibrated_score | 13.81% | 0.1123 | 0.411 | 0.4074 | -2.4214 | 0.5032 | 8.6% | 18.0% | 0.1165 | 30.5% | 6.1% | -0.57% | +6.11% / -5.88% | No |
| `baseline_article_12_rules` | uncalibrated_rule_count | 13.81% | 0.1144 | 0.4064 | 0.3692 | -2.1011 | 0.44 | 10.3% | 24.1% | 0.1442 | 33.7% | 8.3% | -0.88% | +6.43% / -6.54% | No |
| `baseline_climatology` | base_rate | 13.81% | 0.1381 | 0.5 | 0.1201 | -0.0084 | 0.0317 | 13.8% | 100.0% | 0.2428 | 100.0% | 15.0% | 1.22% | +7.3% / -5.62% | No |

## 5. Engine B Model Comparison — Secondary Target (10D / +5% Realized)
- **Target:** `realized_10d_5pct` | **Train:** `8,850` · **Val:** `2,775` · **Untouched Test:** `2,850` | **Features:** `41`

| Model | Calibrator | Base % | PR-AUC | ROC-AUC | Brier | Brier Skill | ECE | Prec % | Rec % | F1 | FPR % | Top-5 Prec % | Top-5 Net Ret % | Top-5 MFE / MAE | Cal > Base? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `logistic_regression` | isotonic | 20.49% | 0.2827 | 0.621 | 0.1591 | 0.0233 | 0.0113 | 30.8% | 30.3% | 0.3057 | 17.5% | 33.2% | 0.98% | +9.19% / -7.66% | Yes |
| `random_forest` | isotonic | 20.49% | 0.276 | 0.6149 | 0.1591 | 0.0234 | 0.0087 | 28.9% | 28.9% | 0.2891 | 18.4% | 33.2% | 1.43% | +8.83% / -6.6% | Yes |
| `xgboost` | isotonic | 20.49% | 0.2778 | 0.6058 | 0.1611 | 0.0111 | 0.013 | 30.1% | 32.4% | 0.3119 | 19.4% | 30.0% | 1.17% | +8.2% / -6.55% | Yes |
| `lightgbm` | isotonic | 20.49% | 0.2984 | 0.6176 | 0.1592 | 0.0231 | 0.0115 | 25.6% | 64.4% | 0.3665 | 48.2% | 33.2% | 2.0% | +8.64% / -6.13% | Yes |
| `baseline_stock_analyst_v1` | uncalibrated_score | 20.49% | 0.1845 | 0.4569 | 0.3835 | -1.3537 | 0.4355 | 16.7% | 23.1% | 0.1942 | 29.6% | 14.2% | -0.45% | +4.12% / -4.44% | No |
| `baseline_article_12_rules` | uncalibrated_rule_count | 20.49% | 0.1814 | 0.4384 | 0.3587 | -1.2019 | 0.3866 | 16.6% | 25.9% | 0.2019 | 33.6% | 14.7% | -0.33% | +4.51% / -4.69% | No |
| `baseline_climatology` | base_rate | 20.49% | 0.2049 | 0.5 | 0.1641 | -0.0074 | 0.0347 | 20.5% | 100.0% | 0.3401 | 100.0% | 17.4% | 0.37% | +4.82% / -4.16% | No |

## 6. Top 15 Exact TreeSHAP Features (20D / +10% Target)

| Rank | Feature | Mean |SHAP| | Mean Signed SHAP (Direction) |
|---:|---|---:|---:|
| 1 | `pct_from_52w_high` | 0.25697 | +0.11436 |
| 2 | `bb_width` | 0.21737 | +0.08884 |
| 3 | `log_dollar_vol_20d` | 0.20389 | +0.10904 |
| 4 | `sector_delta_prebreakout_4w` | 0.14914 | +0.00616 |
| 5 | `ema_spread_pct` | 0.10136 | +0.03503 |
| 6 | `obv_slope_60d` | 0.0834 | +0.00507 |
| 7 | `rs_spy_60d` | 0.08323 | -0.03958 |
| 8 | `rs_spy_20d` | 0.07618 | +0.00185 |
| 9 | `atr_contraction_10_50` | 0.07461 | -0.00522 |
| 10 | `bb_width_pctile_120` | 0.06349 | +0.00304 |
| 11 | `rsi_slope_5d` | 0.06272 | -0.00243 |
| 12 | `dist_ema200_pct` | 0.05875 | +0.00144 |
| 13 | `rs_spy_slope_20d` | 0.05785 | -0.03075 |
| 14 | `mom_60d` | 0.05548 | +0.02138 |
| 15 | `vcp_tightness_ratio` | 0.05188 | +0.00322 |

## 7. Historical Case Studies (Untouched Test Set)
- **Successful Pre-Breakout:** `AMD` on `2026-03-19` (Fwd 20D: `+35.87%`) — `charts/example_successful_prebreakout.png`
- **Failed Pre-Breakout:** `CRM` on `2026-10-22` (Fwd 20D: `-26.26%`) — `charts/example_failed_prebreakout.png`

## 8. Generated Research Charts & Live Engine B Persistence
- `charts/cluster_discovery.html` / `.png`
- `charts/sector_rotation_heatmap.html` / `.png`
- `charts/calibration_reliability.html` / `.png`
- `charts/shap_feature_importance.html` / `.png`
- `charts/example_successful_prebreakout.html` / `.png`
- `charts/example_failed_prebreakout.html` / `.png`
- **Immutable Engine B `live_forward` Event Predictions Persisted:** `10` rows in `breakout_event_predictions` (strictly separate from Engine A `predictions`).
- **Note on Sector Signals:** All technical OBV/up-down volume signals are classified strictly as *observed accumulation-like behavior*, distinct from verified SEC 13F / Form 4 institutional filings.
