"""Unified Typer CLI entry point for the AI Stock Analyst skill and automations."""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import typer
from rich.console import Console
from rich.table import Table

# Ensure sibling scripts are importable regardless of working directory
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from automation_gate import check_output_freshness, evaluate_gate
from backtest import run_forecast_model_benchmark, run_walk_forward_backtest
from charts import generate_stock_forecast_chart
from common import (
    DASHBOARD_DIR,
    ensure_runtime_dirs,
    get_logger,
    get_screening_config,
    latest_closed_trading_session,
)
from dashboard import build_prediction_dashboard
from evaluation import (
    compute_performance_summary,
    compute_segregated_performance,
    evaluate_pending_predictions,
    generate_governance_recommendations,
)
from verify_remote import run_remote_verification
from forecasting import generate_multi_horizon_forecast
from fundamentals import analyze_fundamentals, apply_sector_peer_comparison
from indicators import (
    analyze_ema_conditions,
    analyze_multi_timeframe,
    compute_all_indicators,
    detect_patterns,
)
from market_data import (
    DataUnavailableError,
    FredMacroProvider,
    SECEdgarProvider,
    YFinanceMarketDataProvider,
    resolve_universe,
)
from market_intelligence import collect_market_intelligence
from reporting import (
    render_daily_report,
    render_monthly_report,
    render_stock_report,
    render_weekly_report,
)
from screener import rank_watchlist, score_stock
from storage import PredictionRepository

app = typer.Typer(name="stock-analyst", help="AI Stock Analyst CLI — Quantitative Research & Immutable Prediction Registry")
console = Console()
logger = get_logger("stock_analyst.cli")


def _persist_forecast_bundle(
    repo: PredictionRepository,
    run_id: str | None,
    ticker: str,
    company_name: str,
    sector: str,
    market_regime: str,
    data_freshness: str,
    data_source: str,
    input_data_hash: str,
    scored: dict,
    forecast,
    chart_paths: dict[str, str],
    model_version_id: int,
    strategy_version_id: int,
    is_replay: bool = False,
    prediction_origin: str | None = None,
) -> list[str]:
    """Persist immutable prediction rows for all 4 horizons (1, 5, 10, 20D)."""
    eff_origin = prediction_origin or ("historical_replay" if is_replay else "live_forward")
    created_ids: list[str] = []
    for h, fh in forecast.horizon_summaries.items():
        pts = [pt for pt in forecast.price_points if pt["step_day"] <= h]
        inds = [ip for ip in forecast.indicator_points if ip["step_day"] <= h]
        pid = repo.create_prediction_bundle(
            prediction_data={
                "run_id": run_id,
                "ticker": ticker,
                "company_name": company_name,
                "sector": sector,
                "data_as_of": forecast.data_as_of,
                "data_freshness": data_freshness,
                "market_data_source": data_source,
                "market_regime": market_regime,
                "current_price": forecast.current_price,
                "horizon_days": h,
                "expiration_date": fh["expiration_date"],
                "predicted_price": fh["predicted_price"],
                "predicted_price_low": fh["predicted_low"],
                "predicted_price_high": fh["predicted_high"],
                "bullish_price": fh["bullish_price"],
                "bearish_price": fh["bearish_price"],
                "predicted_direction": fh["predicted_direction"],
                "predicted_ema_20": fh["predicted_ema_20"],
                "predicted_ema_50": fh["predicted_ema_50"],
                "predicted_ema_200": fh["predicted_ema_200"],
                "predicted_sma_20": fh.get("predicted_sma_20"),
                "predicted_sma_50": fh.get("predicted_sma_50"),
                "predicted_sma_200": fh.get("predicted_sma_200"),
                "predicted_rsi": fh["predicted_rsi"],
                "predicted_macd": fh["predicted_macd"],
                "predicted_macd_signal": fh["predicted_macd_signal"],
                "breakout_score": scored.get("breakout_score"),
                "breakout_probability": scored.get("breakout_probability"),
                "breakout_level": scored.get("breakout_level"),
                "entry_zone_low": scored.get("entry_zone_low"),
                "entry_zone_high": scored.get("entry_zone_high"),
                "target_zone_low": scored.get("target_zone_low"),
                "target_zone_high": scored.get("target_zone_high"),
                "invalidation_level": scored.get("invalidation_level"),
                "uncertainty_pct": fh["uncertainty_pct"],
                "baseline_unchanged_price": fh["baseline_unchanged_price"],
                "baseline_trend_price": fh["baseline_trend_price"],
                "reasons": {
                    "selected_model": fh.get("selected_model", forecast.selected_model),
                    "confidence": forecast.confidence_label,
                    "supporting": scored.get("supporting_conditions", []),
                    "contradicting": scored.get("contradicting_conditions", []),
                },
                "model_version_id": model_version_id,
                "strategy_version_id": strategy_version_id,
                "original_chart_html_path": chart_paths.get("html_path"),
                "original_chart_png_path": chart_paths.get("png_path"),
                "input_data_hash": input_data_hash,
                "prediction_origin": eff_origin,
                "selected_model": fh.get("selected_model", forecast.selected_model),
                "setup_category": scored.get("setup_category", "early_watchlist_candidate"),
                "is_replay": (eff_origin == "historical_replay"),
            },
            price_points=pts,
            indicator_points=inds,
        )
        created_ids.append(pid)
    return created_ids


