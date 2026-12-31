---
name: stock-analyst
description: >-
  Quantitative US stock market research, multi-sector breakout screening,
  deterministic technical analysis (EMA 20/50/200), CPU-first forecasting,
  interactive Plotly charting, backtesting, and immutable prediction history
  evaluation. Use when analyzing US stocks, running daily/weekly/monthly market
  scans, generating price forecast scenarios, producing technical charts,
  verifying past predictions against actual outcomes, or running scheduled
  stock intelligence workflows.
---

# AI Stock Analyst Skill (`stock-analyst`)

Evidence-based quantitative research and continuous prediction accountability
system for US equities across 15 sectors. **Never** fabricate market data,
manually compute technical indicators, invent projected EMA/RSI/MACD values,
or modify historical prediction records after observing market outcomes.

## Core Principles & Guardrails

1. **Deterministic Computation Only**: Always run the Python tools in
   `./scripts/` via `./scripts/cli.py`. Never estimate EMA, RSI, MACD, ATR,
   pattern geometry, or forecast errors by hand.
2. **Standardized Moving Averages**: Use EMA 20 (`#F0B90B`), EMA 50 (`#E83EAB`),
   and EMA 200 (`#B084F5`) as the **primary** moving averages across all charts,
   screens, forecasts, and reports. Secondary SMA 20 (`#06B6D4`), SMA 50
   (`#3B82F6`), and SMA 200 (`#475569`) overlays are enabled as configurable
   references (toggleable / hidden by default on interactive HTML charts,
   optional in PNG via `--show-sma`, and deterministically derived on forecasts).
3. **Immutable Prediction History**: Every generated forecast is written once
   to persistent SQLite/PostgreSQL (`predictions`, `forecast_price_points`,
   `forecast_technical_indicators`) protected by database triggers. Actual
   outcomes and evaluations are recorded in **separate tables**
   (`actual_market_outcomes`, `prediction_evaluations`).
4. **Derived Projected Indicators**: Projected EMA 20/50/200, RSI(14), and MACD
   must come from appending each forecasted price path onto historical closes
   and running the exact indicator formulas.
5. **Data Transparency**: Always disclose provider source, freshness label
   (`real-time`, `delayed`, or `end-of-day`), and timeframe caps (e.g., Yahoo
   Finance `1H` history is capped at ~730 days; `4H` is aggregated from RTH
   `1H` sessions).
6. **Stoic Discipline**: Follow [risk_management.md](./references/risk_management.md)
   (Buffett's 5 Stoic principles). Distinguish strong companies from strong
   trading setups, report contradictory evidence and invalidation levels, and
   output "No qualifying setups" when thresholds are not met.
7. **Top-Down First-Look Checklist & Evidence-Tiered Auto Engine**: Follow the
   top-down institutional order (`01` **5-Gate First-Look Checklist**:
   `10:00–15:30 ET` window, `Yesterday Close > 200D SMA`, `Price > PDH`,
   `Price > Premarket High PMH`, `Price >= HOD` + Scanner A `Gap % / RVOL`
   context → `02` Higher-TF Trend & 200D SMA → `03` Key Levels & Market
   Structure → `04` Volume & Money Flow → `05` Active Chart Strategy). The
   chart still auto-applies the best **Tier 1** (`Volatility Squeeze`,
   `Breakout & Range`) or **Tier 2** (`Smart Money SMC`, `Trend Pullback & Fib`,
   `Momentum & Divergence`) playbook while excluding **Tier 3** visual-only
   playbooks (`Reversal & Exhaustion`, `Heikin Ashi Trend`). Always execute and
   backtest strictly on real OHLC data and pass strategies through the 5-Gate
   Pre-Live Validator (`evaluate_prelive_validation_gates`).

## Reference Documentation (Progressive Disclosure)

Read only what is needed for the current task:
  - [technical_methodology.md](./references/technical_methodology.md) — EMA rules,
  momentum/volatility/volume formulas, Fair Value Gaps (FVG), RSI/MACD
  divergence, candlestick patterns, Heikin Ashi, multi-timeframe alignment, and
  chart pattern criteria.
- [scoring_methodology.md](./references/scoring_methodology.md) — 0–100
  configurable scoring weights, score vs. calibrated probability separation,
  and transparent filter explanations.
- [risk_management.md](./references/risk_management.md) — Buffett's 5 Stoic
  principles, anti-FOMO rules, earnings-risk flags, and governance discipline.
- [forecasting_methodology.md](./references/forecasting_methodology.md) —
  CPU-first model zoo, baseline comparisons, probability calibration, and
  6-step model improvement governance.

## Standard CLI Workflow

Run commands from the workspace root (`f:\projects\trading bot`):

```powershell
# 1. Initialize persistent database and seed v1.0.0 model/strategy versions
python .agents/skills/stock-analyst/scripts/cli.py init-db

# 2. Check calendar/idempotency gate before automated runs
python .agents/skills/stock-analyst/scripts/cli.py gate --job pre_market

# 3. Verify matured pending predictions against actual market closes
python .agents/skills/stock-analyst/scripts/cli.py evaluate

# 4. Run multi-sector scan, generate charts, persist predictions, and build daily report
python .agents/skills/stock-analyst/scripts/cli.py scan --universe core_multi_sector --report daily

# 5. Analyze a single ticker in depth (1H/4H/1D/1W + fundamentals + forecast + chart)
python .agents/skills/stock-analyst/scripts/cli.py analyze AAPL

# 6. Run walk-forward backtest and validation report
python .agents/skills/stock-analyst/scripts/cli.py backtest --universe core_multi_sector

# 7. Rebuild the interactive Prediction History & Evaluation Dashboard
python .agents/skills/stock-analyst/scripts/cli.py dashboard

# 8. Generate periodic intelligence + evaluation reports
python .agents/skills/stock-analyst/scripts/cli.py report weekly
python .agents/skills/stock-analyst/scripts/cli.py report monthly
```

## Configuration Files

- [indicators.yaml](./config/indicators.yaml) — Standardized EMA colors,
  oscillators, volatility, volume, and pattern parameters.
- [screening_rules.yaml](./config/screening_rules.yaml) — Weights (25/20/15/15/10/10/5),
  liquidity/cap filters, anti-FOMO caps, and max watchlist size (10).
- [sectors.yaml](./config/sectors.yaml) — 15 US market sectors/sub-industries
  mapped to benchmark ETFs.
- [universes.yaml](./config/universes.yaml) — `core_multi_sector`, `dow30`,
  `nasdaq100`, `sp500`, `russell2000`, and `custom_watchlist`.
- [automation.yaml](./config/automation.yaml) — Schedule specs, retries,
  timeouts, freshness SLAs, and storage configuration.

## Verification Before Delivering Outputs

- Confirm `data_freshness` and `market_data_source` are printed on every report.
- Verify no historical prediction row was overwritten or regenerated.
- Verify composite `breakout_score` is never labeled as a probability.
- Confirm any model or strategy change proposal awaits explicit user approval
  before flipping `is_production = True` in `model_versions` / `strategy_versions`.
- Note clearly that this system is for **research and analysis only**, not
  autonomous trade execution.
