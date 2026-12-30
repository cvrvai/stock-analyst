"""Phase 11 QA tests: origin segregation, chart SHA-256 integrity, RSI invariance, setup categories, metrics."""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from common import compute_trading_dates, get_screening_config
from evaluation import compute_segregated_performance
from forecasting import generate_multi_horizon_forecast, verify_forecast_indicators
from indicators import compute_rsi
from screener import classify_setup_category, score_stock
from indicators import analyze_ema_conditions, compute_all_indicators, detect_patterns
from storage import PredictionRepository


def _make_df(n: int = 260, drift: float = 0.001, seed: int = 5) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2025-01-02", periods=n)
    c = 100.0 * np.exp(np.cumsum(drift + rng.normal(0, 0.01, size=n)))
    return pd.DataFrame(
        {"Open": c * 0.999, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": np.full(n, 1_500_000.0)},
        index=dates,
    )


def _insert_pred(repo, mv_id, sv_id, origin, pred_dir, act_price, status="evaluated", chart_html=None, chart_png=None):
    as_of = date(2026, 11, 2)
    exp = compute_trading_dates(as_of, 5)[-1]
    pid = repo.create_prediction_bundle(
        prediction_data={
            "ticker": "TEST",
            "company_name": "Test Corp",
            "sector": "Technology",
            "data_as_of": as_of,
            "current_price": 100.0,
            "horizon_days": 5,
            "expiration_date": exp,
            "predicted_price": 105.0 if pred_dir == "Bullish" else (95.0 if pred_dir == "Bearish" else 100.0),
            "predicted_price_low": 96.0,
            "predicted_price_high": 108.0,
            "bullish_price": 107.0,
            "bearish_price": 94.0,
            "predicted_direction": pred_dir,
            "model_version_id": mv_id,
            "strategy_version_id": sv_id,
            "prediction_origin": origin,
            "selected_model": "baseline_trend" if pred_dir != "Neutral" else "baseline_unchanged",
            "original_chart_html_path": str(chart_html) if chart_html else None,
            "original_chart_png_path": str(chart_png) if chart_png else None,
        },
        price_points=[],
        indicator_points=[],
    )
    if act_price is not None:
        dir_ok = (pred_dir == "Bullish" and act_price > 100) or (pred_dir == "Bearish" and act_price < 100) or (pred_dir == "Neutral" and 99.65 <= act_price <= 100.35)
        repo.record_evaluation(
            {
                "prediction_id": pid,
                "status": status,
                "actual_price": act_price,
                "actual_direction": "Bullish" if act_price > 100 else "Bearish",
                "abs_error": abs(105.0 - act_price),
                "pct_error": abs(105.0 - act_price) / act_price * 100.0,
                "squared_error": (105.0 - act_price) ** 2,
                "direction_correct": dir_ok,
            }
        )
    return pid


def test_segregated_origins_and_3_directional_accuracy_views(tmp_path):
    repo = PredictionRepository(db_path=tmp_path / "seg.db")
    mv, sv = repo.seed_defaults()

    # Live forward: 1 pending (0 closed)
    _insert_pred(repo, mv.id, sv.id, "live_forward", "Bullish", None)
    # Historical replay: 1 eval correct, 1 eval neutral incorrect, 1 invalidated correct
    _insert_pred(repo, mv.id, sv.id, "historical_replay", "Bullish", 104.0, status="evaluated")
    _insert_pred(repo, mv.id, sv.id, "historical_replay", "Neutral", 94.0, status="evaluated")
    _insert_pred(repo, mv.id, sv.id, "historical_replay", "Bearish", 91.0, status="invalidated")
    # Historical backtest: 1 eval incorrect
    _insert_pred(repo, mv.id, sv.id, "historical_backtest", "Bullish", 92.0, status="evaluated")

    seg = compute_segregated_performance(repo)
    assert seg["live_forward"]["total_predictions"] == 1
    assert seg["live_forward"]["overall"]["count"] == 0

    rep = seg["historical_replay"]["overall"]
    assert rep["count"] == 3
    assert rep["n_evaluated"] == 2
    assert rep["n_invalidated"] == 1
    assert rep["n_directional_calls"] == 2
    assert rep["evaluated_only_dir_acc_pct"] == 50.0        # 1/2
    assert rep["including_invalidated_dir_acc_pct"] == 66.7  # 2/3
    assert rep["directional_calls_only_acc_pct"] == 100.0    # 2/2 (excludes Neutral!)

    assert seg["historical_backtest"]["overall"]["count"] == 1
    assert seg["historical_backtest"]["overall"]["including_invalidated_dir_acc_pct"] == 0.0


def test_chart_sha256_integrity_check(tmp_path):
    html_p = tmp_path / "orig.html"
    png_p = tmp_path / "orig.png"
    html_p.write_text("<html>original</html>", encoding="utf-8")
    png_p.write_bytes(b"\x89PNG\r\n\x1a\nORIGINAL")

    repo = PredictionRepository(db_path=tmp_path / "sha.db")
    mv, sv = repo.seed_defaults()
    pid = _insert_pred(repo, mv.id, sv.id, "live_forward", "Bullish", None, chart_html=html_p, chart_png=png_p)

    check_ok = repo.verify_chart_integrity(pid)
    assert check_ok["valid"] is True
    assert check_ok["html_sha256_match"] is True
    assert check_ok["png_sha256_match"] is True

    # Simulate external tampering (remove read-only then modify)
    import os, stat
    os.chmod(html_p, stat.S_IWRITE | stat.S_IREAD)
    html_p.write_text("<html>TAMPERED</html>", encoding="utf-8")
    check_bad = repo.verify_chart_integrity(pid)
    assert check_bad["valid"] is False
    assert check_bad["html_sha256_match"] is False


def test_wilder_rsi_mathematical_invariance_and_forecast_verification():
    df = _make_df(260, drift=0.002)
    hist_c = df["Close"]
    # When all future closes equal last close (unchanged-price baseline), Wilder RSI is mathematically unchanged
    flat_ext = pd.concat([hist_c.reset_index(drop=True), pd.Series([float(hist_c.iloc[-1])] * 10)], ignore_index=True)
    rsi_now = float(compute_rsi(hist_c, 14).iloc[-1])
    rsi_flat_10 = float(compute_rsi(flat_ext, 14).iloc[-1])
    assert abs(rsi_now - rsi_flat_10) < 1e-6

    fc = generate_multi_horizon_forecast("TEST", df, horizons=(1, 5, 10, 20), cv_splits=2, fast_mode=True)
    ver = verify_forecast_indicators(hist_c, fc)
    assert ver["passed"] is True
    assert "bullish_rsi" in fc.horizon_summaries[10]
    assert "bearish_rsi" in fc.horizon_summaries[10]
    assert fc.horizon_summaries[10]["bullish_rsi"] > fc.horizon_summaries[10]["bearish_rsi"]


def test_weak_volume_never_confirmed_breakout_and_risk_coherence():
    cfg = get_screening_config()
    ema_ok = {"alignment": "bullish_aligned", "price_above_ema50": True, "price_above_ema200": True, "compression": True}

    # Above resistance with weak volume (RVOL 0.65) -> Breakout awaiting confirmation, NOT Confirmed breakout!
    slug_weak, _ = classify_setup_category(102.0, 100.0, 0.65, {"breakout"}, ema_ok, 75.0, 2.0, [], cfg)
    assert slug_weak == "breakout_awaiting_confirmation"

    # Above resistance with strong volume (RVOL 1.50) + R:R >= 1.5 -> Confirmed breakout
    slug_conf, _ = classify_setup_category(102.0, 100.0, 1.50, {"breakout"}, ema_ok, 75.0, 2.0, [], cfg)
    assert slug_conf == "confirmed_breakout"

    # False breakout -> Failed breakout
    slug_fail, _ = classify_setup_category(99.0, 100.0, 1.50, {"false_breakout"}, ema_ok, 75.0, 2.0, [], cfg)
    assert slug_fail == "failed_breakout"

    # Check risk coherence: stock with imminent earnings CANNOT be tagged Low Risk
    df = _make_df(240, drift=0.002)
    ind = compute_all_indicators(df)
    sc = score_stock(
        "RISK", ind, analyze_ema_conditions(ind), detect_patterns(ind),
        {"company_name": "Risk", "sector": "Technology", "market_cap": 5e10, "fundamental_score": 60, "earnings_risk": True, "days_to_earnings": 3},
        55.0, cfg=cfg,
    )
    assert sc["risk_level"] != "Low"
    assert sc["stop_distance_pct"] <= 10.0
