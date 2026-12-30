# Weekly Market Outlook & Evaluation Report — 2026-12-29

> **Research Only:** Evidence-based weekly review. Not autonomous trading advice.
> **Market Regime:** **Bullish | Normal volatility | Risk-on** | **Data Source:** `yfinance + FRED`

## 1. Weekly Market Benchmarks

| Benchmark | Last | 5D % | 1M % | 3M % | Above EMA 200 |
|---|---:|---:|---:|---:|---|
| S&P 500 | 7393.4 | 0.6% | 1.31% | -3.62% | Yes |
| Nasdaq-100 | 27755.77 | -0.51% | 3.85% | -8.52% | No |
| Dow Jones Industrial Average | 50455.94 | 1.32% | -0.63% | -1.74% | No |
| Russell 2000 | 2686.33 | -0.35% | -2.33% | -4.33% | No |
| CBOE Volatility Index (VIX) | 15.55 | -8.53% | -34.69% | -4.83% | No |
| US Dollar Index (DXY) | 106.77 | 0.58% | 2.66% | 5.33% | Yes |
| WTI Crude Oil | 78.58 | -4.1% | -5.42% | -12.08% | No |
| Gold Futures | 3553.1 | -2.28% | -2.38% | -14.99% | No |
| US 10-Year Treasury Yield | 5.06 | 1.08% | 2.59% | -3.63% | Yes |

## 2. Sector Rotation Overview (15 Sectors)

| Rank | Sector | ETF | 1W % | 1M % | 3M % | RS vs S&P (1M) |
|---:|---|---|---:|---:|---:|---:|
| 1 | Communication Services | `XLC` | 0.69% | 8.3% | 4.42% | 6.99% |
| 2 | Energy | `XLE` | 4.23% | 3.02% | 3.24% | 1.71% |
| 3 | Technology | `XLK` | -1.36% | 4.0% | -14.37% | 2.69% |
| 4 | Real Estate | `XLRE` | 2.12% | 2.64% | 9.6% | 1.33% |
| 5 | Industrials | `XLI` | 1.43% | 2.49% | 0.33% | 1.18% |
| 6 | Utilities | `XLU` | 1.75% | 0.5% | 10.67% | -0.81% |
| 7 | Oil & Gas | `XOP` | 4.06% | -1.11% | -5.95% | -2.42% |
| 8 | Healthcare | `XLV` | 2.05% | -0.95% | 6.86% | -2.26% |
| 9 | Semiconductors | `SMH` | -4.7% | 1.17% | -26.64% | -0.14% |
| 10 | Pharmaceuticals | `XPH` | -2.06% | 0.19% | 2.35% | -1.12% |
| 11 | Consumer Discretionary | `XLY` | 0.75% | -1.06% | 8.74% | -2.37% |
| 12 | Financial Services | `XLF` | 1.86% | -1.7% | 4.03% | -3.01% |
| 13 | Beverages | `PBJ` | 1.64% | -2.03% | 2.01% | -3.34% |
| 14 | Consumer Staples | `XLP` | 2.27% | -2.74% | 10.13% | -4.05% |
| 15 | Materials | `XLB` | 2.31% | -3.37% | 2.63% | -4.68% |

## 3. Macro Economic Calendar Snapshot (FRED)
| Indicator | Series | Latest | Delta | As Of |
|---|---|---:|---:|---|
| Federal Funds Effective Rate | `DFF` | 4.14 | 0.0 | 2026-12-28 |
| US CPI All Urban Consumers | `CPIAUCSL` | 337.196 | -0.28 | 2026-11-01 |
| 10-Year Treasury Constant Maturity | `DGS10` | 5.04 | 0.0 | 2026-12-28 |
| 10Y-2Y Treasury Spread | `T10Y2Y` | 0.22 | 0.03 | 2026-12-29 |
| WTI Crude Oil Spot (FRED) | `DCOILWTICO` | 86.64 | 2.17 | 2026-12-22 |

## 4. Weekly Prediction Evaluation

- **Total Predictions Tracked:** 52 | **Pending:** 40
- **Overall Directional Accuracy:** 33.3%
- **Overall MAPE:** 6.33%
- **80% / 95% Interval Coverage:** 50.0% / 83.3%

### Performance by Forecast Horizon
| Horizon | Count | Dir Acc % | MAE ($) | RMSE ($) | MAPE % | Beat Naive % |
|---|---:|---:|---:|---:|---:|---:|
| 10D | 6 | 33.3 | 11.5403 | 14.3403 | 4.05 | 33.3 |
| 1D | 0 | None | None | None | None |  |
| 20D | 0 | None | None | None | None |  |
| 5D | 6 | 33.3 | 29.7089 | 38.0055 | 8.61 | 33.3 |

### Performance by Sector
| Sector | Count | Dir Acc % | MAPE % |
|---|---:|---:|---:|
| Beverages | 0 | None | None |
| Communication Services | 0 | None | None |
| Consumer Defensive | 2 | 100.0 | 1.52 |
| Consumer Discretionary | 0 | None | None |
| Consumer Staples | 0 | None | None |
| Energy | 2 | 0.0 | 5.46 |
| Financial Services | 2 | 0.0 | 9.45 |
| Industrials | 2 | 100.0 | 7.67 |
| Pharmaceuticals | 0 | None | None |
| Real Estate | 0 | None | None |
| Technology | 4 | 0.0 | 6.93 |

### Model Performance Comparison
| Model Version | Count | Dir Acc % | MAE ($) | MAPE % | Baseline Unchanged MAE |
|---|---:|---:|---:|---:|---:|
| `v1.0.0-cpu-ensemble` | 12 | 33.3 | 20.6246 | 6.33 | 23.4557 |

## 5. Governance Status (No Auto-Modifications)
- **[Warning] Forecasting Model:** Overall directional accuracy (33.3%) is below 50%. — *Run controlled ablation comparing ARIMA, LightGBM quantile, and optional Chronos-Bolt on unseen walk-forward windows.* (Approval: Yes — requires explicit approval before promotion.)
- **[Notice] Horizon 10D:** Horizon 10D directional accuracy is 33.3% (MAPE 4.05%). — *Investigate feature lag and target volatility scaling specifically for 10D predictions.* (Approval: Yes — candidate test only.)
- **[Notice] Horizon 5D:** Horizon 5D directional accuracy is 33.3% (MAPE 8.61%). — *Investigate feature lag and target volatility scaling specifically for 5D predictions.* (Approval: Yes — candidate test only.)
