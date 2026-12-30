"""Tests for CPU-first forecasting, backtest no-leakage, evaluation lifecycle, dashboard, and gate."""

from datetime import date

import numpy as np
import pandas as pd

from automation_gate import evaluate_gate
from backtest import run_walk_forward_backtest
from dashboard import build_prediction_dashboard
from evaluation import compute_performance_summary, evaluate_pending_predictions
from forecasting import generate_multi_horizon_forecast
from indicators import compute_ema, compute_rsi
from market_data import DataPacket
from storage import PredictionRepository


def _synthetic_df(n: int = 320, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2025-01-02", periods=n)
    rets = 0.0012 + rng.normal(0, 0.012, size=n)
    close = 150.0 * np.exp(np.cumsum(rets))
    high = close * (1.0 + rng.uniform(0.003, 0.015, size=n))
    low = close * (1.0 - rng.uniform(0.003, 0.015, size=n))
    open_ = close * (1.0 + rng.normal(0, 0.003, size=n))
    vol = rng.integers(800_000, 2_500_000, size=n).astype(float)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=dates)


def test_forecast_cpu_and_derived_indicators():
    df = _synthetic_df(280)
    fc = generate_multi_horizon_forecast("TEST", df, horizons=(1, 5, 10, 20), cv_splits=3, fast_mode=True)
    assert set(fc.horizon_summaries.keys()) == {1, 5, 10, 20}
    assert len(fc.price_points) == 20
    assert len(fc.indicator_points) == 60  # 20 days x 3 scenarios

    # Verify projected EMA20/RSI match appended series
    neut_closes = [p["neutral_price"] for p in fc.price_points]
    comb = pd.concat([df["Close"].reset_index(drop=True), pd.Series(neut_closes)], ignore_index=True)
    assert np.isclose(fc.horizon_summaries[10]["predicted_ema_20"], compute_ema(comb, 20).iloc[len(df) + 9], atol=1e-3)
    assert np.isclose(fc.horizon_summaries[10]["predicted_rsi"], compute_rsi(comb, 14).iloc[len(df) + 9], atol=1e-1)


def test_backtest_runs_with_costs_and_baselines():
    pmap = {"AAA": _synthetic_df(320, seed=1), "BBB": _synthetic_df(320, seed=2)}
    spy = _synthetic_df(320, seed=99)
    res = run_walk_forward_backtest(pmap, spy_df=spy, hold_days=10, save_report=False)
    assert res.n_tickers == 2
    assert "spy_buy_and_hold" in res.benchmark_metrics
    assert res.forecast_metrics["baseline_unchanged_mape_pct"] is not None
    assert len(res.disclosures) >= 3


class _StubProvider:
    def __init__(self, df: pd.DataFrame):
        self.df = df

    def get_ohlcv(self, ticker, timeframe="1D", period="3y", end_date=None):
        return DataPacket(
            ticker=ticker, timeframe=timeframe, df=self.df, source="stub",
            freshness="end-of-day", fetched_at=pd.Timestamp.utcnow().to_pydatetime(),
            data_as_of=self.df.index[-1].date(), data_hash="stubhash",
        )

    def get_ticker_info(self, ticker):
        return {}

    def get_news(self, ticker, limit=8):
        return []


def test_evaluation_lifecycle_and_dashboard(tmp_path):
    full_df = _synthetic_df(280, seed=12)
    cut_df = full_df.iloc[:-20].copy()
    repo = PredictionRepository(db_path=tmp_path / "eval.db")
    mv, sv = repo.seed_defaults()

    fc = generate_multi_horizon_forecast("MSFT", cut_df, horizons=(5,), cv_splits=2, fast_mode=True)
    h5 = fc.horizon_summaries[5]
    repo.create_prediction_bundle(
        prediction_data={
            "ticker": "MSFT", "company_name": "Microsoft", "sector": "Technology",
            "data_as_of": fc.data_as_of, "current_price": fc.current_price,
            "horizon_days": 5, "expiration_date": h5["expiration_date"],
            "predicted_price": h5["predicted_price"], "predicted_price_low": h5["predicted_low"],
            "predicted_price_high": h5["predicted_high"], "bullish_price": h5["bullish_price"],
            "bearish_price": h5["bearish_price"], "predicted_direction": h5["predicted_direction"],
            "predicted_ema_20": h5["predicted_ema_20"], "predicted_rsi": h5["predicted_rsi"],
            "breakout_score": 72.0, "model_version_id": mv.id, "strategy_version_id": sv.id,
        },
        price_points=[p for p in fc.price_points if p["step_day"] <= 5],
        indicator_points=[ip for ip in fc.indicator_points if ip["step_day"] <= 5],
    )

    ev_res = evaluate_pending_predictions(repo, _StubProvider(full_df), as_of_date=full_df.index[-1].date(), generate_charts=False)
    assert ev_res["matured_count"] == 1
    assert ev_res["evaluated"] + ev_res["invalidated"] == 1

    perf = compute_performance_summary(repo)
    assert perf["overall"]["count"] == 1
    dash = build_prediction_dashboard(repo, output_path=tmp_path / "dash.html")
    html_text = dash.read_text(encoding="utf-8")
    assert "MSFT" in html_text
    assert "Immutable Prediction Registry" in html_text
    assert "Live Forward Predictions" in html_text
    assert "Historical Replay" in html_text


def test_automation_gate_calendar_rules():
    # First Sunday of Dec 2026 is Dec 6
    assert evaluate_gate("monthly", date(2026, 12, 6))["should_run"] is True
    # Second Sunday of Dec 2026 is Dec 13 -> must NOT run
    assert evaluate_gate("monthly", date(2026, 12, 13))["should_run"] is False
    # Christmas 2026 -> NYSE holiday
    assert evaluate_gate("pre_market", date(2026, 12, 25))["should_run"] is False
    # Christmas Eve 2026 -> NYSE early close trading day
    eve = evaluate_gate("post_market", date(2026, 12, 24))
    assert eve["should_run"] is True
    assert eve["early_close"] is True
    # Regular Sunday check
    assert evaluate_gate("weekly", date(2026, 12, 27))["should_run"] is True
    assert evaluate_gate("weekly", date(2026, 12, 28))["should_run"] is False


def test_cli_run_job_gate_dry_run_respects_holidays_and_first_sunday():
    import json
    from typer.testing import CliRunner
    import cli

    runner = CliRunner()

    r_xmas = runner.invoke(cli.app, ["run-job", "--job", "pre_market", "--date", "2026-12-25", "--dry-run"])
    assert r_xmas.exit_code == 0, r_xmas.output
    d_xmas = json.loads(r_xmas.output)
    assert d_xmas["status"] == "dry_run"
    assert d_xmas["gate"]["should_run"] is False

    r_sun2 = runner.invoke(cli.app, ["run-job", "--job", "monthly", "--date", "2026-12-13", "--dry-run"])
    assert r_sun2.exit_code == 0, r_sun2.output
    assert json.loads(r_sun2.output)["gate"]["should_run"] is False

    r_sun1 = runner.invoke(cli.app, ["run-job", "--job", "monthly", "--date", "2026-12-06", "--dry-run"])
    assert r_sun1.exit_code == 0, r_sun1.output
    assert json.loads(r_sun1.output)["gate"]["should_run"] is True

    r_early = runner.invoke(cli.app, ["run-job", "--job", "post_market", "--date", "2026-11-27", "--dry-run"])
    assert r_early.exit_code == 0, r_early.output
    d_early = json.loads(r_early.output)
    assert d_early["gate"]["should_run"] is True
    assert d_early["gate"]["early_close"] is True
