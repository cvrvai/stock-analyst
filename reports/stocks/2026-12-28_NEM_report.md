# Individual Stock Analysis Report — NEM (Newmont Corporation)

> **Sector:** Materials | **Data As Of:** 2026-12-28 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$107.98** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $107.43 / $109.50 / $107.88 |
| EMA Alignment | `mixed` |
| RSI (14) / RVOL (20) / ATR (14) | 50.18 / 0.5x / $3.51 (3.25%) |
| Breakout Score (0–100) | **67.2** *(raw 67.2, penalty -0.0)* |
| Setup Category | **Early watchlist candidate** |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $106.23 – $110.61 |
| Conditional Target Zone | $114.99 – $120.25 |
| Invalidation Level | **$101.67** *(stop 5.84%)* |
| Estimated Risk-to-Reward | **1.53x** |
| Risk Level | **Medium** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/NEM_20261228_forecast.html)
![NEM Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\NEM_20261228_forecast.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Mixed / Contradictory

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Neutral | `bullish_aligned` | 47.67 | -1.221 |
| **1D** (Primary) | 750 | Neutral | `mixed` | 50.18 | 0.3804 |
| **4H** | 1452 | Neutral | `bearish_aligned` | 47.66 | 0.1819 |
| **1H** | 5077 | Bearish | `mixed` | 41.56 | -0.2262 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:baseline_trend`
- **Model Confidence:** Moderate (beat naive baseline OOS)

| Horizon | Exp. Date | Model | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj RSI (Bear–Bull) | Proj MACD |
|---:|---|---|---:|---|---:|---:|---|---:|---:|---:|---|---:|
| 1D | 2026-12-29 | `baseline_trend` | $108.04 | $103.97–$112.26 | $111.62 | $104.58 | Neutral | $107.48 | $109.44 | $107.88 | 50.29 (44.34–56.35) | -0.539 |
| 5D | 2027-01-05 | `baseline_trend` | $108.26 | $99.37–$117.95 | $116.50 | $100.70 | Neutral | $107.71 | $109.25 | $107.89 | 50.8 (38.21–63.62) | -0.1955 |
| 10D | 2027-01-12 | `baseline_trend` | $108.54 | $96.15–$122.53 | $120.43 | $98.01 | Bullish | $108.00 | $109.10 | $107.92 | 51.68 (33.69–69.39) | 0.0472 |
| 20D | 2027-01-27 | `baseline_trend` | $109.10 | $91.91–$129.50 | $126.44 | $94.49 | Bullish | $108.57 | $109.03 | $108.01 | 54.55 (26.46–78.6) | 0.2594 |

> *Projected RSI Note:* Derived deterministically by appending forecasted close path to historical closes.

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.028034 | 0.021238 | 50.0% |
| `baseline_trend` | 0.024984 | 0.021532 | 60.0% |
| `random_forest` | 0.043241 | 0.040163 | 80.0% |
| `lightgbm` | 0.054948 | 0.046751 | 80.0% |

## 5. Fundamental Analysis & Sector Peer Comparison

- **Alignment:** Strongly Supports Setup (Fundamental Score: 100.0/100)
- **Sources:** `yfinance, sec_edgar`
- **Peer Valuation:** In-line (-14.4% vs Materials median Fwd P/E)

| Metric | Value | Metric | Value |
|---|---:|---|---:|
| Market Cap | $110.54B | Revenue Growth YoY | 15.2% |
| Earnings Growth YoY | 40.7% | EPS (TTM / Fwd) | 8.62 / 9.95 |
| P/E / Forward P/E | 12.34 / 10.69 | PEG Ratio | 0.44 |
| Free Cash Flow | $9.15B | FCF Yield | 8.28% |
| Gross / Op / Net Margin | 68.04% / 55.56% / 34.73% | Debt / Equity | 15.6 |
| ROE / Approx ROIC | 27.26% / 35.44% | Last EPS Surprise | 13.03% |
| Next Earnings | 2027-02-18 | Analyst Target Mean | $131.99 |

## 6. Stoic Discipline Checklist & Recent News

- **Supporting Conditions:**
  - Price above EMA 200
  - Constructive RSI momentum (50.2)
  - Positive MACD histogram
  - EMA compression (1.9% spread) — potential expansion setup
  - Constructive pullback/retest to dynamic EMA support
  - Near breakout resistance $111.53 (3.3% away)
  - Rising 20-day OBV (accumulation)
  - Strong revenue growth (15.2% YoY)
- **Contradicting Conditions & Risk Flags:**
  - Light participation (RVOL 0.50x)
- **Invalidation Conditions:**
  - Daily close below $101.67 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($109.50) on elevated volume
  - Broad market shift to Bearish / Risk-off regime
- **Model Limitations:**
  - Forecasts are probabilistic research scenarios, not guarantees.
  - Free end-of-day OHLCV excludes earnings whisper/options implied volatility skew.

### Recent News (Confirmed vs. Unconfirmed)
| Classification | Headline | Publisher |
|---|---|---|
| Market Commentary / Unconfirmed | Newmont Corporation (NEM) Falls More Steeply Than Broader Market: What Investors Need to Know | Zacks |
| Market Commentary / Unconfirmed | Can Seabee Fuel SSR Mining's Production Upside in the Quarters Ahead? | Zacks |
| Market Commentary / Unconfirmed | Stanley Druckenmiller and 3 Other Big Funds Bought Barrick Mining. It’s 35% Below Its High. Bargain or Trap? | TIKR |
| Market Commentary / Unconfirmed | Gold Prices Today: What Investors Need to Know About Gold’s Latest Move | 24/7 Wall St. |
| Market Commentary / Unconfirmed | Gold Hit a Record Near $5,600 in January and Has Fallen by About a Third Since. These 2 ETFs Let a Retiree Own a Little Without a Safe | 24/7 Wall St. |
