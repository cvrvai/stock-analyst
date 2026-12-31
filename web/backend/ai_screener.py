"""Deterministic TradingView-style Natural Language AI Stock Screener.

Maps free-text English prompts (6-164 chars recommended) onto verified technical
indicators computed across the multi-sector US stock universe (cached 1D bars).
Never fabricates metrics or executes LLM-only opinions.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .market_structure import get_market_session_status
from .services import (
    KNOWN_COMPANY_NAMES,
    PROJECT_ROOT,
    YFinanceMarketDataProvider,
    _cache_get,
    _clean_json,
    analyze_ema_conditions,
    analyze_sma_conditions,
    compute_all_indicators,
    get_daily_and_session_levels,
    get_universe_tickers,
)
from .user_store import user_store

CACHE_DIR = PROJECT_ROOT / "data" / "cache"
_SNAPSHOT_CACHE: dict[str, Any] = {"ts": 0.0, "rows": [], "as_of": None}
_SNAPSHOT_TTL = 600.0


AI_SCREENER_TEMPLATES: list[dict[str, str]] = [
    {
        "id": "scanner_a_in_play",
        "title": "Stage 1 · Stocks in Play (Scanner A)",
        "prompt": "scanner a stocks in play",
        "category": "Funnel",
        "description": "Gappers (|Gap| >= 1.5%) or unusual volume (RVOL >= 1.35x) with liquid avg volume >= 1M.",
    },
    {
        "id": "scanner_b_trend_join",
        "title": "Stage 2 · 5-Gate Trend Join (Scanner B)",
        "prompt": "scanner b 5-gate trend join",
        "category": "Funnel",
        "description": "Humbled Trader 5-gate checklist: >10 AM ET, Prev Close > 200D SMA, >PDH, >PMH, >=HOD.",
    },
    {
        "id": "golden_cross",
        "title": "Golden Cross (SMA 50/200)",
        "prompt": "golden cross",
        "category": "Trend",
        "description": "SMA 50 above SMA 200 with SMA technical layout sorted by Technical Rating.",
    },
    {
        "id": "ema_bullish",
        "title": "Bullish EMA Alignment",
        "prompt": "bullish EMA alignment above 200",
        "category": "Trend",
        "description": "EMA 20 > EMA 50 > EMA 200 uptrend leaders across all 15 US sectors.",
    },
    {
        "id": "oversold_rsi",
        "title": "Oversold RSI Pullback",
        "prompt": "oversold RSI under 40",
        "category": "Momentum",
        "description": "Stocks with RSI(14) below 40 sorted lowest-first for mean-reversion watch.",
    },
    {
        "id": "overbought_mom",
        "title": "Overbought Momentum",
        "prompt": "overbought RSI above 65",
        "category": "Momentum",
        "description": "High-momentum stocks with RSI(14) above 65 sorted strongest-first.",
    },
    {
        "id": "high_rvol",
        "title": "High Relative Volume",
        "prompt": "high relative volume above 1.2",
        "category": "Volume",
        "description": "Unusual trading activity where 20-day RVOL exceeds 1.2x.",
    },
    {
        "id": "bb_squeeze",
        "title": "Volatility Squeeze (Pre-Breakout)",
        "prompt": "bollinger squeeze pre-breakout",
        "category": "Volatility",
        "description": "Tight Bollinger Band Width in the bottom 25th percentile of the last 120 bars.",
    },
    {
        "id": "near_52w_high",
        "title": "Near 52-Week High",
        "prompt": "near 52 week high bullish",
        "category": "Breakout",
        "description": "Bullish setups trading within 8% of their 52-week high.",
    },
    {
        "id": "semi_tech",
        "title": "Semiconductors & Tech Check",
        "prompt": "golden cross in semiconductors",
        "category": "Sector",
        "description": "Semiconductor equities with golden cross structure and SMA columns.",
    },
    {
        "id": "death_cross",
        "title": "Bearish Death Cross",
        "prompt": "death cross bearish",
        "category": "Trend",
        "description": "Downtrending stocks where SMA 50 sits below SMA 200.",
    },
    {
        "id": "energy_mom",
        "title": "Energy & Oil Momentum",
        "prompt": "energy stocks with bullish macd",
        "category": "Sector",
        "description": "Energy & Oil/Gas companies showing positive MACD momentum.",
    },
]

# Maps natural language aliases -> canonical sector names from universe config
SECTOR_ALIAS_MAP: list[tuple[list[str], list[str], str]] = [
    (["semiconductor", "semiconductors", "semi", "semis", "chip", "chips", "chipmaker"], ["Semiconductors"], "Semiconductors"),
    (["tech", "technology", "software", "cloud", "ai stock", "big tech"], ["Technology"], "Technology"),
    (["communication", "communications", "telecom", "media", "internet", "social media"], ["Communication Services"], "Communication Services"),
    (["oil and gas", "oil & gas", "oil", "drilling", "refining"], ["Oil & Gas", "Energy"], "Energy / Oil & Gas"),
    (["energy", "crude", "petroleum"], ["Energy", "Oil & Gas"], "Energy"),
    (["bank", "banks", "banking", "financial", "financials", "finance", "fintech", "payments"], ["Financial Services"], "Financial Services"),
    (["pharma", "pharmaceutical", "pharmaceuticals", "biotech", "drug", "drugs"], ["Pharmaceuticals"], "Pharmaceuticals"),
    (["health", "healthcare", "medical", "medtech", "hospital"], ["Healthcare"], "Healthcare"),
    (["beverage", "beverages", "drink", "drinks", "soda"], ["Beverages"], "Beverages"),
    (["staples", "consumer staples", "grocery", "household"], ["Consumer Staples", "Beverages"], "Consumer Staples"),
    (["discretionary", "consumer discretionary", "retail", "restaurant", "restaurants", "auto", "travel"], ["Consumer Discretionary"], "Consumer Discretionary"),
    (["industrial", "industrials", "aerospace", "defense", "machinery", "rail"], ["Industrials"], "Industrials"),
    (["material", "materials", "mining", "metal", "metals", "copper", "gold", "chemicals"], ["Materials"], "Materials"),
    (["utility", "utilities", "power", "electric"], ["Utilities"], "Utilities"),
    (["real estate", "reit", "reits", "property"], ["Real Estate"], "Real Estate"),
]

NON_US_MARKETS = [
    "india", "nse", "bse", "nifty", "japan", "nikkei", "china", "hong kong",
    "europe", "uk", "london", "ftse", "germany", "dax", "korea", "canada",
    "australia", "asx", "crypto", "bitcoin", "btc", "eth", "forex", "bond", "bonds",
]


def _load_cached_1d(ticker: str) -> pd.DataFrame | None:
    """Prefer local cached parquet files (instant, zero network cost)."""
    safe = ticker.replace("^", "_").replace("=", "_").replace(".", "_")
    candidates = [
        CACHE_DIR / f"yf_{safe}_1D_3y.parquet",
        CACHE_DIR / f"yf_{safe}_1D_5y.parquet",
        CACHE_DIR / f"yf_{ticker}_1D_3y.parquet",
        CACHE_DIR / f"yf_{ticker}_1D_5y.parquet",
    ]
    existing = [p for p in candidates if p.exists()]
    if existing:
        existing.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        try:
            df = pd.read_parquet(existing[0])
            if not df.empty and len(df) >= 50:
                df = df[~df.index.duplicated(keep="last")].sort_index()
                return df
        except Exception:
            pass
    return None


def _compute_row(ticker: str, sector: str, df: pd.DataFrame) -> dict[str, Any] | None:
    try:
        ind = compute_all_indicators(df)
        if ind.empty or len(ind) < 30:
            return None
        ema = analyze_ema_conditions(ind)
        sma = analyze_sma_conditions(ind)
        last = ind.iloc[-1]
        prev = ind.iloc[-2] if len(ind) >= 2 else last
        close = float(last["Close"])
        prev_close = float(prev["Close"])

        def _pct_ago(bars: int) -> float | None:
            if len(ind) <= bars:
                return None
            base = float(ind["Close"].iloc[-(bars + 1)])
            return round(((close - base) / base) * 100.0, 2) if base > 0 else None

        def _num(col: str, digits: int = 2) -> float | None:
            val = last.get(col)
            if val is None or pd.isna(val):
                return None
            fv = float(val)
            return round(fv, digits) if np.isfinite(fv) else None

        e20, e50, e200 = _num("ema_20"), _num("ema_50"), _num("ema_200")
        s20, s50, s200 = _num("sma_20"), _num("sma_50"), _num("sma_200")
        rsi = _num("rsi_14", 1)
        macd = _num("macd", 3)
        macd_sig = _num("macd_signal", 3)
        macd_hist = _num("macd_hist", 3)
        adx = _num("adx_14", 1)
        atr_pct = round(float(last["atr_pct"]) * 100.0, 2) if pd.notna(last.get("atr_pct")) else None
        bb_width = _num("bb_width", 4)
        vwap = _num("vwap_20")
        vol = _num("Volume", 0)
        avg_vol = _num("avg_vol_20", 0)
        rvol = _num("rvol_20", 2)

        # Recent SMA 50/200 golden cross or death cross within last 30 bars
        sma_gc_recent = False
        sma_dc_recent = False
        if "sma_50" in ind.columns and "sma_200" in ind.columns and len(ind) >= 210:
            diff = (ind["sma_50"] - ind["sma_200"]).tail(31).dropna()
            if len(diff) >= 2:
                signs = np.sign(diff.to_numpy())
                for i in range(1, len(signs)):
                    if signs[i - 1] <= 0 < signs[i]:
                        sma_gc_recent = True
                    elif signs[i - 1] >= 0 > signs[i]:
                        sma_dc_recent = True

        # Bollinger Band squeeze (current width <= 25th percentile over last 120 bars)
        bb_squeeze = False
        if "bb_width" in ind.columns and bb_width is not None:
            bw_hist = ind["bb_width"].tail(120).dropna()
            if len(bw_hist) >= 30:
                bb_squeeze = bool(bb_width <= float(np.nanpercentile(bw_hist.to_numpy(), 25)))

        # 52-week range metrics
        tail_252 = ind.tail(252)
        hi52 = float(tail_252["High"].max())
        lo52 = float(tail_252["Low"].min())
        dist_hi52 = round(((close - hi52) / hi52) * 100.0, 2) if hi52 > 0 else None
        pos_52w = round(((close - lo52) / (hi52 - lo52)) * 100.0, 1) if hi52 > lo52 else None

        # Composite deterministic Technical Rating (-100 to +100)
        rating = 0.0
        if e20 and e50 and e200:
            if e20 > e50 > e200:
                rating += 30.0
            elif e20 < e50 < e200:
                rating -= 30.0
            if close > e20:
                rating += 10.0
            else:
                rating -= 10.0
            if close > e200:
                rating += 15.0
            else:
                rating -= 15.0
        if s50 and s200:
            rating += 15.0 if s50 > s200 else -15.0
        if macd_hist is not None:
            rating += 12.0 if macd_hist > 0 else -12.0
        if rsi is not None:
            if 50 <= rsi <= 70:
                rating += 12.0
            elif rsi > 70:
                rating += 6.0
            elif rsi < 30:
                rating -= 12.0
            elif rsi < 45:
                rating -= 6.0
        if adx is not None and adx >= 25:
            rating += 6.0 if rating >= 0 else -6.0
        rating = round(max(-100.0, min(100.0, rating)), 1)

        if rating >= 25:
            trend_label = "Bullish"
        elif rating <= -25:
            trend_label = "Bearish"
        else:
            trend_label = "Neutral"

        today_open = round(float(last["Open"]), 2)
        prev_high = round(float(prev["High"]), 2)
        prev_low = round(float(prev["Low"]), 2)
        prev_s200 = (
            round(float(prev["sma_200"]), 2)
            if ("sma_200" in ind.columns and pd.notna(prev.get("sma_200")))
            else s200
        )
        hod_d = round(float(last["High"]), 2)
        gap_pct = round(((today_open - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0

        # Pull warm cached extended-hours PMH / HOD & news count when available
        cached_sess = _cache_get(f"sess_lvls:{ticker}", ttl_seconds=900.0) or {}
        pmh_val = cached_sess.get("pmh")
        hod_val = cached_sess.get("hod") if cached_sess.get("hod") is not None else hod_d
        prior_hod_val = cached_sess.get("prior_hod") if cached_sess.get("prior_hod") is not None else hod_val
        cached_news = _cache_get(f"news:{ticker}", ttl_seconds=1800.0)
        catalyst_str = f"{len(cached_news)} headline{'s' if len(cached_news) != 1 else ''}" if isinstance(cached_news, list) and len(cached_news) > 0 else "—"

        row_out = {
            "ticker": ticker,
            "company_name": KNOWN_COMPANY_NAMES.get(ticker, ticker),
            "sector": sector or "Unknown",
            "as_of": pd.Timestamp(ind.index[-1]).strftime("%Y-%m-%d"),
            "close": round(close, 2),
            "today_open": today_open,
            "prev_close": round(prev_close, 2),
            "gap_pct": gap_pct,
            "pdh": prev_high,
            "pdl": prev_low,
            "pmh": pmh_val,
            "hod": hod_val,
            "prior_hod": prior_hod_val,
            "prev_sma_200": prev_s200,
            "prev_above_sma_200": bool(prev_s200 is not None and prev_close > prev_s200),
            "catalyst": catalyst_str,
            "chg_1d_pct": round(((close - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0,
            "chg_5d_pct": _pct_ago(5),
            "chg_20d_pct": _pct_ago(20),
            "chg_60d_pct": _pct_ago(60),
            "ema_20": e20,
            "ema_50": e50,
            "ema_200": e200,
            "ema_alignment": ema.get("alignment", "mixed"),
            "ema_golden_cross": bool(e50 is not None and e200 is not None and e50 > e200),
            "sma_20": s20,
            "sma_50": s50,
            "sma_200": s200,
            "sma_alignment": sma.get("sma_alignment", "mixed"),
            "sma_golden_cross": bool(s50 is not None and s200 is not None and s50 > s200),
            "sma_golden_cross_recent": sma_gc_recent,
            "sma_death_cross": bool(s50 is not None and s200 is not None and s50 < s200),
            "sma_death_cross_recent": sma_dc_recent,
            "above_ema_20": bool(e20 is not None and close > e20),
            "above_ema_50": bool(e50 is not None and close > e50),
            "above_ema_200": bool(e200 is not None and close > e200),
            "above_sma_50": bool(s50 is not None and close > s50),
            "above_sma_200": bool(s200 is not None and close > s200),
            "above_vwap": bool(vwap is not None and close > vwap),
            "rsi_14": rsi,
            "macd": macd,
            "macd_signal": macd_sig,
            "macd_hist": macd_hist,
            "macd_bullish": bool(macd_hist is not None and macd_hist > 0),
            "adx_14": adx,
            "atr_pct": atr_pct,
            "bb_width": bb_width,
            "bb_squeeze": bb_squeeze,
            "vwap_20": vwap,
            "volume": vol,
            "avg_vol_20": avg_vol,
            "rvol_20": rvol,
            "high_52w": round(hi52, 2),
            "low_52w": round(lo52, 2),
            "dist_52w_high_pct": dist_hi52,
            "pos_52w_pct": pos_52w,
            "trend_label": trend_label,
            "technical_rating": rating,
        }
        return _attach_five_gates(row_out)
    except Exception:
        return None


def _attach_five_gates(row: dict[str, Any], sess: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach Humbled Trader 5-Gate evaluation fields to a screener row."""
    ms = sess or get_market_session_status()
    close = row.get("close")
    prev_c = row.get("prev_close")
    prev_s200 = row.get("prev_sma_200")
    pdh = row.get("pdh")
    pmh = row.get("pmh")
    hod = row.get("hod")
    prior_hod = row.get("prior_hod") if row.get("prior_hod") is not None else hod

    if ms.get("is_after_10am_window"):
        g1 = ("pass", "After 10 AM ET (Active)")
    elif ms.get("is_opening_chop"):
        g1 = ("wait", "9:30–10:00 ET opening chop")
    else:
        g1 = ("standby", f"Standby ({ms.get('session', 'Closed')})")

    g2_ok = bool(prev_c is not None and prev_s200 is not None and float(prev_c) > float(prev_s200))
    g2 = ("pass" if g2_ok else "fail", f"Prev Close ${prev_c} vs 200D SMA ${prev_s200}")

    g3_ok = bool(close is not None and pdh is not None and float(close) > float(pdh))
    g3 = ("pass" if g3_ok else "fail", f"Price ${close} vs PDH ${pdh}")

    if pmh is None:
        g4_ok = False
        g4 = ("na", "PMH pending / no premarket prints")
    else:
        g4_ok = bool(close is not None and float(close) > float(pmh))
        g4 = ("pass" if g4_ok else "fail", f"Price ${close} vs PMH ${pmh}")

    if hod is None or not close:
        g5_ok = False
        g5 = ("na", "HOD unavailable")
    else:
        ref_h = float(prior_hod) if prior_hod else float(hod)
        g5_ok = (float(close) > ref_h) or (float(close) >= float(hod) * 0.9985)
        g5 = ("pass" if g5_ok else "fail", f"Price ${close} vs HOD ${hod}")

    detail = [
        {"id": "after_10am", "label": ">10 AM ET", "status": g1[0], "detail": g1[1]},
        {"id": "above_200sma", "label": ">200D SMA", "status": g2[0], "detail": g2[1]},
        {"id": "above_pdh", "label": ">PDH", "status": g3[0], "detail": g3[1]},
        {"id": "above_pmh", "label": ">PMH", "status": g4[0], "detail": g4[1]},
        {"id": "above_hod", "label": ">=HOD", "status": g5[0], "detail": g5[1]},
    ]
    price_passed = int(g2_ok) + int(g3_ok) + int(g4_ok) + int(g5_ok)
    total_passed = price_passed + (1 if g1[0] == "pass" else 0)
    row["gates_detail"] = detail
    row["price_gates_passed"] = price_passed
    row["gates_passed"] = total_passed
    # Sort score prioritizes total_passed, then price_passed, then RVOL
    row["gates_sort_score"] = round(total_passed * 10.0 + price_passed + min(0.99, float(row.get("rvol_20") or 0.0) / 10.0), 3)
    return row


