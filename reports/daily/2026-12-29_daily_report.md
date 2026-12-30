# Daily Market Intelligence & Stock Watchlist Report — 2026-12-29

> **Research Only:** Evidence-based quantitative analysis, not investment advice or autonomous trade execution.
> **Market Data Source:** `yfinance + SEC EDGAR + FRED` | **Freshness:** `end-of-day / delayed` | **Strategy:** `v1.0.0` | **Model:** `v1.0.0-cpu-ensemble`

## 1. Market Regime & Benchmarks

- **Detected Regime:** **Bullish | Normal volatility | Risk-on**
- **Top Sectors (1M RS):** Communication Services, Technology, Semiconductors
- **Weakest Sectors (1M RS):** Materials, Beverages, Consumer Staples

| Benchmark | Symbol | Last | 1D % | 5D % | 1M % | 3M % | Above EMA 200 |
|---|---|---:|---:|---:|---:|---:|---|
| S&P 500 | `^GSPC` | 7393.4 | -0.34% | 0.6% | 1.31% | -3.62% | Yes |
| Nasdaq-100 | `^NDX` | 27755.77 | -0.6% | -0.51% | 3.85% | -8.52% | No |
| Dow Jones Industrial Average | `^DJI` | 50455.94 | -0.05% | 1.32% | -0.63% | -1.74% | No |
| Russell 2000 | `^RUT` | 2686.33 | -0.22% | -0.35% | -2.33% | -4.33% | No |
| CBOE Volatility Index (VIX) | `^VIX` | 15.55 | 0.78% | -8.53% | -34.69% | -4.83% | No |
| US Dollar Index (DXY) | `DX-Y.NYB` | 106.75 | 0.33% | 0.56% | 2.64% | 5.31% | Yes |
| WTI Crude Oil | `CL=F` | 78.7 | -1.49% | -3.95% | -5.27% | -11.95% | No |
| Gold Futures | `GC=F` | 3559.0 | -1.22% | -2.12% | -2.21% | -14.85% | No |
| US 10-Year Treasury Yield | `^TNX` | 5.06 | 0.56% | 1.08% | 2.59% | -3.63% | Yes |

### Macro Snapshot (FRED)
| Indicator | Series | Latest | Prev | Delta | As Of |
|---|---|---:|---:|---:|---|
| Federal Funds Effective Rate | `DFF` | 4.14 | 4.14 | 0.0 | 2026-12-28 |
| US CPI All Urban Consumers | `CPIAUCSL` | 337.196 | 337.476 | -0.28 | 2026-11-01 |
| 10-Year Treasury Constant Maturity | `DGS10` | 5.04 | 5.04 | 0.0 | 2026-12-28 |
| 10Y-2Y Treasury Spread | `T10Y2Y` | 0.22 | 0.19 | 0.03 | 2026-12-29 |
| WTI Crude Oil Spot (FRED) | `DCOILWTICO` | 86.64 | 84.47 | 2.17 | 2026-12-22 |

## 2. Sector Rotation (15 Sectors)

| Rank | Sector | ETF | 1W % | 1M % | 3M % | RS vs S&P (1M) | Score |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | Communication Services | `XLC` | 2.97% | 11.39% | 5.58% | 10.08% | 99.8 |
| 2 | Technology | `XLK` | -0.4% | 7.58% | -13.85% | 6.27% | 77.6 |
| 3 | Semiconductors | `SMH` | -3.73% | 7.25% | -24.49% | 5.94% | 71.1 |
| 4 | Industrials | `XLI` | 2.55% | 4.46% | 0.85% | 3.15% | 68.0 |
| 5 | Real Estate | `XLRE` | 2.98% | 4.01% | 10.33% | 2.7% | 66.6 |
| 6 | Energy | `XLE` | 4.44% | 2.98% | 0.99% | 1.67% | 64.2 |
| 7 | Pharmaceuticals | `XPH` | -1.27% | 2.2% | 1.83% | 0.89% | 52.1 |
| 8 | Utilities | `XLU` | 2.37% | 0.87% | 12.07% | -0.44% | 51.6 |
| 9 | Consumer Discretionary | `XLY` | 0.95% | 1.1% | 8.98% | -0.21% | 50.5 |
| 10 | Financial Services | `XLF` | 2.35% | -0.55% | 3.71% | -1.86% | 45.2 |
| 11 | Healthcare | `XLV` | 2.27% | -0.87% | 6.32% | -2.18% | 43.6 |
| 12 | Oil & Gas | `XOP` | 3.36% | -1.52% | -8.2% | -2.83% | 42.3 |
| 13 | Materials | `XLB` | 2.7% | -1.81% | 1.64% | -3.12% | 40.0 |
| 14 | Beverages | `PBJ` | 1.42% | -1.69% | 1.64% | -3.0% | 38.6 |
| 15 | Consumer Staples | `XLP` | 1.18% | -2.28% | 9.62% | -3.59% | 35.6 |

