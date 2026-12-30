# Engine B Macro-Feature Ablation Report

> **Generated (UTC):** 2026-12-30T00:43:25 | **Universe:** `75` US stocks / `15` sectors | **Panel Rows:** `15,075` (stride `5` trading days, `75/75` loaded from Parquet cache)
> **Engine A DB Integrity (Read-Only Check):** `56 -> 56` rows (`56 -> 56` SHA-256 chart hashes valid)
> **Governance:** Production `v1.0.0` scoring weights (`25/20/15/15/10/10/5`) untouched; candidate model NOT promoted; Phase 12 automations NOT created/activated.

## Why This Ablation Exists

In R4, exact TreeSHAP ranked macro regime features (`dgs10_level`, `dff_level`, `yield_curve_10y2y`, `vix_slope_20d`, `vix_level`) among the top 10 features. Because those 5 macro series are identical across every stock on any given date `t`, a model could achieve strong *pooled* PR-AUC / ROC-AUC simply by timing broad 2022–2026 market/rate regimes rather than genuinely ranking which individual stocks will outperform cross-sectionally.

This ablation isolates stock-selection skill using **within-date cross-sectional metrics** (`Rank IC`, `Within-Date ROC-AUC`, and `Top-5 Excess Gross Return vs Same-Date Universe`), alongside pooled metrics (`PR-AUC`, `ROC-AUC`, `Brier Skill`, `ECE`).

*(Caveat: `t*` is a naive date-level t-statistic assuming independent dates; overlapping 10D/20D forward-return horizons create autocorrelation, so treat `t*` as directional evidence rather than a strict p-value.)*

### Feature Subsets Tested

- **`F1_core12_only`** (24 cols): Mit Desai core 12 feature group only.
- **`F2_price_vol_rs_no_macro`** (37 cols): Core 12 + volatility/liquidity + RS vs SPY/Sector ETF (NO sector breadth, NO macro).
- **`F3_price_vol_sector_no_macro`** (41 cols): `F2` + 4 normalized sector breadth features (ZERO macro features).
- **`F4_full_with_macro`** (46 cols): `F3` + 5 VIX/FRED macro features (exact R4 model feature set).
- **`F5_macro_only_control`** (5 cols): 5 macro features ONLY (pure regime-timing control; must have zero within-date ranking ability).

### Quick Verdict Summary

- **`20D_+10pct_realized`:** F3 (No-Macro) mean PR-AUC=0.2155, XS-AUC=0.6422, RankIC=+0.0387, Top5-Excess=+1.94% | F4 (+Macro) mean PR-AUC=0.2125, XS-AUC=0.6304, RankIC=+0.0325, Top5-Excess=+1.31% | F5 (Macro-Only) mean PR-AUC=0.1363 (const-pred dates=36/36)
- **`10D_+5pct_realized`:** F3 (No-Macro) mean PR-AUC=0.2819, XS-AUC=0.6371, RankIC=+0.0443, Top5-Excess=+1.07% | F4 (+Macro) mean PR-AUC=0.2824, XS-AUC=0.6324, RankIC=+0.0503, Top5-Excess=+1.30% | F5 (Macro-Only) mean PR-AUC=0.2237 (const-pred dates=38/38)

## Target: `20D_+10pct_realized`

- **Train:** `2022-12-30..2025-04-17` (`n=8,700`, base rate `10.64%`)
- **Val (Calibration):** `2025-06-02..2026-02-04` (`n=2,625`, base rate `12.65%`)
- **Untouched Test:** `2026-03-19..2026-11-27` (`n=2,700`, base rate `13.81%`)
- **Headline Delta (`F4 - F3`):** PR-AUC `-0.0030` · XS-AUC `-0.0118` · Rank IC `-0.0062` · Top-5 Excess `-0.64%`

### Subset Averages (Mean Across 4 ML Models)