@app.command("init-db")
def init_db() -> None:
    """Initialize persistent database, immutability triggers, and default v1.0.0 versions."""
    ensure_runtime_dirs()
    repo = PredictionRepository()
    mv, sv = repo.seed_defaults()
    console.print(f"[green]Database initialized.[/green] Path: {repo.sqlite_path or 'Remote DB'}")
    console.print(f"Production Model: [bold]{mv.version_tag}[/bold] | Strategy: [bold]{sv.version_tag}[/bold]")


@app.command("gate")
def gate_cmd(
    job: str = typer.Option(..., "--job", help="pre_market | post_market | weekly | monthly"),
    target_date: Optional[str] = typer.Option(None, "--date", help="ISO date override (YYYY-MM-DD)"),
    check_db: bool = typer.Option(False, "--check-db", help="Also check duplicate-run lock in SQLite"),
    freshness: bool = typer.Option(False, "--check-freshness", help="Print output freshness report"),
) -> None:
    """Check XNYS calendar, holidays, early closes, first-Sunday rule, and idempotency."""
    if freshness:
        console.print(json.dumps(check_output_freshness(), indent=2))
        return
    repo = PredictionRepository() if check_db else None
    res = evaluate_gate(job_type=job, target_date=target_date, repo=repo)
    console.print(json.dumps(res, indent=2))


