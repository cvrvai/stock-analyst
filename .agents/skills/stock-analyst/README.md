# AI Stock Analyst — Quantitative Research & Auditable Prediction System

A modular, CPU-first, workspace-local Antigravity skill (`.agents/skills/stock-analyst/`)
for multi-sector US stock screening, technical analysis, forecasting,
interactive Plotly charting, walk-forward backtesting, and **immutable
prediction history tracking**.

> **Research Only:** This system produces evidence-based research reports and
> hypothetical scenario forecasts. It does **not** execute trades or provide
> personalized financial advice.

## Key Capabilities

1. **Multi-Sector US Coverage (15 Sectors)**: Technology, Semiconductors,
   Communication Services, Energy, Oil & Gas, Financial Services, Healthcare,
   Pharmaceuticals, Consumer Staples, Beverages, Consumer Discretionary,
   Industrials, Materials, Utilities, and Real Estate.
2. **Standardized EMA System (Exclusive Default)**:
   - EMA 20 — Close — Yellow `#F0B90B`
   - EMA 50 — Close — Pink `#E83EAB`
   - EMA 200 — Close — Purple `#B084F5`
3. **Zero-Key Modular Data Layer**: `yfinance` (OHLCV, fundamentals, news,
   benchmarks), SEC EDGAR REST (official XBRL filings), and FRED public CSV
   (macro rates/CPI/oil/yield curve), behind abstract provider interfaces ready
   for Polygon.io, FMP, Finnhub, or Alpaca upgrades.
4. **Deterministic Technical & Pattern Engine**: EMA alignment/compression/crosses,
   RSI(14), MACD(12,26,9), StochRSI, ADX(14), ROC(12), ATR(14), Bollinger Bands,
   HV, RVOL, OBV, VWAP, divergence, and testable geometric patterns (S/R,
   trendlines, HH/HL, LH/LL, consolidation, breakout/breakdown, false breakout,
   VCP, bull flag, cup & handle, ascending/descending triangles, double top/bottom).
5. **CPU-First Multi-Horizon Forecasting (1/5/10/20 Trading Days)**: Compares
   unchanged-price & historical-trend baselines, ARIMA, Random Forest, XGBoost,
   LightGBM, and optional Chronos-Bolt (auto-detects CUDA or runs CPU if
   installed). Projected EMA/RSI/MACD are strictly computed by appending each
   forecasted close path to historical closes.
6. **Immutable Prediction Registry & Continuous Evaluation**: SQLAlchemy 2.0
   database (SQLite WAL locally, PostgreSQL-compatible via `STOCK_ANALYST_DB_URL`
   for remote cloud runners) with `BEFORE UPDATE` / `BEFORE DELETE` SQLite
   triggers preventing mutation of historical predictions, forecast price paths,
   and forecast technical indicators.
7. **Interactive Charts & Dashboard**: 3-pane Plotly HTML + PNG charts (solid
   historical, dashed forecast), immutable Prediction vs. Actual comparison
   charts, and a filterable Historical Comparison Dashboard.
8. **Walk-Forward Backtesting & Governance**: Strict `t -> t+1` execution,
   commissions/slippage, regime splits, Brier calibration, survivorship-bias
   disclosure, and approval-gated model/strategy version management.

## Installation

```powershell
python -m pip install -e ".[dev]"
# Optional: Chronos-Bolt foundation model benchmark
python -m pip install chronos-forecasting
```

## Remote Storage Configuration

By default, records persist in `data/stock_analyst.db` (SQLite with WAL mode
and `filelock` concurrency guard). For multi-host remote automation runners, set
`STOCK_ANALYST_DB_URL` in `.env` (or environment secrets):

```env
STOCK_ANALYST_DB_URL=postgresql+psycopg2://user:password@host:5432/stock_analyst
SEC_EDGAR_USER_AGENT=AIStockAnalyst/1.0 (your-email@domain.com)
```

## Database Schema (9 Entities)

- `model_versions` — Versioned forecasting models & production approval flags
- `strategy_versions` — Versioned screening weights/thresholds & config hashes
- `automation_runs` — Audit log & idempotency locks (`unique idempotency_key`)
- `predictions` *(immutable)* — Original prediction snapshot & chart links
- `forecast_price_points` *(immutable)* — Day-by-day scenario paths & CI bands
- `forecast_technical_indicators` *(immutable)* — Derived projected EMAs/RSI/MACD
- `actual_market_outcomes` — Realized daily OHLCV & indicators linked by FK
- `prediction_evaluations` — Errors, direction/range/breakout hits, chart links, failure diagnosis
- `historical_reports` — Registry of daily, weekly, monthly, and stock reports

## CLI Quick Reference

```powershell
python .agents/skills/stock-analyst/scripts/cli.py init-db
python .agents/skills/stock-analyst/scripts/cli.py scan --universe core_multi_sector --report daily
python .agents/skills/stock-analyst/scripts/cli.py analyze MSFT
python .agents/skills/stock-analyst/scripts/cli.py forecast MSFT
python .agents/skills/stock-analyst/scripts/cli.py evaluate
python .agents/skills/stock-analyst/scripts/cli.py backtest --universe core_multi_sector
python .agents/skills/stock-analyst/scripts/cli.py dashboard
python .agents/skills/stock-analyst/scripts/cli.py report weekly
python .agents/skills/stock-analyst/scripts/cli.py report monthly
python .agents/skills/stock-analyst/scripts/cli.py gate --job monthly --date 2026-12-06
```

## Testing

```powershell
pytest -v
```