| Feature Subset | # Feats | Mean Pooled PR-AUC | Mean Pooled ROC-AUC | Mean BSS | Mean ECE | Mean XS Rank IC | Mean XS ROC-AUC | Mean Top-5 Prec % | Mean Top-5 Net % | Mean Top-5 Excess % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `F1_core12_only` | 24 | 0.2122 | 0.6368 | +0.0179 | 0.0094 | +0.0263 | 0.6411 | 24.0% | +2.49% | +1.61% |
| `F2_price_vol_rs_no_macro` | 37 | 0.2110 | 0.6376 | +0.0211 | 0.0078 | +0.0460 | 0.6455 | 25.8% | +2.75% | +1.86% |
| `F3_price_vol_sector_no_macro` | 41 | 0.2155 | 0.6342 | +0.0192 | 0.0071 | +0.0387 | 0.6422 | 26.0% | +2.82% | +1.94% |
| `F4_full_with_macro` | 46 | 0.2125 | 0.6419 | +0.0074 | 0.0230 | +0.0325 | 0.6304 | 24.9% | +2.19% | +1.31% |
| `F5_macro_only_control` | 5 | 0.1363 | 0.4929 | -0.0062 | 0.0146 | N/A (const) | N/A (const) | 13.8% | +0.88% | +0.00% |

### Full Per-Model Matrix

| Subset | Model | Cal | Pooled PR-AUC | Pooled ROC-AUC | BSS | ECE | XS Rank IC (t*) | % Pos IC | XS ROC-AUC | Top-5 Prec % | Top-5 Net % | Univ Net % | Top-5 Excess % |
|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| `F1_core12_only` | `logistic_regression` | isotonic | 0.2552 | 0.6678 | +0.0325 | 0.0144 | +0.0448 (+0.9) | 61.1% | 0.6665 | 28.3% | +2.46% | +0.88% | +1.58% |
| `F1_core12_only` | `random_forest` | isotonic | 0.2048 | 0.6418 | +0.0163 | 0.0052 | +0.0124 (+0.3) | 61.1% | 0.6428 | 23.9% | +2.81% | +0.88% | +1.92% |
| `F1_core12_only` | `xgboost` | isotonic | 0.1921 | 0.6158 | +0.0135 | 0.0115 | +0.0240 (+0.7) | 61.1% | 0.6293 | 22.2% | +2.68% | +0.88% | +1.80% |
| `F1_core12_only` | `lightgbm` | isotonic | 0.1969 | 0.6218 | +0.0093 | 0.0064 | +0.0242 (+0.6) | 58.3% | 0.6259 | 21.7% | +2.01% | +0.88% | +1.13% |
| `F2_price_vol_rs_no_macro` | `logistic_regression` | isotonic | 0.2344 | 0.6606 | +0.0171 | 0.0044 | +0.0587 (+1.3) | 58.3% | 0.6578 | 28.3% | +3.42% | +0.88% | +2.54% |
| `F2_price_vol_rs_no_macro` | `random_forest` | isotonic | 0.2136 | 0.6476 | +0.0273 | 0.0134 | +0.0404 (+0.9) | 58.3% | 0.6505 | 27.8% | +3.44% | +0.88% | +2.56% |
| `F2_price_vol_rs_no_macro` | `xgboost` | isotonic | 0.1954 | 0.6187 | +0.0220 | 0.0049 | +0.0318 (+0.8) | 58.3% | 0.6340 | 23.3% | +1.58% | +0.88% | +0.70% |
| `F2_price_vol_rs_no_macro` | `lightgbm` | isotonic | 0.2006 | 0.6235 | +0.0180 | 0.0086 | +0.0530 (+1.4) | 61.1% | 0.6398 | 23.9% | +2.54% | +0.88% | +1.66% |
| `F3_price_vol_sector_no_macro` | `logistic_regression` | isotonic | 0.2353 | 0.6580 | +0.0197 | 0.0061 | +0.0541 (+1.2) | 52.8% | 0.6581 | 27.2% | +2.81% | +0.88% | +1.93% |
| `F3_price_vol_sector_no_macro` | `random_forest` | isotonic | 0.2164 | 0.6471 | +0.0242 | 0.0088 | +0.0335 (+0.8) | 58.3% | 0.6488 | 28.3% | +3.46% | +0.88% | +2.58% |
| `F3_price_vol_sector_no_macro` | `xgboost` | isotonic | 0.2055 | 0.6092 | +0.0161 | 0.0052 | +0.0237 (+0.7) | 61.1% | 0.6237 | 24.4% | +2.54% | +0.88% | +1.66% |
| `F3_price_vol_sector_no_macro` | `lightgbm` | isotonic | 0.2050 | 0.6224 | +0.0167 | 0.0083 | +0.0435 (+1.1) | 55.6% | 0.6381 | 23.9% | +2.48% | +0.88% | +1.60% |
| `F4_full_with_macro` | `logistic_regression` | isotonic | 0.2286 | 0.6694 | +0.0072 | 0.0102 | +0.0491 (+1.1) | 55.6% | 0.6628 | 28.9% | +3.00% | +0.88% | +2.12% |
| `F4_full_with_macro` | `random_forest` | isotonic | 0.2141 | 0.6548 | +0.0234 | 0.0232 | +0.0376 (+0.9) | 61.1% | 0.6426 | 25.6% | +2.55% | +0.88% | +1.66% |
| `F4_full_with_macro` | `xgboost` | isotonic | 0.2027 | 0.6205 | +0.0112 | 0.0219 | +0.0133 (+0.3) | 52.8% | 0.6089 | 22.8% | +1.69% | +0.88% | +0.81% |
| `F4_full_with_macro` | `lightgbm` | isotonic | 0.2048 | 0.6228 | -0.0124 | 0.0366 | +0.0300 (+0.8) | 55.6% | 0.6072 | 22.2% | +1.52% | +0.88% | +0.64% |
| `F5_macro_only_control` | `logistic_regression` | platt | 0.1364 | 0.5088 | -0.0130 | 0.0312 | N/A (36 const) | — | — | 13.8% | +0.88% | +0.88% | +0.00% |
| `F5_macro_only_control` | `random_forest` | isotonic | 0.1407 | 0.4937 | -0.0018 | 0.0032 | N/A (36 const) | — | — | 13.8% | +0.88% | +0.88% | +0.00% |
| `F5_macro_only_control` | `xgboost` | isotonic | 0.1382 | 0.4939 | -0.0062 | 0.0147 | N/A (36 const) | — | — | 13.8% | +0.88% | +0.88% | +0.00% |
| `F5_macro_only_control` | `lightgbm` | isotonic | 0.1298 | 0.4754 | -0.0037 | 0.0092 | N/A (36 const) | — | — | 13.8% | +0.88% | +0.88% | +0.00% |
| `REF_baseline` | `baseline_stock_analyst_v1` | uncalibrated_score | 0.1123 | 0.4110 | -2.4214 | 0.5032 | -0.0460 (-1.6) | 50.0% | 0.4447 | 6.1% | -0.57% | +0.88% | -1.46% |
| `REF_baseline` | `baseline_article_12_rules` | uncalibrated_rule_count | 0.1144 | 0.4067 | -2.1004 | 0.4398 | -0.0738 (-2.3) | 36.1% | 0.4382 | 8.3% | -0.88% | +0.88% | -1.76% |
| `REF_baseline` | `baseline_climatology` | base_rate | 0.1381 | 0.5000 | -0.0084 | 0.0317 | N/A (36 const) | — | — | 13.8% | +0.88% | +0.88% | +0.00% |