## 3. Qualifying Stock Watchlist (Up to 10 Setups)

| Ticker | Sector | Setup Category | Price | EMA 20 / 50 / 200 | RSI | Proj RSI 10D (Model) | RVOL | Score | Entry Zone | Target Zone | Invalidation | Stop % | R:R | Risk |
|---|---|---|---:|---|---:|---|---:|---:|---|---|---|---:|---:|---|
| **EQIX** | Real Estate | Early watchlist candidate | $1077.65 | 1034.41 / 1022.48 / 996.62 | 64.92 | 64.92 (41.41–78.38) · `baseline_unchanged` | 0.62x | **77.9** | $1065.1–$1096.48 | $1127.86–$1165.52 | $1014.89 | 5.82% | 1.1x | Medium |
| **MCD** | Consumer Discretionary | Early watchlist candidate | $287.81 | 281.74 / 273.40 / 272.15 | 63.74 | 69.13 (45.28–79.8) · `baseline_trend` | 0.54x | **77.2** | $285.48–$291.3 | $297.12–$304.11 | $276.17 | 4.04% | 1.1x | Low |
| **PG** | Consumer Staples | Early watchlist candidate | $175.35 | 173.46 / 168.28 / 155.41 | 59.17 | 63.3 (40.13–76.45) · `baseline_trend` | 0.68x | **74.8** | $174.11–$177.21 | $180.31–$184.04 | $169.14 | 3.54% | 1.1x | Low |
| **HON** | Industrials | Breakout preparation | $234.90 | 228.09 / 224.56 / 222.71 | 59.63 | 63.82 (44.88–74.73) · `baseline_trend` | 0.46x | **74.7** | $232.2–$238.94 | $245.68–$253.77 | $225.2 | 4.13% | 1.53x | Low |
| **ABBV** | Pharmaceuticals | Early watchlist candidate | $293.21 | 288.92 / 285.38 / 257.10 | 57.68 | 57.68 (37.08–73.4) · `baseline_unchanged` | 0.61x | **72.7** | $290.3–$296.23 | $304.85–$313.58 | $278.66 | 4.96% | 1.1x | Low |
| **ISRG** | Healthcare | Breakout preparation | $436.40 | 423.53 / 422.26 / 429.17 | 57.7 | 57.7 (38.39–72.86) · `baseline_unchanged` | 0.5x | **68.9** | $430.58–$445.13 | $459.68–$477.15 | $415.44 | 4.8% | 1.53x | Medium |
| **KO** | Beverages | Breakout preparation | $94.86 | 94.31 / 93.68 / 86.11 | 52.9 | 37.96 (37.55–62.99) · `lightgbm` | 0.51x | **68.0** | $94.15–$95.93 | $97.71–$99.85 | $92.29 | 2.71% | 1.53x | Low |
| **MNST** | Beverages | Early watchlist candidate | $44.35 | 44.03 / 44.36 / 43.31 | 52.0 | 52.0 (34.82–68.68) · `baseline_unchanged` | 0.5x | **68.0** | $43.85–$45.1 | $46.35–$47.85 | $42.55 | 4.06% | 1.53x | Low |
| **NEM** | Materials | Early watchlist candidate | $107.98 | 107.43 / 109.50 / 107.88 | 50.18 | 51.68 (33.69–69.39) · `baseline_trend` | 0.5x | **67.2** | $106.23–$110.61 | $114.99–$120.25 | $101.67 | 5.84% | 1.53x | Medium |
| **AAPL** | Technology | Early watchlist candidate | $343.76 | 342.20 / 342.15 / 316.52 | 51.01 | 51.01 (35.47–66.58) · `baseline_unchanged` | 0.53x | **66.8** | $340.49–$348.66 | $356.83–$366.63 | $332.0 | 3.42% | 1.53x | Low |

### Applied Filters & Score Breakdown (Transparency)
- **Scanned:** 45 stocks | **Passed Liquidity:** 45 | **Above Threshold (58.0):** 24 | **Selected:** 10 (max 10, max 3/sector)
- **Weights:** Tech 25% · Breakout 20% · Vol 15% · Fund 15% · Sentiment 10% · Sector 10% · Risk 5%
- *Note: `Breakout Score` (0–100) is a ranking heuristic, strictly distinct from calibrated probability (`N/A` until out-of-sample calibrated).*

