# Technical Analysis Methodology

All calculations are performed deterministically in `scripts/indicators.py`.

## 1. Standardized Exponential Moving Averages (Exclusive Default)

| Indicator | Period | Source | Color |
|---|---:|---|---|
| EMA 20 | 20 | Close | Yellow `#F0B90B` |
| EMA 50 | 50 | Close | Pink `#E83EAB` |
| EMA 200 | 200 | Close | Purple `#B084F5` |

Formula: `EMA_t = Close_t * alpha + EMA_{t-1} * (1 - alpha)`, where `alpha = 2 / (n + 1)` (`pandas.Series.ewm(span=n, adjust=False).mean()`).

### Recognized EMA Conditions
- **Bullish alignment**: `EMA 20 > EMA 50 > EMA 200` (all rising adds conviction).
- **Bearish alignment**: `EMA 20 < EMA 50 < EMA 200`.
- **EMA compression**: `(max(EMA20, EMA50, EMA200) - min(EMA20, EMA50, EMA200)) / Close <= 3.5%` — signals consolidation or imminent regime transition.
- **EMA expansion**: 5-bar EMA slope magnitude >= 0.8% with widening inter-EMA spread.
- **Golden cross**: `EMA 50` crosses above `EMA 200` (checked within recent 15 bars).
- **Death cross**: `EMA 50` crosses below `EMA 200`.
- **Slope**: `(EMA_t - EMA_{t-5}) / EMA_{t-5}`.
- **Distance to EMA**: Both percentage `(Close - EMA) / EMA` and ATR-normalized `(Close - EMA) / ATR(14)`.
- **Dynamic pullback / retest**: Price low touches within `0.75 * ATR` of rising EMA 20 or EMA 50 while closing above it.

## 2. Momentum, Volatility & Volume Indicators
- **RSI (14)**: Wilder's smoothed exponential average of gains vs. losses (`alpha = 1/14`). Overbought = 70, Oversold = 30.
- **MACD (12, 26, 9)**: `MACD = EMA(12) - EMA(26)`, `Signal = EMA(MACD, 9)`, `Hist = MACD - Signal`.
- **Stochastic RSI (14, 14, 3, 3)**: Min-max scaling of RSI(14) over 14 bars, smoothed with 3-bar SMA (%K) and 3-bar SMA of %K (%D).
- **ADX (14)**: Wilder's smoothing of `+DI`, `-DI`, and `DX`. Strong trend when `ADX >= 25`.
- **ROC (12)**: `(Close_t / Close_{t-12} - 1) * 100`.
- **ATR (14)**: Wilder's smoothed True Range.
- **Bollinger Bands (20, 2)**: `SMA(20) ± 2 * std(20)`. **BB Width** = `(Upper - Lower) / Mid`.
- **Historical Volatility (20)**: `std(log returns, 20) * sqrt(252)`.
- **Relative Volume (RVOL)**: `Volume_t / mean(Volume_{t-20..t-1})`. Spike >= 2.0×.
- **OBV**: Cumulative signed volume.
- **VWAP**: Rolling 20-day typical-price volume-weighted average on daily bars; true session VWAP on intraday `1H` bars.
- **Price-Volume Divergence**: Price makes a higher high over the lookback window while OBV fails to confirm (bearish divergence), or lower low with rising OBV (bullish divergence).

## 3. Documented, Testable Chart Pattern Criteria
- **Support & Resistance**: Fractal pivot highs/lows (`left=4, right=4`) clustered within 2% price tolerance, ranked by touch count and recency.
- **Trendlines**: Ordinary least-squares regression lines across the last 3–5 swing highs (resistance line) and swing lows (support line).
- **Market Structure**: Comparing last two swing highs and lows (`HH/HL` bullish, `LH/LL` bearish, else mixed).
- **Consolidation**: 20-bar range `(high_max - low_min) / close <= 8%` or BB Width below its 25th percentile.
- **Breakout / Breakdown**: Close above nearest cluster resistance (or below support) with `RVOL >= 1.2` (volume confirmation noted separately).
- **False Breakout**: Bar within prior 3 sessions closed above resistance (or below support) followed by current close back inside the prior range.
- **VCP (Volatility Contraction Pattern)**: Close within 15% of 52-week high, at least 2 shrinking pullback depth contractions over 60 bars, and declining volume in the tightest contraction.
- **Bull Flag**: Prior pole >= +10% within 15 bars followed by a controlled downward/sideways channel (<= 12 bars, retracement < 50% of pole) on contracting volume.
- **Cup & Handle**: U-shaped base (depth 12–38%, recovering near left rim) followed by a shallow tight handle (<= 12% pullback).
- **Ascending / Descending Triangle**: Flat horizontal boundary (<= 2.5% drift) paired with rising lows (ascending) or falling highs (descending).
- **Double Top / Double Bottom**: Two prominent pivots within 3% price tolerance separated by >= 8 bars with a neckline confirmation level.

