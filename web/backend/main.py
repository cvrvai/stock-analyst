"""FastAPI server for the AI Stock Analyst Interactive Web Terminal."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .ai_screener import AI_SCREENER_TEMPLATES, run_ai_screener
from .copilot import handle_copilot_message
from .gemini_store import gemini_store
from .jobs import job_manager
from .trade_planner import build_v2_research_report, calculate_position_size
from .services import (
    PROJECT_ROOT,
    REPORTS_DIR,
    DataUnavailableError,
    get_automations_status,
    get_backtest_validation,
    get_health,
    get_overview,
    get_prediction_detail,
    get_predictions,
    get_research_summary,
    get_saved_workspace,
    get_stock_mtf_summary,
    get_stock_terminal_data,
    get_universe_tickers,
    render_report_html,
    run_evaluate_job,
    run_scan_job,
    run_stock_analyze_job,
    search_symbols,
    validate_ticker,
)
from .user_store import user_store

FRONTEND_DIST = PROJECT_ROOT / "web" / "frontend" / "dist"

app = FastAPI(
    title="AI Stock Analyst Terminal API",
    version="1.0.0",
    description="Interactive quantitative research API backed by immutable prediction storage.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)

if REPORTS_DIR.exists():
    app.mount("/reports", StaticFiles(directory=str(REPORTS_DIR)), name="reports")


class AnalyzeRequest(BaseModel):
    persist: bool = False
    show_sma_in_png: bool = False
    full_forecast: bool = False


class ScanRequest(BaseModel):
    universe: str = "core_multi_sector"


class AiScreenerRequest(BaseModel):
    prompt: str
    refresh: bool = False


class CopilotChatRequest(BaseModel):
    ticker: str
    timeframe: str = "1D"
    message: str
    risk_budget: float = 100.0
    account_size: float = 10000.0


class PositionSizeRequest(BaseModel):
    entry_price: float
    stop_price: float
    risk_budget_usd: float = 100.0
    account_size_usd: float = 10000.0


class CreateAlertRequest(BaseModel):
    ticker: str
    condition: str = "cross_above"
    target_price: float
    note: str = ""
    timeframe: str = "1D"
    confirmation_type: str = "price_cross"
    min_rvol: float | None = None


class GeminiResearchSubmitRequest(BaseModel):
    report_type: str
    ticker: str | None = None
    company_name: str = ""
    sector: str = ""
    horizon: str = "swing"
    market_data_as_of: str
    reference_price: float | None = None
    market_direction: str
    final_conclusion: str
    summary: str
    technical_outlook: str = ""
    fundamental_outlook: str = ""
    news_catalysts: str = ""
    main_opportunity: str = ""
    biggest_risk: str = ""
    what_would_change: str = ""
    supporting_evidence: list[str] = []
    opposing_evidence: list[str] = []
    key_support: float | None = None
    key_resistance: float | None = None
    target_price: float | None = None
    invalidation_price: float | None = None
    next_confirmation: str = ""
    main_risks: list[str] = []
    data_sources: list[Any]
    research_origin: str
    strategy_version: str = "v1.0.0"
    model_name: str = "gemini-antigravity"
    market_regime: str = "Unknown"
    quant_direction_at_time: str | None = None
    quant_conclusion_at_time: str | None = None
    quant_reason: str = ""
    disagreement_reason: str = ""


class SaveStockRequest(BaseModel):
    ticker: str
    company_name: str = ""
    sector: str = ""
    note: str = ""


class SaveSnapshotRequest(BaseModel):
    ticker: str
    company_name: str = ""
    price: float | None = None
    overall_verdict: str = ""
    tf_4h_verdict: str = ""
    tf_1d_verdict: str = ""
    tf_1w_verdict: str = ""
    note: str = ""
    payload: dict[str, Any] = {}


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    return get_health()


@app.get("/api/universe")
def api_universe() -> list[dict[str, str]]:
    return get_universe_tickers()


@app.get("/api/search")
def api_search(q: str = Query("")) -> list[dict[str, str]]:
    return search_symbols(q)


@app.get("/api/saved")
def api_saved() -> dict[str, Any]:
    return get_saved_workspace()


@app.post("/api/saved/stocks")
def api_save_stock(payload: SaveStockRequest) -> dict[str, Any]:
    try:
        tkr = validate_ticker(payload.ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return user_store.upsert_saved_stock(
        ticker=tkr,
        company_name=payload.company_name,
        sector=payload.sector,
        note=payload.note,
    )


@app.delete("/api/saved/stocks/{ticker}")
def api_delete_saved_stock(ticker: str) -> dict[str, Any]:
    ok = user_store.delete_saved_stock(ticker)
    return {"deleted": ok, "ticker": ticker.upper()}


@app.post("/api/saved/snapshots")
def api_save_snapshot(payload: SaveSnapshotRequest) -> dict[str, Any]:
    try:
        tkr = validate_ticker(payload.ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    data = payload.model_dump()
    data["ticker"] = tkr
    return user_store.create_saved_snapshot(data)


@app.delete("/api/saved/snapshots/{snapshot_id}")
def api_delete_snapshot(snapshot_id: str) -> dict[str, Any]:
    ok = user_store.delete_saved_snapshot(snapshot_id)
    return {"deleted": ok, "snapshot_id": snapshot_id}


@app.get("/api/reports/render")
def api_render_report(rel: str = Query(...)) -> HTMLResponse:
    try:
        html = render_report_html(rel)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return HTMLResponse(content=html)


@app.get("/api/overview")
def api_overview(refresh: bool = Query(False)) -> dict[str, Any]:
    return get_overview(refresh=refresh)


@app.get("/api/stock/{ticker}")
def api_stock(
    ticker: str,
    timeframe: str = Query("1D"),
    include_forecast: bool = Query(True),
    fast_forecast: bool = Query(True),
    include_extended: bool = Query(False),
) -> dict[str, Any]:
    try:
        return get_stock_terminal_data(
            ticker=ticker,
            timeframe=timeframe,
            include_forecast=include_forecast,
            fast_forecast=fast_forecast,
            include_extended=include_extended,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DataUnavailableError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/stock/{ticker}/mtf")
def api_stock_mtf(ticker: str) -> dict[str, Any]:
    try:
        return get_stock_mtf_summary(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DataUnavailableError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/stock/{ticker}/analyze")
def api_stock_analyze(ticker: str, payload: AnalyzeRequest) -> dict[str, Any]:
    try:
        tkr = validate_ticker(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    job = job_manager.submit(
        "analyze",
        run_stock_analyze_job,
        tkr,
        persist=payload.persist,
        show_sma_in_png=payload.show_sma_in_png,
        full_forecast=payload.full_forecast,
        label=f"Analyze {tkr}" + (" (persist)" if payload.persist else " (preview)"),
    )
    return job


@app.get("/api/predictions")
def api_predictions(
    origin: str = Query("all"),
    ticker: str | None = Query(None),
    sector: str | None = Query(None),
    horizon: int | None = Query(None),
    status: str | None = Query(None),
    model: str | None = Query(None),
    regime: str | None = Query(None),
) -> dict[str, Any]:
    return get_predictions(
        origin=origin,
        ticker=ticker,
        sector=sector,
        horizon=horizon,
        status=status,
        model=model,
        regime=regime,
    )


@app.get("/api/predictions/{prediction_id}")
def api_prediction_detail(prediction_id: str) -> dict[str, Any]:
    res = get_prediction_detail(prediction_id)
    if res is None:
        raise HTTPException(status_code=404, detail="Prediction not found")
    return res


@app.get("/api/research")
def api_research() -> dict[str, Any]:
    return get_research_summary()


@app.get("/api/automations")
def api_automations() -> dict[str, Any]:
    return get_automations_status()


@app.get("/api/gemini-research")
def api_gemini_research(
    report_type: str | None = Query(None),
    ticker: str | None = Query(None),
    origin: str | None = Query(None),
    direction: str | None = Query(None),
    limit: int = Query(100),
) -> dict[str, Any]:
    rows = gemini_store.list_gemini_research(
        report_type=report_type,
        ticker=ticker,
        origin=origin,
        direction=direction,
        limit=limit,
    )
    return {
        "reports": rows,
        "counts_by_type": gemini_store.counts_by_type(),
        "performance": gemini_store.get_performance_summary(),
    }


@app.get("/api/gemini-research/performance")
def api_gemini_research_performance() -> dict[str, Any]:
    return gemini_store.get_performance_summary()


@app.get("/api/gemini-research/latest/{ticker}")
def api_gemini_research_latest(ticker: str, horizon: str = Query("swing")) -> dict[str, Any]:
    try:
        tkr = validate_ticker(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    q_dir: str | None = None
    q_conc: str | None = None
    q_reason = ""
    try:
        rep = build_v2_research_report(tkr, horizon=horizon)
        tkr = rep.get("ticker", tkr)
        fc = rep.get("final_conclusion") or {}
        q_dir = fc.get("market_direction")
        q_conc = fc.get("label")
        q_reason = fc.get("explanation", "")
    except Exception:
        pass
    return gemini_store.get_latest_gemini_for_ticker(
        tkr,
        current_quant_direction=q_dir,
        current_quant_conclusion=q_conc,
        current_quant_reason=q_reason,
    )


@app.post("/api/gemini-research")
def api_gemini_research_submit(payload: GeminiResearchSubmitRequest) -> dict[str, Any]:
    try:
        return gemini_store.submit_gemini_research(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/gemini-research/evaluate")
def api_gemini_research_evaluate() -> dict[str, Any]:
    ev = gemini_store.evaluate_gemini_research()
    return {"evaluation": ev, "performance": gemini_store.get_performance_summary()}


@app.get("/api/screener/templates")
def api_screener_templates() -> list[dict[str, str]]:
    return AI_SCREENER_TEMPLATES


@app.post("/api/screener/ai")
def api_screener_ai(payload: AiScreenerRequest) -> dict[str, Any]:
    return run_ai_screener(payload.prompt, refresh=payload.refresh)


@app.get("/api/stock/{ticker}/analysis-v2")
def api_stock_analysis_v2(
    ticker: str,
    timeframe: str | None = Query(None),
    horizon: str = Query("swing"),
    risk_budget: float = Query(100.0),
    account_size: float = Query(10000.0),
) -> dict[str, Any]:
    try:
        return build_v2_research_report(
            ticker,
            timeframe=timeframe,
            horizon=horizon,
            risk_budget_usd=risk_budget,
            account_size_usd=account_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DataUnavailableError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/backtest/{ticker}/validate")
def api_backtest_validate(ticker: str, years: int = Query(5, ge=1, le=10)) -> dict[str, Any]:
    try:
        return get_backtest_validation(ticker, years=years)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DataUnavailableError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/copilot/chat")
def api_copilot_chat(payload: CopilotChatRequest) -> dict[str, Any]:
    try:
        return handle_copilot_message(
            ticker=payload.ticker,
            timeframe=payload.timeframe,
            message=payload.message,
            risk_budget=payload.risk_budget,
            account_size=payload.account_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/position-size")
def api_position_size(payload: PositionSizeRequest) -> dict[str, Any]:
    return calculate_position_size(
        entry_price=payload.entry_price,
        stop_price=payload.stop_price,
        risk_budget_usd=payload.risk_budget_usd,
        account_size_usd=payload.account_size_usd,
    )


@app.get("/api/alerts")
def api_list_alerts(ticker: str | None = Query(None)) -> list[dict[str, Any]]:
    return user_store.list_alerts(ticker=ticker)


@app.post("/api/alerts")
def api_create_alert(payload: CreateAlertRequest) -> dict[str, Any]:
    try:
        tkr = validate_ticker(payload.ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return user_store.create_alert(
        ticker=tkr,
        condition=payload.condition,
        target_price=payload.target_price,
        note=payload.note,
        timeframe=payload.timeframe,
        confirmation_type=payload.confirmation_type,
        min_rvol=payload.min_rvol,
    )


@app.delete("/api/alerts/{alert_id}")
def api_delete_alert(alert_id: str) -> dict[str, Any]:
    deleted = user_store.delete_alert(alert_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"deleted": True, "alert_id": alert_id}


@app.post("/api/jobs/evaluate")
def api_jobs_evaluate() -> dict[str, Any]:
    return job_manager.submit("evaluate", run_evaluate_job, label="Evaluate Pending Predictions")


@app.post("/api/jobs/scan")
def api_jobs_scan(payload: ScanRequest | None = None) -> dict[str, Any]:
    univ = payload.universe if payload else "core_multi_sector"
    return job_manager.submit("scan", run_scan_job, univ, label=f"Scan Universe ({univ})")


@app.get("/api/jobs")
def api_jobs() -> list[dict[str, Any]]:
    return job_manager.list_recent(limit=20)


@app.get("/api/jobs/{job_id}")
def api_job_detail(job_id: str) -> dict[str, Any]:
    rec = job_manager.get(job_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return rec


# Serve built React SPA when present (single-origin localhost deployment)
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or full_path.startswith("reports/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(FRONTEND_DIST.resolve())):
            return FileResponse(str(candidate))
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )
