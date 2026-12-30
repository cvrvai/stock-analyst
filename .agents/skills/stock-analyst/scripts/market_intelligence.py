"""Market intelligence: benchmarks, macro FRED series, sector rotation, and regime classifier."""

from __future__ import annotations

from typing import Any

import numpy as np

from common import get_logger, get_sectors_config
from indicators import compute_ema
from market_data import BaseMacroProvider, BaseMarketDataProvider, DataUnavailableError

logger = get_logger("stock_analyst.market_intel")


def _ret_pct(series, bars: int) -> float | None:
    if len(series) <= bars:
        return None
    prev = float(series.iloc[-1 - bars])
    curr = float(series.iloc[-1])
    if prev == 0:
        return None
    return round((curr / prev - 1.0) * 100.0, 2)


def collect_market_intelligence(
    market_provider: BaseMarketDataProvider,
    macro_provider: BaseMacroProvider | None = None,
) -> dict[str, Any]:
    """Fetch major benchmarks, FRED macro indicators, 15-sector ETF rotation, and classify regime."""
    sec_cfg = get_sectors_config()
    benchmarks_cfg = sec_cfg.get("benchmarks", {})
    sectors_cfg = sec_cfg.get("sectors", [])
    fred_cfg = sec_cfg.get("fred_series", {})

    benchmarks: dict[str, dict[str, Any]] = {}
    spy_df = None
    rut_df = None
    vix_level = None

    for key, meta in benchmarks_cfg.items():
        sym = meta["symbol"]
        try:
            pkt = market_provider.get_ohlcv(sym, timeframe="1D", period="2y")
            c = pkt.df["Close"]
            last = float(c.iloc[-1])
            ema20 = float(compute_ema(c, 20).iloc[-1])
            ema50 = float(compute_ema(c, 50).iloc[-1])
            ema200 = float(compute_ema(c, 200).iloc[-1])
            benchmarks[key] = {
                "symbol": sym,
                "name": meta["name"],
                "last": round(last, 2),
                "chg_1d_pct": _ret_pct(c, 1),
                "chg_5d_pct": _ret_pct(c, 5),
                "chg_1m_pct": _ret_pct(c, 21),
                "chg_3m_pct": _ret_pct(c, 63),
                "ema_20": round(ema20, 2),
                "ema_50": round(ema50, 2),
                "ema_200": round(ema200, 2),
                "above_ema200": last > ema200,
                "data_as_of": pkt.data_as_of.isoformat(),
                "freshness": pkt.freshness,
            }
            if key == "sp500":
                spy_df = pkt.df
            elif key == "russell2000":
                rut_df = pkt.df
            elif key == "vix":
                vix_level = last
        except DataUnavailableError as exc:
            logger.warning("Benchmark %s (%s) unavailable: %s", key, sym, exc)
            benchmarks[key] = {"symbol": sym, "name": meta["name"], "available": False}
        except Exception as exc:
            logger.warning("Benchmark %s (%s) failed: %s", key, sym, exc)
            benchmarks[key] = {"symbol": sym, "name": meta["name"], "available": False}

    # Sector rotation across all 15 sectors/sub-industries
    sp_1m = benchmarks.get("sp500", {}).get("chg_1m_pct") or 0.0
    sector_rows: list[dict[str, Any]] = []
    for sec in sectors_cfg:
        etf = sec["etf"]
        try:
            pkt = market_provider.get_ohlcv(etf, timeframe="1D", period="1y")
            c = pkt.df["Close"]
            r1w = _ret_pct(c, 5)
            r1m = _ret_pct(c, 21)
            r3m = _ret_pct(c, 63)
            rs_1m = round((r1m or 0.0) - sp_1m, 2) if r1m is not None else None
            # Sector strength score 0-100 anchored around relative return vs S&P 500
            raw_strength = 50.0 + (rs_1m or 0.0) * 4.5 + ((r1w or 0.0) * 1.5)
            sector_rows.append(
                {
                    "sector": sec["name"],
                    "etf": etf,
                    "last": round(float(c.iloc[-1]), 2),
                    "chg_1w_pct": r1w,
                    "chg_1m_pct": r1m,
                    "chg_3m_pct": r3m,
                    "rel_strength_1m_pct": rs_1m,
                    "sector_score": round(float(np.clip(raw_strength, 0.0, 100.0)), 1),
                }
            )
        except Exception as exc:
            logger.debug("Sector ETF %s unavailable: %s", etf, exc)
            sector_rows.append(
                {
                    "sector": sec["name"],
                    "etf": etf,
                    "last": None,
                    "chg_1w_pct": None,
                    "chg_1m_pct": None,
                    "chg_3m_pct": None,
                    "rel_strength_1m_pct": None,
                    "sector_score": 50.0,
                }
            )

    sector_rows.sort(key=lambda r: (r["sector_score"] or 0.0), reverse=True)
    sector_score_map = {r["sector"]: r["sector_score"] for r in sector_rows}

    # Macro economic indicators from FRED (zero-key CSV)
    macro: dict[str, dict[str, Any]] = {}
    if macro_provider is not None:
        for key, meta in fred_cfg.items():
            sid = meta["id"]
            df_m = macro_provider.get_series(sid, limit=24)
            if not df_m.empty:
                latest_val = float(df_m["value"].iloc[-1])
                prev_val = float(df_m["value"].iloc[-2]) if len(df_m) > 1 else latest_val
                macro[key] = {
                    "series_id": sid,
                    "name": meta["name"],
                    "latest": round(latest_val, 3),
                    "previous": round(prev_val, 3),
                    "delta": round(latest_val - prev_val, 3),
                    "as_of": df_m["date"].iloc[-1].date().isoformat(),
                    "source": "FRED",
                }
            else:
                macro[key] = {"series_id": sid, "name": meta["name"], "available": False}

    # Deterministic Market Regime Classification
    trend_regime = "Sideways"
    if spy_df is not None and len(spy_df) >= 200:
        c = spy_df["Close"]
        last = float(c.iloc[-1])
        e20 = float(compute_ema(c, 20).iloc[-1])
        e50 = float(compute_ema(c, 50).iloc[-1])
        e200 = float(compute_ema(c, 200).iloc[-1])
        if last > e50 > e200 and last >= e20 * 0.985:
            trend_regime = "Bullish"
        elif last < e50 and last < e200:
            trend_regime = "Bearish"
        else:
            trend_regime = "Sideways"

    vol_regime = "High volatility" if (vix_level is not None and vix_level >= 22.0) else "Normal volatility"

    # Risk-on / Risk-off heuristic combining trend, VIX, and small-cap breadth
    risk_score = 0
    if trend_regime == "Bullish":
        risk_score += 2
    elif trend_regime == "Bearish":
        risk_score -= 2
    if vix_level is not None:
        if vix_level < 17:
            risk_score += 1
        elif vix_level >= 24:
            risk_score -= 2
    if rut_df is not None and spy_df is not None and len(rut_df) > 21 and len(spy_df) > 21:
        rut_1m = _ret_pct(rut_df["Close"], 21) or 0.0
        spy_1m_val = _ret_pct(spy_df["Close"], 21) or 0.0
        if rut_1m > spy_1m_val:
            risk_score += 1
        else:
            risk_score -= 1
    risk_regime = "Risk-on" if risk_score >= 1 else ("Risk-off" if risk_score <= -1 else "Balanced")

    regime_label = f"{trend_regime} | {vol_regime} | {risk_regime}"

    return {
        "regime_trend": trend_regime,
        "regime_volatility": vol_regime,
        "regime_risk": risk_regime,
        "regime_label": regime_label,
        "benchmarks": benchmarks,
        "sector_rotation": sector_rows,
        "sector_score_map": sector_score_map,
        "top_sectors": [r["sector"] for r in sector_rows[:3]],
        "weakest_sectors": [r["sector"] for r in sector_rows[-3:]],
        "macro": macro,
    }
