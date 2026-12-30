"""Tests for immutable SQLite Prediction Registry, triggers, XNYS dates, and run locks."""

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from common import compute_trading_dates, is_trading_day
from storage import PredictionRepository


def _sample_bundle(mv_id: int, sv_id: int, as_of: date = date(2026, 11, 2)):
    tdates = compute_trading_dates(as_of, 5)
    pred = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "sector": "Technology",
        "data_as_of": as_of,
        "current_price": 220.0,
        "horizon_days": 5,
        "expiration_date": tdates[-1],
        "predicted_price": 225.0,
        "predicted_price_low": 218.0,
        "predicted_price_high": 232.0,
        "bullish_price": 230.0,
        "bearish_price": 216.0,
        "predicted_direction": "Bullish",
        "predicted_ema_20": 221.5,
        "predicted_ema_50": 218.0,
        "predicted_ema_200": 205.0,
        "predicted_rsi": 61.2,
        "predicted_macd": 1.15,
        "breakout_score": 74.0,
        "breakout_probability": None,
        "breakout_level": 224.0,
        "invalidation_level": 212.0,
        "model_version_id": mv_id,
        "strategy_version_id": sv_id,
        "input_data_hash": "abc123",
    }
    pts = [
        {
            "step_day": i + 1,
            "target_date": d,
            "neutral_price": 220.0 + (i + 1),
            "bullish_price": 221.0 + (i + 1) * 1.5,
            "bearish_price": 219.0 - (i + 1) * 0.5,
            "ci_lower_80": 218.0,
            "ci_upper_80": 232.0,
            "ci_lower_95": 214.0,
            "ci_upper_95": 236.0,
        }
        for i, d in enumerate(tdates)
    ]
    inds = [
        {
            "step_day": i + 1,
            "target_date": d,
            "scenario": "neutral",
            "ema_20": 220.5 + i * 0.2,
            "ema_50": 218.0 + i * 0.1,
            "ema_200": 205.0,
            "rsi_14": 58.0 + i,
            "macd": 1.0,
            "macd_signal": 0.8,
            "macd_hist": 0.2,
        }
        for i, d in enumerate(tdates)
    ]
    return pred, pts, inds


def test_immutability_triggers_block_update_and_delete(tmp_path):
    repo = PredictionRepository(db_path=tmp_path / "test space.db")
    mv, sv = repo.seed_defaults()
    pred, pts, inds = _sample_bundle(mv.id, sv.id)
    pid = repo.create_prediction_bundle(pred, pts, inds)

    # UPDATE on predictions must abort
    with pytest.raises(IntegrityError):
        with repo.engine.begin() as conn:
            conn.execute(text("UPDATE predictions SET predicted_price = 999.0 WHERE prediction_id = :pid"), {"pid": pid})

    # DELETE on predictions must abort
    with pytest.raises(IntegrityError):
        with repo.engine.begin() as conn:
            conn.execute(text("DELETE FROM predictions WHERE prediction_id = :pid"), {"pid": pid})

    # UPDATE on forecast_price_points must abort
    with pytest.raises(IntegrityError):
        with repo.engine.begin() as conn:
            conn.execute(text("UPDATE forecast_price_points SET neutral_price = 1.0 WHERE prediction_id = :pid"), {"pid": pid})

    # UPDATE on forecast_technical_indicators must abort
    with pytest.raises(IntegrityError):
        with repo.engine.begin() as conn:
            conn.execute(text("UPDATE forecast_technical_indicators SET rsi_14 = 10.0 WHERE prediction_id = :pid"), {"pid": pid})

    # Separate evaluation & actual_outcomes tables remain writable
    repo.record_actual_outcomes(pid, [{
        "step_day": 1, "trading_date": pts[0]["target_date"],
        "open_price": 220, "high_price": 222, "low_price": 219, "close_price": 221, "volume": 1000,
    }])
    repo.record_evaluation({"prediction_id": pid, "status": "evaluated", "actual_price": 226.0, "direction_correct": True})

    history = repo.query_prediction_history()
    assert len(history) == 1
    assert history[0]["predicted_price"] == 225.0
    assert history[0]["actual_price"] == 226.0
    assert history[0]["evaluation_result"] == "Correct"


def test_xnys_trading_calendar_skips_holidays():
    # Christmas 2026 (Friday Dec 25) is closed
    assert not is_trading_day(date(2026, 12, 25))
    dates = compute_trading_dates(date(2026, 12, 24), 2)
    assert date(2026, 12, 25) not in dates
    assert date(2026, 12, 26) not in dates
    assert date(2026, 12, 27) not in dates
    assert dates[0] == date(2026, 12, 28)


def test_run_lock_idempotency(tmp_path):
    repo = PredictionRepository(db_path=tmp_path / "lock.db")
    r1 = repo.acquire_run_lock("pre_market", date(2026, 12, 28), "pre_market:2026-12-28")
    r2 = repo.acquire_run_lock("pre_market", date(2026, 12, 28), "pre_market:2026-12-28")
    assert r1 is not None
    assert r2 is None
