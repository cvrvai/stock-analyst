# Individual Stock Analysis Report — HON (Honeywell International Inc.)

> **Sector:** Industrials | **Data As Of:** 2026-12-29 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$236.18** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $228.86 / $225.02 / $222.85 |
| EMA Alignment | `bullish_aligned` |
| RSI (14) / RVOL (20) / ATR (14) | 60.86 / 0.49x / $5.21 (2.2%) |
| Breakout Score (0–100) | **71.6** *(raw 71.6, penalty -0.0)* |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $233.58 – $240.08 |
| Conditional Target Zone | $246.59 – $254.4 |
| Invalidation Level | **$226.81** |
| Estimated Risk-to-Reward | **1.53x** |
| Risk Level | **Low** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/HON_20261229_forecast.html)
![HON Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\HON_20261229_forecast.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Supportive (Majority Bullish)

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Bullish | `bullish_aligned` | 57.77 | 2.5444 |
| **1D** (Primary) | 751 | Bullish | `bullish_aligned` | 60.86 | 0.7958 |
| **4H** | 1452 | Bullish | `bullish_aligned` | 65.82 | 1.1615 |
| **1H** | 5077 | Neutral | `bullish_aligned` | 72.01 | -0.1885 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:random_forest`
- **Model Confidence:** Low–Moderate (slight OOS edge vs naive)

| Horizon | Exp. Date | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj RSI | Proj MACD |
|---:|---|---:|---|---:|---:|---|---:|---:|---:|---:|---:|
| 1D | 2026-12-30 | $236.24 | $230.93–$241.66 | $240.85 | $231.73 | Neutral | $229.56 | $225.46 | $222.98 | 60.92 | 2.7404 |
| 5D | 2027-01-06 | $235.87 | $224.19–$248.16 | $246.31 | $225.94 | Neutral | $231.68 | $227.02 | $223.49 | 60.23 | 3.0606 |
| 10D | 2027-01-13 | $226.43 | $210.74–$243.30 | $240.77 | $213.09 | Bearish | $230.94 | $227.56 | $223.82 | 42.85 | 0.9869 |
| 20D | 2027-01-28 | $237.40 | $214.47–$262.79 | $258.98 | $217.91 | Bullish | $232.44 | $229.29 | $224.64 | 64.22 | 1.5732 |

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.032245 | 0.029879 | 50.0% |
| `baseline_trend` | 0.030355 | 0.024716 | 80.0% |
| `random_forest` | 0.029609 | 0.027324 | 40.0% |
| `lightgbm` | 0.035163 | 0.031349 | 40.0% |

## 5. Fundamental Analysis & Sector Peer Comparison

- **Alignment:** Strongly Supports Setup (Fundamental Score: 66.0/100)
- **Sources:** `yfinance, sec_edgar`
- **Peer Valuation:** In-line (+0.0% vs Industrials median Fwd P/E)

| Metric | Value | Metric | Value |
|---|---:|---|---:|
| Market Cap | $74.95B | Revenue Growth YoY | 1.3% |
| Earnings Growth YoY | -63.6% | EPS (TTM / Fwd) | 20.17 / 9.87 |
| P/E / Forward P/E | 11.71 / 23.92 | PEG Ratio | 2.18 |
| Free Cash Flow | $7.02B | FCF Yield | 9.37% |
| Gross / Op / Net Margin | 37.21% / 20.26% / 18.68% | Debt / Equity | 76.1 |
| ROE / Approx ROIC | 44.39% / 17.51% | Last EPS Surprise | 4.88% |
| Next Earnings | 2027-01-28 | Analyst Target Mean | $255.39 |

## 6. Stoic Discipline Checklist & Recent News

- **Supporting Conditions:**
  - EMA 20 > EMA 50 > EMA 200 (bullish alignment)
  - Constructive RSI momentum (60.9)
  - Positive MACD histogram
  - Detected pattern: Double Bottom
  - EMA compression (2.5% spread) — potential expansion setup
  - Near breakout resistance $238.45 (1.0% away)
  - Rising 20-day OBV (accumulation)
  - High operating margin (20.3%)
- **Contradicting Conditions & Risk Flags:**
  - Light participation (RVOL 0.49x)
  - Declining earnings (-63.6% YoY)
- **Invalidation Conditions:**
  - Daily close below $226.81 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($225.02) on elevated volume
  - Broad market shift to Bearish / Risk-off regime
- **Model Limitations:**
  - Forecasts are probabilistic research scenarios, not guarantees.
  - Free end-of-day OHLCV excludes earnings whisper/options implied volatility skew.

### Recent News (Confirmed vs. Unconfirmed)
| Classification | Headline | Publisher |
|---|---|---|
| Market Commentary / Unconfirmed | All 30 Dow Jones Stocks Ranked: Buy, Sell or Hold? | Kiplinger |
| Market Commentary / Unconfirmed | Retiring On GE Aerospace Stock? What To Decide First | Trefis |
| Confirmed Event | Solstice Advanced Materials' Earnings Call Results Are Out. Here's What Matters Most | Motley Fool |
| Market Commentary / Unconfirmed | Is GE Vernova Stock Cheap Enough Yet? | Trefis |
| Market Commentary / Unconfirmed | Quantum Computing Stocks Sold Off. Are They Buys for 2027? | Motley Fool |
