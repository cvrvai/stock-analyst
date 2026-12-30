"""Tests for deterministic technical indicators, EMA rules, and pattern detection."""

import numpy as np
import pandas as pd

from indicators import (
    analyze_ema_conditions,
    analyze_sma_conditions,
    compute_all_indicators,
    compute_ema,
    compute_macd,
    compute_projected_indicators,
    compute_rsi,
    compute_sma,
    detect_patterns,
)


def _make_ohlcv(n: int = 260, drift: float = 0.002, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2025-01-02", periods=n)
    rets = drift + rng.normal(0, 0.01, size=n)
    close = 100.0 * np.exp(np.cumsum(rets))
    high = close * (1.0 + rng.uniform(0.002, 0.015, size=n))
    low = close * (1.0 - rng.uniform(0.002, 0.015, size=n))
    open_ = close * (1.0 + rng.normal(0, 0.004, size=n))
    vol = rng.integers(500_000, 2_000_000, size=n).astype(float)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=dates)


def test_only_standard_emas_computed_and_bullish_alignment():
    df = _make_ohlcv(260, drift=0.003)
    ind = compute_all_indicators(df)
    for col in ("ema_20", "ema_50", "ema_200", "sma_20", "sma_50", "sma_200", "rsi_14", "macd", "macd_signal", "macd_hist", "atr_14", "bb_width", "rvol_20", "obv", "vwap_20"):
        assert col in ind.columns

    # Exact SMA 200 semantics: NaN before bar 199, exact rolling mean from bar 199 onward
    assert ind["sma_200"].iloc[:199].isna().all()
    assert np.isclose(ind["sma_200"].iloc[199], df["Close"].iloc[:200].mean(), atol=1e-9)

    ema_info = analyze_ema_conditions(ind)
    assert ema_info["alignment"] == "bullish_aligned"
    assert ema_info["ema_20"] > ema_info["ema_50"] > ema_info["ema_200"]

    sma_info = analyze_sma_conditions(ind)
    expected_align = (
        "bullish_aligned"
        if (sma_info["sma_20"] > sma_info["sma_50"] > sma_info["sma_200"])
        else ("bearish_aligned" if (sma_info["sma_20"] < sma_info["sma_50"] < sma_info["sma_200"]) else "mixed")
    )
    assert sma_info["sma_alignment"] == expected_align

    # Deterministic monotonic uptrend MUST classify SMA as bullish_aligned
    dates_ramp = pd.bdate_range("2025-01-02", periods=260)
    ramp_c = pd.Series(np.linspace(100.0, 220.0, 260), index=dates_ramp)
    ramp_df = pd.DataFrame({"Open": ramp_c, "High": ramp_c + 1.0, "Low": ramp_c - 1.0, "Close": ramp_c, "Volume": 1_000_000.0}, index=dates_ramp)
    ramp_ind = compute_all_indicators(ramp_df)
    ramp_sma = analyze_sma_conditions(ramp_ind)
    assert ramp_sma["sma_alignment"] == "bullish_aligned"
    assert ramp_sma["sma_20"] > ramp_sma["sma_50"] > ramp_sma["sma_200"]

    # Opt-out config cleanly disables SMAs
    ind_no_sma = compute_all_indicators(df, cfg={"moving_averages": {"smas_enabled": False}})
    assert "sma_20" not in ind_no_sma.columns
    assert "sma_50" not in ind_no_sma.columns
    assert "sma_200" not in ind_no_sma.columns


