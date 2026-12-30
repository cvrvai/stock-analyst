# Stock Analyst — Research Workspace

A chart-first quantitative US stock research workspace combining deterministic Python technical and fundamental analysis, interactive TradingView Lightweight Charts, a structured Gemini research workflow, and immutable prediction tracking.

## Key Features

- **Chart-First Analyze Workspace** (`web/frontend/`): Minimal stock header directly above a responsive interactive candlestick chart with clean light and charcoal dark modes (`#FFFFFF` / `#191919`), `Standard` / `Research` (sticky resizable splitter) / `Fullscreen` viewing modes, and `Ctrl+K` command palette.
- **Explain on Chart**: Bidirectional link between numbered analysis observations below the chart and SVG evidence overlays on the chart (consolidation range + boundary touches, EMA 20/50/200 & swing trendlines, RSI(14) / MACD panes, clickable support/resistance anchors, `Escape` to restore).
- **Setup & Target Box**: TradingView-style translucent green Reward / red Risk rectangles anchored to the right of the latest candlestick, gold dashed target extensions, stacked right-side callouts, and verified structural supply/support zones.
- **Multi-Timeframe Analysis & Screening**: Supports `15M`, `1H`, `4H`, `1D`, `1W`, and extra timeframes (`1M`, `5M`, `30M`, `1MO`) across Day Trading, Swing Trading, and Investing modes, plus natural-language AI Screener templates.
- **Gemini Research Integration** (`analyst.py`, `web/backend/gemini_store.py`): Deterministic CLI outputs structured JSON for AI interpretation, storing validated Gemini reports separately from rule-based quantitative outputs with SHA-256 immutability triggers and `1D`/`5D`/`10D`/`20D` outcome tracking.
- **Immutable Prediction Tracking**: SQLite (default) or PostgreSQL storage recording forecasts, model/strategy versions, and closed-session exchange-calendar evaluations.

## Repository Layout

```text
.
├── analyst.py                       # Unified CLI for market scans, analysis, research import & evaluation
├── pyproject.toml                   # Python dependencies and pytest configuration
├── .env.example                     # Optional environment variable template (DB URL, SEC User-Agent, API keys)
├── .agents/skills/stock-analyst/    # Reusable deterministic stock-analyst skill, configs, scripts & tests
├── web/
│   ├── backend/                     # FastAPI server, market structure, trade planner & immutable stores
│   ├── frontend/                    # React + TypeScript + Vite + lightweight-charts workspace
│   └── tests/                       # Backend API & regression tests
└── reports/                         # Sample generated charts, evaluations, and audit reports
```

## Market Data Stack

Uses a free, zero-key data stack by default:

- **yfinance** — OHLCV price history and basic company metrics (delayed / end-of-day)
- **SEC EDGAR** — Official filings lookup (set `SEC_EDGAR_USER_AGENT` in `.env` per fair-access policy)
- **FRED** — Macroeconomic series

Optional paid API keys (`POLYGON_API_KEY`, `FMP_API_KEY`, `FINNHUB_API_KEY`, `ALPACA_API_KEY`, `FRED_API_KEY`) and a PostgreSQL URL (`STOCK_ANALYST_DB_URL`) can be configured via `.env` (copied from `.env.example`).

## Quick Start

### 1. Environment & Python Dependencies

```bash
cp .env.example .env
pip install -e ".[dev]"
pip install fastapi uvicorn
```

### 2. Build Frontend

```bash
cd web/frontend
npm install
npm run build
cd ../..
```

### 3. Run the Web Workspace

```bash
python -m uvicorn web.backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser.

### 4. CLI Usage

```bash
python analyst.py scan
python analyst.py analyze INTC
python analyst.py premarket
python analyst.py postmarket
python analyst.py weekly
python analyst.py monthly
python analyst.py backtest INTC
```

### 5. Run Tests

```bash
pytest web/tests -v
pytest
```

## Disclaimer

This project is for **educational and quantitative research purposes only**. It relies on free delayed/end-of-day market data, does **not** constitute financial or investment advice, and does **not** connect to live brokerage accounts or execute real-money trades.