def get_screener_snapshot(refresh: bool = False) -> tuple[list[dict[str, Any]], str | None]:
    now = time.time()
    if not refresh and _SNAPSHOT_CACHE["rows"] and (now - _SNAPSHOT_CACHE["ts"]) < _SNAPSHOT_TTL:
        return _SNAPSHOT_CACHE["rows"], _SNAPSHOT_CACHE["as_of"]

    ticker_sectors: dict[str, str] = {}
    for entry in get_universe_tickers():
        ticker_sectors[entry["ticker"].upper()] = entry["sector"]
    for s in user_store.list_saved_stocks():
        tkr = str(s.get("ticker", "")).upper()
        if tkr and tkr not in ticker_sectors:
            ticker_sectors[tkr] = str(s.get("sector") or "Saved")

    md: YFinanceMarketDataProvider | None = None
    rows: list[dict[str, Any]] = []
    latest_date: str | None = None
    for tkr, sec in sorted(ticker_sectors.items()):
        df = _load_cached_1d(tkr)
        if df is None:
            # Skip uncached live fetches during bulk snapshot to stay fast (<1s)
            if refresh:
                try:
                    if md is None:
                        md = YFinanceMarketDataProvider()
                    df = md.get_ohlcv(tkr, timeframe="1D", period="3y").df
                except Exception:
                    continue
            else:
                continue
        row = _compute_row(tkr, sec, df)
        if row is not None:
            rows.append(row)
            if latest_date is None or row["as_of"] > latest_date:
                latest_date = row["as_of"]

    _SNAPSHOT_CACHE["ts"] = now
    _SNAPSHOT_CACHE["rows"] = rows
    _SNAPSHOT_CACHE["as_of"] = latest_date
    return rows, latest_date


