# Individual Stock Analysis Report — ISRG (Intuitive Surgical, Inc.)

> **Sector:** Healthcare | **Data As Of:** 2026-12-28 | **Source:** `yfinance` (`end-of-day`)
> **Market Regime:** Bullish | Normal volatility | Risk-on | **Research Only — Not Investment Advice**

## 1. Executive Setup Snapshot

| Field | Value |
|---|---|
| Current Price | **$436.40** |
| EMA 20 (`#F0B90B`) / EMA 50 (`#E83EAB`) / EMA 200 (`#B084F5`) | $423.53 / $422.26 / $429.17 |
| EMA Alignment | `mixed` |
| RSI (14) / RVOL (20) / ATR (14) | 57.7 / 0.5x / $11.64 (2.67%) |
| Breakout Score (0–100) | **68.9** *(raw 68.9, penalty -0.0)* |
| Setup Category | **Breakout preparation** |
| Breakout Probability | N/A (uncalibrated) |
| Hypothetical Entry Zone | $430.58 – $445.13 |
| Conditional Target Zone | $459.68 – $477.15 |
| Invalidation Level | **$415.44** *(stop 4.8%)* |
| Estimated Risk-to-Reward | **1.53x** |
| Risk Level | **Medium** |
| Strong Company vs. Strong Setup | Strong company & constructive setup |

## 2. Technical Chart & Forecast Visualization

- **Interactive HTML Chart:** [Open Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/ISRG_20261228_forecast.html)
![ISRG Technical & Forecast Chart](F:\projects\trading bot\reports\charts\forecasts\ISRG_20261228_forecast.png)

## 3. Multi-Timeframe Alignment (1W / 1D Primary / 4H / 1H)

**Overall Confluence:** Supportive (Majority Bullish)

| Timeframe | Bars | Trend | EMA Alignment | RSI (14) | MACD Hist |
|---|---:|---|---|---:|---:|
| **1W** | 262 | Neutral | `mixed` | 52.61 | 3.4718 |
| **1D** (Primary) | 750 | Bullish | `mixed` | 57.7 | 3.829 |
| **4H** | 1452 | Bullish | `bullish_aligned` | 58.61 | 1.3909 |
| **1H** | 5077 | Neutral | `bullish_aligned` | 46.68 | -1.2752 |

## 4. Multi-Horizon Forecast (Strictly Derived Indicators)

- **Selected Model (OOS CV):** `v1.0.0-cpu-ensemble:baseline_unchanged`
- **Model Confidence:** Low (no clear OOS edge over naive baseline)

| Horizon | Exp. Date | Model | Neutral | 80% Range | Bullish | Bearish | Dir | Proj EMA 20 | Proj EMA 50 | Proj EMA 200 | Proj RSI (Bear–Bull) | Proj MACD |
|---:|---|---|---:|---|---:|---:|---|---:|---:|---:|---|---:|
| 1D | 2026-12-29 | `baseline_unchanged` | $436.40 | $423.71–$449.47 | $447.51 | $425.61 | Neutral | $424.76 | $422.81 | $429.24 | 57.7 (51.12–62.65) | 2.5516 |
| 5D | 2027-01-05 | `baseline_unchanged` | $436.40 | $408.53–$466.17 | $461.71 | $412.71 | Neutral | $428.60 | $424.82 | $429.52 | 57.7 (43.89–68.37) | 3.9666 |
| 10D | 2027-01-12 | `baseline_unchanged` | $436.40 | $397.51–$479.09 | $472.69 | $403.35 | Neutral | $431.67 | $426.92 | $429.86 | 57.7 (38.39–72.86) | 3.8892 |
| 20D | 2027-01-27 | `baseline_unchanged` | $436.40 | $382.44–$497.97 | $488.74 | $390.53 | Neutral | $434.66 | $430.05 | $430.48 | 57.7 (29.44–80.18) | 2.3765 |

> *Projected RSI Note:* Unchanged-price baseline selected: Wilder RSI is mathematically invariant when delta=0 (avg gain and avg loss decay identically); see bullish/bearish scenario RSI range.

### Model Benchmark (Out-of-Sample CV vs. Baselines)
| Model | RMSE (log-ret) | MAE (log-ret) | Dir Acc |
|---|---:|---:|---:|
| `baseline_unchanged` | 0.052933 | 0.047301 | 50.0% |
| `baseline_trend` | 0.070256 | 0.057737 | 40.0% |
| `random_forest` | 0.055869 | 0.052783 | 40.0% |
| `lightgbm` | 0.057096 | 0.0541 | 60.0% |

## 5. Fundamental Analysis & Sector Peer Comparison

- **Alignment:** Strongly Supports Setup (Fundamental Score: 72.0/100)
- **Sources:** `yfinance, sec_edgar`
- **Peer Valuation:** Premium (+32.0% vs Healthcare median Fwd P/E)

| Metric | Value | Metric | Value |
|---|---:|---|---:|
| Market Cap | $149.92B | Revenue Growth YoY | 21.7% |
| Earnings Growth YoY | -23.6% | EPS (TTM / Fwd) | 8.27 / 12.48 |
| P/E / Forward P/E | 52.3 / 34.67 | PEG Ratio | 4.31 |
| Free Cash Flow | $3.43B | FCF Yield | 2.29% |
| Gross / Op / Net Margin | 66.64% / 31.7% / 25.54% | Debt / Equity | None |
| ROE / Approx ROIC | 17.93% / 24.33% | Last EPS Surprise | 13.61% |
| Next Earnings | 2027-01-21 | Analyst Target Mean | $488.62 |

## 6. Stoic Discipline Checklist & Recent News

- **Supporting Conditions:**
  - Price above EMA 200
  - Constructive RSI momentum (57.7)
  - Positive MACD histogram
  - Detected pattern: Double Bottom
  - EMA compression (1.6% spread) — potential expansion setup
  - Tight price consolidation
  - Near breakout resistance $446.81 (2.4% away)
  - Rising 20-day OBV (accumulation)
- **Contradicting Conditions & Risk Flags:**
  - Light participation (RVOL 0.50x)
  - Declining earnings (-23.6% YoY)
- **Invalidation Conditions:**
  - Daily close below $415.44 (below support/ATR stop buffer)
  - Breakdown below EMA 50 ($422.26) on elevated volume
  - Broad market shift to Bearish / Risk-off regime
- **Model Limitations:**
  - Forecasts are probabilistic research scenarios, not guarantees.
  - Free end-of-day OHLCV excludes earnings whisper/options implied volatility skew.
  - No candidate beat naive unchanged-price baseline on recent OOS window (RMSE 0.0529 vs 0.0529); uncertainty weighted conservatively.

### Recent News (Confirmed vs. Unconfirmed)
| Classification | Headline | Publisher |
|---|---|---|
| Market Commentary / Unconfirmed | Own Boston Scientific For Growth? Plan On Waiting | Trefis |
| Market Commentary / Unconfirmed | Why Intuitive Surgical Is Choosing Volume Over Price | Trefis |
| Market Commentary / Unconfirmed | ISRG Faces ASC Competition: Can Its Ecosystem Protect Market Leadership? | Zacks |
| Market Commentary / Unconfirmed | The 3 Best Healthcare Stocks to Buy With $500 Right Now | Motley Fool |
| Market Commentary / Unconfirmed | 2 Beaten-Down Healthcare Stocks to Buy for 2027 and Beyond | Motley Fool |