### Test-Window Temporal Stability (First Half vs Second Half)

| Subset | Model | H1 Base % | H1 Rank IC | H1 XS-AUC | H1 Top-5 Excess | H2 Base % | H2 Rank IC | H2 XS-AUC | H2 Top-5 Excess |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `F2_price_vol_rs_no_macro` | `logistic_regression` | 15.78% | +0.1399 | 0.7154 | +6.26% | 11.85% | -0.0224 | 0.6002 | -1.18% |
| `F2_price_vol_rs_no_macro` | `random_forest` | 15.78% | +0.0990 | 0.6630 | +4.47% | 11.85% | -0.0182 | 0.6380 | +0.65% |
| `F2_price_vol_rs_no_macro` | `lightgbm` | 15.78% | +0.0923 | 0.6411 | +3.71% | 11.85% | +0.0137 | 0.6386 | -0.39% |
| `F3_price_vol_sector_no_macro` | `logistic_regression` | 15.78% | +0.1366 | 0.7171 | +5.49% | 11.85% | -0.0283 | 0.5991 | -1.64% |
| `F3_price_vol_sector_no_macro` | `random_forest` | 15.78% | +0.0890 | 0.6572 | +4.75% | 11.85% | -0.0220 | 0.6403 | +0.41% |
| `F3_price_vol_sector_no_macro` | `lightgbm` | 15.78% | +0.0745 | 0.6354 | +3.36% | 11.85% | +0.0125 | 0.6408 | -0.16% |
| `F4_full_with_macro` | `logistic_regression` | 15.78% | +0.1402 | 0.7246 | +5.39% | 11.85% | -0.0419 | 0.6011 | -1.16% |
| `F4_full_with_macro` | `random_forest` | 15.78% | +0.1068 | 0.6703 | +2.29% | 11.85% | -0.0316 | 0.6150 | +1.04% |
| `F4_full_with_macro` | `lightgbm` | 15.78% | +0.0999 | 0.6560 | +2.27% | 11.85% | -0.0400 | 0.5585 | -0.99% |
| `F5_macro_only_control` | `logistic_regression` | 15.78% | N/A | N/A | +0.00% | 11.85% | N/A | N/A | +0.00% |
| `F5_macro_only_control` | `random_forest` | 15.78% | N/A | N/A | +0.00% | 11.85% | N/A | N/A | +0.00% |
| `F5_macro_only_control` | `lightgbm` | 15.78% | N/A | N/A | +0.00% | 11.85% | N/A | N/A | +0.00% |

