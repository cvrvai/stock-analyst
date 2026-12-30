# Scoring & Screening Methodology

All weights and thresholds live in `config/screening_rules.yaml` and are
versioned inside the `strategy_versions` database table.

## 1. Initial Composite Score (0–100)

| Category | Default Weight | Key Inputs |
|---|---:|---|
| Technical strength | 25% | EMA 20/50/200 alignment & slope, ADX(14), RSI(14) healthy zone, MACD histogram, 1W/1D/4H/1H alignment |
| Breakout readiness | 20% | Proximity to resistance, EMA compression, BB squeeze, VCP / bull flag / ascending triangle / cup & handle |
| Volume confirmation | 15% | RVOL(20), OBV trend, accumulation vs. distribution, no bearish divergence |
| Fundamental strength | 15% | Revenue/EPS growth, FCF, operating/gross/net margins, ROE/ROIC, Debt/Equity, valuation vs. sector peers |
| Market sentiment & catalysts | 10% | News/event sentiment, earnings surprises, confirmed vs. unconfirmed catalyst tags |
| Sector strength | 10% | Sector ETF 1W/1M/3M relative strength vs. SPY |
| Risk assessment | 5% | ATR%, distance to invalidation, risk-to-reward ratio, earnings proximity |

**Anti-FOMO Discipline Adjustments** (deducted transparently after raw sum):
- RSI > 72 (mild) / > 78 (severe overextension warning)
- Price > 2.0× ATR(14) above EMA 20 (`-12 pts` cap penalty)
- Unexplained 1-day price spike >= 8% (`-8 pts` penalty)
- Earnings announcement within 10 trading days (`-5 pts` risk flag)

## 2. Composite Score ≠ Calibrated Probability

- The **Breakout Score (0–100)** is a **ranking heuristic** combining technical,
  volume, fundamental, sector, and risk evidence.
- **Breakout Probability (0–100%)** is reported **only** when a classification
  model has been validated out-of-sample with Brier score and calibration bins
  in walk-forward backtesting. Otherwise it is explicitly marked `N/A (uncalibrated)`.

## 3. Transparency & Zero-Setup Discipline

Every screening run emits a TradingView-inspired **Applied Filters & Score
Breakdown** explaining:
- Exact numeric thresholds used
- Why each stock qualified (or why no stocks qualified)
- Supporting vs. contradicting conditions
- Concrete setup invalidation conditions
- Potential catalysts and macro/regime sensitivities

If fewer than 10 (or zero) stocks pass liquidity filters and
`min_qualifying_score`, the screener outputs the smaller set honestly rather
than lowering standards.
