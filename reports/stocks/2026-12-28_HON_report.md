# Individual Stock Analysis Report — HON (Honeywell International Inc.)

> **Sector:** Industrials | **Data As Of:** 2026-12-28 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$234.90** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $228.09 / $224.56 / $222.71 |
| EMA Alignment | `bullish_aligned` |
| RSI (14) / RVOL (20) / ATR (14) | 59.63 / 0.46x / $5.39 (2.3%) |
| Breakout Score (0–100) | **74.7** *(raw 74.7, penalty -0.0)* |
| Setup Category | **Breakout preparation** |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $232.2 – $238.94 |
| Conditional Target Zone | $245.68 – $253.77 |
| Invalidation Level | **$225.2** *(stop 4.13%)* |
| Estimated Risk-to-Reward | **1.53x** |
| Risk Level | **Low** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/HON_20261228_forecast.html)
![HON Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\HON_20261228_forecast.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Supportive (Majority Bullish)

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Bullish | `bullish_aligned` | 57.77 | 2.5444 |
| **1D** (Primary) | 750 | Bullish | `bullish_aligned` | 59.63 | 0.5992 |
| **4H** | 1452 | Bullish | `bullish_aligned` | 65.82 | 1.1615 |
| **1H** | 5077 | Neutral | `bullish_aligned` | 72.01 | -0.1885 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:baseline_trend`
- **Model Confidence:** Moderate (beat naive baseline OOS)

| Horizon | Exp. Date | Model | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj RSI (Bear–Bull) | Proj MACD |
|---:|---|---|---:|---|---:|---:|---|---:|---:|---:|---|---:|
| 1D | 2026-12-29 | `baseline_trend` | $235.23 | $229.94–$240.63 | $239.82 | $230.74 | Neutral | $228.77 | $224.98 | $222.84 | 59.95 (54.06–64.0) | 2.3779 |
| 5D | 2027-01-05 | `baseline_trend` | $236.53 | $224.82–$248.85 | $247.00 | $226.58 | Bullish | $231.18 | $226.62 | $223.36 | 61.44 (48.59–69.79) | 3.0674 |
| 10D | 2027-01-12 | `baseline_trend` | $238.18 | $221.68–$255.91 | $253.25 | $224.15 | Bullish | $233.70 | $228.60 | $224.05 | 63.82 (44.88–74.73) | 3.2259 |
| 20D | 2027-01-27 | `baseline_trend` | $241.50 | $218.18–$267.31 | $263.44 | $221.68 | Bullish | $237.86 | $232.40 | $225.57 | 70.36 (39.45–82.85) | 2.9319 |

> *Projected RSI Note:* Derived deterministically by appending forecasted close path to historical closes.

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.030131 | 0.023825 | 50.0% |
| `baseline_trend` | 0.024053 | 0.020091 | 80.0% |
| `random_forest` | 0.032394 | 0.029505 | 60.0% |
| `lightgbm` | 0.034624 | 0.028116 | 40.0% |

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
  - Recent Golden Cross (14d ago)
  - Constructive RSI momentum (59.6)
  - Positive MACD histogram
  - Detected pattern: Double Bottom
  - EMA compression (2.3% spread) — potential expansion setup
  - Near breakout resistance $238.45 (1.5% away)
  - Rising 20-day OBV (accumulation)
- **Contradicting Conditions & Risk Flags:**
  - Light participation (RVOL 0.46x)
  - Declining earnings (-63.6% YoY)
- **Invalidation Conditions:**
  - Daily close below $225.20 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($224.56) on elevated volume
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