## Target: `10D_+5pct_realized`

- **Train:** `2022-12-30..2025-05-02` (`n=8,850`, base rate `17.02%`)
- **Val (Calibration):** `2025-06-02..2026-02-19` (`n=2,775`, base rate `18.2%`)
- **Untouched Test:** `2026-03-19..2026-12-11` (`n=2,850`, base rate `20.49%`)
- **Headline Delta (`F4 - F3`):** PR-AUC `+0.0005` · XS-AUC `-0.0048` · Rank IC `+0.0060` · Top-5 Excess `+0.23%`

### Subset Averages (Mean Across 4 ML Models)

| Feature Subset | # Feats | Mean Pooled PR-AUC | Mean Pooled ROC-AUC | Mean BSS | Mean ECE | Mean XS Rank IC | Mean XS ROC-AUC | Mean Top-5 Prec % | Mean Top-5 Net % | Mean Top-5 Excess % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `F1_core12_only` | 24 | 0.2744 | 0.6069 | +0.0199 | 0.0108 | +0.0288 | 0.6282 | 32.5% | +1.80% | +1.49% |
| `F2_price_vol_rs_no_macro` | 37 | 0.2801 | 0.6154 | +0.0162 | 0.0131 | +0.0434 | 0.6387 | 31.7% | +1.29% | +0.99% |
| `F3_price_vol_sector_no_macro` | 41 | 0.2819 | 0.6122 | +0.0215 | 0.0073 | +0.0443 | 0.6371 | 32.5% | +1.37% | +1.07% |
| `F4_full_with_macro` | 46 | 0.2824 | 0.6113 | +0.0115 | 0.0216 | +0.0503 | 0.6324 | 31.7% | +1.60% | +1.30% |
| `F5_macro_only_control` | 5 | 0.2237 | 0.5062 | -0.0156 | 0.0392 | N/A (const) | N/A (const) | 20.5% | +0.30% | +0.00% |

### Full Per-Model Matrix

