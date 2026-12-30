"""Tool-Connected AI Chart Copilot.

Routes natural language questions to validated, deterministic backend tools.
Never invents prices, indicators, or backtest statistics.
"""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np
import pandas as pd

from .market_structure import compute_market_structure
from .services import (
    YFinanceMarketDataProvider,
    _clean_json,
    analyze_ema_conditions,
    compute_all_indicators,
    resolve_symbol,
    validate_timeframe,
)
from .trade_planner import build_v2_research_report, calculate_position_size
from .user_store import user_store


def run_quick_backtest(ticker: str, years: int = 5, start_capital: float = 10000.0) -> dict[str, Any]:
    """Fast, zero-lookahead swing backtest (next-bar open execution + slippage + fee).

    Rule: Buy next open when Close > EMA200, Close pulls within 3% of EMA20, and RSI 40..58.
    Exit: Close < EMA50 or -6% stop or +12% target (evaluated at next bar open).
    """
    md = YFinanceMarketDataProvider()
    pkt = md.get_ohlcv(ticker, timeframe="1D", period=f"{max(1, min(10, years))}y")
    ind = compute_all_indicators(pkt.df)
    if ind.empty or len(ind) < 220:
        return {"error": f"Insufficient historical data to backtest {ticker}."}

    opens = ind["Open"].to_numpy(dtype=float)
    closes = ind["Close"].to_numpy(dtype=float)
    ema20 = ind["ema_20"].to_numpy(dtype=float)
    ema50 = ind["ema_50"].to_numpy(dtype=float)
    ema200 = ind["ema_200"].to_numpy(dtype=float)
    rsi = ind["rsi_14"].to_numpy(dtype=float)

    slippage = 0.0005  # 5 bps
    commission = 1.0   # $1/order
    equity = start_capital
    peak = equity
    max_dd = 0.0
    in_pos = False
    entry_p = 0.0
    entry_idx = 0
    shares = 0
    trades: list[float] = []
    trade_pct_rets: list[float] = []
    hold_bars: list[int] = []

    for i in range(205, len(ind) - 1):
        c, e20, e50, e200, r = closes[i], ema20[i], ema50[i], ema200[i], rsi[i]
        next_open = opens[i + 1]
        if not np.isfinite(next_open) or next_open <= 0:
            continue
        if not in_pos:
            if np.isfinite(e200) and c > e200 and abs(c - e20) / max(1e-6, e20) <= 0.03 and 40 <= r <= 58:
                buy_p = next_open * (1.0 + slippage)
                shares = math.floor((equity - commission) / buy_p)
                if shares > 0:
                    entry_p = buy_p
                    entry_idx = i + 1
                    equity -= shares * buy_p + commission
                    in_pos = True
        else:
            pnl_pct = (c - entry_p) / entry_p
            if c < e50 or pnl_pct <= -0.06 or pnl_pct >= 0.12:
                sell_p = next_open * (1.0 - slippage)
                proceeds = shares * sell_p - commission
                cost = shares * entry_p + commission
                trades.append(proceeds - cost)
                trade_pct_rets.append((proceeds - cost) / max(1e-6, cost))
                hold_bars.append(max(1, (i + 1) - entry_idx))
                equity += proceeds
                shares = 0
                in_pos = False
        cur_eq = equity + (shares * closes[i + 1] if in_pos else 0.0)
        if cur_eq > peak:
            peak = cur_eq
        dd = (cur_eq - peak) / peak if peak > 0 else 0.0
        if dd < max_dd:
            max_dd = dd

    # Close any open position at last close
    if in_pos and shares > 0:
        sell_p = closes[-1] * (1.0 - slippage)
        proceeds = shares * sell_p - commission
        cost = shares * entry_p + commission
        trades.append(proceeds - cost)
        trade_pct_rets.append((proceeds - cost) / max(1e-6, cost))
        hold_bars.append(max(1, (len(ind) - 1) - entry_idx))
        equity += proceeds

    wins = [t for t in trades if t > 0]
    losses = [t for t in trades if t <= 0]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
    tot_ret = round(((equity - start_capital) / start_capital) * 100.0, 2)
    win_rate = round((len(wins) / len(trades)) * 100.0, 1) if trades else 0.0
    avg_hold = int(round(float(np.mean(hold_bars)))) if hold_bars else 10
    d0 = pd.Timestamp(ind.index[205]).strftime("%Y-%m-%d")
    d1 = pd.Timestamp(ind.index[-1]).strftime("%Y-%m-%d")

    from backtest import evaluate_prelive_validation_gates
    validation_gates = evaluate_prelive_validation_gates(
        ind,
        trade_pct_rets,
        tot_ret,
        avg_hold_bars=avg_hold,
        execution_mode="raw_ohlc",
        commission_bps=5.0,
        slippage_bps=5.0,
        n_trials=7,
        n_random_runs=200,
    )

    return {
        "strategy": "EMA200 Trend Pullback to EMA20 (RSI 40-58)",
        "sample_period": f"{d0} to {d1}",
        "total_trades": len(trades),
        "avg_hold_bars": avg_hold,
        "win_rate_pct": win_rate,
        "profit_factor": pf,
        "total_return_pct": tot_ret,
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "final_equity": round(equity, 2),
        "execution_assumptions": "Next-bar open, 0.05% slippage, $1 commission/side.",
        "validation_gates": validation_gates,
    }


