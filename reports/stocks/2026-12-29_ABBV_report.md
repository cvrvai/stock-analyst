# Individual Stock Analysis Report — ABBV (AbbVie Inc.)

> **Sector:** Pharmaceuticals | **Data As Of:** 2026-12-29 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$295.04** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $289.51 / $285.76 / $257.48 |
| EMA Alignment | `bullish_aligned` |
| RSI (14) / RVOL (20) / ATR (14) | 60.09 / 0.41x / $5.68 (1.93%) |
| Breakout Score (0–100) | **71.7** *(raw 71.7, penalty -0.0)* |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $292.2 – $299.3 |
| Conditional Target Zone | $306.4 – $314.92 |
| Invalidation Level | **$275.43** |
| Estimated Risk-to-Reward | **0.8x** |
| Risk Level | **Low** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/ABBV_20261229_forecast.html)
![ABBV Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\ABBV_20261229_forecast.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Supportive (Majority Bullish)

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Neutral | `bullish_aligned` | 66.16 | -0.8032 |
| **1D** (Primary) | 751 | Bullish | `bullish_aligned` | 60.09 | 0.7121 |
| **4H** | 1452 | Bullish | `bullish_aligned` | 64.28 | 1.0251 |
| **1H** | 5077 | Neutral | `bullish_aligned` | 68.8 | -0.0356 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:baseline_unchanged`
- **Model Confidence:** Low (no clear OOS edge over naive baseline)

| Horizon | Exp. Date | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj RSI | Proj MACD |
|---:|---|---:|---|---:|---:|---|---:|---:|---:|---:|---:|
| 1D | 2026-12-30 | $295.04 | $290.03–$300.14 | $299.37 | $290.78 | Neutral | $290.03 | $286.13 | $257.85 | 60.09 | 1.3446 |
| 5D | 2027-01-06 | $295.04 | $283.96–$306.55 | $304.83 | $285.62 | Neutral | $291.69 | $287.44 | $259.31 | 60.09 | 1.9127 |
| 10D | 2027-01-13 | $295.04 | $279.49–$311.45 | $308.99 | $281.82 | Neutral | $293.01 | $288.82 | $261.05 | 60.09 | 1.8276 |
| 20D | 2027-01-28 | $295.04 | $273.29–$318.52 | $315.00 | $276.55 | Neutral | $294.29 | $290.87 | $264.29 | 60.09 | 1.1007 |

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.021618 | 0.018254 | 50.0% |
| `baseline_trend` | 0.036108 | 0.03036 | 60.0% |
| `random_forest` | 0.023221 | 0.016769 | 60.0% |
| `lightgbm` | 0.023585 | 0.015909 | 80.0% |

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
  - Constructive RSI momentum (60.1)
  - Positive MACD histogram
  - Detected pattern: Vcp
  - Detected pattern: Double Bottom
  - Tight price consolidation
  - Constructive pullback/retest to dynamic EMA support
  - Near breakout resistance $302.37 (2.5% away)
- **Contradicting Conditions & Risk Flags:**
  - Bearish/caution pattern: Descending Triangle
  - Bearish/caution pattern: Double Top
  - Light participation (RVOL 0.41x)
- **Invalidation Conditions:**
  - Daily close below $275.43 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($285.76) on elevated volume
  - Broad market shift to Bearish / Risk-off regime
- **Model Limitations:**
  - Forecasts are probabilistic research scenarios, not guarantees.
  - Free end-of-day OHLCV excludes earnings whisper/options implied volatility skew.
  - No candidate beat naive unchanged-price baseline on recent OOS window (RMSE 0.0216 vs 0.0216); uncertainty weighted conservatively.

### Recent News (Confirmed vs. Unconfirmed)
| Classification | Headline | Publisher |
|---|---|---|
| Market Commentary / Unconfirmed | Merck's Cancer Drug Loses Its Patent In 2028. Sell? | Trefis |
| Confirmed Event | Want Over $12,000 in Passive Income? Invest $100,000 Into These 4 Unstoppable Dividend Giants. | 24/7 Wall St. |
| Market Commentary / Unconfirmed | Can AbbVie (ABBV) Trade At A Discount After New Drug Deals? | Simply Wall St. |
| Market Commentary / Unconfirmed | Your AbbVie Shares Face A Slow Drug Price Risk | Trefis |
| Market Commentary / Unconfirmed | Can ABBV's Recent Move Help Establish a Foothold in the Obesity Space? | Zacks |