## 4. Multi-Timeframe Alignment
- `1W`: Long-term structural trend (dominant bias).
- `1D`: **Primary** analysis, screening, and forecasting timeframe.
- `4H`: Breakout confirmation (deterministically aggregated from `1H` regular trading hours `09:30–13:30 ET` and `13:30–16:00 ET`; shorter afternoon bar is explicitly disclosed).
- `1H`: Entry timing and short-term momentum (note: `yfinance` caps `1H` history to ~730 days).


## 5. Additional Deterministic Price-Action Tools (Added from Data Trader Framework)
- **Fair Value Gaps (FVG)**: 3-candle imbalance (`Low[i+1] > High[i-1]` bullish; `High[i+1] < Low[i-1]` bearish; minimum width `0.25%`). Fill status tracked forward strictly across subsequent candles as `unfilled`, `partially_filled`, or `mitigated`.
- **RSI / MACD Divergence**: Backward-confirmed swing pivots (`pivot_lb=3`). Bullish when price makes a lower low (`< -0.3%`) while RSI(14) rises (`> +1.5`) or MACD histogram turns up; bearish on higher high (`> +0.3%`) with falling RSI (`< -1.5`) or weakening histogram.
- **Candlestick Patterns**: Deterministic rules for **Bullish/Bearish Engulfing**, **Hammer**, **Shooting Star**, and **Inside Bar**, gated by ATR significance and 10-bar range location.
- **Heikin Ashi (Visual Mode Only)**: `HA_Close = (O+H+L+C)/4`, `HA_Open[i] = (HA_Open[i-1]+HA_Close[i-1])/2`. Used exclusively for optional chart noise smoothing — all indicators, S/R levels, and forecasts remain anchored strictly to real OHLC prices.

## 6. Orthogonal Factors, MFI(14) & Contextual AMT Volume Profile
- **MFI (14)** (*Money Flow Index*): Volume-weighted typical-price momentum (`TP = (H+L+C)/3`, `RawMF = TP * Volume`). Orthogonal to price-only RSI so liquidity/flow confirmation does not merely echo price momentum.
- **Volume Z-Score (20)**: `(Vol_t - mean(Vol_{t-20..t-1})) / std(Vol_{t-20..t-1})` computed causally on prior bars only.
- **3 Orthogonal Factors** (avoiding collinear oscillator stacking where RSI, Stochastic, and MACD share ~86% variance):
  1. **Higher-TF Regime**: EMA 50/200 alignment + non-repainting market structure.
  2. **Volatility State**: 120-bar BBW percentile (`Squeeze <= 25%`, `Normal`, `Expanded >= 75%`) + `ATR%`.
  3. **Liquidity & Flow**: `MFI(14)`, `Volume Z-Score(20)`, `RVOL(20)`, and `VWAP(20)` positioning.
- **Evidence Tiers**:
  - `Tier 1 · Institutional` (`auto_eligible=True`): `Volatility Squeeze (BBW + MFI + 20-MA Trail)`, `Breakout & Range`.
  - `Tier 2 · Regime-Dependent` (`auto_eligible=True`): `Smart Money (SMC)`, `Trend Pullback & Fib`, `Momentum & Divergence`.
  - `Tier 3 · Visual Only` (`auto_eligible=False`): `Reversal & Exhaustion`, `Heikin Ashi Trend` (excluded from Auto selection; OHLC execution only).
- **Contextual AMT Volume Profile (`VAH / VAL / POC`)**: Computes 70% Value Area (`VAH`, `VAL`) around `POC`, anchored to the prior completed session on intraday timeframes (`1M–4H`) and visible window on `>= 1D`. Includes an automatic **`50/60/70` row-count stability check** (flags `poc_stable=False` if `POC` drifts `> 1.0%`) and an **overnight gap flag** (`|gap| >= 2.0%`).
