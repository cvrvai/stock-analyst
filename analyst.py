"""Gemini Research CLI Interface for AI Stock Analyst (CPU-first, JSON stdout).

Allows Gemini (in manual Antigravity sessions or scheduled automations) to invoke
deterministic Python calculations and persist validated, immutable Gemini research
reports into `data/stock_analyst.db` without exposing localhost publicly.

Usage:
  python analyst.py scan [--prompt "..."] [--top 15]
  python analyst.py analyze INTC [--horizon swing|day|investing] [--timeframe 1D]
  python analyst.py premarket [--check-gate] [--run-scan]
  python analyst.py postmarket [--check-gate] [--run-eval]
  python analyst.py weekly [--check-gate]
  python analyst.py monthly [--check-gate]
  python analyst.py backtest INTC [--years 5]
  python analyst.py submit-research --file path/to/report.json | --stdin
  python analyst.py evaluate-research [--as-of YYYY-MM-DD]
  python analyst.py list-research [--type stock_research] [--ticker INTC] [--limit 20]
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

# Always enforce CPU-first execution before importing ML/data modules
os.environ["CUDA_VISIBLE_DEVICES"] = ""

PROJECT_ROOT = Path(__file__).resolve().parent
SKILL_SCRIPTS = PROJECT_ROOT / ".agents" / "skills" / "stock-analyst" / "scripts"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))


def _emit_json(obj: Any, exit_code: int = 0) -> None:
    sys.stdout.write(json.dumps(obj, indent=2, default=str) + "\n")
    sys.stdout.flush()
    if exit_code:
        sys.exit(exit_code)


def _cmd_scan(args: argparse.Namespace) -> None:
    from web.backend.ai_screener import run_ai_screener
    from web.backend.services import get_overview

    if args.prompt:
        res = run_ai_screener(args.prompt, refresh=args.refresh)
        rows = (res.get("rows") or [])[: args.top]
        _emit_json(
            {
                "command": "scan",
                "mode": "ai_screener_prompt",
                "prompt": args.prompt,
                "mapped": res.get("mapped"),
                "as_of": res.get("as_of"),
                "universe_scanned": res.get("universe_scanned"),
                "match_count": res.get("match_count"),
                "filters": res.get("filters"),
                "explanation": res.get("explanation"),
                "top_candidates": rows,
                "data_source": "yfinance (cached / delayed)",
            }
        )
        return

    ov = get_overview(refresh=args.refresh)
    mi = ov.get("market_intel") or {}
    _emit_json(
        {
            "command": "scan",
            "mode": "market_overview",
            "as_of": ov.get("data_as_of"),
            "market_regime": mi.get("regime_label"),
            "benchmarks": mi.get("benchmarks"),
            "sector_rotation": mi.get("sector_rotation"),
            "top_candidates": (ov.get("watchlist") or [])[: args.top],
            "data_source": "yfinance + FRED (free delayed data)",
        }
    )


def _cmd_analyze(args: argparse.Namespace) -> None:
    from web.backend.gemini_store import gemini_store
    from web.backend.services import get_stock_terminal_data
    from web.backend.trade_planner import build_v2_research_report

    tkr = args.ticker.strip().upper()
    horizon = args.horizon.lower().strip()
    tf = args.timeframe.upper().strip() if args.timeframe else None

    rep = build_v2_research_report(tkr, timeframe=tf, horizon=horizon)
    eff_tf = rep.get("timeframe") or ("1D" if horizon == "swing" else "1W" if horizon == "investing" else "15M")
    st = get_stock_terminal_data(rep["ticker"], timeframe=eff_tf, include_forecast=(eff_tf == "1D"), fast_forecast=True)

    fc = rep.get("final_conclusion") or {}
    gem = gemini_store.get_latest_gemini_for_ticker(
        rep["ticker"],
        current_quant_direction=fc.get("market_direction"),
        current_quant_conclusion=fc.get("label"),
        current_quant_reason=fc.get("explanation", ""),
    )

    ohlcv = st.get("ohlcv") or {}
    def _last(arr):
        if not arr:
            return None
        for v in reversed(arr):
            if v is not None:
                return v
        return None

    forecast_summary = None
    if st.get("forecast"):
        forecast_summary = {
            "selected_model": st["forecast"].get("selected_model"),
            "model_version_tag": st["forecast"].get("model_version_tag"),
            "confidence_label": st["forecast"].get("confidence_label"),
            "horizons": st["forecast"].get("horizon_summaries"),
            "limitations": st["forecast"].get("limitations"),
        }

    _emit_json(
        {
            "command": "analyze",
            "ticker": rep["ticker"],
            "company_name": rep.get("company_name"),
            "sector": rep.get("sector"),
            "horizon": rep.get("horizon"),
            "timeframe": eff_tf,
            "data_as_of": rep.get("data_as_of"),
            "data_freshness": rep.get("data_freshness"),
            "data_source": st.get("data_source", "yfinance"),
            "current_price": rep.get("current_price"),
            "chg_1d_pct": rep.get("chg_1d_pct"),
            "market_session": rep.get("market_session"),
            "session_levels": st.get("session_levels") or rep.get("session_levels"),
            "first_look_checklist": st.get("first_look_checklist") or rep.get("first_look_checklist"),
            "quant_final_conclusion": fc,
            "price_levels": rep.get("price_levels"),
            "mtf_alignment": rep.get("mtf_alignment"),
            "indicators_latest": {
                "ema_20": st.get("ema_info", {}).get("ema_20"),
                "ema_50": st.get("ema_info", {}).get("ema_50"),
                "ema_200": st.get("ema_info", {}).get("ema_200"),
                "ema_alignment": st.get("ema_info", {}).get("alignment"),
                "sma_20": st.get("sma_info", {}).get("sma_20"),
                "sma_50": st.get("sma_info", {}).get("sma_50"),
                "sma_200": st.get("sma_info", {}).get("sma_200"),
                "sma_alignment": st.get("sma_info", {}).get("sma_alignment"),
                "rsi_14": _last(ohlcv.get("rsi_14")),
                "macd": _last(ohlcv.get("macd")),
                "macd_signal": _last(ohlcv.get("macd_signal")),
                "macd_hist": _last(ohlcv.get("macd_hist")),
                "rvol_20": _last(ohlcv.get("rvol_20")),
                "vol_zscore_20": _last(ohlcv.get("vol_zscore_20")),
                "mfi_14": _last(ohlcv.get("mfi_14")),
                "bb_width": _last(ohlcv.get("bb_width")),
                "adx_14": _last(ohlcv.get("adx_14")),
                "atr_14": _last(ohlcv.get("atr_14")),
            },
            "volume_profile": st.get("volume_profile"),
            "market_structure": rep.get("structure"),
            "strategy_automation": st.get("strategy_automation") or rep.get("strategy_automation"),
            "setup_scoring": rep.get("setup_scoring"),
            "trade_plan": rep.get("trade_plan"),
            "fundamentals": st.get("fundamentals"),
            "news": st.get("news"),
            "forecast": forecast_summary,
            "historical_similar_setups": rep.get("historical_similar_setups"),
            "limitations": rep.get("limitations"),
            "existing_gemini_research": gem,
        }
    )


def _cmd_premarket(args: argparse.Namespace) -> None:
    from automation_gate import evaluate_gate
    from storage import PredictionRepository
    from web.backend.gemini_store import gemini_store
    from web.backend.services import get_overview

    repo = PredictionRepository()
    gate = evaluate_gate("pre_market", repo=repo if args.check_gate else None)
    if args.check_gate and not gate["should_run"]:
        _emit_json({"command": "premarket", "status": "skipped", "gate": gate})
        return

    scan_result = None
    if args.run_scan and gate["should_run"]:
        from cli import _execute_scan
        scan_result = _execute_scan(universe=args.universe, report="daily", max_tickers=None, fast_forecast=True)

    ov = get_overview(refresh=False)
    mi = ov.get("market_intel") or {}
    gem_perf = gemini_store.get_performance_summary()
    _emit_json(
        {
            "command": "premarket",
            "status": "ready",
            "gate": gate,
            "scan_executed": scan_result,
            "as_of": ov.get("data_as_of"),
            "market_regime": mi.get("regime_label"),
            "benchmarks": mi.get("benchmarks"),
            "macro_snapshot": mi.get("macro_snapshot"),
            "sector_rotation": mi.get("sector_rotation"),
            "top_watchlist": (ov.get("watchlist") or [])[:10],
            "gemini_pending_evals": gem_perf["gemini_overall"]["pending"],
            "data_source": "yfinance + SEC EDGAR + FRED (free delayed data)",
        }
    )


def _cmd_postmarket(args: argparse.Namespace) -> None:
    from automation_gate import evaluate_gate
    from evaluation import compute_segregated_performance, evaluate_pending_predictions
    from market_data import YFinanceMarketDataProvider
    from storage import PredictionRepository
    from web.backend.gemini_store import gemini_store
    from web.backend.services import get_overview

    repo = PredictionRepository()
    gate = evaluate_gate("post_market", repo=repo if args.check_gate else None)
    if args.check_gate and not gate["should_run"]:
        _emit_json({"command": "postmarket", "status": "skipped", "gate": gate})
        return

    eval_quant = None
    eval_gem = None
    if args.run_eval:
        eval_quant = evaluate_pending_predictions(repo, YFinanceMarketDataProvider(), generate_charts=True)
        eval_gem = gemini_store.evaluate_gemini_research()

    ov = get_overview(refresh=False)
    mi = ov.get("market_intel") or {}
    seg = compute_segregated_performance(repo)
    gem_perf = gemini_store.get_performance_summary()
    _emit_json(
        {
            "command": "postmarket",
            "status": "ready",
            "gate": gate,
            "early_close": gate.get("early_close", False),
            "quant_evaluation_run": eval_quant,
            "gemini_evaluation_run": eval_gem,
            "as_of": ov.get("data_as_of"),
            "market_regime": mi.get("regime_label"),
            "sector_rotation": mi.get("sector_rotation"),
            "watchlist": (ov.get("watchlist") or [])[:10],
            "quant_performance_segregated": seg,
            "gemini_performance": gem_perf,
            "data_source": "yfinance + SEC EDGAR + FRED (free delayed data)",
        }
    )


def _cmd_weekly(args: argparse.Namespace) -> None:
    from automation_gate import evaluate_gate
    from evaluation import compute_segregated_performance
    from storage import PredictionRepository
    from web.backend.gemini_store import gemini_store
    from web.backend.services import get_overview

    repo = PredictionRepository()
    gate = evaluate_gate("weekly", repo=repo if args.check_gate else None)
    if args.check_gate and not gate["should_run"]:
        _emit_json({"command": "weekly", "status": "skipped", "gate": gate})
        return

    ov = get_overview(refresh=False)
    mi = ov.get("market_intel") or {}
    seg = compute_segregated_performance(repo)
    _emit_json(
        {
            "command": "weekly",
            "status": "ready",
            "gate": gate,
            "as_of": ov.get("data_as_of"),
            "market_regime": mi.get("regime_label"),
            "benchmarks": mi.get("benchmarks"),
            "sector_rotation": mi.get("sector_rotation"),
            "watchlist_candidates": (ov.get("watchlist") or [])[:10],
            "quant_performance_segregated": seg,
            "gemini_performance": gemini_store.get_performance_summary(),
            "data_source": "yfinance + FRED (free delayed data)",
        }
    )


def _cmd_monthly(args: argparse.Namespace) -> None:
    from automation_gate import evaluate_gate
    from evaluation import compute_performance_summary, compute_segregated_performance, generate_governance_recommendations
    from storage import PredictionRepository
    from web.backend.gemini_store import gemini_store

    repo = PredictionRepository()
    gate = evaluate_gate("monthly", repo=repo if args.check_gate else None)
    if args.check_gate and not gate["should_run"]:
        _emit_json({"command": "monthly", "status": "skipped", "gate": gate})
        return

    perf = compute_performance_summary(repo, include_replay=True)
    seg = compute_segregated_performance(repo)
    recs = generate_governance_recommendations(perf)
    _emit_json(
        {
            "command": "monthly",
            "status": "ready",
            "gate": gate,
            "quant_performance_summary": perf,
            "quant_performance_segregated": seg,
            "quant_governance_recommendations": recs,
            "gemini_vs_quant_performance": gemini_store.get_performance_summary(),
            "note": "Read-only governance briefing. Production models/weights are never modified automatically.",
        }
    )


def _cmd_backtest(args: argparse.Namespace) -> None:
    from web.backend.copilot import run_quick_backtest
    from web.backend.trade_planner import build_v2_research_report

    tkr = args.ticker.strip().upper()
    bt = run_quick_backtest(tkr, years=args.years)
    rep = build_v2_research_report(tkr, horizon="swing")
    _emit_json(
        {
            "command": "backtest",
            "ticker": rep["ticker"],
            "years": args.years,
            "backtest": bt,
            "historical_similar_setups": rep.get("historical_similar_setups"),
            "limitations": [
                "Single-ticker historical simulation does not guarantee future returns.",
                "Commission/slippage assumptions are simplified; verify against walk-forward portfolio backtest reports.",
            ],
        }
    )


def _cmd_submit_research(args: argparse.Namespace) -> None:
    from web.backend.gemini_store import gemini_store

    if args.stdin:
        raw = sys.stdin.read()
    elif args.file:
        raw = Path(args.file).read_text(encoding="utf-8")
    else:
        _emit_json({"command": "submit-research", "ok": False, "error": "Provide --file <path> or --stdin"}, exit_code=2)
        return

    try:
        payload = json.loads(raw)
        res = gemini_store.submit_gemini_research(payload)
        rep = res["report"]
        _emit_json(
            {
                "command": "submit-research",
                "ok": True,
                "research_id": rep["research_id"],
                "report_type": rep["report_type"],
                "ticker": rep["ticker"],
                "market_direction": rep["market_direction"],
                "final_conclusion": rep["final_conclusion"],
                "agreement_status": rep["agreement_status"],
                "disagreement_reason": rep["disagreement_reason"],
                "content_hash": rep["content_hash"],
                "evaluations_created": res["evaluations_created"],
            }
        )
    except Exception as exc:
        _emit_json({"command": "submit-research", "ok": False, "error": str(exc)}, exit_code=1)


def _cmd_evaluate_research(args: argparse.Namespace) -> None:
    from web.backend.gemini_store import gemini_store

    cutoff = date.fromisoformat(args.as_of) if args.as_of else None
    ev = gemini_store.evaluate_gemini_research(as_of_date=cutoff)
    perf = gemini_store.get_performance_summary()
    _emit_json({"command": "evaluate-research", "evaluation": ev, "performance": perf})


def _cmd_list_research(args: argparse.Namespace) -> None:
    from web.backend.gemini_store import gemini_store

    rows = gemini_store.list_gemini_research(
        report_type=args.type,
        ticker=args.ticker,
        origin=args.origin,
        direction=args.direction,
        limit=args.limit,
    )
    _emit_json(
        {
            "command": "list-research",
            "count": len(rows),
            "counts_by_type": gemini_store.counts_by_type(),
            "reports": rows,
        }
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Gemini Research CLI for AI Stock Analyst")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Run AI Screener or market overview scan")
    p_scan.add_argument("--prompt", default=None, help="Natural language screener prompt")
    p_scan.add_argument("--top", type=int, default=15, help="Max candidates to return")
    p_scan.add_argument("--refresh", action="store_true", help="Force data refresh")
    p_scan.set_defaults(func=_cmd_scan)

    p_an = sub.add_parser("analyze", help="Return full verified research dossier for a stock")
    p_an.add_argument("ticker", help="Ticker symbol (e.g. INTC, AAPL)")
    p_an.add_argument("--horizon", default="swing", choices=["day", "swing", "investing"])
    p_an.add_argument("--timeframe", default=None, help="Optional timeframe override (e.g. 4H, 1D, 1W)")
    p_an.set_defaults(func=_cmd_analyze)

    p_pre = sub.add_parser("premarket", help="Pre-market briefing context & gate check")
    p_pre.add_argument("--check-gate", action="store_true")
    p_pre.add_argument("--run-scan", action="store_true")
    p_pre.add_argument("--universe", default="core_multi_sector")
    p_pre.set_defaults(func=_cmd_premarket)

    p_post = sub.add_parser("postmarket", help="Post-market review context & evaluation")
    p_post.add_argument("--check-gate", action="store_true")
    p_post.add_argument("--run-eval", action="store_true")
    p_post.set_defaults(func=_cmd_postmarket)

    p_wk = sub.add_parser("weekly", help="Weekly market outlook dossier")
    p_wk.add_argument("--check-gate", action="store_true")
    p_wk.set_defaults(func=_cmd_weekly)

    p_mo = sub.add_parser("monthly", help="Monthly model & Gemini evaluation dossier")
    p_mo.add_argument("--check-gate", action="store_true")
    p_mo.set_defaults(func=_cmd_monthly)

    p_bt = sub.add_parser("backtest", help="Run zero-lookahead backtest for a ticker")
    p_bt.add_argument("ticker")
    p_bt.add_argument("--years", type=int, default=5)
    p_bt.set_defaults(func=_cmd_backtest)

    p_sub = sub.add_parser("submit-research", help="Validate & immutably store genuine Gemini research JSON")
    g = p_sub.add_mutually_exclusive_group(required=True)
    g.add_argument("--file", help="Path to Gemini research JSON file")
    g.add_argument("--stdin", action="store_true", help="Read JSON from stdin")
    p_sub.set_defaults(func=_cmd_submit_research)

    p_ev = sub.add_parser("evaluate-research", help="Evaluate matured 1D/5D/10D/20D Gemini research records")
    p_ev.add_argument("--as-of", default=None, help="Override cutoff date YYYY-MM-DD")
    p_ev.set_defaults(func=_cmd_evaluate_research)

    p_ls = sub.add_parser("list-research", help="List persisted Gemini research reports")
    p_ls.add_argument("--type", default=None)
    p_ls.add_argument("--ticker", default=None)
    p_ls.add_argument("--origin", default=None)
    p_ls.add_argument("--direction", default=None)
    p_ls.add_argument("--limit", type=int, default=20)
    p_ls.set_defaults(func=_cmd_list_research)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    real_stdout = sys.stdout
    try:
        # Redirect any stray Rich/print output from imported skill modules to stderr so stdout stays pure JSON
        with contextlib.redirect_stdout(sys.stderr):
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                pass
        # Call handler while sending internal prints to stderr, restore real_stdout inside _emit_json
        orig_emit = globals()["_emit_json"]

        def _clean_emit(obj: Any, exit_code: int = 0) -> None:
            real_stdout.write(json.dumps(obj, indent=2, default=str) + "\n")
            real_stdout.flush()
            if exit_code:
                sys.exit(exit_code)

        globals()["_emit_json"] = _clean_emit
        with contextlib.redirect_stdout(sys.stderr):
            args.func(args)
        globals()["_emit_json"] = orig_emit
    except SystemExit:
        raise
    except Exception as exc:
        real_stdout.write(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}) + "\n")
        real_stdout.flush()
        sys.exit(1)


if __name__ == "__main__":
    main()
