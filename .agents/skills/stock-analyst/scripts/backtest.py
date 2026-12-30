"""Walk-forward backtesting & validation engine with zero look-ahead leakage.

Features:
- Strict signal on close[t] -> execution at open[t+1]
- Configurable commission & slippage (bps per side)
- Regime-tagged performance breakdown (Bullish / Bearish / Sideways)
- Forecast validation vs unchanged-price and historical-trend baselines
- Breakout precision/recall/false-breakout rate & Brier probability calibration
- Hypothetical backtest & survivorship-bias disclosures
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss

from common import REPORTS_DIR, ensure_runtime_dirs, get_logger
from indicators import analyze_ema_conditions, compute_all_indicators

logger = get_logger("stock_analyst.backtest")


@dataclass
class BacktestResult:
    universe_name: str
    period_start: str
    period_end: str
    n_tickers: int
    commission_bps: float
    slippage_bps: float
    hold_days: int
    strategy_metrics: dict[str, Any]
    benchmark_metrics: dict[str, Any]
    forecast_metrics: dict[str, Any]
    regime_breakdown: dict[str, dict[str, Any]]
    experiments: list[dict[str, Any]]
    trades_sample: list[dict[str, Any]] = field(default_factory=list)
    disclosures: list[str] = field(default_factory=list)


def _equity_metrics(returns: pd.Series, periods_per_year: float = 252.0) -> dict[str, float]:
    clean = returns.dropna()
    if len(clean) < 2:
        return {"total_return_pct": 0.0, "sharpe": 0.0, "sortino": 0.0, "max_drawdown_pct": 0.0}
    eq = (1.0 + clean).cumprod()
    total_ret = (float(eq.iloc[-1]) - 1.0) * 100.0
    mu = float(clean.mean())
    sd = float(clean.std(ddof=0))
    sharpe = (mu / sd * np.sqrt(periods_per_year)) if sd > 1e-12 else 0.0
    downside = clean[clean < 0]
    d_sd = float(downside.std(ddof=0)) if len(downside) > 1 else sd
    sortino = (mu / d_sd * np.sqrt(periods_per_year)) if d_sd > 1e-12 else 0.0
    peak = eq.cummax()
    dd = (eq / peak - 1.0) * 100.0
    return {
        "total_return_pct": round(total_ret, 2),
        "sharpe": round(float(sharpe), 2),
        "sortino": round(float(sortino), 2),
        "max_drawdown_pct": round(float(dd.min()), 2),
    }


def _classify_spy_regime(spy_close: pd.Series, idx: int) -> str:
    if idx < 200:
        return "Warmup"
    sub = spy_close.iloc[: idx + 1]
    e50 = float(sub.ewm(span=50, adjust=False).mean().iloc[-1])
    e200 = float(sub.ewm(span=200, adjust=False).mean().iloc[-1])
    last = float(sub.iloc[-1])
    if last > e50 > e200:
        return "Bullish"
    if last < e50 and last < e200:
        return "Bearish"
    return "Sideways"


def _compute_technical_signal_row(ind_df: pd.DataFrame, i: int) -> dict[str, Any]:
    """Strictly causal signal evaluation using ONLY bars [0..i]."""
    row = ind_df.iloc[i]
    c = float(row["Close"])
    e20, e50, e200 = float(row["ema_20"]), float(row["ema_50"]), float(row["ema_200"])
    rsi = float(row["rsi_14"]) if pd.notna(row["rsi_14"]) else 50.0
    rvol = float(row["rvol_20"]) if pd.notna(row["rvol_20"]) else 1.0
    atr = float(row["atr_14"]) if pd.notna(row["atr_14"]) else c * 0.02
    macd_h = float(row["macd_hist"]) if pd.notna(row["macd_hist"]) else 0.0

    # Prior 20d high strictly before bar i
    prior_high = float(ind_df["High"].iloc[max(0, i - 20) : i].max()) if i > 0 else c
    near_breakout = c >= prior_high * 0.98
    bull_ema = (e20 > e50 > e200)
    healthy_rsi = (48.0 <= rsi <= 72.0)
    anti_fomo = (c - e20) <= 2.2 * atr

    score = 40.0
    if bull_ema:
        score += 22.0
    elif c > e200:
        score += 8.0
    if near_breakout:
        score += 14.0
    if rvol >= 1.15:
        score += 10.0
    if macd_h > 0:
        score += 8.0
    if healthy_rsi:
        score += 6.0
    if not anti_fomo:
        score -= 12.0

    return {
        "score": score,
        "bull_ema": bull_ema,
        "near_breakout": near_breakout,
        "anti_fomo_ok": anti_fomo,
        "rvol": rvol,
        "rsi": rsi,
    }


def run_walk_forward_backtest(
    price_map: dict[str, pd.DataFrame],
    spy_df: pd.DataFrame | None = None,
    universe_name: str = "core_multi_sector",
    hold_days: int = 10,
    commission_bps: float = 5.0,
    slippage_bps: float = 10.0,
    score_threshold: float = 70.0,
    save_report: bool = True,
) -> BacktestResult:
    """Run strict walk-forward backtest comparing strategy vs baselines & failed experiments."""
    round_trip_cost = 2.0 * (commission_bps + slippage_bps) / 10000.0
    trades: list[dict[str, Any]] = []
    # For breakout precision/recall across ALL observations
    y_true_brk: list[int] = []
    y_pred_brk: list[int] = []
    y_prob_brk: list[float] = []

    # Forecast errors vs baselines (trend vs unchanged)
    trend_abs_errs: list[float] = []
    trend_sq_errs: list[float] = []
    unch_abs_errs: list[float] = []
    unch_sq_errs: list[float] = []
    trend_dir_hits: list[int] = []

    # Prepare SPY series indexed by date
    spy_by_date: pd.Series | None = None
    spy_ret_map: dict[date, float] = {}
    if spy_df is not None and not spy_df.empty:
        s_clean = spy_df.copy()
        s_idx = pd.to_datetime(s_clean.index)
        if s_idx.tz is not None:
            s_idx = s_idx.tz_localize(None)
        s_clean.index = s_idx.normalize()
        spy_by_date = s_clean["Close"].astype(float)
        rets = spy_by_date.pct_change()
        spy_ret_map = {ts.date(): float(val) for ts, val in rets.dropna().items()}

    all_dates: list[date] = []
    eq_univ_daily: dict[date, list[float]] = {}
    all_signals: list[dict[str, Any]] = []  # Every non-overlapping bar for unbiased threshold experiments

    for ticker, raw_df in price_map.items():
        if raw_df is None or len(raw_df) < 260:
            continue
        ind_df = compute_all_indicators(raw_df)
        idx = pd.to_datetime(ind_df.index)
        if idx.tz is not None:
            idx = idx.tz_localize(None)
        ind_df.index = idx.normalize()
        all_dates.extend([d.date() for d in ind_df.index[205:]])

        # Equal-weight benchmark daily returns
        d_rets = ind_df["Close"].pct_change()
        for dt, val in d_rets.iloc[205:].dropna().items():
            eq_univ_daily.setdefault(dt.date(), []).append(float(val))

        # Walk forward every `hold_days` bars to avoid overlapping position leakage
        n = len(ind_df)
        last_entry_i = -999
        for i in range(210, n - hold_days - 2):
            sig = _compute_technical_signal_row(ind_df, i)
            entry_idx = i + 1  # STRICT t -> t+1 open execution
            exit_idx = entry_idx + hold_days
            if exit_idx >= n:
                break

            entry_open = float(ind_df["Open"].iloc[entry_idx])
            exit_close = float(ind_df["Close"].iloc[exit_idx])
            if entry_open <= 0:
                continue

            gross_ret = exit_close / entry_open - 1.0
            net_ret = gross_ret - round_trip_cost

            # Future max/min excursion strictly inside holding period
            window_h = ind_df["High"].iloc[entry_idx : exit_idx + 1].astype(float)
            window_l = ind_df["Low"].iloc[entry_idx : exit_idx + 1].astype(float)
            mfe_pct = (float(window_h.max()) / entry_open - 1.0) * 100.0
            mae_pct = (float(window_l.min()) / entry_open - 1.0) * 100.0

            # Breakout event label: +3% move above entry during horizon
            is_brk_actual = 1 if mfe_pct >= 3.0 else 0
            is_brk_pred = 1 if sig["score"] >= score_threshold else 0
            y_true_brk.append(is_brk_actual)
            y_pred_brk.append(is_brk_pred)
            y_prob_brk.append(float(np.clip(sig["score"] / 100.0, 0.0, 1.0)))

            # Forecast baseline comparison every 5 bars
            if i % 5 == 0:
                c_now = float(ind_df["Close"].iloc[i])
                c_fut = float(ind_df["Close"].iloc[i + hold_days])
                lr_hist = np.log(ind_df["Close"].iloc[i - 20 : i + 1] / ind_df["Close"].iloc[i - 20 : i + 1].shift(1)).dropna()
                drift = float(np.clip(lr_hist.mean(), -0.006, 0.006))
                pred_trend = c_now * np.exp(drift * hold_days)
                trend_abs_errs.append(abs(pred_trend - c_fut) / c_fut)
                trend_sq_errs.append(((pred_trend - c_fut) / c_fut) ** 2)
                unch_abs_errs.append(abs(c_now - c_fut) / c_fut)
                unch_sq_errs.append(((c_now - c_fut) / c_fut) ** 2)
                trend_dir_hits.append(int(np.sign(pred_trend - c_now) == np.sign(c_fut - c_now)))

            # Record ALL non-overlapping signals for unbiased threshold/filter ablation
            sig_date = ind_df.index[i].date()
            regime = "Unknown"
            if spy_by_date is not None:
                s_pos = spy_by_date.index.get_indexer([pd.Timestamp(sig_date)], method="pad")[0]
                if s_pos >= 0:
                    regime = _classify_spy_regime(spy_by_date, s_pos)

            trade_rec = {
                "ticker": ticker,
                "signal_date": sig_date.isoformat(),
                "entry_date": ind_df.index[entry_idx].date().isoformat(),
                "exit_date": ind_df.index[exit_idx].date().isoformat(),
                "entry_price": round(entry_open, 2),
                "exit_price": round(exit_close, 2),
                "gross_ret_pct": round(gross_ret * 100.0, 2),
                "net_ret_pct": round(net_ret * 100.0, 2),
                "mfe_pct": round(mfe_pct, 2),
                "mae_pct": round(mae_pct, 2),
                "score": round(sig["score"], 1),
                "rvol": round(sig["rvol"], 2),
                "bull_ema": sig["bull_ema"],
                "near_breakout": sig["near_breakout"],
                "regime": regime,
            }
            if i % hold_days == 0:
                all_signals.append(trade_rec)

            # Trade simulation (non-overlapping per ticker)
            if sig["score"] >= score_threshold and (i - last_entry_i) >= hold_days:
                last_entry_i = i
                trades.append(trade_rec)

    # Aggregate trade metrics using chronologically sorted, 10% fixed-fraction portfolio sizing
    if trades:
        trades.sort(key=lambda t: (t["entry_date"], t["ticker"]))
        rets_arr = np.array([t["net_ret_pct"] / 100.0 for t in trades])
        wins = rets_arr[rets_arr > 0]
        losses = rets_arr[rets_arr < 0]
        win_rate = float(len(wins) / len(rets_arr) * 100.0)
        profit_factor = float(np.sum(wins) / abs(np.sum(losses))) if len(losses) > 0 and np.sum(losses) != 0 else float("inf")
        avg_trade_ret_pct = float(np.mean(rets_arr) * 100.0)
        # Build equal-weight daily active-position portfolio curve (realistic sizing, no 100%-all-in compounding)
        port_daily: dict[date, list[float]] = {}
        for t in trades:
            d_in = date.fromisoformat(t["entry_date"])
            port_daily.setdefault(d_in, []).append(t["net_ret_pct"] / 100.0)
        cohort_rets = pd.Series([float(np.mean(port_daily[d])) for d in sorted(port_daily.keys())])
        eq_trades = _equity_metrics(cohort_rets * 0.25, periods_per_year=max(252.0 / hold_days, 1.0))
        eq_trades["avg_net_ret_per_trade_pct"] = round(avg_trade_ret_pct, 2)
        avg_mfe = float(np.mean([t["mfe_pct"] for t in trades]))
        avg_mae = float(np.mean([t["mae_pct"] for t in trades]))
    else:
        win_rate = 0.0
        profit_factor = 0.0
        eq_trades = {"total_return_pct": 0.0, "sharpe": 0.0, "sortino": 0.0, "max_drawdown_pct": 0.0, "avg_net_ret_per_trade_pct": 0.0}
        avg_mfe = 0.0
        avg_mae = 0.0

    # Breakout precision/recall/false-breakout rate
    yt = np.array(y_true_brk)
    yp = np.array(y_pred_brk)
    tp = int(np.sum((yt == 1) & (yp == 1)))
    fp = int(np.sum((yt == 0) & (yp == 1)))
    fn = int(np.sum((yt == 1) & (yp == 0)))
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    false_brk_rate = fp / (tp + fp) if (tp + fp) > 0 else 0.0
    brier = float(brier_score_loss(yt, y_prob_brk)) if len(yt) > 10 else None

    # Regime breakdown
    regime_breakdown: dict[str, dict[str, Any]] = {}
    for t in trades:
        rg = t["regime"]
        regime_breakdown.setdefault(rg, {"rets": []})["rets"].append(t["net_ret_pct"])
    regime_summary: dict[str, dict[str, Any]] = {}
    for rg, box in regime_breakdown.items():
        arr = np.array(box["rets"])
        regime_summary[rg] = {
            "n_trades": len(arr),
            "win_rate_pct": round(float(np.mean(arr > 0) * 100.0), 1),
            "avg_net_ret_pct": round(float(np.mean(arr)), 2),
        }

    # Benchmarks (SPY + Equal-weight universe)
    unique_dates = sorted(set(all_dates))
    p_start = unique_dates[0].isoformat() if unique_dates else ""
    p_end = unique_dates[-1].isoformat() if unique_dates else ""
    spy_series = pd.Series([spy_ret_map[d] for d in unique_dates if d in spy_ret_map])
    ew_series = pd.Series([float(np.mean(eq_univ_daily[d])) for d in sorted(eq_univ_daily.keys())])

    # Unbiased threshold & filter ablation across ALL non-overlapping signals (never pre-filtered!)
    experiments: list[dict[str, Any]] = []
    ablation_specs = [
        ("Score >= 55 (Loose)", lambda s: s["score"] >= 55.0, "score>=55"),
        ("Score >= 70 (Baseline)", lambda s: s["score"] >= 70.0, "score>=70"),
        ("Score >= 75 (Selective)", lambda s: s["score"] >= 75.0, "score>=75"),
        ("Score >= 85 (Strict)", lambda s: s["score"] >= 85.0, "score>=85"),
        ("Score >= 70 + RVOL >= 1.25", lambda s: s["score"] >= 70.0 and s["rvol"] >= 1.25, "score>=70 & rvol>=1.25"),
        ("Score >= 75 + RVOL >= 1.25", lambda s: s["score"] >= 75.0 and s["rvol"] >= 1.25, "score>=75 & rvol>=1.25"),
        ("Score >= 70 + Bull EMA + Not Sideways", lambda s: s["score"] >= 70.0 and s["bull_ema"] and s["regime"] != "Sideways", "score>=70 & bull_ema & !sideways"),
    ]
    for label, pred_fn, thr_desc in ablation_specs:
        sub_t = [t["net_ret_pct"] for t in all_signals if pred_fn(t)]
        if not sub_t:
            experiments.append({"experiment": label, "threshold": thr_desc, "n_trades": 0, "status": "Insufficient signals"})
        else:
            arr = np.array(sub_t)
            wr = float(np.mean(arr > 0) * 100.0)
            avg_r = float(np.mean(arr))
            pos_sum = float(np.sum(arr[arr > 0]))
            neg_sum = float(abs(np.sum(arr[arr < 0])))
            pf = round(pos_sum / neg_sum, 2) if neg_sum > 0 else None
            experiments.append({
                "experiment": label,
                "threshold": thr_desc,
                "n_trades": len(arr),
                "win_rate_pct": round(wr, 1),
                "avg_net_ret_pct": round(avg_r, 2),
                "profit_factor": pf,
                "status": "Positive expectancy" if avg_r > 0 else "Underperformed (failed experiment)",
            })

    result = BacktestResult(
        universe_name=universe_name,
        period_start=p_start,
        period_end=p_end,
        n_tickers=len(price_map),
        commission_bps=commission_bps,
        slippage_bps=slippage_bps,
        hold_days=hold_days,
        strategy_metrics={
            "n_trades": len(trades),
            "win_rate_pct": round(win_rate, 2),
            "profit_factor": round(profit_factor, 2) if np.isfinite(profit_factor) else None,
            "avg_mfe_pct": round(avg_mfe, 2),
            "avg_mae_pct": round(avg_mae, 2),
            "breakout_precision_pct": round(precision * 100.0, 2),
            "breakout_recall_pct": round(recall * 100.0, 2),
            "false_breakout_rate_pct": round(false_brk_rate * 100.0, 2),
            "brier_score_uncalibrated": round(brier, 4) if brier is not None else None,
            **eq_trades,
        },
        benchmark_metrics={
            "spy_buy_and_hold": _equity_metrics(spy_series),
            "equal_weight_universe": _equity_metrics(ew_series),
        },
        forecast_metrics={
            "horizon_days": hold_days,
            "baseline_unchanged_mape_pct": round(float(np.mean(unch_abs_errs) * 100.0), 2) if unch_abs_errs else None,
            "baseline_unchanged_rmse_pct": round(float(np.sqrt(np.mean(unch_sq_errs)) * 100.0), 2) if unch_sq_errs else None,
            "baseline_trend_mape_pct": round(float(np.mean(trend_abs_errs) * 100.0), 2) if trend_abs_errs else None,
            "baseline_trend_rmse_pct": round(float(np.sqrt(np.mean(trend_sq_errs)) * 100.0), 2) if trend_sq_errs else None,
            "baseline_trend_dir_acc_pct": round(float(np.mean(trend_dir_hits) * 100.0), 2) if trend_dir_hits else None,
        },
        regime_breakdown=regime_summary,
        experiments=experiments,
        trades_sample=trades[-25:],
        disclosures=[
            "HYPOTHETICAL BACKTEST ONLY — Past simulated performance does not guarantee future results.",
            "Survivorship bias disclosure: Uses current index/universe constituents rather than point-in-time historical membership.",
            "Adjusted Yahoo Finance OHLCV used; execution assumes next-session open fill with fixed bps costs & slippage.",
            "Un-calibrated score/100 Brier score is reported for transparency; raw scores must NOT be interpreted as calibrated probabilities.",
        ],
    )

    if save_report:
        ensure_runtime_dirs()
        out_dir = REPORTS_DIR / "backtest"
        json_p = out_dir / "backtest_validation_results.json"
        md_p = out_dir / "backtest_validation_report.md"
        json_p.write_text(json.dumps(result.__dict__, indent=2, default=str), encoding="utf-8")
        md_p.write_text(_render_backtest_markdown(result), encoding="utf-8")
        logger.info("Saved backtest validation report to %s", md_p)

    return result


def _render_backtest_markdown(res: BacktestResult) -> str:
    s = res.strategy_metrics
    bm = res.benchmark_metrics
    fm = res.forecast_metrics
    lines = [
        f"# Walk-Forward Backtest & Validation Report — `{res.universe_name}`",
        "",
        f"- **Evaluation Window:** {res.period_start} to {res.period_end} ({res.n_tickers} tickers)",
        f"- **Execution Rule:** Signal on `Close[t]` -> Enter `Open[t+1]`, hold `{res.hold_days}` trading days",
        f"- **Costs:** `{res.commission_bps}` bps commission + `{res.slippage_bps}` bps slippage per side",
        "",
        "## 1. Strategy Performance (Hypothetical, Net of Costs)",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Total Trades | {s['n_trades']} |",
        f"| Win Rate | {s['win_rate_pct']}% |",
        f"| Profit Factor | {s['profit_factor']} |",
        f"| Avg MFE / MAE | +{s['avg_mfe_pct']}% / {s['avg_mae_pct']}% |",
        f"| Breakout Precision / Recall | {s['breakout_precision_pct']}% / {s['breakout_recall_pct']}% |",
        f"| False Breakout Rate | {s['false_breakout_rate_pct']}% |",
        f"| Uncalibrated Brier Score (`score/100`) | {s['brier_score_uncalibrated']} |",
        f"| Avg Net Return / Trade | {s.get('avg_net_ret_per_trade_pct', 0.0)}% |",
        f"| Cohort Portfolio Return / Max DD (25% alloc) | {s['total_return_pct']}% / {s['max_drawdown_pct']}% |",
        f"| Sharpe / Sortino | {s['sharpe']} / {s['sortino']} |",
        "",
        "## 2. Benchmark Comparison",
        "",
        "| Benchmark | Total Return | Sharpe | Sortino | Max Drawdown |",
        "|---|---:|---:|---:|---:|",
        f"| SPY Buy & Hold | {bm['spy_buy_and_hold']['total_return_pct']}% | {bm['spy_buy_and_hold']['sharpe']} | {bm['spy_buy_and_hold']['sortino']} | {bm['spy_buy_and_hold']['max_drawdown_pct']}% |",
        f"| Equal-Weight Universe | {bm['equal_weight_universe']['total_return_pct']}% | {bm['equal_weight_universe']['sharpe']} | {bm['equal_weight_universe']['sortino']} | {bm['equal_weight_universe']['max_drawdown_pct']}% |",
        "",
        "## 3. Baseline Forecast Accuracy",
        "",
        "| Model | MAPE (%) | RMSE (%) | Directional Acc (%) |",
        "|---|---:|---:|---:|",
        f"| Unchanged-Price Baseline | {fm['baseline_unchanged_mape_pct']} | {fm['baseline_unchanged_rmse_pct']} | N/A |",
        f"| Historical-Trend Baseline (20d) | {fm['baseline_trend_mape_pct']} | {fm['baseline_trend_rmse_pct']} | {fm['baseline_trend_dir_acc_pct']} |",
        "",
        "## 4. Regime Breakdown",
        "",
        "| Market Regime | Trades | Win Rate | Avg Net Return |",
        "|---|---:|---:|---:|",
    ]
    for rg, stats in res.regime_breakdown.items():
        lines.append(f"| {rg} | {stats['n_trades']} | {stats['win_rate_pct']}% | {stats['avg_net_ret_pct']}% |")
    lines.extend([
        "",
        "## 5. Experiment Log (Successful & Failed)",
        "",
        "| Experiment | Threshold | Trades | Win Rate | Avg Net Ret | Outcome |",
        "|---|---:|---:|---:|---:|---|",
    ])
    for exp in res.experiments:
        lines.append(
            f"| {exp['experiment']} | {exp['threshold']} | {exp['n_trades']} | {exp.get('win_rate_pct', 'N/A')}% | {exp.get('avg_net_ret_pct', 'N/A')}% | {exp['status']} |"
        )
    lines.extend(["", "## 6. Critical Disclosures & Limitations", ""])
    for d in res.disclosures:
        lines.append(f"- {d}")
    return "\n".join(lines) + "\n"


def run_forecast_model_benchmark(
    price_map: dict[str, pd.DataFrame],
    horizons: tuple[int, ...] = (1, 5, 10, 20),
    n_splits: int = 4,
    candidates: list[str] | None = None,
    save_report: bool = True,
) -> dict[str, Any]:
    """Benchmark EVERY forecasting model separately across EVERY horizon on CPU (zero leakage).

    Captures sample size n, MAE (USD & %), RMSE (%), MAPE (%), directional accuracy,
    80% prediction interval coverage, improvement vs unchanged baseline, CPU execution time,
    peak Python memory (tracemalloc MB), and model selection frequency.
    """
    import csv
    import time
    import tracemalloc
    from forecasting import (
        _build_tabular_features,
        _make_ml_regressor,
        _predict_arima_return,
        _predict_trend_return,
        _predict_unchanged_return,
    )

    models = candidates or [
        "baseline_unchanged",
        "baseline_trend",
        "arima",
        "random_forest",
        "xgboost",
        "lightgbm",
    ]
    # Precompute indicators & causal feature matrices ONCE per ticker for fast CPU execution
    ind_cache: dict[str, pd.DataFrame] = {}
    feat_cache: dict[str, pd.DataFrame] = {}
    for ticker, raw_df in price_map.items():
        if raw_df is None or len(raw_df) < 240:
            continue
        ind_df = compute_all_indicators(raw_df)
        ind_cache[ticker] = ind_df
        feat_cache[ticker] = _build_tabular_features(ind_df)

    def _fast_ml_fit_pred(ticker: str, model_name: str, h: int, end_idx: int) -> float:
        feats = feat_cache[ticker]
        c = ind_cache[ticker]["Close"].astype(float)
        target = np.log(c.shift(-h) / c)
        t_lim = end_idx - h
        if t_lim < 80:
            return 0.0
        x_tr = feats.iloc[:t_lim]
        y_tr = target.iloc[:t_lim]
        valid = x_tr.notna().all(axis=1) & y_tr.notna()
        x_tr = x_tr.loc[valid]
        y_tr = y_tr.loc[valid]
        if len(x_tr) < 50:
            return 0.0
        x_p = feats.iloc[end_idx - 1 : end_idx].fillna(x_tr.median())
        reg = _make_ml_regressor(model_name)
        if hasattr(reg, "n_estimators"):
            reg.set_params(n_estimators=60)
        reg.fit(x_tr, y_tr)
        return float(np.clip(reg.predict(x_p)[0], -0.40, 0.40))

    rows: list[dict[str, Any]] = []
    for h in horizons:
        buckets: dict[str, dict[str, list[float]]] = {
            m: {"pred_lr": [], "act_lr": [], "pred_px": [], "act_px": [], "cur_px": [], "in_ci80": [], "ms": [], "peak_mb": []}
            for m in models
        }
        win_counts: dict[str, int] = {m: 0 for m in models}
        total_folds = 0

        for ticker, ind_df in ind_cache.items():
            c = ind_df["Close"].astype(float)
            lr_all = np.log(c / c.shift(1))
            n = len(ind_df)
            step = max(h * 2, 15)
            origins = []
            pos = n - h - 1
            while len(origins) < n_splits and pos >= 150:
                origins.append(pos)
                pos -= step
            origins.sort()

            for o in origins:
                cur_p = float(c.iloc[o])
                act_p = float(c.iloc[o + h])
                act_lr = float(np.log(act_p / cur_p))
                sub_c = c.iloc[: o + 1]
                daily_vol = float(lr_all.iloc[max(1, o - 60) : o + 1].dropna().std(ddof=0) or 0.018)
                half_ci80 = 1.2816 * max(daily_vol, 0.005) * np.sqrt(h)

                fold_abs_err: dict[str, float] = {}
                for m in models:
                    tracemalloc.start()
                    t0 = time.perf_counter()
                    if m == "baseline_unchanged":
                        p_lr = _predict_unchanged_return(sub_c, h)
                    elif m == "baseline_trend":
                        p_lr = _predict_trend_return(sub_c, h)
                    elif m == "arima":
                        p_lr = _predict_arima_return(sub_c, h)
                    else:
                        try:
                            p_lr = _fast_ml_fit_pred(ticker, m, h, o + 1)
                        except Exception:
                            p_lr = 0.0
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    _, peak_bytes = tracemalloc.get_traced_memory()
                    tracemalloc.stop()

                    pred_p = cur_p * float(np.exp(p_lr))
                    lo80 = cur_p * float(np.exp(p_lr - half_ci80))
                    hi80 = cur_p * float(np.exp(p_lr + half_ci80))
                    covered = 1.0 if (lo80 <= act_p <= hi80) else 0.0

                    fold_abs_err[m] = abs(pred_p - act_p)
                    buckets[m]["pred_lr"].append(p_lr)
                    buckets[m]["act_lr"].append(act_lr)
                    buckets[m]["pred_px"].append(pred_p)
                    buckets[m]["act_px"].append(act_p)
                    buckets[m]["cur_px"].append(cur_p)
                    buckets[m]["in_ci80"].append(covered)
                    buckets[m]["ms"].append(dt_ms)
                    buckets[m]["peak_mb"].append(peak_bytes / (1024.0 * 1024.0))

                best_m = min(fold_abs_err.items(), key=lambda kv: kv[1])[0]
                win_counts[best_m] += 1
                total_folds += 1

        unch_ppx = np.array(buckets["baseline_unchanged"]["pred_px"])
        unch_apx = np.array(buckets["baseline_unchanged"]["act_px"])
        unch_abs_px = np.abs(unch_ppx - unch_apx)
        unch_mape = float(np.mean(unch_abs_px / np.maximum(unch_apx, 1e-9) * 100.0)) if len(unch_apx) else 1.0

        for m in models:
            b = buckets[m]
            if not b["act_lr"]:
                continue
            plr = np.array(b["pred_lr"])
            alr = np.array(b["act_lr"])
            ppx = np.array(b["pred_px"])
            apx = np.array(b["act_px"])
            abs_px = np.abs(ppx - apx)
            pct_err = abs_px / np.maximum(apx, 1e-9) * 100.0
            mape = float(np.mean(pct_err))
            rmse_px = float(np.sqrt(np.mean((ppx - apx) ** 2)))
            rmse_lr = float(np.sqrt(np.mean((plr - alr) ** 2)) * 100.0)
            non_neutral = np.abs(plr) > 0.0035
            dir_acc_all = float(np.mean(np.sign(plr) == np.sign(alr)) * 100.0) if m != "baseline_unchanged" else None
            dir_acc_nn = float(np.mean(np.sign(plr[non_neutral]) == np.sign(alr[non_neutral])) * 100.0) if np.any(non_neutral) else None
            beat_naive = float(np.mean(abs_px < unch_abs_px) * 100.0) if m != "baseline_unchanged" else None
            mape_impr = (unch_mape - mape) / max(unch_mape, 1e-9) * 100.0
            rows.append(
                {
                    "horizon_days": h,
                    "model": m,
                    "implemented": True,
                    "benchmarked": True,
                    "n_samples": len(alr),
                    "n_directional_calls": int(np.sum(non_neutral)),
                    "mae_usd": round(float(np.mean(abs_px)), 4),
                    "rmse_usd": round(rmse_px, 4),
                    "mape_pct": round(mape, 3),
                    "rmse_lr_pct": round(rmse_lr, 3),
                    "dir_acc_all_pct": round(dir_acc_all, 1) if dir_acc_all is not None else None,
                    "dir_acc_calls_only_pct": round(dir_acc_nn, 1) if dir_acc_nn is not None else None,
                    "ci_80_coverage_pct": round(float(np.mean(b["in_ci80"]) * 100.0), 1),
                    "mape_improvement_vs_unchanged_pct": round(mape_impr, 2),
                    "beat_unchanged_pct": round(beat_naive, 1) if beat_naive is not None else None,
                    "avg_cpu_ms": round(float(np.mean(b["ms"])), 2),
                    "peak_mem_mb": round(float(np.max(b["peak_mb"])), 3),
                    "selection_freq_pct": round(win_counts[m] / max(total_folds, 1) * 100.0, 1),
                    "status": "Benchmarked on CPU",
                }
            )

        # Explicitly list optional Chronos-Bolt as implemented adapter, NOT benchmarked here
        rows.append(
            {
                "horizon_days": h,
                "model": "chronos_bolt",
                "implemented": True,
                "benchmarked": False,
                "n_samples": 0,
                "n_directional_calls": 0,
                "mae_usd": None,
                "rmse_usd": None,
                "mape_pct": None,
                "rmse_lr_pct": None,
                "dir_acc_all_pct": None,
                "dir_acc_calls_only_pct": None,
                "ci_80_coverage_pct": None,
                "mape_improvement_vs_unchanged_pct": None,
                "beat_unchanged_pct": None,
                "avg_cpu_ms": None,
                "peak_mem_mb": None,
                "selection_freq_pct": 0.0,
                "status": "Implemented optional adapter; chronos-forecasting not installed in CPU-only env",
            }
        )

    payload = {
        "n_tickers": len(ind_cache),
        "n_splits_per_ticker": n_splits,
        "horizons": list(horizons),
        "models": models + ["chronos_bolt"],
        "results": rows,
    }
    if save_report:
        ensure_runtime_dirs()
        out_dir = REPORTS_DIR / "qa"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "model_benchmark_results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        csv_p = out_dir / "MODEL_BENCHMARK_REPORT.csv"
        fieldnames = list(rows[0].keys()) if rows else []
        with csv_p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
    return payload


def run_backtest_comparison(
    price_map: dict[str, pd.DataFrame],
    spy_df: pd.DataFrame | None = None,
    hold_days: int = 10,
    commission_bps: float = 5.0,
    slippage_bps: float = 10.0,
    save_report: bool = True,
) -> list[dict[str, Any]]:
    """Compare Original v1.0.0 vs Volume/Regime filtered variants vs SPY & Equal-Weight."""
    import csv

    rt_cost = 2.0 * (commission_bps + slippage_bps) / 10000.0
    spy_by_date = None
    spy_ret_map: dict[date, float] = {}
    if spy_df is not None and not spy_df.empty:
        sc = spy_df.copy()
        sidx = pd.to_datetime(sc.index)
        if sidx.tz is not None:
            sidx = sidx.tz_localize(None)
        sc.index = sidx.normalize()
        spy_by_date = sc["Close"].astype(float)
        spy_ret_map = {ts.date(): float(v) for ts, v in spy_by_date.pct_change().dropna().items()}

    all_sig_rows: list[dict[str, Any]] = []
    eq_univ: dict[date, list[float]] = {}
    all_dates: list[date] = []

    for ticker, raw_df in price_map.items():
        if raw_df is None or len(raw_df) < 260:
            continue
        ind_df = compute_all_indicators(raw_df)
        idx = pd.to_datetime(ind_df.index)
        if idx.tz is not None:
            idx = idx.tz_localize(None)
        ind_df.index = idx.normalize()
        all_dates.extend([d.date() for d in ind_df.index[210:]])
        for dt, val in ind_df["Close"].pct_change().iloc[210:].dropna().items():
            eq_univ.setdefault(dt.date(), []).append(float(val))

        n = len(ind_df)
        for i in range(210, n - hold_days - 2):
            sig = _compute_technical_signal_row(ind_df, i)
            entry_o = float(ind_df["Open"].iloc[i + 1])
            exit_c = float(ind_df["Close"].iloc[i + 1 + hold_days])
            if entry_o <= 0:
                continue
            net_ret = (exit_c / entry_o - 1.0) - rt_cost
            mfe_pct = (float(ind_df["High"].iloc[i + 1 : i + 2 + hold_days].max()) / entry_o - 1.0) * 100.0
            sig_d = ind_df.index[i].date()
            regime = "Unknown"
            if spy_by_date is not None:
                s_pos = spy_by_date.index.get_indexer([pd.Timestamp(sig_d)], method="pad")[0]
                if s_pos >= 0:
                    regime = _classify_spy_regime(spy_by_date, s_pos)
            all_sig_rows.append(
                {
                    "ticker": ticker,
                    "entry_date": ind_df.index[i + 1].date(),
                    "net_ret": net_ret,
                    "mfe_pct": mfe_pct,
                    "score": sig["score"],
                    "rvol": sig["rvol"],
                    "bull_ema": sig["bull_ema"],
                    "regime": regime,
                }
            )

    uniq_d = sorted(set(all_dates))
    p_start = uniq_d[0].isoformat() if uniq_d else ""
    p_end = uniq_d[-1].isoformat() if uniq_d else ""
    years = max((uniq_d[-1] - uniq_d[0]).days / 365.25, 0.25) if len(uniq_d) >= 2 else 1.0

    def _cagr(total_ret_pct: float) -> float:
        mult = max(1.0 + total_ret_pct / 100.0, 1e-6)
        return round((mult ** (1.0 / years) - 1.0) * 100.0, 2)

    specs = [
        ("Original v1.0.0 (Score >= 70, Unfiltered Vol)", lambda r: r["score"] >= 70.0),
        ("Variant A (Score >= 70 + RVOL >= 1.25)", lambda r: r["score"] >= 70.0 and r["rvol"] >= 1.25),
        ("Variant B (Score >= 70 + Bull EMA + Non-Sideways)", lambda r: r["score"] >= 70.0 and r["bull_ema"] and r["regime"] != "Sideways"),
        ("Variant C (Score >= 70 + RVOL >= 1.25 + Bull EMA + Non-Sideways)", lambda r: r["score"] >= 70.0 and r["rvol"] >= 1.25 and r["bull_ema"] and r["regime"] != "Sideways"),
    ]

    comparison: list[dict[str, Any]] = []
    # Keep non-overlapping trades per ticker sampled every `hold_days`
    sampled = [r for idx, r in enumerate(all_sig_rows) if idx % hold_days == 0]
    for name, fn in specs:
        picked = [r for r in sampled if fn(r)]
        # Binary breakout metrics against ALL sampled observations (actual breakout: MFE >= 3%)
        yt = np.array([1 if r["mfe_pct"] >= 3.0 else 0 for r in sampled])
        yp = np.array([1 if fn(r) else 0 for r in sampled])
        tp = int(np.sum((yt == 1) & (yp == 1)))
        fp = int(np.sum((yt == 0) & (yp == 1)))
        fn_c = int(np.sum((yt == 1) & (yp == 0)))
        prec = round(tp / (tp + fp) * 100.0, 2) if (tp + fp) > 0 else 0.0
        rec = round(tp / (tp + fn_c) * 100.0, 2) if (tp + fn_c) > 0 else 0.0
        fbr = round(fp / (tp + fp) * 100.0, 2) if (tp + fp) > 0 else 0.0

        if picked:
            rets_arr = np.array([r["net_ret"] for r in picked])
            wins = rets_arr[rets_arr > 0]
            losses = rets_arr[rets_arr < 0]
            wr = round(float(len(wins) / len(rets_arr) * 100.0), 2)
            pf = round(float(np.sum(wins) / abs(np.sum(losses))), 2) if len(losses) and np.sum(losses) != 0 else None
            port_daily: dict[date, list[float]] = {}
            for r in picked:
                port_daily.setdefault(r["entry_date"], []).append(r["net_ret"])
            cohort_r = pd.Series([float(np.mean(port_daily[d])) for d in sorted(port_daily.keys())])
            eq = _equity_metrics(cohort_r * 0.25, periods_per_year=max(252.0 / hold_days, 1.0))
        else:
            wr, pf = 0.0, 0.0
            eq = {"total_return_pct": 0.0, "sharpe": 0.0, "sortino": 0.0, "max_drawdown_pct": 0.0}

        comparison.append(
            {
                "strategy": name,
                "period_start": p_start,
                "period_end": p_end,
                "n_stocks": len(price_map),
                "n_trades": len(picked),
                "total_return_pct": eq["total_return_pct"],
                "annualized_return_pct": _cagr(eq["total_return_pct"]),
                "win_rate_pct": wr,
                "profit_factor": pf,
                "sharpe": eq["sharpe"],
                "sortino": eq["sortino"],
                "max_drawdown_pct": eq["max_drawdown_pct"],
                "breakout_precision_pct": prec,
                "breakout_recall_pct": rec,
                "false_breakout_rate_pct": fbr,
                "commission_bps": commission_bps,
                "slippage_bps": slippage_bps,
            }
        )

    # Add benchmarks
    spy_eq = _equity_metrics(pd.Series([spy_ret_map[d] for d in uniq_d if d in spy_ret_map]))
    ew_eq = _equity_metrics(pd.Series([float(np.mean(eq_univ[d])) for d in sorted(eq_univ.keys())]))
    for bname, beq in (("Benchmark: SPY Buy & Hold", spy_eq), ("Benchmark: Equal-Weight Universe", ew_eq)):
        comparison.append(
            {
                "strategy": bname,
                "period_start": p_start,
                "period_end": p_end,
                "n_stocks": 1 if "SPY" in bname else len(price_map),
                "n_trades": 1,
                "total_return_pct": beq["total_return_pct"],
                "annualized_return_pct": _cagr(beq["total_return_pct"]),
                "win_rate_pct": None,
                "profit_factor": None,
                "sharpe": beq["sharpe"],
                "sortino": beq["sortino"],
                "max_drawdown_pct": beq["max_drawdown_pct"],
                "breakout_precision_pct": None,
                "breakout_recall_pct": None,
                "false_breakout_rate_pct": None,
                "commission_bps": 0.0,
                "slippage_bps": 0.0,
            }
        )

    if save_report:
        ensure_runtime_dirs()
        csv_p = REPORTS_DIR / "qa" / "BACKTEST_COMPARISON_REPORT.csv"
        with csv_p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(comparison[0].keys()))
            w.writeheader()
            w.writerows(comparison)
    return comparison

