"""Interactive Plotly chart generator & static PNG exporter (with Matplotlib fallback).

Standardized EMA colors (EXCLUSIVE DEFAULT):
- EMA 20: Yellow #F0B90B
- EMA 50: Pink #E83EAB
- EMA 200: Purple #B084F5

Visual language:
- SOLID lines for historical / actual observations
- DASHED lines for forecasted / predicted values
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from common import CHARTS_DIR, ensure_runtime_dirs, get_indicators_config, get_logger

logger = get_logger("stock_analyst.charts")

EMA_COLORS = {
    "ema_20": "#F0B90B",   # Yellow
    "ema_50": "#E83EAB",   # Pink
    "ema_200": "#B084F5",  # Purple
}

SMA_COLORS = {
    "sma_20": "#06B6D4",   # Cyan
    "sma_50": "#3B82F6",   # Royal Blue
    "sma_200": "#475569",  # Slate
}


def _export_plotly_png(fig: go.Figure, png_path: Path, width: int = 1280, height: int = 860) -> bool:
    """Attempt PNG export via Kaleido; return False on failure so caller can use matplotlib fallback."""
    try:
        fig.write_image(str(png_path), width=width, height=height, scale=1.5)
        return png_path.exists() and png_path.stat().st_size > 1000
    except Exception as exc:
        logger.warning("Kaleido PNG export unavailable (%s); using Matplotlib fallback.", exc)
        return False


def _mpl_forecast_fallback(
    ticker: str,
    hist: pd.DataFrame,
    price_points: list[dict[str, Any]],
    neutral_inds: list[dict[str, Any]],
    levels: dict[str, Any],
    png_path: Path,
    subtitle: str,
    show_sma: bool = False,
) -> None:
    """Clean 3-pane Matplotlib fallback ensuring PNG charts are always produced."""
    fig, (ax_p, ax_v, ax_m) = plt.subplots(
        3, 1, figsize=(13, 8.5), sharex=True,
        gridspec_kw={"height_ratios": [3.2, 1.0, 1.3]},
    )
    fig.patch.set_facecolor("#FFFFFF")
    h_dates = pd.to_datetime(hist.index)

    # Candlesticks
    up = hist["Close"] >= hist["Open"]
    colors = np.where(up, "#16A34A", "#DC2626")
    ax_p.vlines(h_dates, hist["Low"], hist["High"], color=colors, linewidth=0.9, alpha=0.85)
    body_low = np.minimum(hist["Open"], hist["Close"])
    body_h = np.maximum((hist["Close"] - hist["Open"]).abs(), 0.01)
    ax_p.bar(h_dates, body_h, bottom=body_low, color=colors, width=0.65, alpha=0.9)

    # Historical solid EMAs
    ax_p.plot(h_dates, hist["ema_20"], color=EMA_COLORS["ema_20"], lw=1.6, label="EMA 20")
    ax_p.plot(h_dates, hist["ema_50"], color=EMA_COLORS["ema_50"], lw=1.6, label="EMA 50")
    ax_p.plot(h_dates, hist["ema_200"], color=EMA_COLORS["ema_200"], lw=1.8, label="EMA 200")

    if show_sma:
        for col, lbl, lw in (("sma_20", "SMA 20", 1.3), ("sma_50", "SMA 50", 1.3), ("sma_200", "SMA 200", 1.5)):
            if col in hist.columns and hist[col].notna().any():
                ax_p.plot(h_dates, hist[col], color=SMA_COLORS[col], lw=lw, alpha=0.9, label=lbl)

    # Forecast dashed overlay
    last_dt = h_dates[-1]
    last_c = float(hist["Close"].iloc[-1])
    f_dates = [last_dt] + [pd.Timestamp(p["target_date"]) for p in price_points]
    f_neut = [last_c] + [p["neutral_price"] for p in price_points]
    f_bull = [last_c] + [p["bullish_price"] for p in price_points]
    f_bear = [last_c] + [p["bearish_price"] for p in price_points]
    f_lo80 = [last_c] + [p["ci_lower_80"] for p in price_points]
    f_hi80 = [last_c] + [p["ci_upper_80"] for p in price_points]

    ax_p.axvline(last_dt, color="#64748B", ls="--", lw=1.2)
    ax_p.axvspan(last_dt, f_dates[-1], color="#EFF6FF", alpha=0.8, zorder=0)
    ax_p.fill_between(f_dates, f_lo80, f_hi80, color="#10B981", alpha=0.14, label="80% Uncertainty Band")
    ax_p.plot(f_dates, f_bull, color="#16A34A", ls="--", lw=1.8, label="Bullish Scenario")
    ax_p.plot(f_dates, f_neut, color="#2563EB", ls="--", lw=1.6, label="Neutral Forecast")
    ax_p.plot(f_dates, f_bear, color="#DC2626", ls="--", lw=1.6, label="Bearish Scenario")

    if neutral_inds:
        ax_p.plot([last_dt] + [pd.Timestamp(x["target_date"]) for x in neutral_inds],
                  [float(hist["ema_20"].iloc[-1])] + [x["ema_20"] for x in neutral_inds],
                  color=EMA_COLORS["ema_20"], ls="--", lw=1.3)
        ax_p.plot([last_dt] + [pd.Timestamp(x["target_date"]) for x in neutral_inds],
                  [float(hist["ema_50"].iloc[-1])] + [x["ema_50"] for x in neutral_inds],
                  color=EMA_COLORS["ema_50"], ls="--", lw=1.3)
        ax_p.plot([last_dt] + [pd.Timestamp(x["target_date"]) for x in neutral_inds],
                  [float(hist["ema_200"].iloc[-1])] + [x["ema_200"] for x in neutral_inds],
                  color=EMA_COLORS["ema_200"], ls="--", lw=1.3)
        if show_sma:
            for col in ("sma_20", "sma_50", "sma_200"):
                if col in hist.columns and pd.notna(hist[col].iloc[-1]) and all(x.get(col) is not None for x in neutral_inds):
                    ax_p.plot([last_dt] + [pd.Timestamp(x["target_date"]) for x in neutral_inds],
                              [float(hist[col].iloc[-1])] + [x[col] for x in neutral_inds],
                              color=SMA_COLORS[col], ls="--", lw=1.2)

    if levels.get("resistance"):
        ax_p.axhline(levels["resistance"], color="#CA8A04", ls=":", lw=1.2, label=f"Resistance ${levels['resistance']:.2f}")
    if levels.get("support"):
        ax_p.axhline(levels["support"], color="#EF4444", ls=":", lw=1.2, label=f"Support ${levels['support']:.2f}")
    if levels.get("invalidation"):
        ax_p.axhline(levels["invalidation"], color="#7F1D1D", ls="-.", lw=1.0, label=f"Invalidation ${levels['invalidation']:.2f}")

    ax_p.set_title(f"{ticker} — Stock Analysis & Forecast  |  {subtitle}", loc="left", fontsize=12, fontweight="bold")
    ax_p.grid(color="#E2E8F0", lw=0.6)
    ax_p.legend(loc="upper left", ncol=4, fontsize=7.5, frameon=True)
    ax_p.set_ylabel("Price ($)")

    # Volume
    ax_v.bar(h_dates, hist["Volume"], color=colors, width=0.65, alpha=0.8)
    if "avg_vol_20" in hist:
        ax_v.plot(h_dates, hist["avg_vol_20"], color="#475569", lw=1.0, label="Avg Vol 20")
    ax_v.axvline(last_dt, color="#64748B", ls="--", lw=1.0)
    ax_v.set_ylabel("Volume")
    ax_v.grid(color="#E2E8F0", lw=0.5)

    # RSI(14) + Projected RSI
    ax_m.plot(h_dates, hist["rsi_14"], color="#7C3AED", lw=1.4, label="RSI (14)")
    if neutral_inds:
        ax_m.plot([last_dt] + [pd.Timestamp(x["target_date"]) for x in neutral_inds],
                  [float(hist["rsi_14"].iloc[-1])] + [x["rsi_14"] for x in neutral_inds],
                  color="#7C3AED", ls="--", lw=1.4, label="Projected RSI")
    ax_m.axhspan(30, 70, color="#F3E8FF", alpha=0.45)
    ax_m.axhline(70, color="#94A3B8", ls="--", lw=0.8)
    ax_m.axhline(30, color="#94A3B8", ls="--", lw=0.8)
    ax_m.axvline(last_dt, color="#64748B", ls="--", lw=1.0)
    ax_m.set_ylim(10, 90)
    ax_m.set_ylabel("RSI (14)")
    ax_m.legend(loc="upper left", fontsize=7.5, ncol=2)
    ax_m.grid(color="#E2E8F0", lw=0.5)
    ax_m.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))

    plt.tight_layout()
    fig.savefig(png_path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def generate_stock_forecast_chart(
    ticker: str,
    ind_df: pd.DataFrame,
    price_points: list[dict[str, Any]],
    indicator_points: list[dict[str, Any]],
    levels: dict[str, Any],
    output_stem: str | None = None,
    lookback_bars: int = 120,
    subtitle: str = "1D Primary Timeframe | Solid = Historical · Dashed = Forecast",
    prediction_id: str | None = None,
    selected_model: str | None = None,
    show_sma_in_png: bool | None = None,
) -> dict[str, str]:
    """Generate 3-pane interactive Plotly HTML + PNG stock forecast chart."""
    ensure_runtime_dirs()
    ma_cfg = get_indicators_config().get("moving_averages", {})
    sma_vis_default = bool(ma_cfg.get("smas_visible_by_default", False))
    eff_show_sma_png = bool(ma_cfg.get("smas_visible_in_png", False)) if show_sma_in_png is None else bool(show_sma_in_png)
    sma_trace_indices: list[int] = []
    hist = ind_df.tail(lookback_bars).copy()
    h_dates = pd.to_datetime(hist.index)
    last_dt = h_dates[-1]
    last_c = float(hist["Close"].iloc[-1])

    neutral_inds = [x for x in indicator_points if x.get("scenario", "neutral") == "neutral"]
    f_dates = [last_dt] + [pd.Timestamp(p["target_date"]) for p in price_points]
    f_neut = [last_c] + [p["neutral_price"] for p in price_points]
    f_bull = [last_c] + [p["bullish_price"] for p in price_points]
    f_bear = [last_c] + [p["bearish_price"] for p in price_points]
    f_lo80 = [last_c] + [p["ci_lower_80"] for p in price_points]
    f_hi80 = [last_c] + [p["ci_upper_80"] for p in price_points]
    f_lo95 = [last_c] + [p["ci_lower_95"] for p in price_points]
    f_hi95 = [last_c] + [p["ci_upper_95"] for p in price_points]

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.58, 0.16, 0.26],
        subplot_titles=(
            f"{ticker} — Price, EMA 20/50/200 & Forecast Scenarios",
            "Volume & Relative Volume (RVOL)",
            "Momentum: RSI (14) & MACD (12, 26, 9)",
        ),
    )

    # Row 1: Candlesticks
    fig.add_trace(
        go.Candlestick(
            x=h_dates,
            open=hist["Open"],
            high=hist["High"],
            low=hist["Low"],
            close=hist["Close"],
            increasing_line_color="#16A34A",
            decreasing_line_color="#DC2626",
            increasing_fillcolor="#16A34A",
            decreasing_fillcolor="#DC2626",
            name="Price (OHLC)",
        ),
        row=1, col=1,
    )

    # Historical solid EMAs (exclusive default)
    for col, label in (("ema_20", "EMA 20"), ("ema_50", "EMA 50"), ("ema_200", "EMA 200")):
        fig.add_trace(
            go.Scatter(
                x=h_dates, y=hist[col], mode="lines",
                line=dict(color=EMA_COLORS[col], width=2.0),
                name=label,
            ),
            row=1, col=1,
        )

    # Secondary toggleable SMAs (legendonly by default so EMA 20/50/200 remains primary & clean)
    for col, label, lw in (("sma_20", "SMA 20 (toggle)", 1.6), ("sma_50", "SMA 50 (toggle)", 1.6), ("sma_200", "SMA 200 (toggle)", 1.8)):
        if col in hist.columns and hist[col].notna().any():
            sma_trace_indices.append(len(fig.data))
            fig.add_trace(
                go.Scatter(
                    x=h_dates, y=hist[col], mode="lines",
                    line=dict(color=SMA_COLORS[col], width=lw),
                    name=label,
                    visible=True if sma_vis_default else "legendonly",
                ),
                row=1, col=1,
            )

    # Uncertainty bands (95% & 80%)
    fig.add_trace(
        go.Scatter(
            x=f_dates + f_dates[::-1],
            y=f_hi95 + f_lo95[::-1],
            fill="toself",
            fillcolor="rgba(37, 99, 235, 0.08)",
            line=dict(color="rgba(0,0,0,0)"),
            hoverinfo="skip",
            name="95% Interval",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=f_dates + f_dates[::-1],
            y=f_hi80 + f_lo80[::-1],
            fill="toself",
            fillcolor="rgba(16, 185, 129, 0.16)",
            line=dict(color="rgba(0,0,0,0)"),
            hoverinfo="skip",
            name="80% Interval",
        ),
        row=1, col=1,
    )

    # Forecasted scenario paths (DASHED)
    fig.add_trace(
        go.Scatter(x=f_dates, y=f_bull, mode="lines", line=dict(color="#16A34A", width=2.4, dash="dash"), name="Bullish Scenario"),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(x=f_dates, y=f_neut, mode="lines", line=dict(color="#2563EB", width=2.0, dash="dash"), name="Neutral Forecast"),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(x=f_dates, y=f_bear, mode="lines", line=dict(color="#DC2626", width=2.0, dash="dash"), name="Bearish Scenario"),
        row=1, col=1,
    )

    # Projected dashed EMAs
    if neutral_inds:
        ind_dates = [last_dt] + [pd.Timestamp(x["target_date"]) for x in neutral_inds]
        for col, label in (("ema_20", "Proj EMA 20"), ("ema_50", "Proj EMA 50"), ("ema_200", "Proj EMA 200")):
            vals = [float(hist[col].iloc[-1])] + [x[col] for x in neutral_inds]
            fig.add_trace(
                go.Scatter(
                    x=ind_dates, y=vals, mode="lines",
                    line=dict(color=EMA_COLORS[col], width=1.8, dash="dash"),
                    name=label,
                ),
                row=1, col=1,
            )
        for col, label in (("sma_20", "Proj SMA 20 (toggle)"), ("sma_50", "Proj SMA 50 (toggle)"), ("sma_200", "Proj SMA 200 (toggle)")):
            if col in hist.columns and pd.notna(hist[col].iloc[-1]) and all(x.get(col) is not None for x in neutral_inds):
                vals = [float(hist[col].iloc[-1])] + [x[col] for x in neutral_inds]
                sma_trace_indices.append(len(fig.data))
                fig.add_trace(
                    go.Scatter(
                        x=ind_dates, y=vals, mode="lines",
                        line=dict(color=SMA_COLORS[col], width=1.5, dash="dash"),
                        name=label,
                        visible=True if sma_vis_default else "legendonly",
                    ),
                    row=1, col=1,
                )

    # Support / Resistance / Entry / Target / Invalidation levels
    x_span = [h_dates[0], f_dates[-1]]
    if levels.get("resistance"):
        fig.add_trace(
            go.Scatter(
                x=x_span, y=[levels["resistance"], levels["resistance"]], mode="lines",
                line=dict(color="#CA8A04", width=1.4, dash="dot"),
                name=f"Resistance (${levels['resistance']:.2f})",
            ),
            row=1, col=1,
        )
    if levels.get("support"):
        fig.add_trace(
            go.Scatter(
                x=x_span, y=[levels["support"], levels["support"]], mode="lines",
                line=dict(color="#EF4444", width=1.4, dash="dot"),
                name=f"Support (${levels['support']:.2f})",
            ),
            row=1, col=1,
        )
    if levels.get("invalidation"):
        fig.add_trace(
            go.Scatter(
                x=x_span, y=[levels["invalidation"], levels["invalidation"]], mode="lines",
                line=dict(color="#7F1D1D", width=1.2, dash="dashdot"),
                name=f"Invalidation (${levels['invalidation']:.2f})",
            ),
            row=1, col=1,
        )

    # Target & Entry shaded rectangles
    if levels.get("entry_low") and levels.get("entry_high"):
        fig.add_hrect(
            y0=levels["entry_low"], y1=levels["entry_high"],
            fillcolor="rgba(59, 130, 246, 0.08)", line_width=0, row=1, col=1,
        )
    if levels.get("target_low") and levels.get("target_high"):
        fig.add_hrect(
            y0=levels["target_low"], y1=levels["target_high"],
            fillcolor="rgba(22, 163, 74, 0.08)", line_width=0, row=1, col=1,
        )

    # Forecast start & end dividers + shaded zone across all panels
    end_dt = f_dates[-1]
    for r in (1, 2, 3):
        fig.add_vline(x=last_dt, line_width=1.3, line_dash="dash", line_color="#64748B", row=r, col=1)
        fig.add_vline(x=end_dt, line_width=1.1, line_dash="dot", line_color="#64748B", row=r, col=1)
        fig.add_vrect(x0=last_dt, x1=end_dt, fillcolor="rgba(219, 234, 254, 0.35)", line_width=0, layer="below", row=r, col=1)

    fig.add_annotation(
        x=last_dt, y=1.01, yref="y domain",
        text=f"Start: {last_dt.strftime('%Y-%m-%d')}", showarrow=False,
        font=dict(color="#334155", size=9.5), xanchor="right", row=1, col=1,
    )
    fig.add_annotation(
        x=end_dt, y=1.01, yref="y domain",
        text=f"End: {end_dt.strftime('%Y-%m-%d')}", showarrow=False,
        font=dict(color="#2563EB", size=9.5), xanchor="right", row=1, col=1,
    )

    # Row 2: Volume + Avg Vol + spikes
    bar_colors = ["#16A34A" if c >= o else "#DC2626" for o, c in zip(hist["Open"], hist["Close"])]
    rvol_text = [f"RVOL: {rv:.2f}x" if pd.notna(rv) else "" for rv in hist.get("rvol_20", pd.Series(index=hist.index))]
    fig.add_trace(
        go.Bar(x=h_dates, y=hist["Volume"], marker_color=bar_colors, name="Volume", text=rvol_text, hovertemplate="%{x|%Y-%m-%d}<br>Vol: %{y:,.0f}<br>%{text}<extra></extra>"),
        row=2, col=1,
    )
    if "avg_vol_20" in hist:
        fig.add_trace(
            go.Scatter(x=h_dates, y=hist["avg_vol_20"], mode="lines", line=dict(color="#475569", width=1.2), name="Avg Vol 20"),
            row=2, col=1,
        )
    if "volume_spike" in hist:
        spikes = hist[hist["volume_spike"].fillna(False)]
        if not spikes.empty:
            fig.add_trace(
                go.Scatter(
                    x=pd.to_datetime(spikes.index), y=spikes["Volume"] * 1.05,
                    mode="markers", marker=dict(symbol="triangle-down", size=8, color="#F59E0B"),
                    name="Volume Spike (>=2x)",
                ),
                row=2, col=1,
            )

    # Row 3: RSI (14) + Projected RSI + MACD (toggleable)
    fig.add_trace(
        go.Scatter(x=h_dates, y=hist["rsi_14"], mode="lines", line=dict(color="#7C3AED", width=1.8), name="RSI (14)"),
        row=3, col=1,
    )
    if neutral_inds:
        ind_dates = [last_dt] + [pd.Timestamp(x["target_date"]) for x in neutral_inds]
        proj_rsi = [float(hist["rsi_14"].iloc[-1])] + [x["rsi_14"] for x in neutral_inds]
        fig.add_trace(
            go.Scatter(x=ind_dates, y=proj_rsi, mode="lines", line=dict(color="#7C3AED", width=1.8, dash="dash"), name="Proj RSI (14)"),
            row=3, col=1,
        )
    fig.add_hrect(y0=30, y1=70, fillcolor="rgba(167, 139, 250, 0.12)", line_width=0, row=3, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color="#94A3B8", line_width=0.9, row=3, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="#94A3B8", line_width=0.9, row=3, col=1)

    # MACD traces visible as legend-only toggle so RSI remains clean on scale by default
    fig.add_trace(
        go.Scatter(x=h_dates, y=hist["macd"], mode="lines", line=dict(color="#0EA5E9", width=1.4), name="MACD (toggle)", visible="legendonly"),
        row=3, col=1,
    )
    fig.add_trace(
        go.Scatter(x=h_dates, y=hist["macd_signal"], mode="lines", line=dict(color="#F97316", width=1.4), name="MACD Signal (toggle)", visible="legendonly"),
        row=3, col=1,
    )
    fig.add_trace(
        go.Bar(x=h_dates, y=hist["macd_hist"], name="MACD Hist (toggle)", marker_color="#94A3B8", visible="legendonly"),
        row=3, col=1,
    )

    meta_parts = []
    if selected_model:
        meta_parts.append(f"Model: {selected_model}")
    if prediction_id:
        meta_parts.append(f"ID: {prediction_id[:8]}")
    meta_parts.append(f"Start: {last_dt.strftime('%Y-%m-%d')} → End: {end_dt.strftime('%Y-%m-%d')}")
    meta_line = " · ".join(meta_parts) + " | " + subtitle

    fig.update_layout(
        template="plotly_white",
        height=880,
        title=dict(text=f"<b>{ticker}</b> — Technical Analysis & Forecast  <span style='font-size:11px;color:#475569'>{meta_line}</span>", x=0.02),
        hovermode="x unified",
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=-0.16, xanchor="center", x=0.5, font=dict(size=10)),
        margin=dict(l=55, r=45, t=78, b=115),
    )
    fig.update_xaxes(
        rangebreaks=[dict(bounds=["sat", "mon"])],
        row=1, col=1,
    )
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])], row=2, col=1)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])], row=3, col=1)
    fig.update_xaxes(
        rangeselector=dict(
            buttons=[
                dict(count=1, label="1M", step="month", stepmode="backward"),
                dict(count=3, label="3M", step="month", stepmode="backward"),
                dict(count=6, label="6M", step="month", stepmode="backward"),
                dict(step="all", label="All"),
            ]
        ),
        row=1, col=1,
    )
    fig.update_yaxes(title_text="Price ($)", side="right", row=1, col=1)
    fig.update_yaxes(title_text="Volume", side="right", row=2, col=1)
    fig.update_yaxes(title_text="RSI", side="right", range=[10, 90], row=3, col=1)

    stem = output_stem or f"{ticker}_{pd.Timestamp(last_dt).strftime('%Y%m%d')}_forecast"
    out_dir = CHARTS_DIR / "forecasts"
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / f"{stem}.html"
    png_path = out_dir / f"{stem}.png"

    fig.write_html(str(html_path), include_plotlyjs="cdn")
    if eff_show_sma_png and sma_trace_indices:
        for idx in sma_trace_indices:
            fig.data[idx].visible = True
    ok = _export_plotly_png(fig, png_path)
    if not ok:
        _mpl_forecast_fallback(ticker, hist, price_points, neutral_inds, levels, png_path, subtitle, show_sma=eff_show_sma_png)

    return {"html_path": str(html_path), "png_path": str(png_path)}


def generate_prediction_vs_actual_chart(
    ticker: str,
    prediction_id: str,
    hist_df: pd.DataFrame,
    original_price_points: list[Any],
    original_indicator_points: list[Any],
    actual_outcomes: list[Any],
    summary_stats: dict[str, Any],
    breakout_level: float | None = None,
    output_stem: str | None = None,
    show_sma_in_png: bool | None = None,
) -> dict[str, str]:
    """Generate immutable Prediction vs. Actual comparison chart.

    All required overlays are VISIBLE by default in both HTML and PNG exports:
    - Historical candlesticks up to forecast start date
    - Original predicted price path (dashed blue) + 80% & 95% intervals
    - Actual subsequent price movement (solid green)
    - Predicted EMA 20/50/200 (dashed) vs Actual EMA 20/50/200 (solid) in exact colors
    - Secondary toggleable SMA 20/50/200 (legendonly in HTML; optional in PNG)
    - Lower panel: Predicted RSI(14) (dashed) vs Actual RSI(14) (solid)
    - Breakout level, Forecast Start & End date markers, model name & error summary
    """
    ensure_runtime_dirs()
    ma_cfg = get_indicators_config().get("moving_averages", {})
    sma_vis_default = bool(ma_cfg.get("smas_visible_by_default", False))
    eff_show_sma_png = bool(ma_cfg.get("smas_visible_in_png", False)) if show_sma_in_png is None else bool(show_sma_in_png)
    sma_trace_indices: list[int] = []
    hist = hist_df.tail(45).copy()
    h_dates = pd.to_datetime(hist.index)
    anchor_dt = h_dates[-1]
    anchor_close = float(hist["Close"].iloc[-1])

    # Extract original predicted arrays
    p_dates = [anchor_dt] + [pd.Timestamp(p.target_date) for p in original_price_points]
    p_neut = [anchor_close] + [float(p.neutral_price) for p in original_price_points]
    p_lo80 = [anchor_close] + [float(p.ci_lower_80) for p in original_price_points]
    p_hi80 = [anchor_close] + [float(p.ci_upper_80) for p in original_price_points]
    p_lo95 = [anchor_close] + [float(p.ci_lower_95) for p in original_price_points]
    p_hi95 = [anchor_close] + [float(p.ci_upper_95) for p in original_price_points]
    end_dt = p_dates[-1]

    # Actual subsequent observations
    a_dates = [anchor_dt] + [pd.Timestamp(a.trading_date) for a in actual_outcomes]
    a_close = [anchor_close] + [float(a.close_price) for a in actual_outcomes]
    a_ema20 = [float(hist["ema_20"].iloc[-1])] + [a.actual_ema_20 for a in actual_outcomes]
    a_ema50 = [float(hist["ema_50"].iloc[-1])] + [a.actual_ema_50 for a in actual_outcomes]
    a_ema200 = [float(hist["ema_200"].iloc[-1])] + [a.actual_ema_200 for a in actual_outcomes]
    a_rsi = [float(hist["rsi_14"].iloc[-1])] + [a.actual_rsi_14 for a in actual_outcomes]

    p_ind_neut = [x for x in original_indicator_points if getattr(x, "scenario", "neutral") == "neutral"]
    pi_dates = [anchor_dt] + [pd.Timestamp(x.target_date) for x in p_ind_neut]

    selected_model = summary_stats.get("selected_model") or "unknown"
    status_label = str(summary_stats.get("status") or "evaluated").upper()

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.07,
        row_heights=[0.70, 0.30],
        subplot_titles=(
            f"{ticker} — Immutable Prediction vs. Actual Outcome (ID: {prediction_id[:8]} · Model: {selected_model})",
            "Predicted RSI (14) [Dashed] vs. Actual RSI (14) [Solid]",
        ),
    )

    # Historical context candles
    fig.add_trace(
        go.Candlestick(
            x=h_dates, open=hist["Open"], high=hist["High"], low=hist["Low"], close=hist["Close"],
            increasing_line_color="#64748B", decreasing_line_color="#334155",
            increasing_fillcolor="#94A3B8", decreasing_fillcolor="#475569",
            name="Historical OHLC",
        ),
        row=1, col=1,
    )

    # Original 95% and 80% uncertainty bands
    fig.add_trace(
        go.Scatter(
            x=p_dates + p_dates[::-1], y=p_hi95 + p_lo95[::-1],
            fill="toself", fillcolor="rgba(59, 130, 246, 0.08)",
            line=dict(color="rgba(0,0,0,0)"), name="Original 95% CI", hoverinfo="skip",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=p_dates + p_dates[::-1], y=p_hi80 + p_lo80[::-1],
            fill="toself", fillcolor="rgba(59, 130, 246, 0.16)",
            line=dict(color="rgba(0,0,0,0)"), name="Original 80% CI", hoverinfo="skip",
        ),
        row=1, col=1,
    )

    # Historical solid EMAs (for continuous context up to start date)
    for col_key, label in (("ema_20", "EMA 20"), ("ema_50", "EMA 50"), ("ema_200", "EMA 200")):
        fig.add_trace(
            go.Scatter(
                x=h_dates, y=hist[col_key], mode="lines",
                line=dict(color=EMA_COLORS[col_key], width=1.6),
                name=f"Hist {label}", showlegend=False,
            ),
            row=1, col=1,
        )

    # Predicted EMAs (DASHED) — VISIBLE BY DEFAULT!
    if p_ind_neut:
        for attr, col_key, label in (
            ("ema_20", "ema_20", "EMA 20"),
            ("ema_50", "ema_50", "EMA 50"),
            ("ema_200", "ema_200", "EMA 200"),
        ):
            p_vals = [float(hist[col_key].iloc[-1])] + [getattr(x, attr) for x in p_ind_neut]
            fig.add_trace(
                go.Scatter(
                    x=pi_dates, y=p_vals, mode="lines",
                    line=dict(color=EMA_COLORS[col_key], width=2.0, dash="dash"),
                    name=f"Pred {label} (dashed)",
                ),
                row=1, col=1,
            )

    # Actual EMAs (SOLID) — VISIBLE BY DEFAULT!
    for vals, col_key, label in (
        (a_ema20, "ema_20", "EMA 20"),
        (a_ema50, "ema_50", "EMA 50"),
        (a_ema200, "ema_200", "EMA 200"),
    ):
        fig.add_trace(
            go.Scatter(
                x=a_dates, y=vals, mode="lines",
                line=dict(color=EMA_COLORS[col_key], width=2.1),
                name=f"Actual {label} (solid)",
            ),
            row=1, col=1,
        )

    # Secondary toggleable SMAs (legendonly by default)
    for col_key, label, lw in (("sma_20", "SMA 20", 1.5), ("sma_50", "SMA 50", 1.5), ("sma_200", "SMA 200", 1.7)):
        if col_key in hist.columns and hist[col_key].notna().any():
            sma_trace_indices.append(len(fig.data))
            fig.add_trace(
                go.Scatter(
                    x=h_dates, y=hist[col_key], mode="lines",
                    line=dict(color=SMA_COLORS[col_key], width=lw),
                    name=f"Hist {label} (toggle)",
                    visible=True if sma_vis_default else "legendonly",
                ),
                row=1, col=1,
            )
            anchor_val = hist[col_key].iloc[-1]
            if pd.notna(anchor_val) and p_ind_neut and all(getattr(x, col_key, None) is not None for x in p_ind_neut):
                sma_trace_indices.append(len(fig.data))
                fig.add_trace(
                    go.Scatter(
                        x=pi_dates, y=[float(anchor_val)] + [getattr(x, col_key) for x in p_ind_neut],
                        mode="lines",
                        line=dict(color=SMA_COLORS[col_key], width=lw, dash="dash"),
                        name=f"Pred {label} (toggle)",
                        visible=True if sma_vis_default else "legendonly",
                    ),
                    row=1, col=1,
                )
            act_attr = f"actual_{col_key}"
            if pd.notna(anchor_val) and actual_outcomes and all(getattr(a, act_attr, None) is not None for a in actual_outcomes):
                sma_trace_indices.append(len(fig.data))
                fig.add_trace(
                    go.Scatter(
                        x=a_dates, y=[float(anchor_val)] + [getattr(a, act_attr) for a in actual_outcomes],
                        mode="lines",
                        line=dict(color=SMA_COLORS[col_key], width=lw),
                        name=f"Actual {label} (toggle)",
                        visible=True if sma_vis_default else "legendonly",
                    ),
                    row=1, col=1,
                )

    # Predicted price path (DASHED) vs Actual price path (SOLID)
    fig.add_trace(
        go.Scatter(
            x=p_dates, y=p_neut, mode="lines+markers",
            line=dict(color="#2563EB", width=2.5, dash="dash"), marker=dict(size=5),
            name="Predicted Price (dashed)",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=a_dates, y=a_close, mode="lines+markers",
            line=dict(color="#15803D", width=2.8), marker=dict(size=6),
            name="Actual Price (solid)",
        ),
        row=1, col=1,
    )

    if breakout_level is not None:
        fig.add_hline(
            y=breakout_level, line_dash="dot", line_color="#CA8A04",
            annotation_text=f"Breakout {breakout_level:.2f}", row=1, col=1,
        )

    # Forecast START and END date markers across both panels
    for r in (1, 2):
        fig.add_vline(x=anchor_dt, line_width=1.3, line_dash="dash", line_color="#475569", row=r, col=1)
        fig.add_vline(x=end_dt, line_width=1.2, line_dash="dot", line_color="#64748B", row=r, col=1)
        fig.add_vrect(x0=anchor_dt, x1=end_dt, fillcolor="rgba(219, 234, 254, 0.25)", line_width=0, layer="below", row=r, col=1)

    fig.add_annotation(
        x=anchor_dt, y=1.01, yref="y domain",
        text=f"Start: {anchor_dt.strftime('%Y-%m-%d')}", showarrow=False,
        font=dict(size=10, color="#334155"), xanchor="right", row=1, col=1,
    )
    fig.add_annotation(
        x=end_dt, y=1.01, yref="y domain",
        text=f"End: {end_dt.strftime('%Y-%m-%d')}", showarrow=False,
        font=dict(size=10, color="#334155"), xanchor="right", row=1, col=1,
    )

    # Row 2: RSI Comparison
    fig.add_trace(
        go.Scatter(x=h_dates, y=hist["rsi_14"], mode="lines", line=dict(color="#A78BFA", width=1.4), name="Historical RSI"),
        row=2, col=1,
    )
    if p_ind_neut:
        p_rsi = [float(hist["rsi_14"].iloc[-1])] + [x.rsi_14 for x in p_ind_neut]
        fig.add_trace(
            go.Scatter(x=pi_dates, y=p_rsi, mode="lines+markers", line=dict(color="#2563EB", width=2.2, dash="dash"), name="Predicted RSI (dashed)"),
            row=2, col=1,
        )
    fig.add_trace(
        go.Scatter(x=a_dates, y=a_rsi, mode="lines+markers", line=dict(color="#15803D", width=2.3), name="Actual RSI (solid)"),
        row=2, col=1,
    )
    fig.add_hline(y=70, line_dash="dash", line_color="#94A3B8", row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="#94A3B8", row=2, col=1)

    # Avoid two literal '$' signs triggering Plotly/MathJax inline LaTeX parsing in the title
    err_txt = (
        f"Model: {selected_model} | Horizon: {summary_stats.get('horizon_days')}D | "
        f"Pred: USD {summary_stats.get('predicted_price', 0):.2f} vs Actual: USD {summary_stats.get('actual_price', 0):.2f} | "
        f"Err: {summary_stats.get('pct_error', 0):.2f}% | "
        f"Dir: {'CORRECT' if summary_stats.get('direction_correct') else 'INCORRECT'} | {status_label}"
    )
    fig.update_layout(
        template="plotly_white",
        height=780,
        title=dict(text=f"<b>{ticker} Prediction vs Actual</b>  <span style='font-size:11.5px;color:#475569'>{err_txt}</span>", x=0.02),
        hovermode="x unified",
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=-0.19, xanchor="center", x=0.5, font=dict(size=9.5)),
        margin=dict(l=55, r=45, t=80, b=130),
    )
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    fig.update_yaxes(title_text="Price (USD)", side="right", row=1, col=1)
    fig.update_yaxes(title_text="RSI (14)", side="right", range=[10, 90], row=2, col=1)

    stem = output_stem or f"{ticker}_cmp_{prediction_id[:8]}"
    out_dir = CHARTS_DIR / "comparisons"
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / f"{stem}.html"
    png_path = out_dir / f"{stem}.png"

    fig.write_html(str(html_path), include_plotlyjs="cdn")
    if eff_show_sma_png and sma_trace_indices:
        for idx in sma_trace_indices:
            fig.data[idx].visible = True
    ok = _export_plotly_png(fig, png_path, width=1280, height=780)
    if not ok:
        # Matplotlib fallback mirroring all visible EMAs, CI bands, start/end dates, and RSI
        fig_m, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 7.6), sharex=True, gridspec_kw={"height_ratios": [2.5, 1.0]})
        ax1.plot(h_dates, hist["Close"], color="#475569", lw=1.4, label="Historical Close")
        ax1.fill_between(p_dates, p_lo95, p_hi95, color="#3B82F6", alpha=0.08, label="95% CI")
        ax1.fill_between(p_dates, p_lo80, p_hi80, color="#3B82F6", alpha=0.16, label="80% CI")
        for col_key, lbl in (("ema_20", "EMA 20"), ("ema_50", "EMA 50"), ("ema_200", "EMA 200")):
            ax1.plot(h_dates, hist[col_key], color=EMA_COLORS[col_key], lw=1.2, alpha=0.8)
        if p_ind_neut:
            for attr, col_key, lbl in (("ema_20", "ema_20", "EMA 20"), ("ema_50", "ema_50", "EMA 50"), ("ema_200", "ema_200", "EMA 200")):
                ax1.plot(pi_dates, [float(hist[col_key].iloc[-1])] + [getattr(x, attr) for x in p_ind_neut], color=EMA_COLORS[col_key], ls="--", lw=1.5, label=f"Pred {lbl}")
        ax1.plot(a_dates, a_ema20, color=EMA_COLORS["ema_20"], lw=1.6, label="Actual EMA 20")
        ax1.plot(a_dates, a_ema50, color=EMA_COLORS["ema_50"], lw=1.6, label="Actual EMA 50")
        ax1.plot(a_dates, a_ema200, color=EMA_COLORS["ema_200"], lw=1.6, label="Actual EMA 200")
        ax1.plot(p_dates, p_neut, color="#2563EB", ls="--", marker="o", ms=3.5, lw=2.2, label="Predicted Price")
        ax1.plot(a_dates, a_close, color="#15803D", ls="-", marker="o", ms=4.0, lw=2.4, label="Actual Price")
        ax1.axvline(anchor_dt, color="#475569", ls="--", lw=1.1)
        ax1.axvline(end_dt, color="#64748B", ls=":", lw=1.1)
        if breakout_level is not None:
            ax1.axhline(breakout_level, color="#CA8A04", ls=":", lw=1.2, label=f"Breakout {breakout_level:.2f}")
        ax1.set_title(f"{ticker} — {err_txt}", loc="left", fontsize=10, fontweight="bold")
        ax1.legend(loc="upper left", ncol=4, fontsize=7)
        ax1.grid(color="#E2E8F0", lw=0.6)
        ax1.set_ylabel("Price (USD)")

        ax2.plot(h_dates, hist["rsi_14"], color="#A78BFA", lw=1.2, label="Historical RSI")
        if p_ind_neut:
            ax2.plot(pi_dates, [float(hist["rsi_14"].iloc[-1])] + [x.rsi_14 for x in p_ind_neut], color="#2563EB", ls="--", lw=1.8, label="Predicted RSI")
        ax2.plot(a_dates, a_rsi, color="#15803D", lw=2.0, label="Actual RSI")
        ax2.axhline(70, color="#94A3B8", ls="--", lw=0.8)
        ax2.axhline(30, color="#94A3B8", ls="--", lw=0.8)
        ax2.axvline(anchor_dt, color="#475569", ls="--", lw=1.0)
        ax2.axvline(end_dt, color="#64748B", ls=":", lw=1.0)
        ax2.set_ylim(10, 90)
        ax2.legend(loc="upper left", ncol=3, fontsize=8)
        ax2.grid(color="#E2E8F0", lw=0.5)
        ax2.set_ylabel("RSI (14)")
        plt.tight_layout()
        fig_m.savefig(png_path, dpi=140, bbox_inches="tight")
        plt.close(fig_m)

    return {"html_path": str(html_path), "png_path": str(png_path)}


def generate_prebreakout_pattern_chart(
    ticker: str,
    ind_df: pd.DataFrame,
    event_date: Any,
    outcome_label: str,
    fwd_ret_pct: float,
    features_note: str,
    output_dir: Path | None = None,
    output_stem: str | None = None,
    pre_bars: int = 55,
    post_bars: int = 25,
) -> dict[str, str]:
    """Visualize a historical pre-breakout compression/contraction phase & realized outcome."""
    ensure_runtime_dirs()
    out_d = output_dir or (REPORTS_DIR / "research" / "charts")
    out_d.mkdir(parents=True, exist_ok=True)

    work = ind_df.copy()
    idx = pd.to_datetime(work.index)
    if idx.tz is not None:
        idx = idx.tz_convert("America/New_York").tz_localize(None)
    work.index = idx.normalize()
    ev_ts = pd.Timestamp(event_date).normalize()
    pos = work.index.get_indexer([ev_ts], method="nearest")[0]
    s_i = max(0, pos - pre_bars)
    e_i = min(len(work), pos + post_bars + 1)
    win = work.iloc[s_i:e_i].copy()
    ev_dt = work.index[pos]
    comp_start_dt = work.index[max(s_i, pos - 12)]
    end_dt = win.index[-1]

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05,
        row_heights=[0.70, 0.30],
        subplot_titles=(f"{ticker} — {outcome_label} (Fwd 20D Ret: {fwd_ret_pct:+.2f}%)", "Volume Contraction & Expansion"),
    )
    fig.add_trace(
        go.Candlestick(
            x=win.index, open=win["Open"], high=win["High"], low=win["Low"], close=win["Close"],
            increasing_line_color="#16A34A", decreasing_line_color="#DC2626", name="Price",
        ),
        row=1, col=1,
    )
    for col, lbl in (("ema_20", "EMA 20"), ("ema_50", "EMA 50"), ("ema_200", "EMA 200")):
        fig.add_trace(
            go.Scatter(x=win.index, y=win[col], mode="lines", line=dict(color=EMA_COLORS[col], width=2.0), name=lbl),
            row=1, col=1,
        )

    bar_cols = ["#D97706" if (comp_start_dt <= dt <= ev_dt) else ("#16A34A" if dt > ev_dt else "#94A3B8") for dt in win.index]
    fig.add_trace(go.Bar(x=win.index, y=win["Volume"], marker_color=bar_cols, name="Volume"), row=2, col=1)

    for r in (1, 2):
        fig.add_vrect(x0=comp_start_dt, x1=ev_dt, fillcolor="rgba(251, 191, 36, 0.16)", line_width=0, layer="below", row=r, col=1)
        fig.add_vrect(x0=ev_dt, x1=end_dt, fillcolor="rgba(22, 163, 74, 0.08)" if fwd_ret_pct >= 0 else "rgba(220, 38, 38, 0.08)", line_width=0, layer="below", row=r, col=1)
        fig.add_vline(x=ev_dt, line_dash="dash", line_color="#334155", line_width=1.2, row=r, col=1)

    fig.add_annotation(x=comp_start_dt, y=1.01, yref="y domain", text="Compression / Vol Contraction", showarrow=False, font=dict(size=10, color="#B45309"), xanchor="left", row=1, col=1)
    fig.add_annotation(x=ev_dt, y=1.01, yref="y domain", text=f"Signal: {ev_dt.strftime('%Y-%m-%d')}", showarrow=False, font=dict(size=10, color="#334155"), xanchor="left", row=1, col=1)

    fig.update_layout(
        template="plotly_white", height=640, width=1160,
        title=dict(text=f"<b>{ticker} Pre-Breakout Case Study</b>  <span style='font-size:11px;color:#475569'>{features_note}</span>", x=0.02),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=-0.16, xanchor="center", x=0.5),
        margin=dict(l=55, r=45, t=75, b=95),
    )
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    stem = output_stem or f"{ticker}_prebreakout_{ev_dt.strftime('%Y%m%d')}"
    html_p = out_d / f"{stem}.html"
    png_p = out_d / f"{stem}.png"
    fig.write_html(str(html_p), include_plotlyjs="cdn")
    try:
        fig.write_image(str(png_p), width=1160, height=640, scale=1.5)
    except Exception as exc:
        logger.warning("Pre-breakout pattern PNG fallback skipped: %s", exc)
    return {"html_path": str(html_p), "png_path": str(png_p)}