| Subset | Model | Cal | Pooled PR-AUC | Pooled ROC-AUC | BSS | ECE | XS Rank IC (t*) | % Pos IC | XS ROC-AUC | Top-5 Prec % | Top-5 Net % | Univ Net % | Top-5 Excess % |
|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| `F1_core12_only` | `logistic_regression` | isotonic | 0.2842 | 0.6147 | +0.0266 | 0.0169 | +0.0235 (+0.5) | 57.9% | 0.6375 | 34.7% | +1.71% | +0.30% | +1.41% |
| `F1_core12_only` | `random_forest` | isotonic | 0.2733 | 0.6118 | +0.0234 | 0.0025 | +0.0281 (+0.7) | 55.3% | 0.6293 | 31.6% | +1.50% | +0.30% | +1.20% |
| `F1_core12_only` | `xgboost` | isotonic | 0.2736 | 0.6056 | +0.0186 | 0.0142 | +0.0361 (+1.0) | 63.2% | 0.6298 | 33.7% | +2.48% | +0.30% | +2.17% |
| `F1_core12_only` | `lightgbm` | isotonic | 0.2666 | 0.5957 | +0.0111 | 0.0097 | +0.0275 (+0.8) | 63.2% | 0.6164 | 30.0% | +1.50% | +0.30% | +1.19% |
| `F2_price_vol_rs_no_macro` | `logistic_regression` | isotonic | 0.2830 | 0.6235 | +0.0225 | 0.0082 | +0.0572 (+1.2) | 57.9% | 0.6531 | 33.2% | +1.09% | +0.30% | +0.78% |
| `F2_price_vol_rs_no_macro` | `random_forest` | isotonic | 0.2753 | 0.6179 | +0.0223 | 0.0062 | +0.0348 (+0.8) | 57.9% | 0.6353 | 31.1% | +1.11% | +0.30% | +0.80% |
| `F2_price_vol_rs_no_macro` | `xgboost` | isotonic | 0.2770 | 0.6048 | +0.0112 | 0.0217 | +0.0328 (+0.8) | 50.0% | 0.6323 | 30.5% | +1.18% | +0.30% | +0.88% |
| `F2_price_vol_rs_no_macro` | `lightgbm` | isotonic | 0.2852 | 0.6154 | +0.0086 | 0.0162 | +0.0489 (+1.2) | 60.5% | 0.6342 | 32.1% | +1.79% | +0.30% | +1.49% |
| `F3_price_vol_sector_no_macro` | `logistic_regression` | isotonic | 0.2824 | 0.6205 | +0.0226 | 0.0091 | +0.0534 (+1.2) | 57.9% | 0.6478 | 33.2% | +0.99% | +0.30% | +0.69% |
| `F3_price_vol_sector_no_macro` | `random_forest` | isotonic | 0.2771 | 0.6153 | +0.0243 | 0.0069 | +0.0331 (+0.8) | 52.6% | 0.6308 | 32.6% | +1.28% | +0.30% | +0.98% |
| `F3_price_vol_sector_no_macro` | `xgboost` | isotonic | 0.2828 | 0.6083 | +0.0185 | 0.0050 | +0.0506 (+1.3) | 55.3% | 0.6377 | 31.6% | +1.19% | +0.30% | +0.89% |
| `F3_price_vol_sector_no_macro` | `lightgbm` | isotonic | 0.2851 | 0.6046 | +0.0204 | 0.0082 | +0.0400 (+0.9) | 52.6% | 0.6322 | 32.6% | +2.01% | +0.30% | +1.71% |
| `F4_full_with_macro` | `logistic_regression` | isotonic | 0.2844 | 0.6326 | +0.0217 | 0.0245 | +0.0485 (+1.1) | 57.9% | 0.6513 | 33.7% | +1.33% | +0.30% | +1.03% |
| `F4_full_with_macro` | `random_forest` | isotonic | 0.2881 | 0.6228 | +0.0168 | 0.0132 | +0.0476 (+1.0) | 55.3% | 0.6330 | 30.5% | +1.36% | +0.30% | +1.06% |
| `F4_full_with_macro` | `xgboost` | isotonic | 0.2714 | 0.5848 | -0.0027 | 0.0229 | +0.0436 (+1.1) | 55.3% | 0.6142 | 29.5% | +1.54% | +0.30% | +1.24% |
| `F4_full_with_macro` | `lightgbm` | isotonic | 0.2857 | 0.6051 | +0.0103 | 0.0257 | +0.0615 (+1.4) | 60.5% | 0.6310 | 33.2% | +2.18% | +0.30% | +1.87% |
| `F5_macro_only_control` | `logistic_regression` | isotonic | 0.2139 | 0.5192 | -0.0236 | 0.0439 | N/A (38 const) | — | — | 20.5% | +0.30% | +0.30% | +0.00% |
| `F5_macro_only_control` | `random_forest` | isotonic | 0.2356 | 0.5178 | -0.0032 | 0.0236 | N/A (38 const) | — | — | 20.5% | +0.30% | +0.30% | +0.00% |
| `F5_macro_only_control` | `xgboost` | isotonic | 0.2272 | 0.4941 | -0.0276 | 0.0483 | N/A (38 const) | — | — | 20.5% | +0.30% | +0.30% | +0.00% |
| `F5_macro_only_control` | `lightgbm` | isotonic | 0.2179 | 0.4937 | -0.0078 | 0.0410 | N/A (38 const) | — | — | 20.5% | +0.30% | +0.30% | +0.00% |
| `REF_baseline` | `baseline_stock_analyst_v1` | uncalibrated_score | 0.1845 | 0.4569 | -1.3537 | 0.4355 | -0.0300 (-0.8) | 44.7% | 0.4812 | 14.2% | -0.45% | +0.30% | -0.75% |
| `REF_baseline` | `baseline_article_12_rules` | uncalibrated_rule_count | 0.1815 | 0.4386 | -1.2014 | 0.3865 | -0.0393 (-1.1) | 44.7% | 0.4686 | 14.7% | -0.33% | +0.30% | -0.64% |
| `REF_baseline` | `baseline_climatology` | base_rate | 0.2049 | 0.5000 | -0.0074 | 0.0347 | N/A (38 const) | — | — | 20.5% | +0.30% | +0.30% | +0.00% |

