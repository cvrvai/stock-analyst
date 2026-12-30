# AI Stock Analyst V2 — Existing System Audit & Reference Video Review

**Generated:** 2026-12-30  
**Scope:** Wave 1 Foundation (Phases 1–5) — Backup, Architecture Audit, 70/30 Analyze Workstation, Market Structure, Trade Planner, 6-Module Research Engine, Validated AI Chart Copilot & Alerts.

> **Research Only:** This platform is for quantitative research, technical analysis, and simulated/paper planning only. It does **not** connect to live brokerage accounts or submit real-money orders.

---

## 1. Reference Video Review (Honest Verification Log)

Direct YouTube video playback and raw verbatim transcripts could **not** be retrieved directly in this environment. Rather than inventing unseen frames or quotes, only publicly indexed descriptions and verified workflow summaries were extracted:

| Reference Video | Verified Public Concepts Extracted | Unverified Parts | V2 Integration Decision |
|---|---|---|---|
| **Humbled Trader — "I Built an AI Trading System With Claude + TradingView"** (`IqvnryFzZD4`) | Semi-automated morning research pipeline; premarket gap + news catalyst scanner; AI-assisted Pine Script rule generation & checking; translating strategies to Python for multi-stock backtesting; scheduled Telegram alert notifications; emphasizing AI as a coding/research multiplier rather than a profit-guarantee bot. | Exact Pine Script code snippets shown on screen, verbatim timestamps/quotes, and exact broker configuration screens. | Adopted: automated morning workflow blueprint, Pine Script export roadmap (Wave 2), Python zero-lookahead backtesting, optional backend-only Telegram alerts (Wave 2), strict human-in-the-loop risk controls. |
| **Samin Yasar — "Claude Just Changed the Stock Market Forever!"** (`lH5wrfNwL3k`) | Connecting AI to structured tools/APIs (MCP pattern) for paper-trading workflows; automated trailing-stop and ladder-entry rule templates; plugging external public data streams into the assistant. | Exact verbatim walkthrough, API payloads shown in video, and copy-trading implementation code. | Adopted: structured validated backend tool layer for AI Chart Copilot (`get_market_data`, `get_market_structure`, `draw_chart_level`, `create_trade_plan`, `calculate_position_size`, `run_quick_backtest`, `create_alert`) and **paper-only** simulation (Wave 2). Live real-money brokerage execution is **intentionally excluded** for safety. |

---

## 2. Existing Codebase Inventory

### Skill Engine (`.agents/skills/stock-analyst/scripts/`)
- `market_data.py` — Modular zero-key stack (`yfinance` OHLCV + RTH 4H aggregation, SEC EDGAR XBRL, FRED macro CSV).
- `indicators.py` — Deterministic EMA 20/50/200, SMA 20/50/200, RSI(14), MACD(12,26,9), Stoch RSI, ADX(14), ROC(12), ATR(14), Bollinger Bands(20,2), HistVol, AvgVol(20), RVOL, OBV, VWAP(20), Volume Spikes.
- `fundamentals.py`, `market_intelligence.py`, `sector_intelligence.py`, `screener.py` — Peer-relative fundamentals, 15-sector rotation, regime detection, v1.0.0 heuristic screener (`25/20/15/15/10/10/5`).
- `forecasting.py`, `backtest.py`, `evaluation.py`, `storage.py` — CPU-only baseline/ARIMA/RF/XGB/LGBM forecasting, immutable trigger-protected SQLite ledger.
- `breakout_classifier.py`, `prebreakout_features.py`, `pattern_discovery.py` — Engine B shadow research candidate (`r1.1.0-nomacro-shadow`, `is_production=False`).

### Web Terminal (`web/`)
- **Backend (`web/backend/`):** `main.py` (FastAPI), `services.py` (terminal data, smart symbol alias resolver, MTF summary, report rendering), `ai_screener.py` (deterministic NL screener), `user_store.py` (mutable `saved_watchlist` & `saved_snapshots`), `jobs.py` (background thread runner).
- **Frontend (`web/frontend/src/`):** React 18 + Vite 5 + TypeScript, TradingView `lightweight-charts` v5.4.0 (`StockTerminalChart.tsx`, `chartDrawings.ts`), Plotly for bar/diagnostic charts (`HomeView`, `ResearchView`, `PredictionCompareModal`), Light/Dark institutional design system (`tokens.css`).

### Database (`data/stock_analyst.db`)
- **Immutable Audit Tables (8 SQLite triggers intact):** `predictions` (96 rows, 96/96 SHA-256 verified), `breakout_event_predictions` (20 rows), `forecast_price_points` (850), `forecast_technical_indicators` (2550), `actual_market_outcomes` (130), `prediction_evaluations` (16), `historical_reports` (25), `automation_runs` (2), `model_versions` (3), `strategy_versions` (1).
- **Mutable User Tables (isolated):** `saved_watchlist` (1 row), `saved_snapshots` (1 row). *Wave 1 adds `price_alerts` cleanly without touching immutable tables.*
- **Pre-V2 Backup:** `data/backups/stock_analyst_pre_v2.db`.

---

## 3. Data Quality & Architecture Constraints
1. **Free zero-key stack disclosure:** `yfinance` provides EOD / ~15-min delayed quotes (no official live Level-1 WebSocket or premarket dark-pool feed). Intraday history limits apply (`1M`: ~5d, `5M`: ~30d, `15M`/`30M`: ~60d, `1H`/`4H`: ~730d).
2. **Non-repainting requirement:** Confirmed swing highs/lows (`HH`/`HL`/`LH`/`LL`), `BOS`, and `CHoCH` in V2 use strictly backward-looking confirmed pivots (`lookback=4`, confirmed only after `i+4` closes).
3. **Production guardrails:** V1.0.0 scoring weights in `.agents/skills/stock-analyst/config/screening_rules.yaml` and `is_production=True` flags remain untouched. The new V2 8-factor rubric (`20/15/15/10/10/10/10/10`) lives independently inside `web/backend/market_structure.py` and is explicitly labeled as a heuristic setup quality score (never a win probability).

---

## 4. Two-Wave V2 Delivery Roadmap

- **Wave 1 (Current — Phases 1–5):**
  - Phase 1: DB backup, Git checkpoint & V2 System Audit.
  - Phase 2: Redesigned 70/30 **Analyze** workstation (compact header, session badge, collapsible AI Analyst Panel, 9 timeframes, non-overlapping annotations, Volume Profile, Supply/Demand, Trade Plan chart zones, Alerts page).
  - Phase 3: Non-repainting **Market Structure Engine** (`HH/HL/LH/LL`, `BOS`, `CHoCH`, S&D zones, PDH/PDL, Volume Profile) + **8-Factor Transparent Setup Scoring**.
  - Phase 4: **6-Module AI Research Engine** + **Structured Lead AI Analysis Table** + **Automatic Conditional Trade Planner** (3 scenarios + Position Sizing Calculator).
  - Phase 5: **Validated Tool-Connected AI Chart Copilot** + persistent SQLite **Price Alerts**.
- **Wave 2 (Next):**
  - Phase 6: Full configurable AI Market Scanner (15 preset categories + editable numeric filters).
  - Phase 7: Strategy Lab (NL → editable structured rules, zero-lookahead walk-forward backtester, Pine Script export).
  - Phase 8: Optional Telegram notification service (disabled until env vars configured) & automated session workflow logs.
  - Phase 9: Paper Trading simulator & automated Trading Journal.
  - Phase 10: Expanded Performance Analytics & Dashboard V2 (economic calendar, earnings, breadth, AI daily briefing).
