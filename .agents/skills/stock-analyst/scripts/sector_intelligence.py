"""Normalized Sector Rotation Intelligence & Pre-Breakout Participation Engine (R2).

Normalizes all participation counts by the number of eligible stocks in each sector
so larger sectors NEVER dominate smaller sectors.

Terminology guarantee: OBV / up-down volume signals are explicitly labeled as
"observed_accumulation_like_behavior", distinct from verified SEC 13F / Form 4 flows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from common import REPORTS_DIR, ensure_runtime_dirs, get_logger

logger = get_logger("stock_analyst.sector_intel")


def compute_sector_rotation_panel(panel_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate normalized sector-level pre-breakout participation & breadth over time."""
    if panel_df.empty:
        return pd.DataFrame()
    work = panel_df.copy()
    work["date"] = pd.to_datetime(work["date"]).dt.normalize()
    work["is_base"] = (work["lifecycle_stage"] == "base_building").astype(float)
    work["is_prep"] = (work["lifecycle_stage"] == "pre_breakout_preparation").astype(float)
    work["is_conf"] = (work["lifecycle_stage"] == "confirmed_breakout").astype(float)
    work["is_any_pre"] = (work["lifecycle_stage"].isin(["base_building", "pre_breakout_preparation"])).astype(float)
    work["is_above_ema50"] = (work["dist_ema50_pct"] > 0).astype(float)
    work["is_pos_obv"] = (work["obv_slope_20d"] > 0).astype(float)

    grouped = (
        work.groupby(["date", "sector"], as_index=False)
        .agg(
            n_eligible=("ticker", "nunique"),
            sum_base=("is_base", "sum"),
            sum_prep=("is_prep", "sum"),
            sum_conf=("is_conf", "sum"),
            sum_any_pre=("is_any_pre", "sum"),
            sum_above_ema50=("is_above_ema50", "sum"),
            sum_pos_obv=("is_pos_obv", "sum"),
            sector_rs_spy_20d=("rs_spy_20d", "median"),
            sector_rs_spy_60d=("rs_spy_60d", "median"),
            median_rvol_20=("rvol_20", "median"),
            median_up_down_vol=("up_down_vol_ratio_20d", "median"),
        )
        .sort_values(["sector", "date"])
        .reset_index(drop=True)
    )

    denom = grouped["n_eligible"].clip(lower=1.0)
    grouped["pct_base_building"] = grouped["sum_base"] / denom * 100.0
    grouped["pct_pre_breakout_prep"] = grouped["sum_prep"] / denom * 100.0
    grouped["pct_confirmed_breakout"] = grouped["sum_conf"] / denom * 100.0
    grouped["pct_any_prebreakout"] = grouped["sum_any_pre"] / denom * 100.0
    grouped["pct_above_ema50"] = grouped["sum_above_ema50"] / denom * 100.0
    grouped["pct_positive_obv_slope"] = grouped["sum_pos_obv"] / denom * 100.0
    grouped["signal_classification"] = "observed_accumulation_like_behavior"

    # Causal participation deltas (1 step ~ 1 week when stride=5, 4 steps ~ 1 month)
    grouped["delta_prebreakout_1step"] = grouped.groupby("sector")["pct_any_prebreakout"].diff(1).fillna(0.0)
    grouped["delta_prebreakout_4step"] = grouped.groupby("sector")["pct_any_prebreakout"].diff(4).fillna(0.0)
    grouped["sector_mom_accel"] = grouped.groupby("sector")["sector_rs_spy_20d"].diff(2).fillna(0.0)

    cols = [
        "date",
        "sector",
        "n_eligible",
        "pct_base_building",
        "pct_pre_breakout_prep",
        "pct_confirmed_breakout",
        "pct_any_prebreakout",
        "delta_prebreakout_1step",
        "delta_prebreakout_4step",
        "pct_above_ema50",
        "pct_positive_obv_slope",
        "sector_rs_spy_20d",
        "sector_rs_spy_60d",
        "sector_mom_accel",
        "median_rvol_20",
        "median_up_down_vol",
        "signal_classification",
    ]
    return grouped[cols]


