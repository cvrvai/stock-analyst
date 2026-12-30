"""Persistent, immutable Prediction Registry & Continuous Evaluation storage layer.

Implements 9 normalized SQLAlchemy 2.0 entities:
1. model_versions
2. strategy_versions
3. automation_runs
4. predictions (IMMUTABLE via API + SQLite BEFORE UPDATE/DELETE triggers)
5. forecast_price_points (IMMUTABLE via API + SQLite BEFORE UPDATE/DELETE triggers)
6. forecast_technical_indicators (IMMUTABLE via API + SQLite BEFORE UPDATE/DELETE triggers)
7. actual_market_outcomes
8. prediction_evaluations
9. historical_reports

Default storage is local SQLite (WAL mode + filelock). Remote/cloud runners can
point STOCK_ANALYST_DB_URL to PostgreSQL with zero code changes.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from filelock import FileLock
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
    text,
)
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from common import (
    DATA_DIR,
    compute_trading_dates,
    ensure_runtime_dirs,
    file_sha256,
    get_db_url_override,
    get_logger,
    get_screening_config,
    stable_hash,
    utc_now,
)

logger = get_logger("stock_analyst.storage")

VALID_ORIGINS = ("historical_backtest", "historical_replay", "live_forward")

IMMUTABLE_TABLES = (
    "predictions",
    "forecast_price_points",
    "forecast_technical_indicators",
    "breakout_event_predictions",
)


class Base(DeclarativeBase):
    pass


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_tag: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    model_family: Mapped[str] = mapped_column(String(80), nullable=False)
    hyperparams_json: Mapped[str] = mapped_column(Text, default="{}")
    training_window: Mapped[str] = mapped_column(String(80), default="rolling_252d")
    cpu_compatible: Mapped[bool] = mapped_column(Boolean, default=True)
    is_production: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class StrategyVersion(Base):
    __tablename__ = "strategy_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_tag: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    weights_json: Mapped[str] = mapped_column(Text, default="{}")
    thresholds_json: Mapped[str] = mapped_column(Text, default="{}")
    config_hash: Mapped[str] = mapped_column(String(32), nullable=False)
    is_production: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AutomationRun(Base):
    __tablename__ = "automation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    job_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    run_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_freshness: Mapped[str] = mapped_column(String(40), default="unknown")
    market_regime: Mapped[str] = mapped_column(String(80), default="unknown")
    summary_json: Mapped[str] = mapped_column(Text, default="{}")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    run_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("automation_runs.run_id"), nullable=True, index=True
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(160), default="")
    sector: Mapped[str] = mapped_column(String(80), default="Unknown", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    data_as_of: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    data_freshness: Mapped[str] = mapped_column(String(40), default="end-of-day")
    market_data_source: Mapped[str] = mapped_column(String(80), default="yfinance")
    market_regime: Mapped[str] = mapped_column(String(80), default="Sideways", index=True)

    current_price: Mapped[float] = mapped_column(Float, nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    expiration_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    predicted_price: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_price_low: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_price_high: Mapped[float] = mapped_column(Float, nullable=False)
    bullish_price: Mapped[float] = mapped_column(Float, nullable=False)
    bearish_price: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_direction: Mapped[str] = mapped_column(String(20), nullable=False)

    predicted_ema_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_ema_50: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_ema_200: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_sma_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_sma_50: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_sma_200: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_rsi: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_macd: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_macd_signal: Mapped[float | None] = mapped_column(Float, nullable=True)

    breakout_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    breakout_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    breakout_level: Mapped[float | None] = mapped_column(Float, nullable=True)
    entry_zone_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    entry_zone_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_zone_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_zone_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    invalidation_level: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_pct: Mapped[float] = mapped_column(Float, default=0.0)

    baseline_unchanged_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_trend_price: Mapped[float | None] = mapped_column(Float, nullable=True)

    reasons_json: Mapped[str] = mapped_column(Text, default="{}")
    model_version_id: Mapped[int] = mapped_column(Integer, ForeignKey("model_versions.id"), nullable=False)
    strategy_version_id: Mapped[int] = mapped_column(Integer, ForeignKey("strategy_versions.id"), nullable=False)
    original_chart_html_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_chart_png_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_chart_html_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_chart_png_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_data_hash: Mapped[str] = mapped_column(String(32), default="")
    prediction_origin: Mapped[str] = mapped_column(String(32), nullable=False, default="live_forward", index=True)
    selected_model: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown", index=True)
    setup_category: Mapped[str] = mapped_column(String(48), nullable=False, default="early_watchlist_candidate")
    is_replay: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    model_version: Mapped[ModelVersion] = relationship("ModelVersion")
    strategy_version: Mapped[StrategyVersion] = relationship("StrategyVersion")
    price_points: Mapped[list[ForecastPricePoint]] = relationship(
        "ForecastPricePoint", back_populates="prediction", order_by="ForecastPricePoint.step_day"
    )
    indicator_points: Mapped[list[ForecastTechnicalIndicator]] = relationship(
        "ForecastTechnicalIndicator",
        back_populates="prediction",
        order_by="ForecastTechnicalIndicator.step_day",
    )
    actual_outcomes: Mapped[list[ActualMarketOutcome]] = relationship(
        "ActualMarketOutcome", back_populates="prediction", order_by="ActualMarketOutcome.step_day"
    )
    evaluation: Mapped[PredictionEvaluation | None] = relationship(
        "PredictionEvaluation", back_populates="prediction", uselist=False
    )

    __table_args__ = (
        Index("ix_predictions_ticker_horizon_date", "ticker", "horizon_days", "data_as_of"),
    )


class ForecastPricePoint(Base):
    __tablename__ = "forecast_price_points"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("predictions.prediction_id"), nullable=False, index=True
    )
    step_day: Mapped[int] = mapped_column(Integer, nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    neutral_price: Mapped[float] = mapped_column(Float, nullable=False)
    bullish_price: Mapped[float] = mapped_column(Float, nullable=False)
    bearish_price: Mapped[float] = mapped_column(Float, nullable=False)
    ci_lower_80: Mapped[float] = mapped_column(Float, nullable=False)
    ci_upper_80: Mapped[float] = mapped_column(Float, nullable=False)
    ci_lower_95: Mapped[float] = mapped_column(Float, nullable=False)
    ci_upper_95: Mapped[float] = mapped_column(Float, nullable=False)

    prediction: Mapped[Prediction] = relationship("Prediction", back_populates="price_points")

    __table_args__ = (
        UniqueConstraint("prediction_id", "step_day", name="uq_forecast_price_pred_step"),
    )


class ForecastTechnicalIndicator(Base):
    __tablename__ = "forecast_technical_indicators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("predictions.prediction_id"), nullable=False, index=True
    )
    step_day: Mapped[int] = mapped_column(Integer, nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    scenario: Mapped[str] = mapped_column(String(20), nullable=False, default="neutral")
    ema_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema_50: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema_200: Mapped[float | None] = mapped_column(Float, nullable=True)
    sma_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    sma_50: Mapped[float | None] = mapped_column(Float, nullable=True)
    sma_200: Mapped[float | None] = mapped_column(Float, nullable=True)
    rsi_14: Mapped[float | None] = mapped_column(Float, nullable=True)
    macd: Mapped[float | None] = mapped_column(Float, nullable=True)
    macd_signal: Mapped[float | None] = mapped_column(Float, nullable=True)
    macd_hist: Mapped[float | None] = mapped_column(Float, nullable=True)

    prediction: Mapped[Prediction] = relationship("Prediction", back_populates="indicator_points")

    __table_args__ = (
        UniqueConstraint("prediction_id", "step_day", "scenario", name="uq_forecast_ind_pred_step_scen"),
    )


class ActualMarketOutcome(Base):
    __tablename__ = "actual_market_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("predictions.prediction_id"), nullable=False, index=True
    )
    step_day: Mapped[int] = mapped_column(Integer, nullable=False)
    trading_date: Mapped[date] = mapped_column(Date, nullable=False)
    open_price: Mapped[float] = mapped_column(Float, nullable=False)
    high_price: Mapped[float] = mapped_column(Float, nullable=False)
    low_price: Mapped[float] = mapped_column(Float, nullable=False)
    close_price: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float] = mapped_column(Float, default=0.0)
    actual_ema_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_ema_50: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_ema_200: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_sma_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_sma_50: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_sma_200: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_rsi_14: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_macd: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_macd_signal: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    prediction: Mapped[Prediction] = relationship("Prediction", back_populates="actual_outcomes")

    __table_args__ = (
        UniqueConstraint("prediction_id", "step_day", name="uq_actual_outcome_pred_step"),
    )


class PredictionEvaluation(Base):
    __tablename__ = "prediction_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("predictions.prediction_id"), unique=True, nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # evaluated | invalidated | data_unavailable
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    actual_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_direction: Mapped[str | None] = mapped_column(String(20), nullable=True)
    price_error: Mapped[float | None] = mapped_column(Float, nullable=True)       # predicted - actual
    abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    pct_error: Mapped[float | None] = mapped_column(Float, nullable=True)         # abs_error / actual * 100
    squared_error: Mapped[float | None] = mapped_column(Float, nullable=True)

    direction_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    target_range_hit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    in_ci_80: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    in_ci_95: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    breakout_event_hit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    invalidation_triggered: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    max_favorable_excursion_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_adverse_excursion_pct: Mapped[float | None] = mapped_column(Float, nullable=True)

    ema_20_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema_50_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema_200_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    rsi_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)

    baseline_unchanged_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_trend_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)

    comparison_chart_html_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    comparison_chart_png_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_diagnosis_json: Mapped[str] = mapped_column(Text, default="{}")
    notes: Mapped[str] = mapped_column(Text, default="")

    prediction: Mapped[Prediction] = relationship("Prediction", back_populates="evaluation")


class HistoricalReport(Base):
    __tablename__ = "historical_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    run_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("automation_runs.run_id"), nullable=True, index=True
    )
    report_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # daily|weekly|monthly|stock|backtest|dashboard
    report_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    markdown_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    html_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    pdf_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class BreakoutEventPrediction(Base):
    """Engine B immutable breakout event prediction (separate from Engine A price paths)."""

    __tablename__ = "breakout_event_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_pred_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    sector: Mapped[str] = mapped_column(String(80), default="Unknown", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    data_as_of: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    return_threshold_pct: Mapped[float] = mapped_column(Float, nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), default="realized")
    expiration_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    current_price: Mapped[float] = mapped_column(Float, nullable=False)
    breakout_level: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    calibrated_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_calibrated: Mapped[bool] = mapped_column(Boolean, default=False)
    lifecycle_stage: Mapped[str] = mapped_column(String(48), default="other")
    cluster_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cluster_label: Mapped[str] = mapped_column(String(80), default="unassigned")
    top_shap_features_json: Mapped[str] = mapped_column(Text, default="[]")
    model_version_id: Mapped[int] = mapped_column(Integer, ForeignKey("model_versions.id"), nullable=False)
    strategy_version_id: Mapped[int] = mapped_column(Integer, ForeignKey("strategy_versions.id"), nullable=False)
    selected_model: Mapped[str] = mapped_column(String(64), default="unknown")
    prediction_origin: Mapped[str] = mapped_column(String(32), default="live_forward", index=True)
    input_data_hash: Mapped[str] = mapped_column(String(32), default="")

    evaluation: Mapped[BreakoutEventEvaluation | None] = relationship(
        "BreakoutEventEvaluation", back_populates="event_prediction", uselist=False
    )


class BreakoutEventEvaluation(Base):
    """Separate evaluation record for Engine B breakout event predictions."""

    __tablename__ = "breakout_event_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_pred_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("breakout_event_predictions.event_pred_id"), unique=True, nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # evaluated | data_unavailable
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    actual_realized_return_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_mfe_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_mae_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    event_occurred: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    brier_contribution: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")

    event_prediction: Mapped[BreakoutEventPrediction] = relationship("BreakoutEventPrediction", back_populates="evaluation")


def _ensure_sqlite_columns(engine: Engine) -> None:
    """Non-destructive migration adding Phase 11 QA and optional SMA columns to existing SQLite DBs."""
    legacy_qa_cols = {
        "original_chart_html_sha256",
        "original_chart_png_sha256",
        "prediction_origin",
        "selected_model",
        "setup_category",
    }
    migrations = {
        "predictions": [
            ("original_chart_html_sha256", "VARCHAR(64)"),
            ("original_chart_png_sha256", "VARCHAR(64)"),
            ("prediction_origin", "VARCHAR(32) NOT NULL DEFAULT 'live_forward'"),
            ("selected_model", "VARCHAR(64) NOT NULL DEFAULT 'unknown'"),
            ("setup_category", "VARCHAR(48) NOT NULL DEFAULT 'early_watchlist_candidate'"),
            ("predicted_sma_20", "FLOAT"),
            ("predicted_sma_50", "FLOAT"),
            ("predicted_sma_200", "FLOAT"),
        ],
        "forecast_technical_indicators": [
            ("sma_20", "FLOAT"),
            ("sma_50", "FLOAT"),
            ("sma_200", "FLOAT"),
        ],
        "actual_market_outcomes": [
            ("actual_sma_20", "FLOAT"),
            ("actual_sma_50", "FLOAT"),
            ("actual_sma_200", "FLOAT"),
        ],
    }
    with engine.begin() as conn:
        for table, cols in migrations.items():
            existing = {
                row[1] for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            }
            if not existing:
                continue
            legacy_qa_added = False
            for col_name, col_type in cols:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}"))
                    if table == "predictions" and col_name in legacy_qa_cols:
                        legacy_qa_added = True
            # Backfill legacy rows ONLY during initial Phase 11 QA migration (NEVER on SMA additions!)
            if legacy_qa_added and table == "predictions":
                conn.execute(text("DROP TRIGGER IF EXISTS trg_predictions_no_update"))
                conn.execute(
                    text(
                        "UPDATE predictions SET prediction_origin = CASE WHEN is_replay = 1 THEN 'historical_replay' ELSE 'live_forward' END "
                        "WHERE prediction_origin IS NULL OR prediction_origin = 'live_forward'"
                    )
                )
                rows = conn.execute(text("SELECT prediction_id, reasons_json, original_chart_html_path, original_chart_png_path FROM predictions")).fetchall()
                for pid, rjson, hpath, ppath in rows:
                    try:
                        sel = json.loads(rjson or "{}").get("selected_model", "unknown")
                    except Exception:
                        sel = "unknown"
                    h_sha = file_sha256(hpath)
                    p_sha = file_sha256(ppath)
                    conn.execute(
                        text(
                            "UPDATE predictions SET selected_model = :sel, "
                            "original_chart_html_sha256 = COALESCE(original_chart_html_sha256, :hs), "
                            "original_chart_png_sha256 = COALESCE(original_chart_png_sha256, :ps) "
                            "WHERE prediction_id = :pid"
                        ),
                        {"sel": sel, "hs": h_sha, "ps": p_sha, "pid": pid},
                    )
                # Ensure original chart files are read-only
                for _, _, hpath, ppath in rows:
                    for fp in (hpath, ppath):
                        _lock_file_readonly(fp)


def _lock_file_readonly(path_str: str | None) -> None:
    if not path_str:
        return
    p = Path(path_str)
    if p.exists() and p.is_file():
        try:
            os.chmod(p, stat.S_IREAD)
        except Exception:
            pass


def _install_sqlite_immutability_triggers(engine: Engine) -> None:
    """Enforce database-level immutability on historical prediction tables."""
    with engine.begin() as conn:
        for table in IMMUTABLE_TABLES:
            conn.execute(
                text(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS trg_{table}_no_update
                    BEFORE UPDATE ON {table}
                    BEGIN
                        SELECT RAISE(ABORT, 'Immutable prediction record cannot be modified');
                    END;
                    """
                )
            )
            conn.execute(
                text(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS trg_{table}_no_delete
                    BEFORE DELETE ON {table}
                    BEGIN
                        SELECT RAISE(ABORT, 'Immutable prediction record cannot be deleted');
                    END;
                    """
                )
            )


def build_engine(db_path: Path | str | None = None, db_url: str | None = None) -> tuple[Engine, Path | None]:
    """Create a SQLAlchemy engine safely handling Windows paths containing spaces."""
    url_override = db_url or get_db_url_override()
    if url_override:
        engine = create_engine(url_override, future=True, pool_pre_ping=True)
        return engine, None

    ensure_runtime_dirs()
    resolved = Path(db_path) if db_path else (DATA_DIR / "stock_analyst.db")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    # Build URL via URL.create so spaces in folder names never break parsing
    sa_url = URL.create("sqlite", database=str(resolved.resolve()))
    engine = create_engine(
        sa_url,
        future=True,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    return engine, resolved


class PredictionRepository:
    """High-level repository for the immutable Prediction Registry & Evaluation store."""

    def __init__(self, db_path: Path | str | None = None, db_url: str | None = None):
        self.engine, self.sqlite_path = build_engine(db_path=db_path, db_url=db_url)
        self.lock_path = (
            Path(f"{self.sqlite_path}.lock") if self.sqlite_path is not None else None
        )
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False, future=True)
        self.init_db()

    @property
    def is_sqlite(self) -> bool:
        return self.engine.dialect.name == "sqlite"

    def init_db(self) -> None:
        """Create schema, apply non-destructive migrations, and install immutability triggers."""
        Base.metadata.create_all(self.engine)
        if self.is_sqlite:
            _ensure_sqlite_columns(self.engine)
            _install_sqlite_immutability_triggers(self.engine)

    @contextmanager
    def _write_guard(self) -> Iterator[None]:
        if self.lock_path is not None:
            with FileLock(str(self.lock_path), timeout=30):
                yield
        else:
            yield

    @contextmanager
    def session(self) -> Iterator[Session]:
        sess = self.SessionLocal()
        try:
            yield sess
            sess.commit()
        except Exception:
            sess.rollback()
            raise
        finally:
            sess.close()

    def seed_defaults(self) -> tuple[ModelVersion, StrategyVersion]:
        """Ensure initial v1.0.0 model and strategy versions exist."""
        scr_cfg = get_screening_config()
        model = self.register_model_version(
            version_tag="v1.0.0-cpu-ensemble",
            model_family="cpu_oos_selected",
            hyperparams={
                "candidates": [
                    "baseline_unchanged",
                    "baseline_trend",
                    "arima",
                    "random_forest",
                    "xgboost",
                    "lightgbm",
                    "chronos_bolt_optional",
                ]
            },
            training_window="rolling_252d",
            cpu_compatible=True,
            is_production=True,
            approved_by="system_init",
            notes="Initial CPU-first multi-model selector benchmarked against naive baselines.",
        )
        strategy = self.register_strategy_version(
            version_tag=scr_cfg.get("strategy_version", "v1.0.0"),
            weights=scr_cfg.get("weights", {}),
            thresholds={
                "liquidity_filters": scr_cfg.get("liquidity_filters", {}),
                "selection_thresholds": scr_cfg.get("selection_thresholds", {}),
                "anti_fomo_guards": scr_cfg.get("anti_fomo_guards", {}),
                "risk_management": scr_cfg.get("risk_management", {}),
            },
            is_production=True,
            approved_by="system_init",
            notes="Initial configurable 25/20/15/15/10/10/5 weights with Stoic anti-FOMO guards.",
        )
        return model, strategy

    def register_model_version(
        self,
        version_tag: str,
        model_family: str,
        hyperparams: dict[str, Any] | None = None,
        training_window: str = "rolling_252d",
        cpu_compatible: bool = True,
        is_production: bool = False,
        approved_by: str | None = None,
        notes: str = "",
    ) -> ModelVersion:
        with self._write_guard(), self.session() as sess:
            existing = sess.scalar(select(ModelVersion).where(ModelVersion.version_tag == version_tag))
            if existing:
                return existing
            mv = ModelVersion(
                version_tag=version_tag,
                model_family=model_family,
                hyperparams_json=json.dumps(hyperparams or {}, sort_keys=True),
                training_window=training_window,
                cpu_compatible=cpu_compatible,
                is_production=is_production,
                approved_by=approved_by,
                approved_at=utc_now() if approved_by else None,
                notes=notes,
            )
            sess.add(mv)
            sess.flush()
            return mv

    def register_strategy_version(
        self,
        version_tag: str,
        weights: dict[str, Any],
        thresholds: dict[str, Any],
        is_production: bool = False,
        approved_by: str | None = None,
        notes: str = "",
    ) -> StrategyVersion:
        cfg_hash = stable_hash({"weights": weights, "thresholds": thresholds})
        with self._write_guard(), self.session() as sess:
            existing = sess.scalar(select(StrategyVersion).where(StrategyVersion.version_tag == version_tag))
            if existing:
                return existing
            sv = StrategyVersion(
                version_tag=version_tag,
                weights_json=json.dumps(weights, sort_keys=True),
                thresholds_json=json.dumps(thresholds, sort_keys=True),
                config_hash=cfg_hash,
                is_production=is_production,
                approved_by=approved_by,
                approved_at=utc_now() if approved_by else None,
                notes=notes,
            )
            sess.add(sv)
            sess.flush()
            return sv

    def get_production_versions(self) -> tuple[ModelVersion, StrategyVersion]:
        with self.session() as sess:
            mv = sess.scalar(
                select(ModelVersion)
                .where(ModelVersion.is_production.is_(True))
                .order_by(ModelVersion.id.desc())
            )
            sv = sess.scalar(
                select(StrategyVersion)
                .where(StrategyVersion.is_production.is_(True))
                .order_by(StrategyVersion.id.desc())
            )
        if mv is None or sv is None:
            return self.seed_defaults()
        return mv, sv

    def acquire_run_lock(
        self,
        job_type: str,
        run_date: date,
        idempotency_key: str,
        data_freshness: str = "end-of-day",
        market_regime: str = "unknown",
    ) -> AutomationRun | None:
        """Create a run record atomically. Returns None if idempotency_key already exists."""
        with self._write_guard(), self.session() as sess:
            existing = sess.scalar(
                select(AutomationRun).where(AutomationRun.idempotency_key == idempotency_key)
            )
            if existing is not None:
                return None
            run = AutomationRun(
                run_id=str(uuid.uuid4()),
                job_type=job_type,
                run_date=run_date,
                status="running",
                started_at=utc_now(),
                data_freshness=data_freshness,
                market_regime=market_regime,
                idempotency_key=idempotency_key,
            )
            sess.add(run)
            sess.flush()
            return run

    def complete_run(
        self,
        run_id: str,
        status: str = "completed",
        summary: dict[str, Any] | None = None,
        error_message: str | None = None,
        data_freshness: str | None = None,
        market_regime: str | None = None,
    ) -> None:
        with self._write_guard(), self.session() as sess:
            run = sess.scalar(select(AutomationRun).where(AutomationRun.run_id == run_id))
            if run is None:
                return
            run.status = status
            run.finished_at = utc_now()
            if summary is not None:
                run.summary_json = json.dumps(summary, default=str)
            if error_message is not None:
                run.error_message = error_message
            if data_freshness is not None:
                run.data_freshness = data_freshness
            if market_regime is not None:
                run.market_regime = market_regime

    def create_prediction_bundle(
        self,
        prediction_data: dict[str, Any],
        price_points: list[dict[str, Any]],
        indicator_points: list[dict[str, Any]],
    ) -> str:
        """Atomically persist one immutable Prediction + forecast path + derived indicators."""
        pred_id = prediction_data.get("prediction_id") or str(uuid.uuid4())
        data_as_of = prediction_data["data_as_of"]
        horizon_days = int(prediction_data["horizon_days"])
        exp_date = prediction_data.get("expiration_date")
        if exp_date is None:
            trading_dates = compute_trading_dates(data_as_of, horizon_days)
            exp_date = trading_dates[-1]

        # Validate & normalize prediction origin
        raw_origin = prediction_data.get("prediction_origin")
        if not raw_origin:
            raw_origin = "historical_replay" if prediction_data.get("is_replay") else "live_forward"
        if raw_origin not in VALID_ORIGINS:
            raise ValueError(f"Invalid prediction_origin '{raw_origin}'. Must be one of {VALID_ORIGINS}")

        orig_html = prediction_data.get("original_chart_html_path")
        orig_png = prediction_data.get("original_chart_png_path")
        html_sha = prediction_data.get("original_chart_html_sha256") or file_sha256(orig_html)
        png_sha = prediction_data.get("original_chart_png_sha256") or file_sha256(orig_png)

        reasons_dict = prediction_data.get("reasons", {}) or {}
        selected_model = str(prediction_data.get("selected_model") or reasons_dict.get("selected_model") or "unknown")
        setup_category = str(prediction_data.get("setup_category") or "early_watchlist_candidate")

        with self._write_guard(), self.session() as sess:
            pred = Prediction(
                prediction_id=pred_id,
                run_id=prediction_data.get("run_id"),
                ticker=str(prediction_data["ticker"]).upper(),
                company_name=prediction_data.get("company_name", ""),
                sector=prediction_data.get("sector", "Unknown"),
                created_at=prediction_data.get("created_at", utc_now()),
                data_as_of=data_as_of,
                data_freshness=prediction_data.get("data_freshness", "end-of-day"),
                market_data_source=prediction_data.get("market_data_source", "yfinance"),
                market_regime=prediction_data.get("market_regime", "Sideways"),
                current_price=float(prediction_data["current_price"]),
                horizon_days=horizon_days,
                expiration_date=exp_date,
                predicted_price=float(prediction_data["predicted_price"]),
                predicted_price_low=float(prediction_data["predicted_price_low"]),
                predicted_price_high=float(prediction_data["predicted_price_high"]),
                bullish_price=float(prediction_data["bullish_price"]),
                bearish_price=float(prediction_data["bearish_price"]),
                predicted_direction=str(prediction_data["predicted_direction"]),
                predicted_ema_20=prediction_data.get("predicted_ema_20"),
                predicted_ema_50=prediction_data.get("predicted_ema_50"),
                predicted_ema_200=prediction_data.get("predicted_ema_200"),
                predicted_sma_20=prediction_data.get("predicted_sma_20"),
                predicted_sma_50=prediction_data.get("predicted_sma_50"),
                predicted_sma_200=prediction_data.get("predicted_sma_200"),
                predicted_rsi=prediction_data.get("predicted_rsi"),
                predicted_macd=prediction_data.get("predicted_macd"),
                predicted_macd_signal=prediction_data.get("predicted_macd_signal"),
                breakout_score=prediction_data.get("breakout_score"),
                breakout_probability=prediction_data.get("breakout_probability"),
                breakout_level=prediction_data.get("breakout_level"),
                entry_zone_low=prediction_data.get("entry_zone_low"),
                entry_zone_high=prediction_data.get("entry_zone_high"),
                target_zone_low=prediction_data.get("target_zone_low"),
                target_zone_high=prediction_data.get("target_zone_high"),
                invalidation_level=prediction_data.get("invalidation_level"),
                uncertainty_pct=float(prediction_data.get("uncertainty_pct", 0.0)),
                baseline_unchanged_price=prediction_data.get("baseline_unchanged_price"),
                baseline_trend_price=prediction_data.get("baseline_trend_price"),
                reasons_json=json.dumps(reasons_dict, default=str),
                model_version_id=int(prediction_data["model_version_id"]),
                strategy_version_id=int(prediction_data["strategy_version_id"]),
                original_chart_html_path=orig_html,
                original_chart_png_path=orig_png,
                original_chart_html_sha256=html_sha,
                original_chart_png_sha256=png_sha,
                input_data_hash=prediction_data.get("input_data_hash", ""),
                prediction_origin=raw_origin,
                selected_model=selected_model,
                setup_category=setup_category,
                is_replay=(raw_origin == "historical_replay"),
            )
            sess.add(pred)
            sess.flush()

            for pt in price_points:
                sess.add(
                    ForecastPricePoint(
                        prediction_id=pred_id,
                        step_day=int(pt["step_day"]),
                        target_date=pt["target_date"],
                        neutral_price=float(pt["neutral_price"]),
                        bullish_price=float(pt["bullish_price"]),
                        bearish_price=float(pt["bearish_price"]),
                        ci_lower_80=float(pt["ci_lower_80"]),
                        ci_upper_80=float(pt["ci_upper_80"]),
                        ci_lower_95=float(pt["ci_lower_95"]),
                        ci_upper_95=float(pt["ci_upper_95"]),
                    )
                )

            for ip in indicator_points:
                sess.add(
                    ForecastTechnicalIndicator(
                        prediction_id=pred_id,
                        step_day=int(ip["step_day"]),
                        target_date=ip["target_date"],
                        scenario=str(ip.get("scenario", "neutral")),
                        ema_20=ip.get("ema_20"),
                        ema_50=ip.get("ema_50"),
                        ema_200=ip.get("ema_200"),
                        sma_20=ip.get("sma_20"),
                        sma_50=ip.get("sma_50"),
                        sma_200=ip.get("sma_200"),
                        rsi_14=ip.get("rsi_14"),
                        macd=ip.get("macd"),
                        macd_signal=ip.get("macd_signal"),
                        macd_hist=ip.get("macd_hist"),
                    )
                )
        # Lock original chart artifacts read-only so they cannot be silently overwritten
        _lock_file_readonly(orig_html)
        _lock_file_readonly(orig_png)
        return pred_id

    def verify_chart_integrity(self, prediction_id: str) -> dict[str, Any]:
        """Recompute SHA-256 hashes of original forecast charts to confirm zero tampering."""
        with self.session() as sess:
            pred = sess.scalar(select(Prediction).where(Prediction.prediction_id == prediction_id))
            if pred is None:
                return {"found": False, "valid": False}
            html_ok = (pred.original_chart_html_sha256 is None) or (
                file_sha256(pred.original_chart_html_path) == pred.original_chart_html_sha256
            )
            png_ok = (pred.original_chart_png_sha256 is None) or (
                file_sha256(pred.original_chart_png_path) == pred.original_chart_png_sha256
            )
            return {
                "found": True,
                "prediction_id": prediction_id,
                "html_sha256_match": html_ok,
                "png_sha256_match": png_ok,
                "valid": bool(html_ok and png_ok),
            }

    def get_prediction_bundle(self, prediction_id: str) -> dict[str, Any] | None:
        """Load immutable prediction together with price points, indicators, actuals, and evaluation."""
        with self.session() as sess:
            pred = sess.scalar(select(Prediction).where(Prediction.prediction_id == prediction_id))
            if pred is None:
                return None
            return {
                "prediction": pred,
                "model_version": pred.model_version,
                "strategy_version": pred.strategy_version,
                "price_points": list(pred.price_points),
                "indicator_points": list(pred.indicator_points),
                "actual_outcomes": list(pred.actual_outcomes),
                "evaluation": pred.evaluation,
            }

    def get_pending_predictions(self, include_replay: bool = True) -> list[Prediction]:
        """Return predictions that do not yet have a PredictionEvaluation row."""
        with self.session() as sess:
            evaluated_subq = select(PredictionEvaluation.prediction_id)
            stmt = select(Prediction).where(Prediction.prediction_id.notin_(evaluated_subq))
            if not include_replay:
                stmt = stmt.where(Prediction.is_replay.is_(False))
            stmt = stmt.order_by(Prediction.expiration_date.asc(), Prediction.ticker.asc())
            preds = list(sess.scalars(stmt).all())
            for p in preds:
                _ = p.price_points
                _ = p.indicator_points
                _ = p.model_version
                _ = p.strategy_version
            return preds

    def record_actual_outcomes(self, prediction_id: str, outcomes: list[dict[str, Any]]) -> int:
        """Insert or skip actual realized market rows for a prediction (never touches immutable tables)."""
        inserted = 0
        with self._write_guard(), self.session() as sess:
            existing_steps = set(
                sess.scalars(
                    select(ActualMarketOutcome.step_day).where(
                        ActualMarketOutcome.prediction_id == prediction_id
                    )
                ).all()
            )
            for row in outcomes:
                step = int(row["step_day"])
                if step in existing_steps:
                    continue
                sess.add(
                    ActualMarketOutcome(
                        prediction_id=prediction_id,
                        step_day=step,
                        trading_date=row["trading_date"],
                        open_price=float(row["open_price"]),
                        high_price=float(row["high_price"]),
                        low_price=float(row["low_price"]),
                        close_price=float(row["close_price"]),
                        volume=float(row.get("volume", 0.0)),
                        actual_ema_20=row.get("actual_ema_20"),
                        actual_ema_50=row.get("actual_ema_50"),
                        actual_ema_200=row.get("actual_ema_200"),
                        actual_sma_20=row.get("actual_sma_20"),
                        actual_sma_50=row.get("actual_sma_50"),
                        actual_sma_200=row.get("actual_sma_200"),
                        actual_rsi_14=row.get("actual_rsi_14"),
                        actual_macd=row.get("actual_macd"),
                        actual_macd_signal=row.get("actual_macd_signal"),
                    )
                )
                inserted += 1
        return inserted

    def record_evaluation(self, eval_data: dict[str, Any]) -> PredictionEvaluation:
        """Insert an evaluation record linked to an immutable prediction."""
        pred_id = str(eval_data["prediction_id"])
        with self._write_guard(), self.session() as sess:
            existing = sess.scalar(
                select(PredictionEvaluation).where(PredictionEvaluation.prediction_id == pred_id)
            )
            if existing is not None:
                return existing
            ev = PredictionEvaluation(
                prediction_id=pred_id,
                status=str(eval_data["status"]),
                evaluated_at=eval_data.get("evaluated_at", utc_now()),
                actual_price=eval_data.get("actual_price"),
                actual_direction=eval_data.get("actual_direction"),
                price_error=eval_data.get("price_error"),
                abs_error=eval_data.get("abs_error"),
                pct_error=eval_data.get("pct_error"),
                squared_error=eval_data.get("squared_error"),
                direction_correct=eval_data.get("direction_correct"),
                target_range_hit=eval_data.get("target_range_hit"),
                in_ci_80=eval_data.get("in_ci_80"),
                in_ci_95=eval_data.get("in_ci_95"),
                breakout_event_hit=eval_data.get("breakout_event_hit"),
                invalidation_triggered=eval_data.get("invalidation_triggered"),
                max_favorable_excursion_pct=eval_data.get("max_favorable_excursion_pct"),
                max_adverse_excursion_pct=eval_data.get("max_adverse_excursion_pct"),
                ema_20_abs_error=eval_data.get("ema_20_abs_error"),
                ema_50_abs_error=eval_data.get("ema_50_abs_error"),
                ema_200_abs_error=eval_data.get("ema_200_abs_error"),
                rsi_abs_error=eval_data.get("rsi_abs_error"),
                baseline_unchanged_abs_error=eval_data.get("baseline_unchanged_abs_error"),
                baseline_trend_abs_error=eval_data.get("baseline_trend_abs_error"),
                comparison_chart_html_path=eval_data.get("comparison_chart_html_path"),
                comparison_chart_png_path=eval_data.get("comparison_chart_png_path"),
                failure_diagnosis_json=json.dumps(eval_data.get("failure_diagnosis", {}), default=str),
                notes=str(eval_data.get("notes", "")),
            )
            sess.add(ev)
            sess.flush()
            return ev

    def query_prediction_history(
        self,
        date_from: date | None = None,
        date_to: date | None = None,
        ticker: str | None = None,
        sector: str | None = None,
        horizon_days: int | None = None,
        model_version: str | None = None,
        strategy_version: str | None = None,
        market_regime: str | None = None,
        status: str | None = None,
        prediction_origin: str | None = None,
        include_replay: bool = True,
    ) -> list[dict[str, Any]]:
        """Return denormalized prediction history records with strict origin filtering."""
        with self.session() as sess:
            stmt = (
                select(Prediction, PredictionEvaluation, ModelVersion, StrategyVersion)
                .outerjoin(PredictionEvaluation, Prediction.prediction_id == PredictionEvaluation.prediction_id)
                .join(ModelVersion, Prediction.model_version_id == ModelVersion.id)
                .join(StrategyVersion, Prediction.strategy_version_id == StrategyVersion.id)
            )
            if date_from:
                stmt = stmt.where(Prediction.data_as_of >= date_from)
            if date_to:
                stmt = stmt.where(Prediction.data_as_of <= date_to)
            if ticker:
                stmt = stmt.where(Prediction.ticker == ticker.upper())
            if sector:
                stmt = stmt.where(Prediction.sector == sector)
            if horizon_days:
                stmt = stmt.where(Prediction.horizon_days == int(horizon_days))
            if model_version:
                stmt = stmt.where(ModelVersion.version_tag == model_version)
            if strategy_version:
                stmt = stmt.where(StrategyVersion.version_tag == strategy_version)
            if market_regime:
                stmt = stmt.where(Prediction.market_regime.ilike(f"%{market_regime}%"))
            if prediction_origin and prediction_origin.lower() != "all":
                stmt = stmt.where(Prediction.prediction_origin == prediction_origin)
            elif not include_replay:
                stmt = stmt.where(Prediction.prediction_origin == "live_forward")
            stmt = stmt.order_by(Prediction.data_as_of.desc(), Prediction.ticker.asc(), Prediction.horizon_days.asc())

            rows: list[dict[str, Any]] = []
            for pred, ev, mv, sv in sess.execute(stmt).all():
                eval_status = "Pending" if ev is None else ev.status
                if ev is not None and ev.status == "evaluated":
                    result_label = "Correct" if ev.direction_correct else "Incorrect"
                elif ev is None:
                    result_label = "Pending"
                else:
                    result_label = ev.status.replace("_", " ").title()

                if status:
                    st_low = status.lower()
                    if st_low not in (eval_status.lower(), result_label.lower()):
                        continue

                reasons_obj = json.loads(pred.reasons_json or "{}")
                sel_model = pred.selected_model if pred.selected_model and pred.selected_model != "unknown" else reasons_obj.get("selected_model", "unknown")

                rows.append(
                    {
                        "prediction_id": pred.prediction_id,
                        "ticker": pred.ticker,
                        "company_name": pred.company_name,
                        "sector": pred.sector,
                        "prediction_date": pred.data_as_of.isoformat(),
                        "created_at": pred.created_at.isoformat() if pred.created_at else "",
                        "expiration_date": pred.expiration_date.isoformat(),
                        "horizon_days": pred.horizon_days,
                        "original_price": round(pred.current_price, 4),
                        "predicted_price": round(pred.predicted_price, 4),
                        "predicted_low": round(pred.predicted_price_low, 4),
                        "predicted_high": round(pred.predicted_price_high, 4),
                        "bullish_price": round(pred.bullish_price, 4),
                        "bearish_price": round(pred.bearish_price, 4),
                        "actual_price": round(ev.actual_price, 4) if ev and ev.actual_price is not None else None,
                        "price_error": round(ev.price_error, 4) if ev and ev.price_error is not None else None,
                        "abs_error": round(ev.abs_error, 4) if ev and ev.abs_error is not None else None,
                        "pct_error": round(ev.pct_error, 4) if ev and ev.pct_error is not None else None,
                        "squared_error": round(ev.squared_error, 6) if ev and ev.squared_error is not None else None,
                        "predicted_direction": pred.predicted_direction,
                        "actual_direction": ev.actual_direction if ev else None,
                        "direction_correct": ev.direction_correct if ev else None,
                        "target_range_hit": ev.target_range_hit if ev else None,
                        "in_ci_80": ev.in_ci_80 if ev else None,
                        "in_ci_95": ev.in_ci_95 if ev else None,
                        "breakout_score": pred.breakout_score,
                        "breakout_probability": pred.breakout_probability,
                        "breakout_level": pred.breakout_level,
                        "breakout_event_hit": ev.breakout_event_hit if ev else None,
                        "invalidation_level": pred.invalidation_level,
                        "invalidation_triggered": ev.invalidation_triggered if ev else None,
                        "predicted_ema_20": pred.predicted_ema_20,
                        "predicted_ema_50": pred.predicted_ema_50,
                        "predicted_ema_200": pred.predicted_ema_200,
                        "predicted_rsi": pred.predicted_rsi,
                        "predicted_macd": pred.predicted_macd,
                        "ema_20_abs_error": ev.ema_20_abs_error if ev else None,
                        "ema_50_abs_error": ev.ema_50_abs_error if ev else None,
                        "ema_200_abs_error": ev.ema_200_abs_error if ev else None,
                        "rsi_abs_error": ev.rsi_abs_error if ev else None,
                        "baseline_unchanged_abs_error": ev.baseline_unchanged_abs_error if ev else None,
                        "baseline_trend_abs_error": ev.baseline_trend_abs_error if ev else None,
                        "market_regime": pred.market_regime,
                        "data_freshness": pred.data_freshness,
                        "market_data_source": pred.market_data_source,
                        "status": eval_status,
                        "evaluation_result": result_label,
                        "model_version": mv.version_tag,
                        "selected_model": sel_model,
                        "setup_category": pred.setup_category,
                        "strategy_version": sv.version_tag,
                        "prediction_origin": pred.prediction_origin,
                        "original_chart_html_path": pred.original_chart_html_path,
                        "original_chart_png_path": pred.original_chart_png_path,
                        "original_chart_html_sha256": pred.original_chart_html_sha256,
                        "original_chart_png_sha256": pred.original_chart_png_sha256,
                        "comparison_chart_html_path": ev.comparison_chart_html_path if ev else None,
                        "comparison_chart_png_path": ev.comparison_chart_png_path if ev else None,
                        "is_replay": (pred.prediction_origin == "historical_replay"),
                        "reasons": reasons_obj,
                    }
                )
            return rows

    def record_report(
        self,
        report_type: str,
        report_date: date,
        title: str,
        run_id: str | None = None,
        markdown_path: str | None = None,
        html_path: str | None = None,
        pdf_path: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> HistoricalReport:
        with self._write_guard(), self.session() as sess:
            rep = HistoricalReport(
                report_id=str(uuid.uuid4()),
                run_id=run_id,
                report_type=report_type,
                report_date=report_date,
                title=title,
                markdown_path=markdown_path,
                html_path=html_path,
                pdf_path=pdf_path,
                metadata_json=json.dumps(metadata or {}, default=str),
            )
            sess.add(rep)
            sess.flush()
            return rep

    def create_event_prediction(self, data: dict[str, Any]) -> str:
        """Persist an immutable Engine B BreakoutEventPrediction row."""
        eid = data.get("event_pred_id") or str(uuid.uuid4())
        origin = data.get("prediction_origin", "live_forward")
        if origin not in VALID_ORIGINS:
            raise ValueError(f"Invalid prediction_origin '{origin}'")
        as_of = data["data_as_of"]
        horizon = int(data["horizon_days"])
        exp_date = data.get("expiration_date") or compute_trading_dates(as_of, horizon)[-1]

        with self._write_guard(), self.session() as sess:
            row = BreakoutEventPrediction(
                event_pred_id=eid,
                ticker=str(data["ticker"]).upper(),
                sector=str(data.get("sector", "Unknown")),
                created_at=data.get("created_at", utc_now()),
                data_as_of=as_of,
                horizon_days=horizon,
                return_threshold_pct=float(data["return_threshold_pct"]),
                target_type=str(data.get("target_type", "realized")),
                expiration_date=exp_date,
                current_price=float(data["current_price"]),
                breakout_level=data.get("breakout_level"),
                raw_probability=data.get("raw_probability"),
                calibrated_probability=data.get("calibrated_probability"),
                is_calibrated=bool(data.get("is_calibrated", False)),
                lifecycle_stage=str(data.get("lifecycle_stage", "other")),
                cluster_id=data.get("cluster_id"),
                cluster_label=str(data.get("cluster_label", "unassigned")),
                top_shap_features_json=json.dumps(data.get("top_shap_features", []), default=str),
                model_version_id=int(data["model_version_id"]),
                strategy_version_id=int(data["strategy_version_id"]),
                selected_model=str(data.get("selected_model", "unknown")),
                prediction_origin=origin,
                input_data_hash=str(data.get("input_data_hash", "")),
            )
            sess.add(row)
            sess.flush()
        return eid

    def get_pending_event_predictions(self) -> list[BreakoutEventPrediction]:
        with self.session() as sess:
            ev_sub = select(BreakoutEventEvaluation.event_pred_id)
            stmt = select(BreakoutEventPrediction).where(
                BreakoutEventPrediction.event_pred_id.notin_(ev_sub)
            )
            return list(sess.scalars(stmt).all())

    def record_event_evaluation(self, data: dict[str, Any]) -> BreakoutEventEvaluation:
        eid = str(data["event_pred_id"])
        with self._write_guard(), self.session() as sess:
            existing = sess.scalar(
                select(BreakoutEventEvaluation).where(BreakoutEventEvaluation.event_pred_id == eid)
            )
            if existing is not None:
                return existing
            ev = BreakoutEventEvaluation(
                event_pred_id=eid,
                status=str(data["status"]),
                evaluated_at=data.get("evaluated_at", utc_now()),
                actual_realized_return_pct=data.get("actual_realized_return_pct"),
                actual_mfe_pct=data.get("actual_mfe_pct"),
                actual_mae_pct=data.get("actual_mae_pct"),
                event_occurred=data.get("event_occurred"),
                brier_contribution=data.get("brier_contribution"),
                notes=str(data.get("notes", "")),
            )
            sess.add(ev)
            sess.flush()
            return ev

    def query_event_predictions(self, prediction_origin: str | None = None) -> list[dict[str, Any]]:
        with self.session() as sess:
            stmt = select(BreakoutEventPrediction, BreakoutEventEvaluation).outerjoin(
                BreakoutEventEvaluation,
                BreakoutEventPrediction.event_pred_id == BreakoutEventEvaluation.event_pred_id,
            )
            if prediction_origin and prediction_origin != "all":
                stmt = stmt.where(BreakoutEventPrediction.prediction_origin == prediction_origin)
            stmt = stmt.order_by(BreakoutEventPrediction.data_as_of.desc(), BreakoutEventPrediction.calibrated_probability.desc())
            out = []
            for p, ev in sess.execute(stmt).all():
                out.append(
                    {
                        "event_pred_id": p.event_pred_id,
                        "ticker": p.ticker,
                        "sector": p.sector,
                        "data_as_of": p.data_as_of.isoformat(),
                        "expiration_date": p.expiration_date.isoformat(),
                        "horizon_days": p.horizon_days,
                        "return_threshold_pct": p.return_threshold_pct,
                        "target_type": p.target_type,
                        "current_price": p.current_price,
                        "calibrated_probability": p.calibrated_probability,
                        "is_calibrated": p.is_calibrated,
                        "lifecycle_stage": p.lifecycle_stage,
                        "cluster_label": p.cluster_label,
                        "selected_model": p.selected_model,
                        "prediction_origin": p.prediction_origin,
                        "status": "Pending" if ev is None else ev.status,
                        "event_occurred": ev.event_occurred if ev else None,
                        "actual_realized_return_pct": ev.actual_realized_return_pct if ev else None,
                    }
                )
            return out
