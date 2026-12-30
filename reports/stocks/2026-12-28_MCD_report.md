# Individual Stock Analysis Report — MCD (McDonald's Corporation)

> **Sector:** Consumer Discretionary | **Data As Of:** 2026-12-28 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$287.81** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $281.74 / $273.40 / $272.15 |
| EMA Alignment | `bullish_aligned` |
| RSI (14) / RVOL (20) / ATR (14) | 63.74 / 0.54x / $4.66 (1.62%) |
| Breakout Score (0–100) | **77.2** *(raw 77.2, penalty -0.0)* |
| Setup Category | **Early watchlist candidate** |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $285.48 – $291.3 |
| Conditional Target Zone | $297.12 – $304.11 |
| Invalidation Level | **$276.17** *(stop 4.04%)* |
| Estimated Risk-to-Reward | **1.1x** |
| Risk Level | **Low** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/MCD_20261228_forecast.html)
![MCD Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\MCD_20261228_forecast.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Mixed / Contradictory

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Bullish | `mixed` | 63.67 | 5.1533 |
| **1D** (Primary) | 750 | Neutral | `bullish_aligned` | 63.74 | -0.314 |
| **4H** | 1452 | Bullish | `bullish_aligned` | 64.03 | 0.6147 |
| **1H** | 5077 | Neutral | `bullish_aligned` | 67.39 | -0.0093 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:baseline_trend`
- **Model Confidence:** Moderate (beat naive baseline OOS)

| Horizon | Exp. Date | Model | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj RSI (Bear–Bull) | Proj MACD |
|---:|---|---|---:|---|---:|---:|---|---:|---:|---:|---|---:|
| 1D | 2026-12-29 | `baseline_trend` | $288.17 | $283.10–$293.34 | $292.56 | $283.86 | Neutral | $282.35 | $273.98 | $272.31 | 64.17 (56.27–68.72) | 3.8846 |
| 5D | 2027-01-05 | `baseline_trend` | $289.63 | $278.35–$301.36 | $299.60 | $280.04 | Bullish | $284.59 | $276.22 | $272.97 | 66.14 (49.51–74.9) | 3.9162 |
| 10D | 2027-01-12 | `baseline_trend` | $291.45 | $275.54–$308.29 | $305.76 | $277.92 | Bullish | $287.03 | $278.85 | $273.84 | 69.13 (45.28–79.8) | 3.6996 |
| 20D | 2027-01-27 | `baseline_trend` | $295.14 | $272.61–$319.54 | $315.88 | $275.99 | Bullish | $291.30 | $283.72 | $275.71 | 76.54 (39.78–87.12) | 3.1989 |

> *Projected RSI Note:* Derived deterministically by appending forecasted close path to historical closes.

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.041619 | 0.035651 | 50.0% |
| `baseline_trend` | 0.038276 | 0.030333 | 80.0% |
| `random_forest` | 0.047521 | 0.033973 | 60.0% |
| `lightgbm` | 0.041452 | 0.033551 | 80.0% |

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
  - Recent Golden Cross (3d ago)
  - Constructive RSI momentum (63.7)
  - Trending ADX (25.5) with +DI > -DI
  - Detected pattern: Vcp
  - Detected pattern: Double Bottom
  - EMA compression (3.3% spread) — potential expansion setup
  - Tight price consolidation
- **Contradicting Conditions & Risk Flags:**
  - Negative MACD histogram
  - Light participation (RVOL 0.54x)
- **Invalidation Conditions:**
  - Daily close below $276.17 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($273.40) on elevated volume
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
