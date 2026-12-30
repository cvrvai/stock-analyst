"""Continuous outcome verification, performance slicing, and Model Improvement Governance."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from charts import generate_prediction_vs_actual_chart
from common import get_logger, latest_closed_trading_session, utc_now
from indicators import compute_all_indicators
from market_data import BaseMarketDataProvider, DataUnavailableError
from storage import PredictionRepository

logger = get_logger("stock_analyst.evaluation")


def _direction_label(start_price: float, end_price: float, flat_band_pct: float = 0.35) -> str:
    pct = (end_price / max(start_price, 1e-9) - 1.0) * 100.0
    if pct > flat_band_pct:
        return "Bullish"
    if pct < -flat_band_pct:
        return "Bearish"
    return "Neutral"


def evaluate_pending_predictions(
    repo: PredictionRepository,
    market_provider: BaseMarketDataProvider,
    as_of_date: date | None = None,
    generate_charts: bool = True,
    include_replay: bool = True,
) -> dict[str, Any]:
    """Verify matured pending predictions against actual market closes WITHOUT mutating originals."""
    cutoff = as_of_date or latest_closed_trading_session()
    pending = repo.get_pending_predictions(include_replay=include_replay)

    matured = [p for p in pending if p.expiration_date <= cutoff]
    summary = {
        "as_of_date": cutoff.isoformat(),
        "total_pending_before": len(pending),
        "matured_count": len(matured),
        "evaluated": 0,
        "invalidated": 0,
        "data_unavailable": 0,
        "results": [],
    }

    # Cache fetched ticker OHLCV inside this evaluation pass
    ticker_cache: dict[str, pd.DataFrame] = {}

    for pred in matured:
        tkr = pred.ticker
        if tkr not in ticker_cache:
            try:
                pkt = market_provider.get_ohlcv(tkr, timeframe="1D", period="3y")
                ind = compute_all_indicators(pkt.df)
                idx = pd.to_datetime(ind.index)
                if idx.tz is not None:
                    idx = idx.tz_localize(None)
                ind.index = idx.normalize()
                ticker_cache[tkr] = ind
            except DataUnavailableError as exc:
                logger.warning("Cannot evaluate %s (%s): %s", pred.prediction_id[:8], tkr, exc)
                repo.record_evaluation(
                    {
                        "prediction_id": pred.prediction_id,
                        "status": "data_unavailable",
                        "evaluated_at": utc_now(),
                        "notes": str(exc),
                    }
                )
                summary["data_unavailable"] += 1
                continue

        ind_df = ticker_cache[tkr]
        anchor_ts = pd.Timestamp(pred.data_as_of)
        exp_ts = pd.Timestamp(pred.expiration_date)
        hist_slice = ind_df.loc[ind_df.index <= anchor_ts]
        post_slice = ind_df.loc[(ind_df.index > anchor_ts) & (ind_df.index <= exp_ts)]

        if hist_slice.empty or len(post_slice) < pred.horizon_days:
            # Data missing for full horizon
            if post_slice.empty:
                repo.record_evaluation(
                    {
                        "prediction_id": pred.prediction_id,
                        "status": "data_unavailable",
                        "evaluated_at": utc_now(),
                        "notes": f"No actual trading bars found between {pred.data_as_of} and {pred.expiration_date}",
                    }
                )
                summary["data_unavailable"] += 1
                continue

        # Record realized outcomes step-by-step
        actual_rows: list[dict[str, Any]] = []
        for step_idx, (ts, row) in enumerate(post_slice.iloc[: pred.horizon_days].iterrows(), start=1):
            actual_rows.append(
                {
                    "step_day": step_idx,
                    "trading_date": ts.date(),
                    "open_price": float(row["Open"]),
                    "high_price": float(row["High"]),
                    "low_price": float(row["Low"]),
                    "close_price": float(row["Close"]),
                    "volume": float(row["Volume"]),
                    "actual_ema_20": float(row["ema_20"]) if pd.notna(row["ema_20"]) else None,
                    "actual_ema_50": float(row["ema_50"]) if pd.notna(row["ema_50"]) else None,
                    "actual_ema_200": float(row["ema_200"]) if pd.notna(row["ema_200"]) else None,
                    "actual_sma_20": float(row["sma_20"]) if "sma_20" in row and pd.notna(row["sma_20"]) else None,
                    "actual_sma_50": float(row["sma_50"]) if "sma_50" in row and pd.notna(row["sma_50"]) else None,
                    "actual_sma_200": float(row["sma_200"]) if "sma_200" in row and pd.notna(row["sma_200"]) else None,
                    "actual_rsi_14": float(row["rsi_14"]) if pd.notna(row["rsi_14"]) else None,
                    "actual_macd": float(row["macd"]) if pd.notna(row["macd"]) else None,
                    "actual_macd_signal": float(row["macd_signal"]) if pd.notna(row["macd_signal"]) else None,
                }
            )
        repo.record_actual_outcomes(pred.prediction_id, actual_rows)

        final_bar = post_slice.iloc[min(pred.horizon_days - 1, len(post_slice) - 1)]
        actual_price = float(final_bar["Close"])
        actual_dir = _direction_label(pred.current_price, actual_price)

        price_error = pred.predicted_price - actual_price
        abs_error = abs(price_error)
        pct_error = abs_error / max(actual_price, 1e-9) * 100.0
        sq_error = price_error**2

        direction_correct = (actual_dir == pred.predicted_direction) or (
            pred.predicted_direction == "Bullish" and actual_price > pred.current_price
        ) or (
            pred.predicted_direction == "Bearish" and actual_price < pred.current_price
        )
        # Strict neutral band handling
        if pred.predicted_direction == "Neutral":
            direction_correct = actual_dir == "Neutral"

        target_range_hit = bool(pred.predicted_price_low <= actual_price <= pred.predicted_price_high)
        in_ci_80 = target_range_hit
        in_ci_95 = False
        if pred.price_points:
            pt_end = pred.price_points[min(pred.horizon_days - 1, len(pred.price_points) - 1)]
            in_ci_80 = bool(pt_end.ci_lower_80 <= actual_price <= pt_end.ci_upper_80)
            in_ci_95 = bool(pt_end.ci_lower_95 <= actual_price <= pt_end.ci_upper_95)

        high_max = float(post_slice["High"].max())
        low_min = float(post_slice["Low"].min())
        mfe_pct = (high_max / max(pred.current_price, 1e-9) - 1.0) * 100.0
        mae_pct = (low_min / max(pred.current_price, 1e-9) - 1.0) * 100.0

        breakout_hit = None
        if pred.breakout_level is not None:
            breakout_hit = bool(high_max >= pred.breakout_level)

        invalidated = False
        if pred.invalidation_level is not None:
            invalidated = bool(float(post_slice["Close"].min()) < pred.invalidation_level)

        # Indicator errors
        e20_err = abs(pred.predicted_ema_20 - float(final_bar["ema_20"])) if pred.predicted_ema_20 is not None and pd.notna(final_bar["ema_20"]) else None
        e50_err = abs(pred.predicted_ema_50 - float(final_bar["ema_50"])) if pred.predicted_ema_50 is not None and pd.notna(final_bar["ema_50"]) else None
        e200_err = abs(pred.predicted_ema_200 - float(final_bar["ema_200"])) if pred.predicted_ema_200 is not None and pd.notna(final_bar["ema_200"]) else None
        rsi_err = abs(pred.predicted_rsi - float(final_bar["rsi_14"])) if pred.predicted_rsi is not None and pd.notna(final_bar["rsi_14"]) else None

        base_unch_err = abs(pred.current_price - actual_price)
        base_trend_err = abs(pred.baseline_trend_price - actual_price) if pred.baseline_trend_price is not None else None

        # Determine status (separate Invalidated vs Evaluated)
        status = "invalidated" if (invalidated and not breakout_hit) else "evaluated"

        # Generate immutable Prediction vs. Actual chart
        cmp_html = None
        cmp_png = None
        if generate_charts and not hist_slice.empty:
            bundle = repo.get_prediction_bundle(pred.prediction_id)
            if bundle:
                chart_res = generate_prediction_vs_actual_chart(
                    ticker=pred.ticker,
                    prediction_id=pred.prediction_id,
                    hist_df=hist_slice,
                    original_price_points=bundle["price_points"],
                    original_indicator_points=bundle["indicator_points"],
                    actual_outcomes=bundle["actual_outcomes"],
                    summary_stats={
                        "horizon_days": pred.horizon_days,
                        "predicted_price": pred.predicted_price,
                        "actual_price": actual_price,
                        "pct_error": pct_error,
                        "direction_correct": direction_correct,
                        "selected_model": pred.selected_model,
                        "status": status,
                    },
                    breakout_level=pred.breakout_level,
                )
                cmp_html = chart_res["html_path"]
                cmp_png = chart_res["png_path"]

        diagnosis = {}
        if not direction_correct or pct_error > 5.0:
            causes = []
            if invalidated:
                causes.append("Setup invalidation level breached intra-horizon")
            if abs(mfe_pct) > 6.0 or abs(mae_pct) > 6.0:
                causes.append("High realized volatility / potential event gap")
            if base_unch_err < abs_error:
                causes.append("Model underperformed naive unchanged-price baseline")
            diagnosis = {
                "flagged": True,
                "likely_causes": causes or ["Regime noise / directional drift miss"],
                "market_regime": pred.market_regime,
            }

        repo.record_evaluation(
            {
                "prediction_id": pred.prediction_id,
                "status": status,
                "evaluated_at": utc_now(),
                "actual_price": round(actual_price, 4),
                "actual_direction": actual_dir,
                "price_error": round(price_error, 4),
                "abs_error": round(abs_error, 4),
                "pct_error": round(pct_error, 4),
                "squared_error": round(sq_error, 6),
                "direction_correct": bool(direction_correct),
                "target_range_hit": bool(target_range_hit),
                "in_ci_80": bool(in_ci_80),
                "in_ci_95": bool(in_ci_95),
                "breakout_event_hit": breakout_hit,
                "invalidation_triggered": invalidated,
                "max_favorable_excursion_pct": round(mfe_pct, 2),
                "max_adverse_excursion_pct": round(mae_pct, 2),
                "ema_20_abs_error": round(e20_err, 4) if e20_err is not None else None,
                "ema_50_abs_error": round(e50_err, 4) if e50_err is not None else None,
                "ema_200_abs_error": round(e200_err, 4) if e200_err is not None else None,
                "rsi_abs_error": round(rsi_err, 2) if rsi_err is not None else None,
                "baseline_unchanged_abs_error": round(base_unch_err, 4),
                "baseline_trend_abs_error": round(base_trend_err, 4) if base_trend_err is not None else None,
                "comparison_chart_html_path": cmp_html,
                "comparison_chart_png_path": cmp_png,
                "failure_diagnosis": diagnosis,
            }
        )
        summary[status] += 1
        summary["results"].append(
            {
                "prediction_id": pred.prediction_id,
                "ticker": pred.ticker,
                "horizon_days": pred.horizon_days,
                "predicted": pred.predicted_price,
                "actual": round(actual_price, 2),
                "pct_error": round(pct_error, 2),
                "direction_correct": bool(direction_correct),
                "status": status,
            }
        )

    return summary


def _aggregate_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    closed_all = [r for r in rows if r["status"] in ("evaluated", "invalidated") and r["actual_price"] is not None]
    eval_only = [r for r in closed_all if r["status"] == "evaluated"]
    inv_only = [r for r in closed_all if r["status"] == "invalidated"]
    dir_calls_only = [r for r in closed_all if r.get("predicted_direction") in ("Bullish", "Bearish")]

    if not closed_all:
        return {
            "count": 0,
            "n_evaluated": 0,
            "n_invalidated": 0,
            "n_directional_calls": 0,
            "mae": None,
            "rmse": None,
            "mape_pct": None,
            "dir_acc_pct": None,
            "evaluated_only_dir_acc_pct": None,
            "including_invalidated_dir_acc_pct": None,
            "directional_calls_only_acc_pct": None,
        }

    abs_e = np.array([r["abs_error"] for r in closed_all if r["abs_error"] is not None], dtype=float)
    sq_e = np.array([r["squared_error"] for r in closed_all if r["squared_error"] is not None], dtype=float)
    pct_e = np.array([r["pct_error"] for r in closed_all if r["pct_error"] is not None], dtype=float)
    dirs_all = np.array([1 if r["direction_correct"] else 0 for r in closed_all if r["direction_correct"] is not None], dtype=float)
    dirs_eval = np.array([1 if r["direction_correct"] else 0 for r in eval_only if r["direction_correct"] is not None], dtype=float)
    dirs_calls = np.array([1 if r["direction_correct"] else 0 for r in dir_calls_only if r["direction_correct"] is not None], dtype=float)

    ci80 = [1 if r["in_ci_80"] else 0 for r in closed_all if r["in_ci_80"] is not None]
    ci95 = [1 if r["in_ci_95"] else 0 for r in closed_all if r["in_ci_95"] is not None]
    e20 = [r["ema_20_abs_error"] for r in closed_all if r["ema_20_abs_error"] is not None]
    rsi_e = [r["rsi_abs_error"] for r in closed_all if r["rsi_abs_error"] is not None]
    b_unch = [r["baseline_unchanged_abs_error"] for r in closed_all if r["baseline_unchanged_abs_error"] is not None]
    b_tr = [r["baseline_trend_abs_error"] for r in closed_all if r["baseline_trend_abs_error"] is not None]

    # Breakout stats (for predictions where breakout_score >= 60)
    brk_rows = [r for r in closed_all if r.get("breakout_event_hit") is not None]
    brk_pred_pos = [r for r in brk_rows if (r.get("breakout_score") or 0) >= 60]
    tp = sum(1 for r in brk_pred_pos if r["breakout_event_hit"])
    fp = sum(1 for r in brk_pred_pos if not r["breakout_event_hit"])
    fn = sum(1 for r in brk_rows if (r.get("breakout_score") or 0) < 60 and r["breakout_event_hit"])

    beat_unch = None
    if len(b_unch) == len(abs_e) and len(abs_e) > 0:
        beat_unch = round(float(np.mean(abs_e < np.array(b_unch)) * 100.0), 1)

    inc_inv_acc = round(float(np.mean(dirs_all) * 100.0), 1) if len(dirs_all) else None
    eval_only_acc = round(float(np.mean(dirs_eval) * 100.0), 1) if len(dirs_eval) else None
    calls_only_acc = round(float(np.mean(dirs_calls) * 100.0), 1) if len(dirs_calls) else None

    return {
        "count": len(closed_all),
        "n_evaluated": len(eval_only),
        "n_invalidated": len(inv_only),
        "n_directional_calls": len(dir_calls_only),
        "correct_count": int(np.sum(dirs_all)) if len(dirs_all) else 0,
        "incorrect_count": int(len(dirs_all) - np.sum(dirs_all)) if len(dirs_all) else 0,
        "mae": round(float(np.mean(abs_e)), 4) if len(abs_e) else None,
        "rmse": round(float(np.sqrt(np.mean(sq_e))), 4) if len(sq_e) else None,
        "mape_pct": round(float(np.mean(pct_e)), 2) if len(pct_e) else None,
        "dir_acc_pct": inc_inv_acc,
        "including_invalidated_dir_acc_pct": inc_inv_acc,
        "evaluated_only_dir_acc_pct": eval_only_acc,
        "directional_calls_only_acc_pct": calls_only_acc,
        "ci_80_coverage_pct": round(float(np.mean(ci80) * 100.0), 1) if ci80 else None,
        "ci_95_coverage_pct": round(float(np.mean(ci95) * 100.0), 1) if ci95 else None,
        "ema_20_mae": round(float(np.mean(e20)), 4) if e20 else None,
        "rsi_mae": round(float(np.mean(rsi_e)), 2) if rsi_e else None,
        "baseline_unchanged_mae": round(float(np.mean(b_unch)), 4) if b_unch else None,
        "baseline_trend_mae": round(float(np.mean(b_tr)), 4) if b_tr else None,
        "beat_unchanged_pct": beat_unch,
        "breakout_precision_pct": round(tp / (tp + fp) * 100.0, 1) if (tp + fp) > 0 else None,
        "breakout_recall_pct": round(tp / (tp + fn) * 100.0, 1) if (tp + fn) > 0 else None,
        "false_breakout_rate_pct": round(fp / (tp + fp) * 100.0, 1) if (tp + fp) > 0 else None,
    }


def compute_performance_summary(
    repo: PredictionRepository,
    prediction_origin: str = "live_forward",
    include_replay: bool = False,
) -> dict[str, Any]:
    """Slice performance strictly for ONE prediction origin (never mixing origins silently).

    Pass `prediction_origin="all"` only when explicitly requesting an audit view.
    """
    eff_origin = "historical_replay" if (include_replay and prediction_origin == "live_forward") else prediction_origin
    rows = repo.query_prediction_history(prediction_origin=eff_origin)
    pending_count = sum(1 for r in rows if r["status"] == "Pending")

    def _slice(key_fn) -> dict[str, dict[str, Any]]:
        buckets: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            buckets.setdefault(str(key_fn(r)), []).append(r)
        return {k: _aggregate_group(v) for k, v in sorted(buckets.items())}

    overall = _aggregate_group(rows)
    return {
        "prediction_origin": eff_origin,
        "total_predictions": len(rows),
        "pending_predictions": pending_count,
        "overall": overall,
        "by_horizon": _slice(lambda r: f"{r['horizon_days']}D"),
        "by_model": _slice(lambda r: r.get("selected_model") or r["model_version"]),
        "by_model_and_horizon": _slice(lambda r: f"{r.get('selected_model') or r['model_version']} | {r['horizon_days']}D"),
        "by_strategy": _slice(lambda r: r["strategy_version"]),
        "by_sector": _slice(lambda r: r["sector"]),
        "by_regime": _slice(lambda r: r["market_regime"]),
        "largest_errors": sorted(
            [r for r in rows if r["pct_error"] is not None],
            key=lambda x: x["pct_error"],
            reverse=True,
        )[:5],
    }


def compute_segregated_performance(repo: PredictionRepository) -> dict[str, dict[str, Any]]:
    """Return strictly separated performance summaries for all 3 prediction origins."""
    return {
        "live_forward": compute_performance_summary(repo, prediction_origin="live_forward", include_replay=False),
        "historical_replay": compute_performance_summary(repo, prediction_origin="historical_replay", include_replay=False),
        "historical_backtest": compute_performance_summary(repo, prediction_origin="historical_backtest", include_replay=False),
    }


def generate_governance_recommendations(perf: dict[str, Any]) -> list[dict[str, str]]:
    """6-step Model Improvement Governance recommendations (never auto-modify production)."""
    recs: list[dict[str, str]] = []
    ov = perf.get("overall", {})
    if (ov.get("count") or 0) < 10:
        recs.append(
            {
                "area": "Sample Size",
                "severity": "Info",
                "finding": f"Only {ov.get('count', 0)} evaluated predictions available.",
                "recommendation": "Continue accumulating forward predictions across regimes before proposing production model or weight changes.",
                "approval_required": "Yes — keep v1.0.0 frozen.",
            }
        )
        return recs

    if ov.get("dir_acc_pct") is not None and ov["dir_acc_pct"] < 50.0:
        recs.append(
            {
                "area": "Forecasting Model",
                "severity": "Warning",
                "finding": f"Overall directional accuracy ({ov['dir_acc_pct']}%) is below 50%.",
                "recommendation": "Run controlled ablation comparing ARIMA, LightGBM quantile, and optional Chronos-Bolt on unseen walk-forward windows.",
                "approval_required": "Yes — requires explicit approval before promotion.",
            }
        )

    if ov.get("mae") is not None and ov.get("baseline_unchanged_mae") is not None and ov["mae"] > ov["baseline_unchanged_mae"]:
        recs.append(
            {
                "area": "Baseline Comparison",
                "severity": "Warning",
                "finding": f"Model MAE (${ov['mae']:.2f}) exceeded unchanged-price baseline (${ov['baseline_unchanged_mae']:.2f}).",
                "recommendation": "Shrink predicted drift magnitude toward 0 or widen regularization in ML regressors; validate on unseen data.",
                "approval_required": "Yes — requires explicit approval before promotion.",
            }
        )

    for hor, stats in perf.get("by_horizon", {}).items():
        if (stats.get("count") or 0) >= 5 and (stats.get("dir_acc_pct") or 100) < 45.0:
            recs.append(
                {
                    "area": f"Horizon {hor}",
                    "severity": "Notice",
                    "finding": f"Horizon {hor} directional accuracy is {stats['dir_acc_pct']}% (MAPE {stats['mape_pct']}%).",
                    "recommendation": f"Investigate feature lag and target volatility scaling specifically for {hor} predictions.",
                    "approval_required": "Yes — candidate test only.",
                }
            )

    if not recs:
        recs.append(
            {
                "area": "Production Status",
                "severity": "OK",
                "finding": "Models are performing within acceptable bounds relative to baselines.",
                "recommendation": "Maintain current production versions and continue monthly monitoring.",
                "approval_required": "None.",
            }
        )
    return recs