@app.command("analyze")
def analyze_cmd(
    ticker: str = typer.Argument(..., help="US stock ticker symbol, e.g. AAPL"),
    include_chronos: bool = typer.Option(False, "--chronos", help="Include optional Chronos-Bolt benchmark"),
    persist: bool = typer.Option(True, "--persist/--no-persist", help="Save immutable predictions to DB"),
    end_date: Optional[str] = typer.Option(None, "--as-of", help="Point-in-time cutoff date YYYY-MM-DD (marks replay)"),
    show_sma: bool = typer.Option(False, "--show-sma", help="Display SMA 20/50/200 overlays in exported PNG chart"),
) -> None:
    """Deep single-stock analysis (1H/4H/1D/1W, fundamentals, forecast, chart, report)."""
    tkr = ticker.upper().strip()
    cutoff = date.fromisoformat(end_date) if end_date else None
    is_replay = cutoff is not None

    md = YFinanceMarketDataProvider()
    sec = SECEdgarProvider()
    macro = FredMacroProvider()
    repo = PredictionRepository()
    mv, sv = repo.get_production_versions()

    pkt_1d = md.get_ohlcv(tkr, timeframe="1D", period="3y", end_date=cutoff)
    frames = {"1D": pkt_1d.df}
    lims = {"1D": pkt_1d.limitations}
    if not is_replay:
        for tf, per in (("1W", "5y"), ("1H", "730d"), ("4H", "730d")):
            try:
                p = md.get_ohlcv(tkr, timeframe=tf, period=per)
                frames[tf] = p.df
                lims[tf] = p.limitations
            except Exception:
                pass

    ind_df = compute_all_indicators(pkt_1d.df)
    ema_info = analyze_ema_conditions(ind_df)
    patterns = detect_patterns(ind_df)
    mtf = analyze_multi_timeframe(frames, limitations=lims)

    info = md.get_ticker_info(tkr) if not is_replay else {"symbol": tkr, "longName": tkr}
    sec_facts = sec.get_sec_facts(tkr) if not is_replay else None
    news = md.get_news(tkr, limit=6) if not is_replay else []
    fund = analyze_fundamentals(tkr, info.get("sector", "Unknown"), info, sec_facts=sec_facts, ref_date=pkt_1d.data_as_of)
    apply_sector_peer_comparison([fund])

    intel = collect_market_intelligence(md, macro) if not is_replay else {"regime_label": "Historical Replay", "sector_score_map": {}}
    sec_score = intel.get("sector_score_map", {}).get(fund["sector"], 50.0)

    scored = score_stock(
        ticker=tkr, ind_df=ind_df, ema_info=ema_info, patterns=patterns, fund=fund,
        sector_score=sec_score, news=news, mtf=mtf, market_regime=intel["regime_label"],
    )
    forecast = generate_multi_horizon_forecast(
        tkr, pkt_1d.df, include_chronos=include_chronos, fast_mode=False, model_version_tag=mv.version_tag
    )
    chart_paths = generate_stock_forecast_chart(
        ticker=tkr,
        ind_df=ind_df,
        price_points=forecast.price_points,
        indicator_points=forecast.indicator_points,
        levels={
            "resistance": patterns.get("nearest_resistance"),
            "support": patterns.get("nearest_support"),
            "invalidation": scored["invalidation_level"],
            "entry_low": scored["entry_zone_low"],
            "entry_high": scored["entry_zone_high"],
            "target_low": scored["target_zone_low"],
            "target_high": scored["target_zone_high"],
        },
        output_stem=f"{tkr}_{pkt_1d.data_as_of.strftime('%Y%m%d')}_{'replay' if is_replay else ('preview_sma' if (not persist and show_sma) else ('preview' if not persist else 'forecast'))}",
        show_sma_in_png=show_sma,
    )

    rep_paths = render_stock_report(
        context={
            "scored": scored,
            "fund": fund,
            "mtf": mtf,
            "forecast": forecast,
            "news": news,
            "data_as_of": pkt_1d.data_as_of.isoformat(),
            "data_source": pkt_1d.source,
            "data_freshness": pkt_1d.freshness,
            "market_regime": intel["regime_label"],
            "chart_html_path": chart_paths["html_path"],
            "chart_png_path": chart_paths["png_path"],
        },
        ticker=tkr,
        report_date=pkt_1d.data_as_of,
        repo=repo,
    )

    if persist:
        ids = _persist_forecast_bundle(
            repo, None, tkr, fund["company_name"], fund["sector"], intel["regime_label"],
            pkt_1d.freshness, pkt_1d.source, pkt_1d.data_hash, scored, forecast, chart_paths,
            mv.id, sv.id, is_replay=is_replay,
        )
        console.print(f"[green]Persisted {len(ids)} immutable predictions (replay={is_replay}).[/green]")

    console.print(f"[bold]{tkr}[/bold] Score: {scored['breakout_score']}/100 | Model: {forecast.model_version_tag}")
    console.print(f"Report: {rep_paths['markdown_path']}")
    console.print(f"Chart HTML: {chart_paths['html_path']} | PNG: {chart_paths['png_path']}")


@app.command("forecast")
def forecast_cmd(
    ticker: str = typer.Argument(..., help="Ticker symbol"),
    include_chronos: bool = typer.Option(False, "--chronos", help="Include optional Chronos-Bolt"),
) -> None:
    """Run multi-horizon (1/5/10/20D) forecast benchmark & print derived indicators."""
    md = YFinanceMarketDataProvider()
    pkt = md.get_ohlcv(ticker.upper(), timeframe="1D", period="3y")
    fc = generate_multi_horizon_forecast(ticker.upper(), pkt.df, include_chronos=include_chronos)
    console.print(f"[bold]{fc.ticker}[/bold] Selected: {fc.selected_model} | Confidence: {fc.confidence_label}")
    tbl = Table(title=f"{fc.ticker} Multi-Horizon Forecast (As Of {fc.data_as_of})")
    for col in ("Horizon", "Exp Date", "Neutral", "80% Band", "Dir", "Proj EMA20", "Proj RSI", "Proj MACD"):
        tbl.add_column(col)
    for h in (1, 5, 10, 20):
        s = fc.horizon_summaries[h]
        tbl.add_row(
            f"{h}D", str(s["expiration_date"]), f"${s['predicted_price']:.2f}",
            f"${s['predicted_low']:.2f}-${s['predicted_high']:.2f}", s["predicted_direction"],
            f"${s['predicted_ema_20']:.2f}", f"{s['predicted_rsi']}", f"{s['predicted_macd']}",
        )
    console.print(tbl)


