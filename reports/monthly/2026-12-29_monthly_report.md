# Monthly Model Evaluation & Governance Report — 2026-12-29

> **Governance Rule:** Production models and screening rules are **never** modified automatically. All recommendations below require explicit human approval after walk-forward validation.

## 1. Executive Summary
- **Total Immutable Predictions:** 52
- **Evaluated Matured Predictions:** 12
- **Pending Predictions:** 40
- **Overall Directional Accuracy:** 33.3%
- **Overall MAE / RMSE / MAPE:** 20.6246 / 28.7233 / 6.33%
- **Baseline Unchanged MAE / Trend MAE:** 23.4557 / 22.5112
- **Projected EMA 20 MAE / RSI MAE:** 8.1434 / 11.61

## 2. Accuracy by Forecast Horizon
| Horizon | Evaluated | Dir Acc % | MAE | RMSE | MAPE % | CI80 Cov % | CI95 Cov % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 10D | 6 | 33.3 | 11.5403 | 14.3403 | 4.05 | 83.3 | 100.0 |
| 1D | 0 | None | None | None | None |  |  |
| 20D | 0 | None | None | None | None |  |  |
| 5D | 6 | 33.3 | 29.7089 | 38.0055 | 8.61 | 16.7 | 66.7 |

## 3. Accuracy by Model Version
| Model Version | Evaluated | Dir Acc % | MAE | MAPE % | Beat Naive % |
|---|---:|---:|---:|---:|---:|
| `v1.0.0-cpu-ensemble` | 12 | 33.3 | 20.6246 | 6.33 | 33.3 |

## 4. Accuracy by Strategy Version
| Strategy Version | Evaluated | Dir Acc % | Breakout Prec % | False Breakout % |
|---|---:|---:|---:|---:|
| `v1.0.0` | 12 | 33.3 | 0.0 | 100.0 |

## 5. Accuracy by Market Regime
| Market Regime | Evaluated | Dir Acc % | MAPE % |
|---|---:|---:|---:|
| Bullish | Normal volatility | Risk-on | 0 | None | None |
| Historical Replay | 12 | 33.3 | 6.33 |

## 6. Model Improvement Governance Recommendations
### 1. [Warning] Forecasting Model
- **Finding:** Overall directional accuracy (33.3%) is below 50%.
- **Recommended Action:** Run controlled ablation comparing ARIMA, LightGBM quantile, and optional Chronos-Bolt on unseen walk-forward windows.
- **Approval Required:** Yes — requires explicit approval before promotion.
### 2. [Notice] Horizon 10D
- **Finding:** Horizon 10D directional accuracy is 33.3% (MAPE 4.05%).
- **Recommended Action:** Investigate feature lag and target volatility scaling specifically for 10D predictions.
- **Approval Required:** Yes — candidate test only.
### 3. [Notice] Horizon 5D
- **Finding:** Horizon 5D directional accuracy is 33.3% (MAPE 8.61%).
- **Recommended Action:** Investigate feature lag and target volatility scaling specifically for 5D predictions.
- **Approval Required:** Yes — candidate test only.