## 4. Individual Setup Summaries
### 1. EQIX — Equinix, Inc. (`Real Estate`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** vcp, cup_and_handle, ascending_triangle, double_bottom
- **Supporting:** EMA 20 > EMA 50 > EMA 200 (bullish alignment); Constructive RSI momentum (64.9); Positive MACD histogram; Detected pattern: Vcp; Detected pattern: Cup And Handle; Detected pattern: Ascending Triangle; Detected pattern: Double Bottom; Near breakout resistance $1088.23 (1.0% away)
- **Contradicting / Risks:** Light participation (RVOL 0.62x); Rich valuation (Forward P/E 52.4x)
- **Invalidation:** Daily close below $1014.89 (below support/ATR stop buffer); Breakdown below EMA 50 ($1022.48) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_EQIX_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/EQIX_20261228_forecast.html)
### 2. MCD — McDonald's Corporation (`Consumer Discretionary`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** consolidation, vcp, double_bottom
- **Supporting:** EMA 20 > EMA 50 > EMA 200 (bullish alignment); Recent Golden Cross (3d ago); Constructive RSI momentum (63.7); Trending ADX (25.5) with +DI > -DI; Detected pattern: Vcp; Detected pattern: Double Bottom; EMA compression (3.3% spread) — potential expansion setup; Tight price consolidation
- **Contradicting / Risks:** Negative MACD histogram; Light participation (RVOL 0.54x)
- **Invalidation:** Daily close below $276.17 (below support/ATR stop buffer); Breakdown below EMA 50 ($273.40) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_MCD_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/MCD_20261228_forecast.html)
### 3. PG — The Procter & Gamble Company (`Consumer Staples`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** consolidation, vcp, double_bottom
- **Supporting:** EMA 20 > EMA 50 > EMA 200 (bullish alignment); Constructive RSI momentum (59.2); Trending ADX (28.7) with +DI > -DI; Detected pattern: Vcp; Detected pattern: Double Bottom; Tight price consolidation; Constructive pullback/retest to dynamic EMA support; Near breakout resistance $178.24 (1.6% away)
- **Contradicting / Risks:** Negative MACD histogram; Light participation (RVOL 0.68x)
- **Invalidation:** Daily close below $169.14 (below support/ATR stop buffer); Breakdown below EMA 50 ($168.28) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_PG_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/PG_20261228_forecast.html)
### 4. HON — Honeywell International Inc. (`Industrials`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** double_bottom
- **Supporting:** EMA 20 > EMA 50 > EMA 200 (bullish alignment); Recent Golden Cross (14d ago); Constructive RSI momentum (59.6); Positive MACD histogram; Detected pattern: Double Bottom; EMA compression (2.3% spread) — potential expansion setup; Near breakout resistance $238.45 (1.5% away); Rising 20-day OBV (accumulation)
- **Contradicting / Risks:** Light participation (RVOL 0.46x); Declining earnings (-63.6% YoY)
- **Invalidation:** Daily close below $225.20 (below support/ATR stop buffer); Breakdown below EMA 50 ($224.56) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_HON_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/HON_20261228_forecast.html)
### 5. ABBV — AbbVie Inc. (`Pharmaceuticals`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** consolidation, vcp, descending_triangle, double_top, double_bottom
- **Supporting:** EMA 20 > EMA 50 > EMA 200 (bullish alignment); Constructive RSI momentum (57.7); Positive MACD histogram; Detected pattern: Vcp; Detected pattern: Double Bottom; Tight price consolidation; Constructive pullback/retest to dynamic EMA support; Near breakout resistance $293.30 (0.0% away)
- **Contradicting / Risks:** Bearish/caution pattern: Descending Triangle; Bearish/caution pattern: Double Top; Light participation (RVOL 0.61x)
- **Invalidation:** Daily close below $278.66 (below support/ATR stop buffer); Breakdown below EMA 50 ($285.38) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_ABBV_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/ABBV_20261228_forecast.html)
### 6. ISRG — Intuitive Surgical, Inc. (`Healthcare`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** consolidation, double_bottom
- **Supporting:** Price above EMA 200; Constructive RSI momentum (57.7); Positive MACD histogram; Detected pattern: Double Bottom; EMA compression (1.6% spread) — potential expansion setup; Tight price consolidation; Near breakout resistance $446.81 (2.4% away); Rising 20-day OBV (accumulation)
- **Contradicting / Risks:** Light participation (RVOL 0.50x); Declining earnings (-23.6% YoY)
- **Invalidation:** Daily close below $415.44 (below support/ATR stop buffer); Breakdown below EMA 50 ($422.26) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_ISRG_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/ISRG_20261228_forecast.html)
### 7. KO — The Coca-Cola Company (`Beverages`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** consolidation, vcp, double_top, double_bottom
- **Supporting:** EMA 20 > EMA 50 > EMA 200 (bullish alignment); Constructive RSI momentum (52.9); Detected pattern: Vcp; Detected pattern: Double Bottom; Tight price consolidation; Constructive pullback/retest to dynamic EMA support; Near breakout resistance $97.71 (3.0% away); Solid revenue growth (7.4% YoY)
- **Contradicting / Risks:** Negative MACD histogram; Bearish/caution pattern: Double Top; Light participation (RVOL 0.51x); Falling 20-day OBV (distribution)
- **Invalidation:** Daily close below $92.29 (below support/ATR stop buffer); Breakdown below EMA 50 ($93.68) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_KO_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/KO_20261228_forecast.html)
### 8. MNST — Monster Beverage Corporation (`Beverages`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** consolidation, double_top, double_bottom
- **Supporting:** Price above EMA 200; Constructive RSI momentum (52.0); Positive MACD histogram; Detected pattern: Double Bottom; EMA compression (2.4% spread) — potential expansion setup; Tight price consolidation; Constructive pullback/retest to dynamic EMA support; Near breakout resistance $44.73 (0.9% away)
- **Contradicting / Risks:** Bearish/caution pattern: Double Top; Light participation (RVOL 0.50x)
- **Invalidation:** Daily close below $42.55 (below support/ATR stop buffer); Breakdown below EMA 50 ($44.36) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_MNST_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/MNST_20261228_forecast.html)
### 9. NEM — Newmont Corporation (`Materials`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** None
- **Supporting:** Price above EMA 200; Constructive RSI momentum (50.2); Positive MACD histogram; EMA compression (1.9% spread) — potential expansion setup; Constructive pullback/retest to dynamic EMA support; Near breakout resistance $111.53 (3.3% away); Rising 20-day OBV (accumulation); Strong revenue growth (15.2% YoY)
- **Contradicting / Risks:** Light participation (RVOL 0.50x)
- **Invalidation:** Daily close below $101.67 (below support/ATR stop buffer); Breakdown below EMA 50 ($109.50) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_NEM_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/NEM_20261228_forecast.html)
### 10. AAPL — Apple Inc. (`Technology`)
- **Company vs. Setup:** Strong company & constructive setup | **Patterns:** None
- **Supporting:** EMA 20 > EMA 50 > EMA 200 (bullish alignment); Constructive RSI momentum (51.0); Positive MACD histogram; Constructive pullback/retest to dynamic EMA support; Near breakout resistance $347.11 (1.0% away); Solid revenue growth (11.7% YoY); High operating margin (33.0%); Positive FCF ($105.66B)
- **Contradicting / Risks:** Light participation (RVOL 0.53x); Falling 20-day OBV (distribution)
- **Invalidation:** Daily close below $332.00 (below support/ATR stop buffer); Breakdown below EMA 50 ($342.15) on elevated volume; Broad market shift to Bearish / Risk-off regime
- **Report & Chart:** [Stock Report](file:///F:/projects/trading bot/reports/stocks/2026-12-28_AAPL_report.md) | [Interactive Chart](file:///F:/projects/trading bot/reports/charts/forecasts/AAPL_20261228_forecast.html)

## 5. Continuous Prediction Evaluation Summary (Strictly Segregated by Origin)
- **Newly Generated Live Forward Predictions Today:** 40
- **Live Forward Ledger (`live_forward`):** Total 80 | Pending 80 | Evaluated 0 | Invalidated 0 | Dir Acc (incl. inv) N/A% (`n=0`)
- **Historical Replay Ledger (`historical_replay` — kept separate!):** Total 16 | Evaluated 11 | Invalidated 5 | Dir Acc (eval only) 27.3% (`n=11`) | Dir Acc (incl. inv) 31.2% (`n=16`) | Dir Calls Only 62.5% (`n=8`) | MAPE 6.0%
- **Historical Dashboard:** [prediction_history.html](../dashboard/prediction_history.html)

### Largest Prediction Errors (Historical Replay Audit — separate from live)
| Ticker | Horizon | Model | Pred Date | Predicted | Actual | Error % | Status | Dir |
|---|---:|---|---|---:|---:|---:|---|---|
| CAT | 5D | `baseline_trend` | 2026-11-13 | $582.46 | $510.45 | 14.11% | invalidated | Invalidated |
| AVGO | 5D | `baseline_unchanged` | 2026-11-13 | $346.37 | $303.85 | 13.99% | evaluated | Incorrect |
| JPM | 5D | `baseline_unchanged` | 2026-11-13 | $346.19 | $310.53 | 11.48% | invalidated | Invalidated |
| META | 10D | `baseline_trend` | 2026-09-25 | $797.53 | $718.12 | 11.06% | evaluated | Incorrect |
| JPM | 10D | `baseline_unchanged` | 2026-11-13 | $346.19 | $322.31 | 7.41% | invalidated | Invalidated |

---
*Data limitations: Free Yahoo Finance EOD/delayed feed; 1H history capped ~730 days; 4H bars aggregated from RTH sessions. Predictions are immutable records stored in persistent database.*