def _execute_scan(
    universe: str = "core_multi_sector",
    report: str = "daily",
    max_tickers: Optional[int] = None,
    fast_forecast: bool = True,
    include_chronos: bool = False,
    existing_run_id: str | None = None,
) -> dict[str, Any]:
    """Execute multi-sector scan, persist immutable predictions, and optionally render daily report."""
    ensure_runtime_dirs()
    md = YFinanceMarketDataProvider()
    sec = SECEdgarProvider()
    macro = FredMacroProvider()
    repo = PredictionRepository()
    mv, sv = repo.get_production_versions()

    today_session = latest_closed_trading_session()
    owns_lock = existing_run_id is None
    run_id = existing_run_id
    if owns_lock:
        run = repo.acquire_run_lock(
            job_type="manual_scan",
            run_date=today_session,
            idempotency_key=f"scan:{universe}:{today_session.isoformat()}:{int(__import__('time').time())}",
            data_freshness="end-of-day",
        )
        run_id = run.run_id if run else None

    console.print("[cyan]Collecting market intelligence (benchmarks, FRED macro, 15 sector ETFs)...[/cyan]")
    intel = collect_market_intelligence(md, macro)
    console.print(f"Market Regime: [bold]{intel['regime_label']}[/bold]")

    entries = resolve_universe(universe)
    if max_tickers:
        entries = entries[:max_tickers]
    console.print(f"[cyan]Scanning {len(entries)} stocks from universe '{universe}'...[/cyan]")

    raw_items: list[dict] = []
    funds_all: list[dict] = []
    for idx, item in enumerate(entries, start=1):
        tkr = item["ticker"]
        sec_name = item["sector"]
        try:
            pkt = md.get_ohlcv(tkr, timeframe="1D", period="3y")
            ind_df = compute_all_indicators(pkt.df)
            if len(ind_df) < 200:
                continue
            ema_info = analyze_ema_conditions(ind_df)
            pats = detect_patterns(ind_df)
            info = md.get_ticker_info(tkr)
            fund = analyze_fundamentals(tkr, sec_name, info, ref_date=pkt.data_as_of)
            news = md.get_news(tkr, limit=5)
            raw_items.append(
                {
                    "ticker": tkr,
                    "sector": fund["sector"],
                    "pkt": pkt,
                    "ind_df": ind_df,
                    "ema_info": ema_info,
                    "patterns": pats,
                    "fund": fund,
                    "news": news,
                }
            )
            funds_all.append(fund)
            if idx % 10 == 0 or idx == len(entries):
                console.print(f"  Fetched {idx}/{len(entries)}...")
        except Exception as exc:
            logger.warning("Skipping %s: %s", tkr, exc)

    apply_sector_peer_comparison(funds_all)
    cfg = get_screening_config()
    scored_list: list[dict] = []
    item_map: dict[str, dict] = {}
    for entry in raw_items:
        tkr = entry["ticker"]
        sec_score = intel["sector_score_map"].get(entry["fund"]["sector"], 50.0)
        sc = score_stock(
            ticker=tkr,
            ind_df=entry["ind_df"],
            ema_info=entry["ema_info"],
            patterns=entry["patterns"],
            fund=entry["fund"],
            sector_score=sec_score,
            news=entry["news"],
            mtf=None,
            market_regime=intel["regime_label"],
            cfg=cfg,
        )
        scored_list.append(sc)
        item_map[tkr] = entry

    watchlist, explanation = rank_watchlist(scored_list, cfg=cfg)
    console.print(f"[green]Selected {len(watchlist)} qualifying setups (scanned {len(scored_list)}).[/green]")

    newly_generated = 0
    for w in watchlist:
        tkr = w["ticker"]
        entry = item_map[tkr]
        pkt = entry["pkt"]
        # Fetch intraday MTF + SEC EDGAR for top qualifying setups only (rate-limit friendly)
        frames = {"1D": pkt.df}
        lims = {"1D": pkt.limitations}
        for tf, per in (("1W", "5y"), ("1H", "730d"), ("4H", "730d")):
            try:
                p = md.get_ohlcv(tkr, timeframe=tf, period=per)
                frames[tf] = p.df
                lims[tf] = p.limitations
            except Exception:
                pass
        mtf = analyze_multi_timeframe(frames, limitations=lims)
        sec_facts = sec.get_sec_facts(tkr)
        if sec_facts.get("_available"):
            entry["fund"]["sec_edgar_available"] = True
            entry["fund"]["data_sources"].append("sec_edgar")

        fc = generate_multi_horizon_forecast(
            tkr, pkt.df, include_chronos=include_chronos, fast_mode=fast_forecast, model_version_tag=mv.version_tag
        )
        h10 = fc.horizon_summaries[10]
        w["projected_rsi_10d"] = h10["predicted_rsi"]
        w["projected_rsi_range"] = f"{h10['bearish_rsi']}–{h10['bullish_rsi']}"
        w["selected_model"] = h10.get("selected_model", fc.selected_model)

        chart_paths = generate_stock_forecast_chart(
            ticker=tkr,
            ind_df=entry["ind_df"],
            price_points=fc.price_points,
            indicator_points=fc.indicator_points,
            levels={
                "resistance": entry["patterns"].get("nearest_resistance"),
                "support": entry["patterns"].get("nearest_support"),
                "invalidation": w["invalidation_level"],
                "entry_low": w["entry_zone_low"],
                "entry_high": w["entry_zone_high"],
                "target_low": w["target_zone_low"],
                "target_high": w["target_zone_high"],
            },
            output_stem=f"{tkr}_{pkt.data_as_of.strftime('%Y%m%d')}_forecast",
        )
        w["chart_html_path"] = chart_paths["html_path"]
        w["chart_png_path"] = chart_paths["png_path"]

        srep = render_stock_report(
            context={
                "scored": w,
                "fund": entry["fund"],
                "mtf": mtf,
                "forecast": fc,
                "news": entry["news"],
                "data_as_of": pkt.data_as_of.isoformat(),
                "data_source": pkt.source,
                "data_freshness": pkt.freshness,
                "market_regime": intel["regime_label"],
                "chart_html_path": chart_paths["html_path"],
                "chart_png_path": chart_paths["png_path"],
            },
            ticker=tkr,
            report_date=pkt.data_as_of,
            repo=repo,
            run_id=run_id,
        )
        w["stock_report_path"] = srep["markdown_path"]

        ids = _persist_forecast_bundle(
            repo, run_id, tkr, w["company_name"], w["sector"], intel["regime_label"],
            pkt.freshness, pkt.source, pkt.data_hash, w, fc, chart_paths,
            mv.id, sv.id, is_replay=False,
        )
        newly_generated += len(ids)

    dash_path = build_prediction_dashboard(repo)
    segregated = compute_segregated_performance(repo)
    eval_summary = segregated["historical_replay"]

    daily_report_path: str | None = None
    if report == "daily":
        rep_paths = render_daily_report(
            context={
                "report_date": today_session.isoformat(),
                "data_source": "yfinance + SEC EDGAR + FRED",
                "data_freshness": "end-of-day / delayed",
                "strategy_version": sv.version_tag,
                "model_version": mv.version_tag,
                "market_intel": intel,
                "watchlist": watchlist,
                "filter_explanation": explanation,
                "newly_generated_count": newly_generated,
                "eval_summary": eval_summary,
                "segregated": segregated,
                "dashboard_path": str(dash_path),
            },
            report_date=today_session,
            repo=repo,
            run_id=run_id,
        )
        daily_report_path = rep_paths["markdown_path"]
        console.print(f"[green]Daily report saved:[/green] {daily_report_path}")
        if rep_paths.get("pdf_path"):
            console.print(f"PDF report: {rep_paths['pdf_path']}")

    if owns_lock and run_id:
        repo.complete_run(
            run_id, status="completed",
            summary={"scanned": len(scored_list), "selected": len(watchlist), "predictions_created": newly_generated},
            market_regime=intel["regime_label"],
        )
    console.print(f"[green]Dashboard updated:[/green] {dash_path}")
    return {
        "scanned": len(scored_list),
        "selected": len(watchlist),
        "predictions_created": newly_generated,
        "market_regime": intel["regime_label"],
        "daily_report_path": daily_report_path,
        "dashboard_path": str(dash_path),
    }