def test_projected_indicators_match_appended_series_exactly():
    df = _make_ohlcv(240, drift=0.001)
    hist_c = df["Close"]
    fcast = [float(hist_c.iloc[-1]) * (1.0 + 0.005 * i) for i in range(1, 11)]

    proj = compute_projected_indicators(hist_c, fcast)
    combined = pd.concat([hist_c.reset_index(drop=True), pd.Series(fcast)], ignore_index=True)

    exp_e20 = compute_ema(combined, 20).iloc[len(hist_c):].values
    exp_e50 = compute_ema(combined, 50).iloc[len(hist_c):].values
    exp_e200 = compute_ema(combined, 200).iloc[len(hist_c):].values
    exp_s20 = compute_sma(combined, 20).iloc[len(hist_c):].values
    exp_s50 = compute_sma(combined, 50).iloc[len(hist_c):].values
    exp_s200 = compute_sma(combined, 200).iloc[len(hist_c):].values
    exp_rsi = compute_rsi(combined, 14).iloc[len(hist_c):].values
    exp_macd, exp_sig, _ = compute_macd(combined, 12, 26, 9)

    assert np.allclose(proj["ema_20"].values, exp_e20, atol=1e-9)
    assert np.allclose(proj["ema_50"].values, exp_e50, atol=1e-9)
    assert np.allclose(proj["ema_200"].values, exp_e200, atol=1e-9)
    assert np.allclose(proj["sma_20"].values, exp_s20, atol=1e-9)
    assert np.allclose(proj["sma_50"].values, exp_s50, atol=1e-9)
    assert np.allclose(proj["sma_200"].values, exp_s200, atol=1e-9)
    assert np.allclose(proj["rsi_14"].values, exp_rsi, atol=1e-9)
    assert np.allclose(proj["macd"].values, exp_macd.iloc[len(hist_c):].values, atol=1e-9)
    assert np.allclose(proj["macd_signal"].values, exp_sig.iloc[len(hist_c):].values, atol=1e-9)


def test_pattern_detection_returns_documented_structure():
    df = _make_ohlcv(240, drift=0.001)
    ind = compute_all_indicators(df)
    pats = detect_patterns(ind)
    assert pats["nearest_support"] is not None
    assert pats["nearest_resistance"] is not None
    names = {p.name for p in pats["patterns"]}
    for required in ("consolidation", "breakout", "breakdown", "false_breakout", "vcp", "bull_flag", "cup_and_handle", "ascending_triangle", "descending_triangle", "double_top", "double_bottom"):
        assert required in names


def test_sma_chart_legendonly_and_png_flag(tmp_path, monkeypatch):
    from pathlib import Path
    import charts

    monkeypatch.setattr(charts, "CHARTS_DIR", tmp_path)
    df = _make_ohlcv(260, drift=0.002)
    ind = compute_all_indicators(df)
    last_dt = ind.index[-1]
    last_c = float(ind["Close"].iloc[-1])
    f_dates = pd.bdate_range(last_dt + pd.Timedelta(days=1), periods=10)
    f_closes = [last_c * (1.0 + 0.003 * i) for i in range(1, 11)]
    proj = compute_projected_indicators(df["Close"], f_closes)

    price_points = [
        {
            "step_day": i + 1,
            "target_date": f_dates[i].date(),
            "neutral_price": f_closes[i],
            "bullish_price": f_closes[i] * 1.03,
            "bearish_price": f_closes[i] * 0.97,
            "ci_lower_80": f_closes[i] * 0.96,
            "ci_upper_80": f_closes[i] * 1.04,
            "ci_lower_95": f_closes[i] * 0.94,
            "ci_upper_95": f_closes[i] * 1.06,
        }
        for i in range(10)
    ]
    ind_points = [
        {
            "step_day": int(r["step_day"]),
            "target_date": f_dates[int(r["step_day"]) - 1].date(),
            "scenario": "neutral",
            "ema_20": float(r["ema_20"]),
            "ema_50": float(r["ema_50"]),
            "ema_200": float(r["ema_200"]),
            "sma_20": float(r["sma_20"]),
            "sma_50": float(r["sma_50"]),
            "sma_200": float(r["sma_200"]),
            "rsi_14": float(r["rsi_14"]),
        }
        for _, r in proj.iterrows()
    ]

    p_off = charts.generate_stock_forecast_chart("TEST", ind, price_points, ind_points, {}, output_stem="sma_off", show_sma_in_png=False)
    p_on = charts.generate_stock_forecast_chart("TEST", ind, price_points, ind_points, {}, output_stem="sma_on", show_sma_in_png=True)

    html_txt = Path(p_off["html_path"]).read_text(encoding="utf-8")
    assert "SMA 20 (toggle)" in html_txt
    assert "Proj SMA 20 (toggle)" in html_txt
    assert "legendonly" in html_txt

    png_off = Path(p_off["png_path"])
    png_on = Path(p_on["png_path"])
    assert png_off.exists() and png_on.exists()
    assert png_off.read_bytes() != png_on.read_bytes(), "PNG with show_sma_in_png=True must visibly render SMA overlays"
