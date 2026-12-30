# Individual Stock Analysis Report — ABBV (AbbVie Inc.)

> **Sector:** Pharmaceuticals | **Data As Of:** 2026-12-28 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$293.21** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $288.92 / $285.38 / $257.10 |
| EMA Alignment | `bullish_aligned` |
| RSI (14) / RVOL (20) / ATR (14) | 57.68 / 0.61x / $5.82 (1.99%) |
| Breakout Score (0–100) | **72.7** *(raw 72.7, penalty -0.0)* |
| Setup Category | **Early watchlist candidate** |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $290.3 – $296.23 |
| Conditional Target Zone | $304.85 – $313.58 |
| Invalidation Level | **$278.66** *(stop 4.96%)* |
| Estimated Risk-to-Reward | **1.1x** |
| Risk Level | **Low** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/ABBV_20261228_forecast.html)
![ABBV Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\ABBV_20261228_forecast.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Supportive (Majority Bullish)

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Neutral | `bullish_aligned` | 66.16 | -0.8032 |
| **1D** (Primary) | 750 | Bullish | `bullish_aligned` | 57.68 | 0.4723 |
| **4H** | 1452 | Bullish | `bullish_aligned` | 64.28 | 1.0251 |
| **1H** | 5077 | Neutral | `bullish_aligned` | 68.8 | -0.0356 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:baseline_unchanged`
- **Model Confidence:** Low (no clear OOS edge over naive baseline)

| Horizon | Exp. Date | Model | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj RSI (Bear–Bull) | Proj MACD |
|---:|---|---|---:|---|---:|---:|---|---:|---:|---:|---|---:|
| 1D | 2026-12-29 | `baseline_unchanged` | $293.21 | $288.22–$298.29 | $297.53 | $288.97 | Neutral | $289.33 | $285.69 | $257.46 | 57.68 (50.6–62.96) | 0.883 |
| 5D | 2027-01-05 | `baseline_unchanged` | $293.21 | $282.16–$304.69 | $302.97 | $283.82 | Neutral | $290.61 | $286.80 | $258.86 | 57.68 (42.89–68.87) | 1.3971 |
| 10D | 2027-01-12 | `baseline_unchanged` | $293.21 | $277.71–$309.57 | $307.12 | $280.04 | Neutral | $291.63 | $287.96 | $260.54 | 57.68 (37.08–73.4) | 1.3764 |
| 20D | 2027-01-27 | `baseline_unchanged` | $293.21 | $271.54–$316.61 | $313.10 | $274.79 | Neutral | $292.63 | $289.69 | $263.64 | 57.68 (27.81–80.62) | 0.8432 |

> *Projected RSI Note:* Unchanged-price baseline selected: Wilder RSI is mathematically invariant when delta=0 (avg gain and avg loss decay identically); see bullish/bearish scenario RSI range.

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.013996 | 0.011823 | 50.0% |
| `baseline_trend` | 0.025927 | 0.021503 | 40.0% |
| `random_forest` | 0.023568 | 0.018856 | 60.0% |
| `lightgbm` | 0.022866 | 0.019066 | 60.0% |

## 5. Fundamental Analysis & Sector Peer Comparison

- **Alignment:** Strongly Supports Setup (Fundamental Score: 85.0/100)
- **Sources:** `yfinance, sec_edgar`
- **Peer Valuation:** Discount (-21.3% vs Pharmaceuticals median Fwd P/E)

| Metric | Value | Metric | Value |
|---|---:|---|---:|
| Market Cap | $521.52B | Revenue Growth YoY | 10.3% |
| Earnings Growth YoY | 2282.1% | EPS (TTM / Fwd) | 5.82 / 16.23 |
| P/E / Forward P/E | 50.69 / 18.17 | PEG Ratio | 7.15 |
| Free Cash Flow | $17.69B | FCF Yield | 3.39% |
| Gross / Op / Net Margin | 73.72% / 36.63% / 15.67% | Debt / Equity | None |
| ROE / Approx ROIC | None% / 31.39% | Last EPS Surprise | 1.47% |
| Next Earnings | 2027-02-03 | Analyst Target Mean | $318.64 |

## 6. Stoic Discipline Checklist & Recent News

- **Supporting Conditions:**
  - EMA 20 > EMA 50 > EMA 200 (bullish alignment)
  - Constructive RSI momentum (57.7)
  - Positive MACD histogram
  - Detected pattern: Vcp
  - Detected pattern: Double Bottom
  - Tight price consolidation
  - Constructive pullback/retest to dynamic EMA support
  - Near breakout resistance $293.30 (0.0% away)
- **Contradicting Conditions & Risk Flags:**
  - Bearish/caution pattern: Descending Triangle
  - Bearish/caution pattern: Double Top
  - Light participation (RVOL 0.61x)
- **Invalidation Conditions:**
  - Daily close below $278.66 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($285.38) on elevated volume
  - Broad market shift to Bearish / Risk-off regime
- **Model Limitations:**
  - Forecasts are probabilistic research scenarios, not guarantees.
  - Free end-of-day OHLCV excludes earnings whisper/options implied volatility skew.
  - No candidate beat naive unchanged-price baseline on recent OOS window (RMSE 0.0140 vs 0.0140); uncertainty weighted conservatively.

### Recent News (Confirmed vs. Unconfirmed)
| Classification | Headline | Publisher |
|---|---|---|
| Market Commentary / Unconfirmed | Merck's Cancer Drug Loses Its Patent In 2028. Sell? | Trefis |
| Confirmed Event | Want Over $12,000 in Passive Income? Invest $100,000 Into These 4 Unstoppable Dividend Giants. | 24/7 Wall St. |
| Market Commentary / Unconfirmed | Can AbbVie (ABBV) Trade At A Discount After New Drug Deals? | Simply Wall St. |
| Market Commentary / Unconfirmed | Your AbbVie Shares Face A Slow Drug Price Risk | Trefis |
| Market Commentary / Unconfirmed | Can ABBV's Recent Move Help Establish a Foothold in the Obesity Space? | Zacks |