@app.command("scan")
def scan_cmd(
    universe: str = typer.Option("core_multi_sector", "--universe", help="Universe key from universes.yaml"),
    report: str = typer.Option("daily", "--report", help="daily | none"),
    max_tickers: Optional[int] = typer.Option(None, "--max-tickers", help="Optional cap for faster smoke runs"),
    fast_forecast: bool = typer.Option(True, "--fast-forecast/--full-forecast"),
    include_chronos: bool = typer.Option(False, "--chronos"),
) -> None:
    """Scan multi-sector US universe, rank up to 10 setups, persist predictions, and build daily report."""
    _execute_scan(
        universe=universe,
        report=report,
        max_tickers=max_tickers,
        fast_forecast=fast_forecast,
        include_chronos=include_chronos,
        existing_run_id=None,
    )


@app.command("evaluate")
def evaluate_cmd(
    as_of: Optional[str] = typer.Option(None, "--as-of", help="Override evaluation cutoff date YYYY-MM-DD"),
    no_charts: bool = typer.Option(False, "--no-charts"),
) -> None:
    """Verify matured pending predictions against actual market closes and rebuild dashboard."""
    repo = PredictionRepository()
    md = YFinanceMarketDataProvider()
    cutoff = date.fromisoformat(as_of) if as_of else None
    res = evaluate_pending_predictions(repo, md, as_of_date=cutoff, generate_charts=not no_charts)
    console.print(json.dumps(res, indent=2))
    dash = build_prediction_dashboard(repo)
    console.print(f"[green]Dashboard rebuilt:[/green] {dash}")


