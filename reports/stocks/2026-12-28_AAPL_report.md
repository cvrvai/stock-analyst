# Individual Stock Analysis Report — AAPL (Apple Inc.)

> **Sector:** Technology | **Data As Of:** 2026-12-28 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$343.76** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $342.20 / $342.15 / $316.52 |
| SMA 20 (`#06B6D4`) / SMA 50 (`#3B82F6`) / SMA 200 (`#475569`) | $342.68 / $345.62 / $312.38 (`mixed`) |
| EMA Alignment | `bullish_aligned` |
| RSI (14) / RVOL (20) / ATR (14) | 51.01 / 0.53x / $6.53 (1.9%) |
| Breakout Score (0–100) | **66.8** *(raw 66.8, penalty -0.0)* |
| Setup Category | **Early watchlist candidate** |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $340.49 – $348.66 |
| Conditional Target Zone | $356.83 – $366.63 |
| Invalidation Level | **$332.0** *(stop 3.42%)* |
| Estimated Risk-to-Reward | **1.53x** |
| Risk Level | **Low** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/AAPL_20261228_preview_sma.html)
![AAPL Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\AAPL_20261228_preview_sma.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Supportive (Majority Bullish)

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Neutral | `bullish_aligned` | 56.62 | -2.2908 |
| **1D** (Primary) | 750 | Bullish | `bullish_aligned` | 51.01 | 0.6452 |
| **4H** | 1452 | Bullish | `mixed` | 55.32 | 1.1804 |
| **1H** | 5077 | Neutral | `mixed` | 54.63 | -0.3552 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:baseline_unchanged`
- **Model Confidence:** Low (no clear OOS edge over naive baseline)

| Horizon | Exp. Date | Model | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj SMA 20 / 50 / 200 | Proj RSI (Bear–Bull) | Proj MACD |
|---:|---|---|---:|---|---:|---:|---|---:|---:|---:|---|---|---:|
| 1D | 2026-12-29 | `baseline_unchanged` | $343.76 | $337.86–$349.76 | $348.86 | $338.74 | Neutral | $342.35 | $342.21 | $316.79 | $342.17 / $345.64 / $312.85 | 51.01 (45.94–55.96) | -1.2684 |
| 5D | 2027-01-05 | `baseline_unchanged` | $343.76 | $330.70–$357.33 | $355.30 | $332.66 | Neutral | $342.81 | $342.44 | $317.85 | $341.17 / $345.66 / $314.71 | 51.01 (40.11–61.82) | -0.4481 |
| 10D | 2027-01-12 | `baseline_unchanged` | $343.76 | $325.44–$363.11 | $360.21 | $328.19 | Neutral | $343.19 | $342.68 | $319.11 | $340.32 / $345.44 / $317.04 | 51.01 (35.47–66.58) | -0.0295 |
| 20D | 2027-01-27 | `baseline_unchanged` | $343.76 | $318.15–$371.44 | $367.29 | $321.99 | Neutral | $343.55 | $343.04 | $321.46 | $343.76 / $345.02 / $321.49 | 51.01 (27.63–74.66) | 0.1195 |

> *Projected RSI Note:* Unchanged-price baseline selected: Wilder RSI is mathematically invariant when delta=0 (avg gain and avg loss decay identically); see bullish/bearish scenario RSI range.

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.02933 | 0.024008 | 50.0% |
| `baseline_trend` | 0.037015 | 0.028069 | 60.0% |
| `arima` | 0.034621 | 0.018404 | 80.0% |
| `random_forest` | 0.038993 | 0.028799 | 60.0% |
| `xgboost` | 0.04252 | 0.03706 | 40.0% |
| `lightgbm` | 0.039462 | 0.031601 | 60.0% |

## 5. Fundamental Analysis & Sector Peer Comparison

- **Alignment:** Strongly Supports Setup (Fundamental Score: 80.0/100)
- **Sources:** `yfinance, sec_edgar`
- **Peer Valuation:** In-line (+0.0% vs Technology median Fwd P/E)

| Metric | Value | Metric | Value |
|---|---:|---|---:|
| Market Cap | $4990.35B | Revenue Growth YoY | 11.7% |
| Earnings Growth YoY | 14.1% | EPS (TTM / Fwd) | 8.98 / 10.57 |
| P/E / Forward P/E | 38.24 / 32.48 | PEG Ratio | 3.88 |
| Free Cash Flow | $105.66B | FCF Yield | 2.12% |
| Gross / Op / Net Margin | 48.79% / 33.01% / 27.6% | Debt / Equity | 84.3 |
| ROE / Approx ROIC | 142.26% / 74.39% | Last EPS Surprise | 5.8% |
| Next Earnings | 2027-01-28 | Analyst Target Mean | $350.33 |

## 6. Stoic Discipline Checklist & Recent News

- **Supporting Conditions:**
  - EMA 20 > EMA 50 > EMA 200 (bullish alignment)
  - Constructive RSI momentum (51.0)
  - Positive MACD histogram
  - Constructive pullback/retest to dynamic EMA support
  - Near breakout resistance $347.11 (1.0% away)
  - Solid revenue growth (11.7% YoY)
  - High operating margin (33.0%)
  - Positive FCF ($105.66B)
- **Contradicting Conditions & Risk Flags:**
  - Light participation (RVOL 0.53x)
  - Falling 20-day OBV (distribution)
- **Invalidation Conditions:**
  - Daily close below $332.00 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($342.15) on elevated volume
  - Broad market shift to Bearish / Risk-off regime
- **Model Limitations:**
  - Forecasts are probabilistic research scenarios, not guarantees.
  - Free end-of-day OHLCV excludes earnings whisper/options implied volatility skew.
  - No candidate beat naive unchanged-price baseline on recent OOS window (RMSE 0.0293 vs 0.0293); uncertainty weighted conservatively.

### Recent News (Confirmed vs. Unconfirmed)
| Classification | Headline | Publisher |
|---|---|---|
| Market Commentary / Unconfirmed | HPQ Owners Should Watch Profit Per Share, Not P/E | Trefis |
| Market Commentary / Unconfirmed | Tim Cook Was Told He’d Be ‘a Fool’ to Leave Compaq for Apple in 1998. Apple Promised to Buy Back His Stock Options for $3 Million if He Wanted Out. He Cashed Them In Early, and They Would Be Worth $27 Billion Today | 24/7 Wall St. |
| Market Commentary / Unconfirmed | Trump: “Almost All Chips Are Made in China (Taiwan!).” Here’s the Downside Scenario for TSMC and Nvidia | TIKR |
| Market Commentary / Unconfirmed | Mizuho Picks Bloom Energy Over Nvidia and Micron as Its Top Stock for 2027 | GuruFocus.com |
| Market Commentary / Unconfirmed | Mizuho Sends a Wake-Up Call to Nvidia Stock Investors | GuruFocus.com |
| Market Commentary / Unconfirmed | Qualcomm Looks Cheap at 13x, Until You Strip Out the Tax Benefit | Trefis |
