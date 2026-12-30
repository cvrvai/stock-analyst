"""Unit & integration tests for R1–R5 Pre-Breakout Pattern Discovery & Event Detection."""

from datetime import date

import joblib
import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from breakout_classifier import train_and_evaluate_event_models
from event_dataset import build_historical_event_dataset, purged_chronological_splits
from prebreakout_features import ALL_MODEL_FEATURES, MACRO_FEATURES, classify_lifecycle_stage_series, compute_prebreakout_features
from sector_intelligence import compute_sector_rotation_panel, enrich_panel_with_sector_features
from storage import PredictionRepository


def _syn_ohlcv(n: int = 420, drift: float = 0.0008, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2022-01-03", periods=n)
    c = 100.0 * np.exp(np.cumsum(drift + rng.normal(0, 0.012, size=n)))
    h = c * (1.0 + rng.uniform(0.003, 0.015, size=n))
    l = c * (1.0 - rng.uniform(0.003, 0.015, size=n))
    o = c * (1.0 + rng.normal(0, 0.004, size=n))
    v = rng.integers(800_000, 2_000_000, size=n).astype(float)
    return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": v}, index=dates)


def test_prebreakout_features_zero_lookahead_leakage():
    df = _syn_ohlcv(340, seed=11)
    cut_i = 280
    f_orig = compute_prebreakout_features(df)

    # Violently perturb EVERY bar strictly AFTER cut_i
    df_pert = df.copy()
    df_pert.iloc[cut_i + 1 :, :4] *= 1.50
    df_pert.iloc[cut_i + 1 :, 4] *= 5.0
    f_pert = compute_prebreakout_features(df_pert)

    # Features at bar cut_i must remain bit-for-bit identical (zero look-ahead!)
    for col in ALL_MODEL_FEATURES:
        v1 = f_orig[col].iloc[cut_i]
        v2 = f_pert[col].iloc[cut_i]
        if pd.isna(v1) and pd.isna(v2):
            continue
        assert abs(float(v1) - float(v2)) < 1e-12, f"Look-ahead leak in feature {col}: {v1} vs {v2}"


def test_purged_chronological_splits_respect_horizon_gap():
    pmap = {"AAA": _syn_ohlcv(420, seed=1), "BBB": _syn_ohlcv(420, seed=2)}
    panel = build_historical_event_dataset(pmap, {"AAA": "Tech", "BBB": "Energy"}, sample_stride=2)
    tr, va, te = purged_chronological_splits(panel, horizon_days=20, train_frac=0.60, val_frac=0.20)
    assert not tr.empty and not va.empty and not te.empty
    assert (va["date"].min() - tr["date"].max()).days >= 25
    assert (te["date"].min() - va["date"].max()).days >= 25


def test_sector_normalization_independent_of_sector_size():
    # Large sector: 10 stocks, 50% in pre_breakout_preparation
    # Small sector: 2 stocks, 50% in pre_breakout_preparation
    d = pd.Timestamp("2026-06-01")
    rows = []
    for i in range(10):
        rows.append({
            "date": d, "ticker": f"L{i}", "sector": "LargeSec",
            "lifecycle_stage": "pre_breakout_preparation" if i < 5 else "other",
            "dist_ema50_pct": 1.0, "obv_slope_20d": 0.1, "rs_spy_20d": 2.0, "rs_spy_60d": 3.0,
            "rvol_20": 0.8, "up_down_vol_ratio_20d": 1.2,
        })
    for i in range(2):
        rows.append({
            "date": d, "ticker": f"S{i}", "sector": "SmallSec",
            "lifecycle_stage": "pre_breakout_preparation" if i < 1 else "other",
            "dist_ema50_pct": 1.0, "obv_slope_20d": 0.1, "rs_spy_20d": 2.0, "rs_spy_60d": 3.0,
            "rvol_20": 0.8, "up_down_vol_ratio_20d": 1.2,
        })
    sp = compute_sector_rotation_panel(pd.DataFrame(rows))
    lg = sp[sp["sector"] == "LargeSec"].iloc[0]
    sm = sp[sp["sector"] == "SmallSec"].iloc[0]
    assert np.isclose(lg["pct_pre_breakout_prep"], 50.0)
    assert np.isclose(sm["pct_pre_breakout_prep"], 50.0)
    assert np.isclose(lg["pct_any_prebreakout"], sm["pct_any_prebreakout"])


def test_lifecycle_stage_volume_contraction_vs_confirmation():
    idx = pd.bdate_range("2026-01-01", periods=5)
    # Row 0: Tight upper-range with LOW/DECLINING volume -> pre_breakout_preparation (NO RVOL>=1.25 needed!)
    # Row 1: Breaks prior 20d high with RVOL 0.7 -> breakout_awaiting_confirmation
    # Row 2: Breaks prior 20d high with RVOL 1.5 -> confirmed_breakout
    df = pd.DataFrame({
        "Close": [100.0, 102.0, 103.0, 99.0, 90.0],
        "High": [100.5, 102.5, 103.5, 100.0, 92.0],
        "Low": [99.5, 101.0, 102.0, 98.0, 89.0],
        "ema_50": [96.0, 96.5, 97.0, 97.0, 96.0],
        "ema_200": [90.0, 90.0, 90.0, 90.0, 90.0],
        "prior_20d_high": [101.0, 101.0, 101.0, 101.0, 101.0],
        "rvol_20": [0.7, 0.8, 1.5, 1.2, 1.8],
        "pos_52w_range": [0.85, 0.95, 0.98, 0.80, 0.50],
        "range_10d_vs_52w": [0.15, 0.15, 0.18, 0.25, 0.40],
        "bb_width_pctile_120": [0.15, 0.20, 0.30, 0.40, 0.80],
        "vol_contraction_10_50": [0.75, 0.78, 1.10, 1.10, 1.40],
        "higher_lows_freq_20d": [0.60, 0.65, 0.70, 0.40, 0.20],
        "obv_slope_20d": [0.15, 0.20, 0.30, -0.10, -0.30],
        "dist_ema50_pct": [4.0, 5.5, 6.0, 2.0, -6.0],
    }, index=idx)
    stages = classify_lifecycle_stage_series(df)
    assert stages.iloc[0] == "pre_breakout_preparation"
    assert stages.iloc[1] == "breakout_awaiting_confirmation"
    assert stages.iloc[2] == "confirmed_breakout"
    assert stages.iloc[3] == "failed_breakout"


def test_engine_b_event_prediction_immutability_triggers(tmp_path):
    repo = PredictionRepository(db_path=tmp_path / "eb.db")
    mv, sv = repo.seed_defaults()
    eid = repo.create_event_prediction({
        "ticker": "AAPL", "sector": "Technology", "data_as_of": date(2026, 12, 29),
        "horizon_days": 20, "return_threshold_pct": 10.0, "current_price": 250.0,
        "calibrated_probability": 0.32, "is_calibrated": True,
        "lifecycle_stage": "pre_breakout_preparation", "model_version_id": mv.id,
        "strategy_version_id": sv.id, "selected_model": "lightgbm",
        "prediction_origin": "live_forward",
    })
    with pytest.raises(IntegrityError):
        with repo.engine.begin() as conn:
            conn.execute(text("UPDATE breakout_event_predictions SET calibrated_probability = 0.99 WHERE event_pred_id = :e"), {"e": eid})
    with pytest.raises(IntegrityError):
        with repo.engine.begin() as conn:
            conn.execute(text("DELETE FROM breakout_event_predictions WHERE event_pred_id = :e"), {"e": eid})

    repo.record_event_evaluation({"event_pred_id": eid, "status": "evaluated", "actual_realized_return_pct": 12.5, "event_occurred": True})
    q = repo.query_event_predictions(prediction_origin="live_forward")
    assert len(q) == 1
    assert q[0]["event_occurred"] is True


def test_calibrated_classifier_and_native_treeshap():
    pmap = {f"T{i}": _syn_ohlcv(420, drift=0.001, seed=100 + i) for i in range(6)}
    smap = {f"T{i}": ("Tech" if i < 3 else "Energy") for i in range(6)}
    panel = build_historical_event_dataset(pmap, smap, sample_stride=4)
    tr, va, te = purged_chronological_splits(panel, horizon_days=20, train_frac=0.60, val_frac=0.20)
    res = train_and_evaluate_event_models(tr, va, te, horizon_days=20, threshold=0.05, save_artifacts=False)
    assert len(res["results"]) == 7  # 4 ML + 3 baselines
    assert len(res["top_shap"]) > 0
    for r in res["results"]:
        assert 0.0 <= r["brier_calibrated"] <= 1.0


def test_engine_b_candidate_excludes_macro_features_by_default(tmp_path):
    pmap = {f"T{i}": _syn_ohlcv(420, drift=0.001, seed=200 + i) for i in range(6)}
    smap = {f"T{i}": ("Tech" if i < 3 else "Energy") for i in range(6)}
    dates = pd.bdate_range("2022-01-03", periods=420)
    rng = np.random.default_rng(42)
    macro_panel = pd.DataFrame(
        {
            "vix_level": 18.0 + rng.normal(0, 2.0, size=len(dates)),
            "vix_slope_20d": rng.normal(0, 5.0, size=len(dates)),
            "dgs10_level": 4.0 + rng.normal(0, 0.2, size=len(dates)),
            "yield_curve_10y2y": -0.3 + rng.normal(0, 0.1, size=len(dates)),
            "dff_level": 5.0 + rng.normal(0, 0.1, size=len(dates)),
        },
        index=dates,
    )
    panel = build_historical_event_dataset(pmap, smap, macro_panel=macro_panel, sample_stride=4)
    sec_panel = compute_sector_rotation_panel(panel)
    panel = enrich_panel_with_sector_features(panel, sec_panel)
    tr, va, te = purged_chronological_splits(panel, horizon_days=20, train_frac=0.60, val_frac=0.20)
    extra_sec = [
        "sector_pct_prebreakout",
        "sector_delta_prebreakout_4w",
        "sector_pct_above_ema50",
        "sector_pct_pos_obv",
    ]
    res = train_and_evaluate_event_models(
        tr,
        va,
        te,
        horizon_days=20,
        threshold=0.05,
        extra_features=extra_sec,
        output_dir=tmp_path / "out",
        model_dir=tmp_path / "models",
        save_artifacts=True,
    )
    bundle = joblib.load(tmp_path / "models" / "engine_b_candidate.joblib")
    assert bundle["is_production"] is False
    assert bundle["shadow_mode"] is True
    assert bundle["include_macro"] is False
    assert bundle["feature_profile"] == "F3_price_vol_sector_no_macro"
    assert set(bundle["feature_columns"]).isdisjoint(set(MACRO_FEATURES))
    assert all(r["feature"] not in MACRO_FEATURES for r in res["top_shap"])