def _add_col(cols: list[dict[str, str]], seen: set[str], key: str, label: str, col_type: str = "number", align: str = "right") -> None:
    if key in seen:
        return
    seen.add(key)
    cols.append({"key": key, "label": label, "type": col_type, "align": align})


def run_ai_screener(prompt: str, refresh: bool = False) -> dict[str, Any]:
    raw = (prompt or "").strip()
    if len(raw) < 3:
        return _clean_json({
            "mapped": False,
            "prompt": raw,
            "error_message": "Enter at least 3 characters describing a sector, indicator, or setup (e.g. 'golden cross in semiconductors').",
            "filters": [],
            "columns": [],
            "rows": [],
            "explanation": [],
        })

    low = raw.lower()
    rows, as_of = get_screener_snapshot(refresh=refresh)

    applied_filters: list[dict[str, str]] = []
    predicates: list[Any] = []
    explanation: list[str] = []
    cols: list[dict[str, str]] = []
    seen_cols: set[str] = set()

    # Core columns always shown first
    _add_col(cols, seen_cols, "ticker", "Ticker", "text", "left")
    _add_col(cols, seen_cols, "close", "Price", "usd", "right")
    _add_col(cols, seen_cols, "chg_1d_pct", "1D %", "pct_signed", "right")
    _add_col(cols, seen_cols, "sector", "Sector", "text", "left")

    sort_by = "technical_rating"
    sort_dir = "descending"
    market_note: str | None = None

    # Non-US market note (TradingView warns market scope explicitly)
    for mkw in NON_US_MARKETS:
        if re.search(rf"\b{re.escape(mkw)}\b", low):
            market_note = (
                f"Detected '{mkw}' in your prompt. This local zero-key screener covers "
                f"{len(rows)} verified US-listed equities, so all technical filters were applied to the US universe."
            )
            explanation.append(market_note)
            break

    # Re-evaluate live ET clock gates on cached snapshot rows
    ms_now = get_market_session_status()
    rows = [_attach_five_gates(dict(r), sess=ms_now) for r in rows]

    # 0. Two-Stage Funnel Rules (Humbled Trader Scanner A & Scanner B)
    is_scanner_a = "scanner a" in low or "stocks in play" in low or "in play" in low or "gappers" in low or "gapper" in low or "gap up" in low or "gap down" in low
    is_scanner_b = "scanner b" in low or "trend join" in low or "5-gate" in low or "5 gate" in low or "humbled trader" in low or "premarket high" in low

    if is_scanner_a:
        m_gap = re.search(r"gap\s*(?:>|>=|above|over)\s*(\d+(?:\.\d+)?)", low)
        if m_gap:
            g_thr = float(m_gap.group(1))
            applied_filters.append({
                "id": "gap_gt",
                "label": f"Gap >= +{g_thr:g}%",
                "field": "gap_pct",
                "rule": f"((Open - PrevClose) / PrevClose) >= +{g_thr:g}%",
                "reason": "Opening gap threshold from prior daily close.",
            })
            predicates.append(lambda r, t=g_thr: r.get("gap_pct") is not None and r["gap_pct"] >= t)
            explanation.append(f"Filtered for stocks gapping up at least +{g_thr:g}% vs prior daily close.")
        elif "gap down" in low:
            applied_filters.append({
                "id": "gap_down",
                "label": "Gap <= -1.5%",
                "field": "gap_pct",
                "rule": "Gap % <= -1.5%",
                "reason": "Downside opening gap filter.",
            })
            predicates.append(lambda r: r.get("gap_pct") is not None and r["gap_pct"] <= -1.5)
            sort_by, sort_dir = "gap_pct", "ascending"
            explanation.append("Filtered for stocks gapping down <= -1.5%.")
        else:
            applied_filters.append({
                "id": "stocks_in_play",
                "label": "In Play (|Gap| >= 1.5% or RVOL >= 1.35x)",
                "field": "gap_pct",
                "rule": "|Gap %| >= 1.5% OR RVOL(20) >= 1.35x (Price >= $5, AvgVol >= 1M)",
                "reason": "Scanner A isolates liquid US stocks moving on gap expansion or unusual volume.",
            })
            predicates.append(
                lambda r: (r.get("close") or 0) >= 5.0
                and (r.get("avg_vol_20") or 0) >= 1_000_000
                and (abs(float(r.get("gap_pct") or 0.0)) >= 1.5 or float(r.get("rvol_20") or 0.0) >= 1.35)
            )
            explanation.append("Applied Stage 1 Scanner A ('Stocks in Play'): Price >= $5, 20D Avg Volume >= 1M, and |Gap| >= 1.5% or RVOL >= 1.35x.")
        _add_col(cols, seen_cols, "gap_pct", "Gap %", "pct_signed", "right")
        _add_col(cols, seen_cols, "rvol_20", "RVOL", "num2", "right")
        _add_col(cols, seen_cols, "avg_vol_20", "Avg Vol", "vol", "right")
        _add_col(cols, seen_cols, "gates_passed", "Gates (5)", "gates", "left")
        _add_col(cols, seen_cols, "pdh", "PDH", "usd", "right")
        _add_col(cols, seen_cols, "sma_200", "200D SMA", "usd", "right")
        if sort_by == "technical_rating":
            sort_by, sort_dir = "rvol_20", "descending"

    if is_scanner_b:
        # Enrich top macro-uptrend candidates with live/cached prepost=True 15m PMH & HOD
        macro_cands = [r for r in rows if r.get("prev_above_sma_200")]
        macro_cands.sort(key=lambda r: (float(r.get("close", 0) > (r.get("pdh") or 1e9)), float(r.get("rvol_20") or 0)), reverse=True)
        for r in macro_cands[:18]:
            if r.get("pmh") is None:
                try:
                    sl = get_daily_and_session_levels(r["ticker"])
                    if sl.get("pmh") is not None:
                        r["pmh"] = sl["pmh"]
                    if sl.get("hod") is not None:
                        r["hod"] = sl["hod"]
                    if sl.get("prior_hod") is not None:
                        r["prior_hod"] = sl["prior_hod"]
                    _attach_five_gates(r, sess=ms_now)
                except Exception:
                    pass

        applied_filters.append({
            "id": "ht_macro_200sma",
            "label": "Prev Close > 200D SMA",
            "field": "prev_above_sma_200",
            "rule": "Yesterday's Close > Daily SMA(200)",
            "reason": "Humbled Trader Macro Trend Gate — only evaluate trend-join longs in macro uptrends.",
        })
        predicates.append(lambda r: bool(r.get("prev_above_sma_200")))
        if "strict" in low or "all gates" in low:
            applied_filters.append({
                "id": "ht_price_gates",
                "label": "Price Gates >= 3/4",
                "field": "price_gates_passed",
                "rule": "Passes >= 3 of (>200D SMA, >PDH, >PMH, >=HOD)",
                "reason": "Strict breakout confirmation across daily + premarket + HOD levels.",
            })
            predicates.append(lambda r: int(r.get("price_gates_passed") or 0) >= 3)

        _add_col(cols, seen_cols, "gates_passed", "Gates (5)", "gates", "left")
        _add_col(cols, seen_cols, "gap_pct", "Gap %", "pct_signed", "right")
        _add_col(cols, seen_cols, "rvol_20", "RVOL", "num2", "right")
        _add_col(cols, seen_cols, "pdh", "PDH", "usd", "right")
        _add_col(cols, seen_cols, "pmh", "PMH", "usd", "right")
        _add_col(cols, seen_cols, "hod", "HOD", "usd", "right")
        _add_col(cols, seen_cols, "prev_sma_200", "200D SMA", "usd", "right")
        sort_by, sort_dir = "gates_sort_score", "descending"
        explanation.append(
            "Applied Stage 2 Scanner B (Humbled Trader 5-Gate Trend Join): evaluates >10:00 AM ET window, "
            "Yesterday Close > 200D SMA, Price > Yesterday High (PDH), Price > Premarket High (PMH via extended-hours 15m feed), "
            "and Price >= Today's HOD, sorted by highest gate pass count first."
        )

    # 1. Sector matching
    matched_sectors: list[str] = []
    matched_sector_labels: list[str] = []
    for aliases, canonical_list, label in SECTOR_ALIAS_MAP:
        for al in aliases:
            if re.search(rf"\b{re.escape(al)}\b", low):
                for cs in canonical_list:
                    if cs not in matched_sectors:
                        matched_sectors.append(cs)
                if label not in matched_sector_labels:
                    matched_sector_labels.append(label)
                break
    if matched_sectors:
        label_str = ", ".join(matched_sector_labels)
        sec_set = set(matched_sectors)
        applied_filters.append({
            "id": "sector",
            "label": f"Sector: {label_str}",
            "field": "sector",
            "rule": f"in {sorted(sec_set)}",
            "reason": f"Matched sector keyword(s) for {label_str}.",
        })
        predicates.append(lambda r, s=sec_set: r["sector"] in s)
        explanation.append(f"Filtered market sector to {label_str}.")

    # 2. Golden Cross / Death Cross (TradingView defaults Golden Cross to SMA 50/200)
    use_ema_cross = "ema" in low and ("golden cross" in low or "death cross" in low)
    if "golden cross" in low or ("50" in low and "200" in low and "cross" in low and "up" in low):
        if use_ema_cross:
            applied_filters.append({
                "id": "ema_golden_cross",
                "label": "EMA 50 > EMA 200",
                "field": "ema_golden_cross",
                "rule": "EMA(50) above EMA(200)",
                "reason": "EMA golden cross structure requested.",
            })
            predicates.append(lambda r: bool(r["ema_golden_cross"]))
            _add_col(cols, seen_cols, "ema_50", "EMA 50", "usd", "right")
            _add_col(cols, seen_cols, "ema_200", "EMA 200", "usd", "right")
            _add_col(cols, seen_cols, "ema_alignment", "EMA State", "badge", "left")
            explanation.append("Applied EMA Golden Cross filter (EMA 50 above EMA 200) and added EMA 50/200 columns.")
        else:
            applied_filters.append({
                "id": "sma_golden_cross",
                "label": "SMA 50 > SMA 200",
                "field": "sma_golden_cross",
                "rule": "SMA(50) above SMA(200)",
                "reason": "Standard golden cross maps to SMA 50/200 bullish alignment.",
            })
            predicates.append(lambda r: bool(r["sma_golden_cross"]))
            _add_col(cols, seen_cols, "sma_50", "SMA 50", "usd", "right")
            _add_col(cols, seen_cols, "sma_200", "SMA 200", "usd", "right")
            _add_col(cols, seen_cols, "sma_alignment", "SMA State", "badge", "left")
            explanation.append("Applied Golden Cross filter (SMA 50 above SMA 200) and added SMA columns to the layout.")

    if "death cross" in low or ("50" in low and "200" in low and "cross" in low and "down" in low):
        if use_ema_cross:
            applied_filters.append({
                "id": "ema_death_cross",
                "label": "EMA 50 < EMA 200",
                "field": "ema_death_cross",
                "rule": "EMA(50) below EMA(200)",
                "reason": "EMA death cross structure requested.",
            })
            predicates.append(lambda r: not bool(r["ema_golden_cross"]))
            _add_col(cols, seen_cols, "ema_50", "EMA 50", "usd", "right")
            _add_col(cols, seen_cols, "ema_200", "EMA 200", "usd", "right")
            explanation.append("Applied EMA Death Cross filter (EMA 50 below EMA 200).")
        else:
            applied_filters.append({
                "id": "sma_death_cross",
                "label": "SMA 50 < SMA 200",
                "field": "sma_death_cross",
                "rule": "SMA(50) below SMA(200)",
                "reason": "Standard death cross maps to SMA 50/200 bearish alignment.",
            })
            predicates.append(lambda r: bool(r["sma_death_cross"]))
            _add_col(cols, seen_cols, "sma_50", "SMA 50", "usd", "right")
            _add_col(cols, seen_cols, "sma_200", "SMA 200", "usd", "right")
            _add_col(cols, seen_cols, "sma_alignment", "SMA State", "badge", "left")
            sort_dir = "ascending"
            explanation.append("Applied Death Cross filter (SMA 50 below SMA 200) and sorted weakest Technical Rating first.")

    # 3. EMA / SMA alignment & price-above/below rules
    if "ema" in low and ("align" in low or "alignment" in low or "stack" in low):
        if "bearish" in low or "down" in low:
            applied_filters.append({"id": "ema_bear_align", "label": "EMA 20 < 50 < 200", "field": "ema_alignment", "rule": "bearish_aligned", "reason": "Full bearish EMA alignment requested."})
            predicates.append(lambda r: r["ema_alignment"] == "bearish_aligned")
            sort_dir = "ascending"
            explanation.append("Filtered for bearish EMA alignment (EMA 20 < EMA 50 < EMA 200).")
        else:
            applied_filters.append({"id": "ema_bull_align", "label": "EMA 20 > 50 > 200", "field": "ema_alignment", "rule": "bullish_aligned", "reason": "Full bullish EMA alignment requested."})
            predicates.append(lambda r: r["ema_alignment"] == "bullish_aligned")
            explanation.append("Filtered for bullish EMA alignment (EMA 20 > EMA 50 > EMA 200).")
        _add_col(cols, seen_cols, "ema_20", "EMA 20", "usd", "right")
        _add_col(cols, seen_cols, "ema_50", "EMA 50", "usd", "right")
        _add_col(cols, seen_cols, "ema_200", "EMA 200", "usd", "right")

    for period in ("20", "50", "200"):
        if re.search(rf"above\s+(?:ema\s*)?{period}\b", low) or (f"ema {period}" in low and "above" in low) or (f"ema{period}" in low and "above" in low):
            if "sma" not in low:
                key = f"above_ema_{period}"
                applied_filters.append({"id": key, "label": f"Price > EMA {period}", "field": key, "rule": f"Close > EMA({period})", "reason": f"Price trading above EMA {period}."})
                predicates.append(lambda r, k=key: bool(r[k]))
                _add_col(cols, seen_cols, f"ema_{period}", f"EMA {period}", "usd", "right")
                explanation.append(f"Kept stocks closing above EMA({period}).")
        if re.search(rf"below\s+(?:ema\s*)?{period}\b", low):
            if "sma" not in low and period in ("20", "50", "200"):
                key = f"above_ema_{period}"
                applied_filters.append({"id": f"below_ema_{period}", "label": f"Price < EMA {period}", "field": key, "rule": f"Close < EMA({period})", "reason": f"Price trading below EMA {period}."})
                predicates.append(lambda r, k=key: not bool(r[k]))
                _add_col(cols, seen_cols, f"ema_{period}", f"EMA {period}", "usd", "right")
                explanation.append(f"Kept stocks closing below EMA({period}).")

    if re.search(r"above\s+sma\s*200", low):
        applied_filters.append({"id": "above_sma_200", "label": "Price > SMA 200", "field": "above_sma_200", "rule": "Close > SMA(200)", "reason": "Price above long-term SMA 200."})
        predicates.append(lambda r: bool(r["above_sma_200"]))
        _add_col(cols, seen_cols, "sma_200", "SMA 200", "usd", "right")
        explanation.append("Kept stocks closing above SMA(200).")
    if re.search(r"above\s+sma\s*50", low):
        applied_filters.append({"id": "above_sma_50", "label": "Price > SMA 50", "field": "above_sma_50", "rule": "Close > SMA(50)", "reason": "Price above SMA 50."})
        predicates.append(lambda r: bool(r["above_sma_50"]))
        _add_col(cols, seen_cols, "sma_50", "SMA 50", "usd", "right")
        explanation.append("Kept stocks closing above SMA(50).")
    if "vwap" in low:
        if "below" in low:
            applied_filters.append({"id": "below_vwap", "label": "Price < VWAP", "field": "above_vwap", "rule": "Close < VWAP(20)", "reason": "Trading below 20-day rolling VWAP."})
            predicates.append(lambda r: not bool(r["above_vwap"]))
        else:
            applied_filters.append({"id": "above_vwap", "label": "Price > VWAP", "field": "above_vwap", "rule": "Close > VWAP(20)", "reason": "Trading above 20-day rolling VWAP."})
            predicates.append(lambda r: bool(r["above_vwap"]))
        _add_col(cols, seen_cols, "vwap_20", "VWAP 20", "usd", "right")
        explanation.append("Added rolling VWAP(20) filter and column.")

    # 4. General Bullish / Bearish trend
    if ("bullish" in low or "uptrend" in low or "strong trend" in low) and "macd" not in low:
        applied_filters.append({"id": "bullish_trend", "label": "Trend: Bullish", "field": "trend_label", "rule": "Technical Rating >= +25", "reason": "Filters for positive composite trend structure."})
        predicates.append(lambda r: r["technical_rating"] >= 25)
        explanation.append("Applied Bullish trend filter (composite Technical Rating >= +25).")
    elif ("bearish" in low or "downtrend" in low) and "death cross" not in low and "macd" not in low:
        applied_filters.append({"id": "bearish_trend", "label": "Trend: Bearish", "field": "trend_label", "rule": "Technical Rating <= -25", "reason": "Filters for negative composite trend structure."})
        predicates.append(lambda r: r["technical_rating"] <= -25)
        sort_dir = "ascending"
        explanation.append("Applied Bearish trend filter (composite Technical Rating <= -25).")

    # 5. RSI rules (between / under / over / oversold / overbought)
    m_rsi_between = re.search(r"rsi\s*(?:between|from)?\s*(\d{1,2})\s*(?:and|to|-)\s*(\d{1,2})", low)
    m_rsi_lt = re.search(r"rsi\s*(?:<|<=|under|below|less than)\s*(\d{1,2})", low)
    m_rsi_gt = re.search(r"rsi\s*(?:>|>=|over|above|greater than)\s*(\d{1,2})", low)
    if m_rsi_between:
        lo_v, hi_v = float(m_rsi_between.group(1)), float(m_rsi_between.group(2))
        applied_filters.append({"id": "rsi_range", "label": f"RSI {int(lo_v)}–{int(hi_v)}", "field": "rsi_14", "rule": f"{lo_v} <= RSI <= {hi_v}", "reason": "Numeric RSI range specified."})
        predicates.append(lambda r, a=lo_v, b=hi_v: r["rsi_14"] is not None and a <= r["rsi_14"] <= b)
        _add_col(cols, seen_cols, "rsi_14", "RSI 14", "num1", "right")
        explanation.append(f"Filtered RSI(14) between {int(lo_v)} and {int(hi_v)}.")
    elif m_rsi_lt:
        thr = float(m_rsi_lt.group(1))
        applied_filters.append({"id": "rsi_lt", "label": f"RSI < {int(thr)}", "field": "rsi_14", "rule": f"RSI(14) < {thr}", "reason": "Upper RSI threshold requested."})
        predicates.append(lambda r, t=thr: r["rsi_14"] is not None and r["rsi_14"] < t)
        _add_col(cols, seen_cols, "rsi_14", "RSI 14", "num1", "right")
        sort_by, sort_dir = "rsi_14", "ascending"
        explanation.append(f"Filtered RSI(14) < {int(thr)} and sorted lowest RSI first.")
    elif m_rsi_gt:
        thr = float(m_rsi_gt.group(1))
        applied_filters.append({"id": "rsi_gt", "label": f"RSI > {int(thr)}", "field": "rsi_14", "rule": f"RSI(14) > {thr}", "reason": "Lower RSI threshold requested."})
        predicates.append(lambda r, t=thr: r["rsi_14"] is not None and r["rsi_14"] > t)
        _add_col(cols, seen_cols, "rsi_14", "RSI 14", "num1", "right")
        sort_by, sort_dir = "rsi_14", "descending"
        explanation.append(f"Filtered RSI(14) > {int(thr)} and sorted highest RSI first.")
    elif "oversold" in low or "pullback" in low or "dip" in low:
        thr = 35.0 if "oversold" in low else 48.0
        lbl = "Oversold (RSI < 35)" if "oversold" in low else "Pullback (RSI < 48)"
        applied_filters.append({"id": "oversold", "label": lbl, "field": "rsi_14", "rule": f"RSI(14) < {thr}", "reason": "Oversold/pullback momentum condition requested."})
        predicates.append(lambda r, t=thr: r["rsi_14"] is not None and r["rsi_14"] < t)
        _add_col(cols, seen_cols, "rsi_14", "RSI 14", "num1", "right")
        sort_by, sort_dir = "rsi_14", "ascending"
        explanation.append(f"Applied {lbl} filter and sorted by RSI(14) ascending.")
    elif "overbought" in low:
        applied_filters.append({"id": "overbought", "label": "Overbought (RSI > 65)", "field": "rsi_14", "rule": "RSI(14) > 65", "reason": "Overbought momentum condition requested."})
        predicates.append(lambda r: r["rsi_14"] is not None and r["rsi_14"] > 65.0)
        _add_col(cols, seen_cols, "rsi_14", "RSI 14", "num1", "right")
        sort_by, sort_dir = "rsi_14", "descending"
        explanation.append("Applied Overbought filter (RSI > 65) and sorted by RSI(14) descending.")
    elif "rsi" in low:
        _add_col(cols, seen_cols, "rsi_14", "RSI 14", "num1", "right")
        explanation.append("Included RSI(14) column in layout.")

    # 6. MACD & ADX
    if "macd" in low:
        if "bearish" in low or "negative" in low or "below" in low:
            applied_filters.append({"id": "macd_bear", "label": "MACD Hist < 0", "field": "macd_hist", "rule": "MACD - Signal < 0", "reason": "Bearish MACD momentum requested."})
            predicates.append(lambda r: r["macd_hist"] is not None and r["macd_hist"] < 0)
            explanation.append("Filtered for bearish MACD histogram (< 0).")
        else:
            applied_filters.append({"id": "macd_bull", "label": "MACD Hist > 0", "field": "macd_hist", "rule": "MACD - Signal > 0", "reason": "Bullish MACD momentum requested."})
            predicates.append(lambda r: r["macd_hist"] is not None and r["macd_hist"] > 0)
            explanation.append("Filtered for bullish MACD histogram (> 0).")
        _add_col(cols, seen_cols, "macd_hist", "MACD Hist", "num3", "right")

    if "adx" in low:
        m_adx = re.search(r"adx\s*(?:>|>=|above|over)\s*(\d{1,2})", low)
        thr = float(m_adx.group(1)) if m_adx else 25.0
        applied_filters.append({"id": "adx_gt", "label": f"ADX > {int(thr)}", "field": "adx_14", "rule": f"ADX(14) > {thr}", "reason": "Trend strength filter via ADX."})
        predicates.append(lambda r, t=thr: r["adx_14"] is not None and r["adx_14"] > t)
        _add_col(cols, seen_cols, "adx_14", "ADX 14", "num1", "right")
        explanation.append(f"Filtered for ADX(14) > {int(thr)} to isolate stronger trends.")

    # 7. Volume / RVOL
    m_rvol = re.search(r"(?:rvol|relative volume|volume)\s*(?:>|>=|above|over)\s*(\d+(?:\.\d+)?)", low)
    if m_rvol or "high volume" in low or "volume spike" in low or "unusual volume" in low or "high relative volume" in low:
        thr = float(m_rvol.group(1)) if m_rvol else 1.2
        applied_filters.append({"id": "high_rvol", "label": f"RVOL >= {thr:.2f}x", "field": "rvol_20", "rule": f"RVOL(20) >= {thr}", "reason": "Unusual trading volume relative to 20-day average."})
        predicates.append(lambda r, t=thr: r["rvol_20"] is not None and r["rvol_20"] >= t)
        _add_col(cols, seen_cols, "volume", "Volume", "vol", "right")
        _add_col(cols, seen_cols, "rvol_20", "RVOL", "num2", "right")
        sort_by, sort_dir = "rvol_20", "descending"
        explanation.append(f"Filtered for relative volume >= {thr:.2f}x and sorted highest RVOL first.")

    # 8. Bollinger Squeeze / Volatility Compression / Pre-Breakout
    if "squeeze" in low or "bollinger" in low or "compression" in low or "pre-breakout" in low or "pre breakout" in low or "consolidation" in low:
        applied_filters.append({"id": "bb_squeeze", "label": "BB Squeeze (<=25th pct)", "field": "bb_squeeze", "rule": "BB Width in bottom 25% of 120D", "reason": "Identifies tight volatility contraction often preceding breakouts."})
        predicates.append(lambda r: bool(r["bb_squeeze"]))
        _add_col(cols, seen_cols, "bb_width", "BB Width", "num3", "right")
        _add_col(cols, seen_cols, "atr_pct", "ATR %", "pct", "right")
        sort_by, sort_dir = "bb_width", "ascending"
        explanation.append("Applied Bollinger Band squeeze filter (bottom 25th percentile of 120-day width) and sorted tightest first.")

    # 9. 52-Week High / Low
    if "52 week high" in low or "52-week high" in low or "52w high" in low or "near high" in low or "breakout" in low and "pre" not in low:
        applied_filters.append({"id": "near_52w_high", "label": "Within 8% of 52W High", "field": "dist_52w_high_pct", "rule": "dist_52w_high >= -8%", "reason": "Leaders consolidating near annual highs."})
        predicates.append(lambda r: r["dist_52w_high_pct"] is not None and r["dist_52w_high_pct"] >= -8.0)
        _add_col(cols, seen_cols, "dist_52w_high_pct", "vs 52W Hi", "pct_signed", "right")
        _add_col(cols, seen_cols, "high_52w", "52W High", "usd", "right")
        sort_by, sort_dir = "dist_52w_high_pct", "descending"
        explanation.append("Filtered for stocks within 8% of their 52-week high and sorted closest first.")
    elif "52 week low" in low or "52-week low" in low or "52w low" in low or "near low" in low:
        applied_filters.append({"id": "near_52w_low", "label": "Bottom 20% of 52W Range", "field": "pos_52w_pct", "rule": "pos_52w_pct <= 20%", "reason": "Stocks trading near annual lows."})
        predicates.append(lambda r: r["pos_52w_pct"] is not None and r["pos_52w_pct"] <= 20.0)
        _add_col(cols, seen_cols, "pos_52w_pct", "52W Pos %", "pct", "right")
        sort_by, sort_dir = "pos_52w_pct", "ascending"
        explanation.append("Filtered for stocks in the bottom 20% of their 52-week range.")

    # 10. Price threshold
    m_p_lt = re.search(r"price\s*(?:<|<=|under|below)\s*\$?(\d+(?:\.\d+)?)", low)
    m_p_gt = re.search(r"price\s*(?:>|>=|over|above)\s*\$?(\d+(?:\.\d+)?)", low)
    if m_p_lt:
        cap = float(m_p_lt.group(1))
        applied_filters.append({"id": "price_lt", "label": f"Price < ${cap:g}", "field": "close", "rule": f"Close < {cap}", "reason": "Maximum share price filter."})
        predicates.append(lambda r, c=cap: r["close"] < c)
        explanation.append(f"Filtered for share price below ${cap:g}.")
    if m_p_gt:
        flr = float(m_p_gt.group(1))
        applied_filters.append({"id": "price_gt", "label": f"Price > ${flr:g}", "field": "close", "rule": f"Close > {flr}", "reason": "Minimum share price filter."})
        predicates.append(lambda r, f=flr: r["close"] > f)
        explanation.append(f"Filtered for share price above ${flr:g}.")

    # 11. Momentum / Top gainers / losers
    if "gainer" in low or "gainers" in low or "top momentum" in low or "momentum" in low or "rally" in low:
        _add_col(cols, seen_cols, "chg_20d_pct", "1M %", "pct_signed", "right")
        _add_col(cols, seen_cols, "chg_60d_pct", "3M %", "pct_signed", "right")
        sort_by, sort_dir = "chg_20d_pct", "descending"
        if not applied_filters:
            applied_filters.append({"id": "pos_1m", "label": "Positive 1M Momentum", "field": "chg_20d_pct", "rule": "chg_20d_pct > 0%", "reason": "Sorted top 20-day gainers."})
            predicates.append(lambda r: r["chg_20d_pct"] is not None and r["chg_20d_pct"] > 0)
        explanation.append("Added 1M/3M return columns and sorted by 1M performance descending.")
    elif "loser" in low or "losers" in low or "worst" in low:
        _add_col(cols, seen_cols, "chg_20d_pct", "1M %", "pct_signed", "right")
        sort_by, sort_dir = "chg_20d_pct", "ascending"
        if not applied_filters:
            applied_filters.append({"id": "neg_1m", "label": "Negative 1M Momentum", "field": "chg_20d_pct", "rule": "chg_20d_pct < 0%", "reason": "Sorted weakest 20-day performers."})
            predicates.append(lambda r: r["chg_20d_pct"] is not None and r["chg_20d_pct"] < 0)
        explanation.append("Sorted weakest 1M performers first.")

    # If nothing could be mapped, mirror TradingView's troubleshooting message
    if not applied_filters:
        return _clean_json({
            "mapped": False,
            "prompt": raw,
            "error_message": "AI couldn't map to existing filters. Try rephrasing your request with a sector (e.g. semiconductors, energy), indicator (EMA, SMA, RSI, MACD, Volume, Bollinger, VWAP), or setup (golden cross, oversold, squeeze).",
            "filters": [],
            "columns": [],
            "rows": [],
            "explanation": [],
        })

    # Always add RSI & Trend & Technical Rating as helpful closing columns
    _add_col(cols, seen_cols, "rsi_14", "RSI 14", "num1", "right")
    _add_col(cols, seen_cols, "rvol_20", "RVOL", "num2", "right")
    _add_col(cols, seen_cols, "trend_label", "Trend", "badge", "left")
    _add_col(cols, seen_cols, "technical_rating", "Tech Rating", "num1", "right")

    matched = [r for r in rows if all(fn(r) for fn in predicates)]
    reverse = sort_dir == "descending"
    matched.sort(
        key=lambda r: (
            r.get(sort_by) is not None,
            r.get(sort_by) if r.get(sort_by) is not None else -1e18,
        ),
        reverse=reverse,
    )

    explanation.append(f"Sorted results by {sort_by} ({sort_dir}). Found {len(matched)} matching stock(s) out of {len(rows)} scanned US equities (as of {as_of or 'latest cache'}).")

    return _clean_json({
        "mapped": True,
        "prompt": raw,
        "as_of": as_of,
        "market_session": ms_now,
        "universe_scanned": len(rows),
        "match_count": len(matched),
        "sort_by": sort_by,
        "sort_dir": sort_dir,
        "market_note": market_note,
        "filters": applied_filters,
        "columns": cols,
        "explanation": explanation,
        "rows": matched,
    })
