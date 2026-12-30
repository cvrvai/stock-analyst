# Individual Stock Analysis Report — MCD (McDonald's Corporation)

> **Sector:** Consumer Discretionary | **Data As Of:** 2026-12-29 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$290.14** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $282.54 / $274.06 / $272.33 |
| EMA Alignment | `bullish_aligned` |
| RSI (14) / RVOL (20) / ATR (14) | 66.37 / 0.49x / $4.56 (1.57%) |
| Breakout Score (0–100) | **72.4** *(raw 72.4, penalty -0.0)* |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $287.86 – $291.69 |
| Conditional Target Zone | $299.25 – $306.08 |
| Invalidation Level | **$270.68** |
| Estimated Risk-to-Reward | **0.64x** |
| Risk Level | **Low** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/MCD_20261229_forecast.html)
![MCD Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\MCD_20261229_forecast.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Mixed / Contradictory

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Bullish | `mixed` | 63.67 | 5.1533 |
| **1D** (Primary) | 751 | Neutral | `bullish_aligned` | 66.37 | -0.0697 |
| **4H** | 1452 | Bullish | `bullish_aligned` | 64.03 | 0.6147 |
| **1H** | 5077 | Neutral | `bullish_aligned` | 67.39 | -0.0093 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:baseline_trend`
- **Model Confidence:** Moderate (beat naive baseline OOS)

| Horizon | Exp. Date | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj RSI | Proj MACD |
|---:|---|---:|---|---:|---:|---|---:|---:|---:|---:|---:|
| 1D | 2026-12-30 | $290.84 | $285.72–$296.05 | $295.27 | $286.49 | Neutral | $283.33 | $274.72 | $272.52 | 67.14 | 4.2291 |
| 5D | 2027-01-06 | $293.66 | $282.22–$305.56 | $303.77 | $283.94 | Bullish | $286.42 | $277.37 | $273.31 | 70.43 | 4.7015 |
| 10D | 2027-01-13 | $297.22 | $280.98–$314.39 | $311.81 | $283.42 | Bullish | $290.16 | $280.72 | $274.40 | 74.89 | 4.9439 |
| 20D | 2027-01-28 | $304.46 | $281.21–$329.64 | $325.86 | $284.70 | Bullish | $297.51 | $287.55 | $276.96 | 83.74 | 5.0656 |

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.041358 | 0.036876 | 50.0% |
| `baseline_trend` | 0.036478 | 0.025788 | 80.0% |
| `random_forest` | 0.047586 | 0.037982 | 60.0% |
| `lightgbm` | 0.046484 | 0.042701 | 40.0% |

## 5. Fundamental Analysis & Sector Peer Comparison

- **Alignment:** Strongly Supports Setup (Fundamental Score: 73.0/100)
- **Sources:** `yfinance, sec_edgar`
- **Peer Valuation:** In-line (+0.0% vs Consumer Discretionary median Fwd P/E)

| Metric | Value | Metric | Value |
|---|---:|---|---:|
| Market Cap | $204.78B | Revenue Growth YoY | 1.1% |
| Earnings Growth YoY | 10.4% | EPS (TTM / Fwd) | 12.64 / 13.62 |
| P/E / Forward P/E | 22.95 / 21.3 | PEG Ratio | 4.19 |
| Free Cash Flow | $5.67B | FCF Yield | 2.77% |
| Gross / Op / Net Margin | 57.62% / 46.08% / 32.38% | Debt / Equity | None |
| ROE / Approx ROIC | None% / 18.49% | Last EPS Surprise | 5.63% |
| Next Earnings | 2027-02-11 | Analyst Target Mean | $298.7 |

## 6. Stoic Discipline Checklist & Recent News

- **Supporting Conditions:**
  - EMA 20 > EMA 50 > EMA 200 (bullish alignment)
  - Recent Golden Cross (4d ago)
  - Constructive RSI momentum (66.4)
  - Trending ADX (25.9) with +DI > -DI
  - Detected pattern: Vcp
  - Detected pattern: Double Bottom
  - Tight price consolidation
  - Rising 20-day OBV (accumulation)
- **Contradicting Conditions & Risk Flags:**
  - Negative MACD histogram
  - Light participation (RVOL 0.49x)
- **Invalidation Conditions:**
  - Daily close below $270.68 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($274.06) on elevated volume
  - Broad market shift to Bearish / Risk-off regime
- **Model Limitations:**
  - Forecasts are probabilistic research scenarios, not guarantees.
  - Free end-of-day OHLCV excludes earnings whisper/options implied volatility skew.

### Recent News (Confirmed vs. Unconfirmed)
| Classification | Headline | Publisher |
|---|---|---|
| Market Commentary / Unconfirmed | McDonald's tests out new Value Meal to give consumers some price relief | Yahoo Finance Video |
| Confirmed Event | McDonald’s Just Became a Dividend King but Its 2.52% Yield Is Easy to Overlook | 24/7 Wall St. |
| Market Commentary / Unconfirmed | All 30 Dow Jones Stocks Ranked: Buy, Sell or Hold? | Kiplinger |
| Market Commentary / Unconfirmed | These 3 Restaurant Stocks Let Investors Collect Royalties Without Owning a Franchise | 24/7 Wall St. |
| Market Commentary / Unconfirmed | Visa paperwork takes an immigration lawyer 50 hours. AI cuts it to 10. | My First Million |
