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
