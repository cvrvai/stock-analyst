"""Fundamental analysis engine combining yfinance snapshots and SEC EDGAR filings."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np

from common import trading_days_between


def _safe_float(val: Any) -> float | None:
    try:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return None
        return float(val)
    except Exception:
        return None


def analyze_fundamentals(
    ticker: str,
    sector: str,
    info: dict[str, Any],
    sec_facts: dict[str, Any] | None = None,
    ref_date: date | None = None,
    earnings_risk_window: int = 10,
) -> dict[str, Any]:
    """Compute fundamental metrics, 0–100 score, earnings proximity flag, and setup alignment."""
    market_cap = _safe_float(info.get("marketCap"))
    rev_growth = _safe_float(info.get("revenueGrowth"))
    earn_growth = _safe_float(info.get("earningsGrowth"))
    eps_ttm = _safe_float(info.get("trailingEps"))
    eps_fwd = _safe_float(info.get("forwardEps"))
    pe = _safe_float(info.get("trailingPE"))
    fwd_pe = _safe_float(info.get("forwardPE"))
    peg = _safe_float(info.get("pegRatio")) or _safe_float(info.get("trailingPegRatio"))
    fcf = _safe_float(info.get("freeCashflow"))
    if fcf is None and sec_facts and sec_facts.get("sec_fcf_fy") is not None:
        fcf = _safe_float(sec_facts["sec_fcf_fy"])
    fcf_yield = (fcf / market_cap * 100.0) if (fcf is not None and market_cap and market_cap > 0) else None

    gross_margin = _safe_float(info.get("grossMargins"))
    op_margin = _safe_float(info.get("operatingMargins"))
    net_margin = _safe_float(info.get("profitMargins"))
    debt_to_equity = _safe_float(info.get("debtToEquity"))
    roe = _safe_float(info.get("returnOnEquity"))
    roa = _safe_float(info.get("returnOnAssets"))
    # Approximate ROIC when totalDebt/totalCash/equity available
    roic = None
    total_debt = _safe_float(info.get("totalDebt"))
    total_cash = _safe_float(info.get("totalCash"))
    ebitda = _safe_float(info.get("ebitda"))
    book_val = _safe_float(info.get("bookValue"))
    shares = _safe_float(info.get("sharesOutstanding"))
    if ebitda and book_val and shares and total_debt is not None:
        invested = max(book_val * shares + total_debt - (total_cash or 0.0), 1.0)
        approx_nopat = ebitda * 0.65
        roic = approx_nopat / invested

    earnings_surprise_pct = _safe_float(info.get("_last_earnings_surprise_pct"))
    target_mean = _safe_float(info.get("targetMeanPrice"))
    current_price = _safe_float(info.get("currentPrice")) or _safe_float(info.get("regularMarketPrice"))
    analyst_upside_pct = (
        (target_mean / current_price - 1.0) * 100.0
        if (target_mean and current_price and current_price > 0)
        else None
    )
    recommendation_key = str(info.get("recommendationKey") or "none")

    # Earnings proximity risk check
    next_earnings = info.get("_next_earnings_date")
    days_to_earnings = None
    earnings_risk = False
    if next_earnings:
        try:
            ed = date.fromisoformat(str(next_earnings)[:10])
            today_ref = ref_date or date.today()
            if ed >= today_ref:
                days_to_earnings = trading_days_between(today_ref, ed)
                earnings_risk = days_to_earnings <= earnings_risk_window
        except Exception:
            pass

    # Compute 0–100 fundamental quality score (deterministic, transparent)
    score = 50.0
    supports: list[str] = []
    contradicts: list[str] = []

    if rev_growth is not None:
        if rev_growth >= 0.15:
            score += 12
            supports.append(f"Strong revenue growth ({rev_growth*100:.1f}% YoY)")
        elif rev_growth >= 0.05:
            score += 6
            supports.append(f"Solid revenue growth ({rev_growth*100:.1f}% YoY)")
        elif rev_growth < 0:
            score -= 8
            contradicts.append(f"Contracting revenue ({rev_growth*100:.1f}% YoY)")

    if earn_growth is not None:
        if earn_growth >= 0.15:
            score += 10
            supports.append(f"Strong earnings growth ({earn_growth*100:.1f}% YoY)")
        elif earn_growth < 0:
            score -= 8
            contradicts.append(f"Declining earnings ({earn_growth*100:.1f}% YoY)")

    if op_margin is not None:
        if op_margin >= 0.20:
            score += 8
            supports.append(f"High operating margin ({op_margin*100:.1f}%)")
        elif op_margin < 0.05:
            score -= 8
            contradicts.append(f"Thin operating margin ({op_margin*100:.1f}%)")

    if fcf is not None:
        if fcf > 0:
            score += 6
            supports.append(f"Positive FCF (${fcf/1e9:.2f}B)")
        else:
            score -= 7
            contradicts.append(f"Negative FCF (${fcf/1e9:.2f}B)")

    if roe is not None:
        if roe >= 0.18:
            score += 6
        elif roe < 0.05:
            score -= 5

    if debt_to_equity is not None:
        if debt_to_equity > 200:
            score -= 7
            contradicts.append(f"Elevated leverage (D/E {debt_to_equity:.0f}%)")
        elif debt_to_equity < 60:
            score += 4

    if fwd_pe is not None:
        if 0 < fwd_pe <= 22:
            score += 5
            supports.append(f"Reasonable forward P/E ({fwd_pe:.1f}x)")
        elif fwd_pe > 45:
            score -= 6
            contradicts.append(f"Rich valuation (Forward P/E {fwd_pe:.1f}x)")

    if earnings_surprise_pct is not None:
        if earnings_surprise_pct > 3:
            score += 4
            supports.append(f"Recent EPS beat (+{earnings_surprise_pct:.1f}%)")
        elif earnings_surprise_pct < -3:
            score -= 5
            contradicts.append(f"Recent EPS miss ({earnings_surprise_pct:.1f}%)")

    if earnings_risk:
        contradicts.append(f"Earnings event risk in ~{days_to_earnings} trading day(s) ({next_earnings})")

    score = float(np.clip(score, 0.0, 100.0))
    if score >= 65:
        alignment_label = "Strongly Supports Setup"
    elif score >= 50:
        alignment_label = "Neutral / Mildly Supportive"
    else:
        alignment_label = "Contradicts Setup (Weak Fundamentals)"

    sources = ["yfinance"]
    if sec_facts and sec_facts.get("_available"):
        sources.append("sec_edgar")

    return {
        "ticker": ticker.upper(),
        "company_name": str(info.get("longName") or info.get("shortName") or ticker.upper()),
        "sector": sector if sector and sector != "Unknown" else str(info.get("sector") or "Unknown"),
        "industry": str(info.get("industry") or "Unknown"),
        "market_cap": market_cap,
        "revenue_growth_pct": round(rev_growth * 100.0, 2) if rev_growth is not None else None,
        "earnings_growth_pct": round(earn_growth * 100.0, 2) if earn_growth is not None else None,
        "eps_ttm": round(eps_ttm, 2) if eps_ttm is not None else None,
        "eps_forward": round(eps_fwd, 2) if eps_fwd is not None else None,
        "pe_ratio": round(pe, 2) if pe is not None else None,
        "forward_pe": round(fwd_pe, 2) if fwd_pe is not None else None,
        "peg_ratio": round(peg, 2) if peg is not None else None,
        "free_cash_flow": fcf,
        "fcf_yield_pct": round(fcf_yield, 2) if fcf_yield is not None else None,
        "gross_margin_pct": round(gross_margin * 100.0, 2) if gross_margin is not None else None,
        "operating_margin_pct": round(op_margin * 100.0, 2) if op_margin is not None else None,
        "net_margin_pct": round(net_margin * 100.0, 2) if net_margin is not None else None,
        "debt_to_equity": round(debt_to_equity, 1) if debt_to_equity is not None else None,
        "roe_pct": round(roe * 100.0, 2) if roe is not None else None,
        "roic_approx_pct": round(roic * 100.0, 2) if roic is not None else None,
        "last_earnings_surprise_pct": round(earnings_surprise_pct, 2) if earnings_surprise_pct is not None else None,
        "analyst_target_mean": round(target_mean, 2) if target_mean is not None else None,
        "analyst_upside_pct": round(analyst_upside_pct, 2) if analyst_upside_pct is not None else None,
        "recommendation_key": recommendation_key,
        "next_earnings_date": next_earnings,
        "days_to_earnings": days_to_earnings,
        "earnings_risk": earnings_risk,
        "fundamental_score": round(score, 1),
        "alignment_label": alignment_label,
        "supports_setup": supports,
        "contradicts_setup": contradicts,
        "sec_edgar_available": bool(sec_facts and sec_facts.get("_available")),
        "data_sources": sources,
    }


def apply_sector_peer_comparison(fundamentals_list: list[dict[str, Any]]) -> None:
    """Enrich each stock's fundamental dict with relative valuation vs. sector peers."""
    by_sector: dict[str, list[dict[str, Any]]] = {}
    for f in fundamentals_list:
        by_sector.setdefault(f.get("sector", "Unknown"), []).append(f)

    for sec, items in by_sector.items():
        fwd_pes = [x["forward_pe"] for x in items if x.get("forward_pe") and x["forward_pe"] > 0]
        rev_gs = [x["revenue_growth_pct"] for x in items if x.get("revenue_growth_pct") is not None]
        med_pe = float(np.median(fwd_pes)) if fwd_pes else None
        med_rev = float(np.median(rev_gs)) if rev_gs else None
        for x in items:
            pe_rel = None
            if med_pe and x.get("forward_pe") and x["forward_pe"] > 0:
                pe_rel = round((x["forward_pe"] / med_pe - 1.0) * 100.0, 1)
            x["sector_median_forward_pe"] = round(med_pe, 2) if med_pe else None
            x["sector_median_rev_growth_pct"] = round(med_rev, 2) if med_rev else None
            x["pe_vs_sector_pct"] = pe_rel
            if pe_rel is not None:
                if pe_rel <= -15:
                    x["sector_valuation_note"] = f"Discount ({pe_rel:+.1f}% vs {sec} median Fwd P/E)"
                elif pe_rel >= 25:
                    x["sector_valuation_note"] = f"Premium ({pe_rel:+.1f}% vs {sec} median Fwd P/E)"
                else:
                    x["sector_valuation_note"] = f"In-line ({pe_rel:+.1f}% vs {sec} median Fwd P/E)"
            else:
                x["sector_valuation_note"] = "Insufficient peer data"