@app.command("replay-seed")
def replay_seed_cmd(
    tickers: str = typer.Option("AAPL,XOM,AVGO,KO,JPM,CAT", "--tickers", help="Comma-separated tickers"),
    days_ago: int = typer.Option(30, "--days-ago", help="Trading days back for point-in-time replay"),
) -> None:
    """Create clearly-labeled point-in-time historical replay predictions (for testing Prediction vs Actual)."""
    from common import compute_trading_dates

    repo = PredictionRepository()
    md = YFinanceMarketDataProvider()
    mv, sv = repo.get_production_versions()
    tkr_list = [t.strip().upper() for t in tickers.split(",") if t.strip()]
    created = 0
    for tkr in tkr_list:
        try:
            full_pkt = md.get_ohlcv(tkr, timeframe="1D", period="3y")
            if len(full_pkt.df) <= days_ago + 220:
                continue
            cut_df = full_pkt.df.iloc[: -days_ago].copy()
            ind_df = compute_all_indicators(cut_df)
            ema_info = analyze_ema_conditions(ind_df)
            pats = detect_patterns(ind_df)
            info = md.get_ticker_info(tkr)
            fund = analyze_fundamentals(tkr, info.get("sector", "Unknown"), info, ref_date=pd.to_datetime(cut_df.index[-1]).date())
            sc = score_stock(tkr, ind_df, ema_info, pats, fund, 55.0, market_regime="Historical Replay")
            fc = generate_multi_horizon_forecast(tkr, cut_df, horizons=(5, 10), fast_mode=True, model_version_tag=mv.version_tag)
            chart_paths = generate_stock_forecast_chart(
                ticker=tkr, ind_df=ind_df, price_points=fc.price_points, indicator_points=fc.indicator_points,
                levels={"resistance": pats.get("nearest_resistance"), "support": pats.get("nearest_support"), "invalidation": sc["invalidation_level"]},
                output_stem=f"{tkr}_{fc.data_as_of.strftime('%Y%m%d')}_replay",
                subtitle="Point-in-Time Historical Replay | Dashed = Original Prediction",
            )
            ids = _persist_forecast_bundle(
                repo, None, tkr, fund["company_name"], fund["sector"], "Historical Replay",
                "end-of-day (replay)", "yfinance", full_pkt.data_hash, sc, fc, chart_paths,
                mv.id, sv.id, is_replay=True,
            )
            created += len(ids)
            console.print(f"  Seeded {len(ids)} replay predictions for {tkr} (as of {fc.data_as_of})")
        except Exception as exc:
            logger.warning("Replay seed failed for %s: %s", tkr, exc)
    console.print(f"[green]Seeded {created} immutable replay predictions. Run `cli.py evaluate` to verify against actuals.[/green]")