def handle_copilot_message(
    ticker: str,
    timeframe: str,
    message: str,
    risk_budget: float = 100.0,
    account_size: float = 10000.0,
) -> dict[str, Any]:
    """Dispatch user questions to deterministic backend tools and return chart actions."""
    tkr, _ = resolve_symbol(ticker)
    tf = validate_timeframe(timeframe)
    raw = (message or "").strip()
    low = raw.lower()

    # Load grounded V2 report (computed strictly from verified backend data)
    report = build_v2_research_report(tkr, timeframe=tf, risk_budget_usd=risk_budget, account_size_usd=account_size)
    st = report["structure"]
    tp = report["trade_plan"]
    sc = report["setup_scoring"]
    close = report["current_price"]

    tools_called: list[str] = ["get_market_data", "get_indicators", "get_market_structure"]
    chart_actions: list[dict[str, Any]] = []
    bullets: list[str] = []
    created_alert: dict[str, Any] | None = None
    backtest_summary: dict[str, Any] | None = None
    pos_sizing: dict[str, Any] | None = None
    reply_parts: list[str] = []

    # 1. Alert creation intent
    if "alert" in low or "notify" in low:
        tools_called.append("create_alert")
        m_price = re.search(r"\$?(\d+(?:\.\d+)?)", low)
        if "resistance" in low or "breakout" in low:
            target = float(st["immediate_resistance"] or close * 1.02)
            cond = "cross_above"
            note = f"Resistance breakout alert ({tf})"
        elif "support" in low or "breakdown" in low:
            target = float(st["immediate_support"] or close * 0.98)
            cond = "cross_below"
            note = f"Support test alert ({tf})"
        elif m_price:
            target = float(m_price.group(1))
            cond = "cross_below" if target < close else "cross_above"
            note = f"Copilot alert ({tf})"
        else:
            target = float(st["immediate_resistance"] or close * 1.02)
            cond = "cross_above"
            note = f"Copilot breakout alert ({tf})"

        created_alert = user_store.create_alert(tkr, cond, target, note)
        chart_actions.append({"type": "draw_level", "price": target, "label": "Alert", "color": "#F59E0B"})
        reply_parts.append(f"Created an active alert for **{tkr}** (`{cond.replace('_', ' ')}` **${target:.2f}**) and saved it to your Alerts list.")

    # 2. Position sizing intent
    if "position" in low or "size" in low or "risk budget" in low or "shares" in low or "lot" in low:
        tools_called.append("calculate_position_size")
        m_risk = re.search(r"\$(\d+(?:\.\d+)?)", raw)
        rb = float(m_risk.group(1)) if m_risk else risk_budget
        pos_sizing = calculate_position_size(tp["entry_zone"]["mid"], tp["stop_loss"], rb, account_size)
        reply_parts.append(
            f"With a **${rb:.0f}** risk budget (entry **${pos_sizing['entry_price']:.2f}**, stop **${pos_sizing['stop_price']:.2f}**), "
            f"size is **{pos_sizing['shares']} shares** (${pos_sizing['position_value_usd']:.0f}, {pos_sizing['account_allocation_pct']:.1f}% of ${account_size:,.0f} account)."
        )
        bullets.append(f"Risk per share: ${pos_sizing['risk_per_share']:.2f} ({pos_sizing.get('stop_distance_pct', 0):.2f}%)")
        bullets.append(f"Max planned loss: ${pos_sizing['max_planned_loss_usd']:.2f}")
        if pos_sizing["capped_by_account"]:
            bullets.append("Note: capped by available account equity.")

    # 3. Backtest intent
    if "backtest" in low or "5 year" in low or "five year" in low or "historical" in low or "similar setup" in low:
        tools_called.append("run_quick_backtest")
        backtest_summary = run_quick_backtest(tkr, years=5, start_capital=account_size)
        if "error" in backtest_summary:
            reply_parts.append(backtest_summary["error"])
        else:
            reply_parts.append(
                f"5-year zero-lookahead backtest on **{tkr}** ({backtest_summary['strategy']}): "
                f"**{backtest_summary['total_trades']} trades**, **{backtest_summary['win_rate_pct']}% win rate**, "
                f"profit factor **{backtest_summary['profit_factor']}**, max drawdown **{backtest_summary['max_drawdown_pct']}%**, "
                f"total return **{backtest_summary['total_return_pct']:+.2f}%**."
            )
            bullets.append(f"Period: {backtest_summary['sample_period']}")
            bullets.append(f"Assumptions: {backtest_summary['execution_assumptions']}")

    # 4. Support / Resistance & Draw Level intent
    if "support" in low or "resistance" in low or "level" in low:
        tools_called.append("draw_chart_level")
        if "support" in low and st.get("major_support"):
            lvl = float(st["major_support"])
            chart_actions.append({"type": "draw_level", "price": lvl, "label": "Sup", "color": "#0ECB81"})
            reply_parts.append(
                f"Strongest **support** for **{tkr}** is **${lvl:.2f}** (immediate support: **${st['immediate_support']:.2f}**)."
            )
        if "resistance" in low and st.get("immediate_resistance"):
            lvl = float(st["immediate_resistance"])
            chart_actions.append({"type": "draw_level", "price": lvl, "label": "Res", "color": "#F6465D"})
            reply_parts.append(
                f"Immediate **resistance** is **${lvl:.2f}** (major resistance: **${st['major_resistance']:.2f}**)."
            )
        chart_actions.append({"type": "enable_auto", "key": "srLines", "value": True})

    # 5. Trendline intent
    if "trendline" in low or "trend line" in low or "channel" in low:
        tools_called.append("draw_chart_zone")
        chart_actions.append({"type": "enable_auto", "key": "trendlines", "value": True})
        reply_parts.append(f"Enabled **Auto Trendlines (`Res TL` / `Sup TL`)** on **{tkr} ({tf})** anchored to confirmed swing pivots.")

    # 6. Breakout / Trade setup intent
    if "breakout" in low or "setup" in low or "trade plan" in low or "entry" in low or "stop" in low or "target" in low:
        tools_called.append("create_trade_plan")
        chart_actions.append({"type": "toggle_trade_plan", "value": True})
        reply_parts.append(
            f"**{tp['setup_name']}** ({tp['status_label']}): Entry zone **${tp['entry_zone']['low']:.2f}–${tp['entry_zone']['high']:.2f}**, "
            f"Stop **${tp['stop_loss']:.2f}**, TP1 **${tp['take_profit_1']:.2f}**, TP2 **${tp['take_profit_2']:.2f}** "
            f"(R:R **{tp['rr_ratios']['tp2']}x**)."
        )
        bullets.append(f"Confirmation: {tp['entry_confirmation']}")
        bullets.append(f"Invalidation: {tp['invalidation']}")

    # 7. Reversal confirmation / Why bullish or bearish
    if "why" in low or "bearish" in low or "bullish" in low or "reversal" in low or "confirm" in low or not reply_parts:
        tools_called.append("detect_patterns")
        tech = report["modules"]["technical"]
        lead = report["modules"]["lead"]
        reply_parts.append(
            f"**{tkr} ({tf})** is currently **{sc['directional_bias']}** — structure **{st['structure_regime']}**, "
            f"Setup Score **{sc['total_score']}/100** (heuristic, not a win probability). Action: **{tp['ai_action']}**."
        )
        bullets.append(tech["summary"])
        bullets.append(f"Bullish reversal trigger: close above **${st['immediate_resistance']:.2f}** with RVOL >= 1.2x.")
        bullets.append(f"Bearish breakdown trigger: close below **${st['immediate_support']:.2f}**.")
        for c in lead.get("conflicts", [])[:2]:
            bullets.append(f"Conflict: {c}")

    # 8. Fundamentals / News
    if "fundamental" in low or "earnings" in low or "valuation" in low or "p/e" in low or "revenue" in low:
        tools_called.append("get_company_financials")
        fm = report["modules"]["fundamental"]
        bullets.append(fm["summary"])
    if "news" in low or "catalyst" in low:
        tools_called.append("get_news")
        cm = report["modules"]["catalyst"]
        bullets.append(cm["summary"])

    return _clean_json({
        "ticker": tkr,
        "timeframe": tf,
        "reply": "\n\n".join(reply_parts),
        "bullets": bullets,
        "tools_called": list(dict.fromkeys(tools_called)),
        "chart_actions": chart_actions,
        "created_alert": created_alert,
        "backtest_summary": backtest_summary,
        "position_sizing": pos_sizing,
    })
