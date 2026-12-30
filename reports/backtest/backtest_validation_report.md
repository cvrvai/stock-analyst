# Walk-Forward Backtest & Validation Report — `core_multi_sector`

- **Evaluation Window:** 2022-10-24 to 2026-12-29 (45 tickers)
- **Execution Rule:** Signal on `Close[t]` -> Enter `Open[t+1]`, hold `10` trading days
- **Costs:** `5.0` bps commission + `10.0` bps slippage per side

## 1. Strategy Performance (Hypothetical, Net of Costs)

| Metric | Value |
|---|---:|
| Total Trades | 2988 |
| Win Rate | 52.78% |
| Profit Factor | 1.15 |
| Avg MFE / MAE | +4.55% / -4.0% |
| Breakout Precision / Recall | 53.86% / 38.35% |
| False Breakout Rate | 46.14% |
| Uncalibrated Brier Score (`score/100`) | 0.2872 |
| Avg Net Return / Trade | 0.31% |
| Cohort Portfolio Return / Max DD (25% alloc) | 125.25% / -33.9% |
| Sharpe / Sortino | 0.43 / 0.67 |

## 2. Benchmark Comparison

| Benchmark | Total Return | Sharpe | Sortino | Max Drawdown |
|---|---:|---:|---:|---:|
| SPY Buy & Hold | 107.86% | 1.19 | 1.65 | -18.76% |
| Equal-Weight Universe | 143.54% | 1.67 | 2.33 | -15.49% |

## 3. Baseline Forecast Accuracy

| Model | MAPE (%) | RMSE (%) | Directional Acc (%) |
|---|---:|---:|---:|
| Unchanged-Price Baseline | 4.27 | 5.83 | N/A |
| Historical-Trend Baseline (20d) | 5.08 | 6.8 | 50.56 |

## 4. Regime Breakdown

| Market Regime | Trades | Win Rate | Avg Net Return |
|---|---:|---:|---:|
| Sideways | 559 | 49.7% | -0.03% |
| Bearish | 194 | 66.0% | 1.11% |
| Bullish | 2235 | 52.4% | 0.32% |

## 5. Experiment Log (Successful & Failed)

| Experiment | Threshold | Trades | Win Rate | Avg Net Ret | Outcome |
|---|---:|---:|---:|---:|---|
| Score >= 55 (Loose) | score>=55 | 3335 | 52.1% | 0.4% | Positive expectancy |
| Score >= 70 (Baseline) | score>=70 | 1963 | 52.9% | 0.44% | Positive expectancy |
| Score >= 75 (Selective) | score>=75 | 1600 | 51.7% | 0.33% | Positive expectancy |
| Score >= 85 (Strict) | score>=85 | 685 | 53.6% | 0.42% | Positive expectancy |
| Score >= 70 + RVOL >= 1.25 | score>=70 & rvol>=1.25 | 537 | 57.4% | 0.84% | Positive expectancy |
| Score >= 75 + RVOL >= 1.25 | score>=75 & rvol>=1.25 | 378 | 54.2% | 0.56% | Positive expectancy |
| Score >= 70 + Bull EMA + Not Sideways | score>=70 & bull_ema & !sideways | 1415 | 53.1% | 0.55% | Positive expectancy |

## 6. Critical Disclosures & Limitations

- HYPOTHETICAL BACKTEST ONLY — Past simulated performance does not guarantee future results.
- Survivorship bias disclosure: Uses current index/universe constituents rather than point-in-time historical membership.
- Adjusted Yahoo Finance OHLCV used; execution assumes next-session open fill with fixed bps costs & slippage.
- Un-calibrated score/100 Brier score is reported for transparency; raw scores must NOT be interpreted as calibrated probabilities.