@app.command("backtest")
def backtest_cmd(
    universe: str = typer.Option("core_multi_sector", "--universe"),
    hold_days: int = typer.Option(10, "--hold-days"),
    max_tickers: Optional[int] = typer.Option(None, "--max-tickers"),
    benchmark_models: bool = typer.Option(False, "--benchmark-models", help="Run per-model x per-horizon CPU benchmark"),
    bench_tickers: int = typer.Option(15, "--bench-tickers", help="Stratified ticker count for model benchmark"),
) -> None:
    """Run strict walk-forward backtest comparing strategy vs benchmarks & baselines."""
    md = YFinanceMarketDataProvider()
    entries = resolve_universe(universe)
    if max_tickers:
        entries = entries[:max_tickers]
    price_map = {}
    for e in entries:
        tkr = e["ticker"]
        try:
            pkt = md.get_ohlcv(tkr, timeframe="1D", period="5y")
            price_map[tkr] = pkt.df
        except DataUnavailableError:
            pass
    spy_df = None
    try:
        spy_df = md.get_ohlcv("SPY", timeframe="1D", period="5y").df
    except Exception:
        pass
    res = run_walk_forward_backtest(price_map, spy_df=spy_df, universe_name=universe, hold_days=hold_days, save_report=True)
    console.print(f"[green]Backtest complete[/green] ({res.period_start} to {res.period_end}, {res.n_tickers} tickers)")
    console.print(json.dumps(res.strategy_metrics, indent=2))
    console.print("Report: reports/backtest/backtest_validation_report.md")
    if benchmark_models:
        # Stratified sample: 1 ticker per sector across the 15 sectors if available
        by_sec: dict[str, dict[str, pd.DataFrame]] = {}
        for e in entries:
            tkr = e["ticker"]
            sec = e["sector"]
            if tkr in price_map and sec not in by_sec:
                by_sec[sec] = {tkr: price_map[tkr]}
        panel = {}
        for d in by_sec.values():
            panel.update(d)
        if not panel:
            panel = dict(list(price_map.items())[:bench_tickers])
        else:
            panel = dict(list(panel.items())[:bench_tickers])
        console.print(f"[cyan]Benchmarking all 6 CPU models x 4 horizons on {len(panel)} stratified tickers...[/cyan]")
        bm = run_forecast_model_benchmark(panel, horizons=(1, 5, 10, 20), n_splits=5, save_report=True)
        console.print(json.dumps(bm["results"], indent=2))


@app.command("verify-remote")
def verify_remote_cmd() -> None:
    """Run 2-session isolated CPU-only remote compatibility & persistence audit."""
    res = run_remote_verification(save_report=True)
    console.print(json.dumps(res, indent=2))
    if not res.get("overall_passed"):
        raise typer.Exit(code=1)


@app.command("research-discover")
def research_discover_cmd(
    expanded_75: bool = typer.Option(True, "--expanded-75/--core-45", help="Use 75-stock 15-sector universe or 45-stock fallback"),
    persist: bool = typer.Option(True, "--persist/--no-persist", help="Persist top 10 live Engine B event predictions immutably"),
) -> None:
    """Run R1–R5 Pre-Breakout Pattern Discovery, Clustering, Calibration, SHAP & Sector Rotation suite."""
    from run_research_pipeline import run_research_discovery

    res = run_research_discovery(use_expanded_75=expanded_75, persist_live_events=persist)
    console.print(json.dumps(res, indent=2))


@app.command("dashboard")
def dashboard_cmd() -> None:
    """Rebuild the interactive HTML Prediction History & Performance Evaluation Dashboard."""
    repo = PredictionRepository()
    p = build_prediction_dashboard(repo)
    console.print(f"[green]Dashboard written to:[/green] {p}")


