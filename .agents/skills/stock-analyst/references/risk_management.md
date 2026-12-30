# Investment Discipline & Risk Management (Stoic Framework)

Adapted from Warren Buffett's Five Stoic Principles (New Trader U reference)
into concrete, testable system rules:

## 1. Dichotomy of Control (Focus on Process, Not Outcomes)
- Market prices, Fed surprises, and overnight gaps are outside our control.
- Controllable elements are data quality, deterministic indicator math,
  position risk boundaries, invalidation levels, and immutable forecast logging.
- Every report must define clear **invalidation levels** and **risk-to-reward**
  ratios before considering any setup attractive.

## 2. Circle of Competence (Stay Within Verifiable Data)
- Never invent missing fundamentals, news, or indicator values.
- Clearly label data freshness (`real-time`, `delayed`, `end-of-day`) and
  timeframe caps (`1H` ~730d limit).
- Flag unverified rumors separately from confirmed filings/earnings events.
- Distinguish a **strong company** (high fundamental score) from a **strong
  trading setup** (technical readiness + reasonable entry risk).

## 3. Inner Scorecard (Consistent Rules Over Crowd Hype)
- Do not chase popular tickers just because they are trending on social media;
  scan all 15 sectors equally.
- Never lower `min_qualifying_score` just to fill 10 watchlist slots. Zero
  qualifying setups is a valid, disciplined research output.
- Do not alter production scoring weights or model versions in response to
  recent short-term wins or losses. All changes require walk-forward testing
  and explicit user approval.

## 4. Emotional Restraint / Cooling-Off (Anti-FOMO & Contradictory Evidence)
- Penalize parabolic extensions (`>2.0 ATR` above EMA 20, `RSI > 72`, sudden
  unexplained `+8%` single-day spikes).
- Mandatory **Contradictory Evidence** section for every featured stock:
  explicitly document bearish indicators, valuation concerns, weak sector flow,
  or macro headwinds.
- Flag imminent earnings announcements (within 10 trading days) as binary event
  risk.

## 5. Sustainable Routines (Accountability & Long-Term Consistency)
- Run consistent scheduled research cycles (Pre-Market, Post-Market, Weekly,
  Monthly) respecting NYSE holidays and early closes.
- Log every prediction immutably and measure real out-of-sample outcomes so the
  system improves from verified evidence rather than selective memory.

## 6. Execution Reality, Friction Cliff & 5-Gate Pre-Live Validation
- **Cost-Adjusted Break-Even Win Rate**:
  `p* = (1 + c_R) / (R + 1)`, where `c_R = round_trip_cost / |entry - stop|`.
  Low-timeframe setups (`1M`/`5M`/`15M`) or any trade with `c_R >= 0.10`
  (`>= 10%` of 1R consumed by spread + slippage) trigger an explicit **Friction
  Cliff Warning** recommending `1H/4H/1D` swing execution.
- **Dynamic 20-MA Trailing Exit**: Provide `EMA 20` / `SMA 20` close-below
  trailing references alongside fixed `TP1`/`TP2` targets so strong trend runs
  are not prematurely capped at `1.5R–2R`.
- **Risk-Survival Cap**: Default risk guidance is `0.5%–1.0%` of account equity
  per trade (warn whenever risk exceeds `2.0%`), paired with pausing after 2
  consecutive losing trades.
- **5 Pre-Live Validation Gates** (`backtest.py: evaluate_prelive_validation_gates`):
  1. **Standard OHLC Execution** (`t -> t+1` open; never synthetic HA fills).
  2. **Full Cost Accounting** (commission + slippage per side).
  3. **Sample Depth & Deflated Sharpe Ratio (DSR)** (Bailey & López de Prado 2014; flags `N < 300` or `DSR < 0.95`).
  4. **Parameter Neighborhood Stability** (`±1` / `±10%` EMA sweep checking for sign flips).
  5. **200-Run Randomized-Entry Null Benchmark** vs. Buy-and-Hold (percentile rank & `p`-value).