### Test-Window Temporal Stability (First Half vs Second Half)

| Subset | Model | H1 Base % | H1 Rank IC | H1 XS-AUC | H1 Top-5 Excess | H2 Base % | H2 Rank IC | H2 XS-AUC | H2 Top-5 Excess |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `F2_price_vol_rs_no_macro` | `logistic_regression` | 22.88% | +0.1391 | 0.6580 | +1.91% | 18.11% | -0.0247 | 0.6481 | -0.34% |
| `F2_price_vol_rs_no_macro` | `random_forest` | 22.88% | +0.0954 | 0.6407 | +0.85% | 18.11% | -0.0258 | 0.6299 | +0.76% |
| `F2_price_vol_rs_no_macro` | `lightgbm` | 22.88% | +0.1185 | 0.6509 | +2.87% | 18.11% | -0.0207 | 0.6174 | +0.10% |
| `F3_price_vol_sector_no_macro` | `logistic_regression` | 22.88% | +0.1431 | 0.6585 | +1.79% | 18.11% | -0.0363 | 0.6372 | -0.41% |
| `F3_price_vol_sector_no_macro` | `random_forest` | 22.88% | +0.0983 | 0.6355 | +1.50% | 18.11% | -0.0321 | 0.6261 | +0.45% |
| `F3_price_vol_sector_no_macro` | `lightgbm` | 22.88% | +0.0970 | 0.6318 | +2.61% | 18.11% | -0.0169 | 0.6326 | +0.81% |
| `F4_full_with_macro` | `logistic_regression` | 22.88% | +0.1416 | 0.6636 | +1.92% | 18.11% | -0.0446 | 0.6390 | +0.13% |
| `F4_full_with_macro` | `random_forest` | 22.88% | +0.1076 | 0.6349 | +1.27% | 18.11% | -0.0124 | 0.6310 | +0.86% |
| `F4_full_with_macro` | `lightgbm` | 22.88% | +0.1258 | 0.6468 | +2.48% | 18.11% | -0.0028 | 0.6152 | +1.27% |
| `F5_macro_only_control` | `logistic_regression` | 22.88% | N/A | N/A | +0.00% | 18.11% | N/A | N/A | +0.00% |
| `F5_macro_only_control` | `random_forest` | 22.88% | N/A | N/A | +0.00% | 18.11% | N/A | N/A | +0.00% |
| `F5_macro_only_control` | `lightgbm` | 22.88% | N/A | N/A | +0.00% | 18.11% | N/A | N/A | +0.00% |

## Methodological Limitations
- **Survivorship bias:** `research_75` consists of surviving US large/mid-cap tickers from 2021–2026; delisted failures are excluded.
- **Single macro cycle:** 5 years of daily history spans one tightening/easing cycle (2022–2026), making macro-level thresholds especially prone to regime overfitting.
- **Sector breadth overlap:** Normalized sector breadth (`sector_pct_above_ema50`, etc.) varies across the 15 sectors on date `t` (genuine cross-sector signal) and also fluctuates with broad market regime.
- **Free data:** Adjusted EOD Yahoo Finance OHLCV + FRED public CSV; no point-in-time historical EPS/rev revisions or verified 13F institutional flows included here.
- **Overlapping return labels:** `stride=5` with `10D`/`20D` horizons means adjacent test dates overlap; naive `t*` overstates statistical significance.