def _execute_periodic_report(period: str, repo: PredictionRepository, run_id: str | None = None) -> dict[str, Any]:
    """Generate Weekly Market Outlook or Monthly Model Evaluation report and rebuild dashboard."""
    md = YFinanceMarketDataProvider()
    macro = FredMacroProvider()
    today = latest_closed_trading_session()
    perf = compute_performance_summary(repo, include_replay=True)
    recs = generate_governance_recommendations(perf)
    market_regime = "N/A"

    p = period.lower().strip()
    if p == "weekly":
        intel = collect_market_intelligence(md, macro)
        market_regime = intel.get("regime_label", "unknown")
        paths = render_weekly_report(
            {
                "report_date": today.isoformat(),
                "data_source": "yfinance + FRED",
                "market_intel": intel,
                "eval_summary": perf,
                "governance_recs": recs,
            },
            report_date=today,
            repo=repo,
            run_id=run_id,
        )
    elif p == "monthly":
        paths = render_monthly_report(
            {
                "report_date": today.isoformat(),
                "eval_summary": perf,
                "governance_recs": recs,
            },
            report_date=today,
            repo=repo,
            run_id=run_id,
        )
    else:
        raise typer.BadParameter("period must be 'weekly' or 'monthly'")

    dash_path = build_prediction_dashboard(repo)
    return {
        "period": p,
        "report_date": today.isoformat(),
        "markdown_path": paths.get("markdown_path"),
        "html_path": paths.get("html_path"),
        "pdf_path": paths.get("pdf_path"),
        "dashboard_path": str(dash_path),
        "market_regime": market_regime,
    }


@app.command("report")
def report_cmd(
    period: str = typer.Argument(..., help="weekly | monthly"),
) -> None:
    """Generate Weekly Market Outlook or Monthly Model Evaluation & Governance Report."""
    repo = PredictionRepository()
    res = _execute_periodic_report(period, repo=repo, run_id=None)
    console.print(f"[green]{period.title()} report saved:[/green] {res['markdown_path']}")


@app.command("run-job")
def run_job_cmd(
    job: str = typer.Option(..., "--job", help="pre_market | post_market | weekly | monthly"),
    universe: str = typer.Option("core_multi_sector", "--universe"),
    target_date: Optional[str] = typer.Option(None, "--date", help="Optional ISO date override YYYY-MM-DD"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Evaluate gate only without locking or executing"),
) -> None:
    """Deterministic, idempotent entry point for scheduled Stock Analyst automations (CPU-first)."""
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    ensure_runtime_dirs()
    repo = PredictionRepository()
    repo.seed_defaults()

    gate = evaluate_gate(job_type=job, target_date=target_date, repo=repo)
    if dry_run:
        typer.echo(json.dumps({"status": "dry_run", "gate": gate}, indent=2))
        return
    if not gate["should_run"]:
        typer.echo(json.dumps({"status": "skipped", "gate": gate}, indent=2))
        return

    ref_d = date.fromisoformat(gate["date"])
    idem_key = gate["idempotency_key"]
    run = repo.acquire_run_lock(
        job_type=job,
        run_date=ref_d,
        idempotency_key=idem_key,
        data_freshness="end-of-day / delayed",
    )
    if run is None:
        typer.echo(json.dumps({"status": "skipped", "reason": f"Duplicate lock held for {idem_key}"}, indent=2))
        return

    try:
        eval_res = evaluate_pending_predictions(repo, YFinanceMarketDataProvider(), generate_charts=True)
        j = job.lower().strip()
        if j in ("pre_market", "post_market"):
            scan_res = _execute_scan(
                universe=universe,
                report="daily",
                max_tickers=None,
                fast_forecast=True,
                include_chronos=False,
                existing_run_id=run.run_id,
            )
            summary: dict[str, Any] = {"job_type": j, "gate": gate, "evaluation": eval_res, "scan": scan_res}
            market_regime = scan_res["market_regime"]
        else:
            rep_res = _execute_periodic_report(j, repo=repo, run_id=run.run_id)
            summary = {"job_type": j, "gate": gate, "evaluation": eval_res, "report": rep_res}
            market_regime = rep_res.get("market_regime", "N/A")

        repo.complete_run(run.run_id, status="completed", summary=summary, market_regime=market_regime)
        typer.echo(json.dumps({"status": "completed", "run_id": run.run_id, "summary": summary}, indent=2, default=str))
    except Exception as exc:
        repo.complete_run(run.run_id, status="failed", error_message=str(exc))
        logger.error("Scheduled job %s failed: %s", job, exc)
        raise typer.Exit(code=1)


if __name__ == "__main__":
    import pandas as pd  # noqa: F401
    app()