def enrich_panel_with_sector_features(panel_df: pd.DataFrame, sector_panel: pd.DataFrame) -> pd.DataFrame:
    """Causally join normalized sector participation features onto stock-date rows (strictly date == t)."""
    if panel_df.empty or sector_panel.empty:
        return panel_df
    keep_cols = [
        "date",
        "sector",
        "pct_any_prebreakout",
        "delta_prebreakout_4step",
        "pct_above_ema50",
        "pct_positive_obv_slope",
    ]
    sp = sector_panel[keep_cols].rename(
        columns={
            "pct_any_prebreakout": "sector_pct_prebreakout",
            "delta_prebreakout_4step": "sector_delta_prebreakout_4w",
            "pct_above_ema50": "sector_pct_above_ema50",
            "pct_positive_obv_slope": "sector_pct_pos_obv",
        }
    )
    out = panel_df.merge(sp, on=["date", "sector"], how="left")
    return out


def generate_sector_rotation_heatmap(
    sector_panel: pd.DataFrame,
    output_dir: Path | None = None,
    output_stem: str = "sector_rotation_heatmap",
    last_n_dates: int = 24,
) -> dict[str, str]:
    """Generate interactive Plotly HTML + PNG Sector Rotation Heatmap (% Pre-Breakout Participation)."""
    ensure_runtime_dirs()
    out_d = output_dir or (REPORTS_DIR / "research" / "charts")
    out_d.mkdir(parents=True, exist_ok=True)

    uniq_dates = sorted(sector_panel["date"].unique())[-last_n_dates:]
    sub = sector_panel[sector_panel["date"].isin(uniq_dates)].copy()
    sub["date_str"] = pd.to_datetime(sub["date"]).dt.strftime("%Y-%m-%d")
    piv = sub.pivot_table(index="sector", columns="date_str", values="pct_any_prebreakout", aggfunc="mean").fillna(0.0)
    # Sort sectors by latest normalized participation
    if not piv.empty:
        piv = piv.loc[piv.iloc[:, -1].sort_values(ascending=True).index]

    fig = go.Figure(
        data=go.Heatmap(
            z=piv.values,
            x=list(piv.columns),
            y=list(piv.index),
            colorscale="YlGnBu",
            zmin=0,
            zmax=100,
            colorbar=dict(title="% Eligible Stocks"),
            hovertemplate="Sector: %{y}<br>Date: %{x}<br>Pre-Breakout: %{z:.1f}%<extra></extra>",
        )
    )
    fig.update_layout(
        template="plotly_white",
        height=600,
        width=1180,
        title=dict(
            text="<b>Normalized Sector Rotation Heatmap</b>  <span style='font-size:12px;color:#475569'>% of eligible sector stocks in Base Building / Pre-Breakout Prep (observed accumulation-like behavior)</span>",
            x=0.02,
        ),
        xaxis_title="Observation Date",
        yaxis_title="Sector (Normalized by Eligible Count)",
        margin=dict(l=175, r=60, t=75, b=65),
    )

    html_p = out_d / f"{output_stem}.html"
    png_p = out_d / f"{output_stem}.png"
    fig.write_html(str(html_p), include_plotlyjs="cdn")
    try:
        fig.write_image(str(png_p), width=1180, height=600, scale=1.5)
    except Exception as exc:
        logger.warning("Kaleido heatmap export fallback: %s", exc)
        import matplotlib.pyplot as plt

        fig_m, ax = plt.subplots(figsize=(12, 6))
        im = ax.imshow(piv.values, aspect="auto", cmap="YlGnBu", vmin=0, vmax=100)
        ax.set_yticks(range(len(piv.index)))
        ax.set_yticklabels(piv.index, fontsize=8)
        ax.set_xticks(range(0, len(piv.columns), max(1, len(piv.columns) // 8)))
        ax.set_xticklabels(list(piv.columns)[:: max(1, len(piv.columns) // 8)], rotation=30, fontsize=8)
        plt.colorbar(im, ax=ax, label="% Eligible Stocks")
        ax.set_title("Normalized Sector Rotation Heatmap (% Pre-Breakout Participation)")
        plt.tight_layout()
        fig_m.savefig(png_p, dpi=140, bbox_inches="tight")
        plt.close(fig_m)

    return {"html_path": str(html_p), "png_path": str(png_p)}
