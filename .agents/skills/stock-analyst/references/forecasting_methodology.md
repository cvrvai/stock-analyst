# Forecasting Methodology & Model Improvement Governance

## 1. Multi-Horizon Forecast Targets
Generate forecasts for **1, 5, 10, and 20 trading days** (respecting the `XNYS`
exchange calendar for expiration dates).

## 2. CPU-First Model Zoo & Mandatory Baselines
Every candidate model is evaluated against two mandatory naive baselines:
1. **`baseline_unchanged`**: Random walk / unchanged close (`y_hat(t+h) = y(t)`).
2. **`baseline_trend`**: Rolling 20-day drift with realized-volatility bands.

Candidate statistical, ML, and foundation models:
3. **`arima`**: Bounded `statsmodels` ARIMA on log-returns (CPU).
4. **`random_forest`**: Direct multi-horizon log-return regressor + residual intervals (CPU).
5. **`xgboost`**: CPU `hist` gradient boosted trees (direct multi-horizon).
6. **`lightgbm`**: CPU gradient boosted trees with quantile heads (10th / 50th / 90th percentile).
7. **`chronos_bolt`** *(optional)*: Amazon Chronos-Bolt (Apache-2.0) zero-shot
   probabilistic model. Auto-detects CUDA when available and falls back to CPU.
   Never a hard requirement for remote automation.

Do **not** assume complex models outperform simple baselines. Selection uses
strict rolling out-of-sample cross-validation (no future leakage). Only models
whose out-of-sample RMSE improves upon (or matches within tolerance of) the
naive baseline are selected; fallback is clearly reported.

## 3. Strict Derived Projected Indicators
For each forecast scenario (`neutral`, `bullish`, `bearish`):
1. Concatenate `historical_closes` (strictly up to `data_as_of`) with the
   scenario's forecasted close path `[p_1, p_2, ..., p_h]`.
2. Run the exact deterministic `EMA(20)`, `EMA(50)`, `EMA(200)`, `RSI(14)`, and
   `MACD(12,26,9)` formulas on the concatenated series.
3. Slice the projected tail steps `1..h`.

Never produce arbitrary or LLM-guessed future indicator numbers.

## 4. Immutability & Evaluation Metrics
- Every live forecast writes immutable rows to `predictions`,
  `forecast_price_points`, and `forecast_technical_indicators`.
- Upon reaching `expiration_date` (XNYS trading day), `scripts/evaluation.py`
  writes realized closes/indicators to `actual_market_outcomes` and computes:
  - MAE, RMSE, MAPE
  - Directional accuracy
  - Target range hit & 80%/95% prediction interval coverage
  - Breakout precision, recall, and false-breakout rate
  - RSI and EMA 20/50/200 prediction errors
  - Baseline comparison delta (vs. unchanged & trend)
- Metrics are sliced separately by **horizon**, **model**, **strategy**,
  **sector**, and **market regime**.

## 5. Model Improvement Governance (6-Step Protocol)
1. **Investigate** original market regime, volatility, and macro conditions.
2. **Diagnose** root causes of errors (earnings gap, data delay, trend shift,
   overfitting, false breakout rule).
3. **Classify** whether weakness originates in data, indicators, model, or
   screening rules.
4. **Propose** candidate model/rule change with evidence.
5. **Validate** candidate against historical walk-forward AND unseen out-of-sample data.
6. **Compare & Gate** candidate vs. current production version. **Never**
   auto-promote a model or modify `strategy_versions` without explicit user
   approval. Keep full version history for before/after comparisons.
