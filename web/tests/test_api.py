"""Read-only FastAPI TestClient verification for the AI Stock Analyst Web Terminal."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from web.backend.main import app  # noqa: E402

client = TestClient(app)


def test_health_and_universe_and_db_counts():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["engine_a_predictions"] >= 96
    assert body["engine_b_predictions"] >= 20
    assert body["production_model"] == "v1.0.0-cpu-ensemble"

    u = client.get("/api/universe")
    assert u.status_code == 200
    tickers = [x["ticker"] for x in u.json()]
    assert "AAPL" in tickers and len(tickers) >= 45


def test_overview_stock_and_validation():
    ov = client.get("/api/overview")
    assert ov.status_code == 200
    ov_j = ov.json()
    assert "market_intel" in ov_j and "watchlist" in ov_j
    assert len(ov_j["market_intel"]["sector_rotation"]) == 15

    bad = client.get("/api/stock/BAD$$TICKER!")
    assert bad.status_code == 400

    st = client.get("/api/stock/AAPL?timeframe=1D&include_forecast=true")
    assert st.status_code == 200
    sj = st.json()
    assert sj["ticker"] == "AAPL"
    assert len(sj["ohlcv"]["dates"]) > 50
    assert len(sj["ohlcv"]["timestamps"]) == len(sj["ohlcv"]["dates"])
    assert all(
        sj["ohlcv"]["timestamps"][i] < sj["ohlcv"]["timestamps"][i + 1]
        for i in range(len(sj["ohlcv"]["timestamps"]) - 1)
    )
    assert "ema_20" in sj["ohlcv"] and "sma_20" in sj["ohlcv"]
    assert sj["forecast"] is not None

    st4 = client.get("/api/stock/INTC?timeframe=4H&include_forecast=false")
    assert st4.status_code == 200
    s4 = st4.json()["ohlcv"]
    assert len(s4["timestamps"]) == len(s4["dates"]) and len(s4["timestamps"]) > 20
    assert all(s4["timestamps"][i] < s4["timestamps"][i + 1] for i in range(len(s4["timestamps"]) - 1))

    # Newly exposed standard charting indicators
    for key in ("bb_upper", "bb_mid", "bb_lower", "vwap_20", "stoch_rsi_k", "adx_14", "atr_14", "obv"):
        assert key in sj["ohlcv"] and len(sj["ohlcv"][key]) == len(sj["ohlcv"]["dates"])


def test_ai_screener_templates_and_natural_language_parsing():
    tp = client.get("/api/screener/templates")
    assert tp.status_code == 200
    tpls = tp.json()
    assert len(tpls) >= 8 and all("prompt" in t and "title" in t for t in tpls)

    gc = client.post("/api/screener/ai", json={"prompt": "golden cross in semiconductors"})
    assert gc.status_code == 200
    gj = gc.json()
    assert gj["mapped"] is True
    assert gj["universe_scanned"] >= 40
    assert any(c["key"] == "sma_50" for c in gj["columns"])
    assert any("Golden Cross" in e for e in gj["explanation"])

    ov = client.post("/api/screener/ai", json={"prompt": "oversold RSI under 45"})
    assert ov.status_code == 200
    oj = ov.json()
    assert oj["mapped"] is True
    assert oj["sort_by"] == "rsi_14" and oj["sort_dir"] == "ascending"

    bad = client.post("/api/screener/ai", json={"prompt": "xyzzy banana purple"})
    assert bad.status_code == 200
    bj = bad.json()
    assert bj["mapped"] is False and "couldn't map" in bj["error_message"].lower()


def test_v2_analysis_position_size_copilot_and_alerts():
    av = client.get("/api/stock/INTC/analysis-v2?timeframe=1D&risk_budget=100&account_size=10000")
    assert av.status_code == 200
    aj = av.json()
    assert aj["ticker"] == "INTC"
    assert len(aj["lead_table"]) == 10
    assert aj["setup_scoring"]["max_score"] == 100
    assert len(aj["setup_scoring"]["components"]) == 8
    assert sum(c["max_points"] for c in aj["setup_scoring"]["components"]) == 100
    assert set(aj["modules"].keys()) == {"technical", "fundamental", "catalyst", "quantitative", "risk", "lead"}
    assert set(aj["trade_plan"]["scenarios"].keys()) == {"bullish", "bearish", "neutral"}

    # Position sizing math check
    ps = client.post(
        "/api/position-size",
        json={"entry_price": 100.0, "stop_price": 95.0, "risk_budget_usd": 100.0, "account_size_usd": 10000.0},
    )
    assert ps.status_code == 200
    pj = ps.json()
    assert pj["shares"] == 20 and pj["max_planned_loss_usd"] == 100.0

    # Copilot support + position size + alert creation + cleanup
    cp_sup = client.post("/api/copilot/chat", json={"ticker": "INTC", "timeframe": "1D", "message": "Where is the strongest support?"})
    assert cp_sup.status_code == 200
    csj = cp_sup.json()
    assert "draw_chart_level" in csj["tools_called"]
    assert any(a["type"] == "draw_level" for a in csj["chart_actions"])

    cp_al = client.post("/api/copilot/chat", json={"ticker": "INTC", "timeframe": "1D", "message": "Create an alert when resistance breaks"})
    assert cp_al.status_code == 200
    caj = cp_al.json()
    assert caj["created_alert"] is not None
    aid = caj["created_alert"]["alert_id"]
    al_list = client.get("/api/alerts").json()
    assert any(a["alert_id"] == aid for a in al_list)
    assert client.delete(f"/api/alerts/{aid}").json()["deleted"] is True

    # Copilot 5Y zero-lookahead backtest
    cp_bt = client.post("/api/copilot/chat", json={"ticker": "INTC", "timeframe": "1D", "message": "Backtest this over 5 years"})
    assert cp_bt.status_code == 200
    assert cp_bt.json()["backtest_summary"] is not None
    assert "total_trades" in cp_bt.json()["backtest_summary"]


def test_final_conclusion_engine_across_four_stocks():
    valid_labels = {
        "STRONG BULLISH SETUP",
        "BULLISH SETUP",
        "WAIT FOR CONFIRMATION",
        "NO VALID SETUP",
        "BEARISH SETUP",
        "STRONG BEARISH SETUP",
        "INSUFFICIENT DATA",
    }
    for sym in ("INTC", "AAPL", "NVDA", "MSFT"):
        r = client.get(f"/api/stock/{sym}/analysis-v2?timeframe=1D")
        assert r.status_code == 200, f"{sym} failed: {r.text}"
        body = r.json()
        fc = body["final_conclusion"]
        assert fc["label"] in valid_labels
        assert fc["market_direction"] in ("Bullish", "Neutral", "Bearish")
        assert fc["current_decision"] in ("Confirmed setup", "Wait", "No valid setup")
        assert 0 <= fc["setup_quality"] <= 100
        assert len(fc["explanation"]) >= 40
        assert "bullish_evidence" in fc["why"] and "what_would_change" in fc["why"]
        # Realistic target check: TP2 must never balloon to distant historical resistance
        assert body["trade_plan"]["rr_ratios"]["tp2"] <= 4.5
        assert body["fibonacci_levels"] is not None


def test_wave15_horizons_canonical_levels_evidence_and_edge_cases():
    # Horizons recalculate using horizon-specific timeframes
    sw = client.get("/api/stock/INTC/analysis-v2?horizon=swing").json()
    inv = client.get("/api/stock/INTC/analysis-v2?horizon=investing").json()
    assert sw["horizon"] == "swing" and sw["horizon_timeframes"] == ["4H", "1D", "1W"]
    assert inv["horizon"] == "investing" and inv["horizon_timeframes"] == ["1D", "1W", "1MO"]

    # Exact % distance math on canonical ladder
    pl = sw["price_levels"]
    cur_p = pl["current_price"]
    assert cur_p is not None and len(pl["ladder"]) >= 3
    for row in pl["ladder"]:
        expected = 0.0 if row["kind"] == "current" else round(((row["price"] - cur_p) / cur_p) * 100.0, 2)
        assert abs(row["distance_pct"] - expected) <= 0.02

    # Single source of truth sync across conclusion / structure / ladder
    assert sw["structure"]["immediate_resistance"] == pl["immediate_resistance"]
    assert sw["structure"]["immediate_support"] == pl["immediate_support"]
    assert sw["bottom_summary"]["final_verdict"] == sw["final_conclusion"]["label"]

    # 8-row Evidence Table + Hypothetical Conditional Plan + Smart Alert Presets + Similar Setups
    ev = sw["final_conclusion"]["evidence_table"]
    assert len(ev) == 8
    assert {r["status"] for r in ev}.issubset({"Positive", "Negative", "Neutral", "Missing data"})
    assert len(sw["smart_alert_presets"]) == 3
    assert "conditional_plan" in sw["trade_plan"]
    assert "sample_count" in sw["historical_similar_setups"]

    # Smart alert CRUD with timeframe & confirmation type
    al = client.post(
        "/api/alerts",
        json={
            "ticker": "INTC",
            "condition": "cross_above",
            "target_price": 60.0,
            "timeframe": "1D",
            "confirmation_type": "candle_close",
            "min_rvol": 1.2,
            "note": "Wave 1.5 test",
        },
    )
    assert al.status_code == 200
    aj = al.json()
    assert aj["confirmation_type"] == "candle_close" and aj["timeframe"] == "1D" and aj["min_rvol"] == 1.2
    assert client.delete(f"/api/alerts/{aj['alert_id']}").json()["deleted"] is True

    # Edge cases: insufficient historical data (15 rows)
    import pandas as pd
    import numpy as np
    from web.backend.trade_planner import build_final_conclusion

    tiny_df = pd.DataFrame(
        {"Open": np.ones(15) * 50, "High": np.ones(15) * 51, "Low": np.ones(15) * 49, "Close": np.ones(15) * 50, "Volume": np.ones(15) * 1000}
    )
    res_tiny = build_final_conclusion("TINY", tiny_df, {}, {"alignment": "mixed"}, None, {}, None, {"total_score": 0}, {"has_valid_setup": False, "rr_ratios": {"tp2": 0}})
    assert res_tiny["label"] == "INSUFFICIENT DATA"


def test_predictions_detail_research_and_automations():
    pr = client.get("/api/predictions")
    assert pr.status_code == 200
    rows = pr.json()["rows"]
    assert len(rows) >= 96

    pid = rows[0]["prediction_id"]
    det = client.get(f"/api/predictions/{pid}")
    assert det.status_code == 200
    assert det.json()["chart_integrity"]["valid"] is True

    res = client.get("/api/research")
    assert res.status_code == 200
    rj = res.json()
    assert rj["candidate"]["include_macro"] is False
    assert rj["candidate"]["is_production"] is False
    assert len(rj["event_predictions"]) >= 20

    auto = client.get("/api/automations")
    assert auto.status_code == 200
    assert len(auto.json()["schedules"]) == 4


def test_stock_mtf_endpoint_returns_4h_1d_1w():
    r = client.get("/api/stock/INTC/mtf")
    assert r.status_code == 200
    body = r.json()
    assert body["ticker"] == "INTC"
    assert isinstance(body["overall_verdict"], str) and len(body["overall_verdict"]) > 0
    tfs = {t["timeframe"]: t for t in body["timeframes"]}
    assert set(tfs.keys()) == {"4H", "1D", "1W"}
    for tf in ("4H", "1D", "1W"):
        assert tfs[tf]["available"] is True
        assert "ema_alignment" in tfs[tf]
        assert "sma_alignment" in tfs[tf]
        assert tfs[tf]["rsi_14"] is not None
        assert tfs[tf]["macd_hist"] is not None


def test_smart_search_intel_resolution_saved_store_and_html_report():
    sr = client.get("/api/search?q=intel")
    assert sr.status_code == 200
    assert any(h["ticker"] == "INTC" for h in sr.json())

    # Typing company name "INTEL" must auto-resolve cleanly to INTC
    rm = client.get("/api/stock/INTEL/mtf")
    assert rm.status_code == 200
    assert rm.json()["ticker"] == "INTC"

    # Saved watchlist CRUD
    s_add = client.post("/api/saved/stocks", json={"ticker": "ZZTEST", "company_name": "Test Co", "note": "watch"})
    assert s_add.status_code == 200
    assert s_add.json()["ticker"] == "ZZTEST"

    sv = client.get("/api/saved")
    assert sv.status_code == 200
    sv_j = sv.json()
    assert any(x["ticker"] == "ZZTEST" for x in sv_j["stocks"])
    assert len(sv_j["reports"]) > 0
    assert all(
        (rp["html_url"] or "").startswith("/api/reports/render?") or (rp["html_url"] or "").endswith(".html")
        for rp in sv_j["reports"]
    )
    render_sample = next((rp["html_url"] for rp in sv_j["reports"] if (rp["html_url"] or "").startswith("/api/reports/render?")), None)
    if render_sample:
        rr = client.get(render_sample)
        assert rr.status_code == 200 and "text/html" in rr.headers.get("content-type", "")

    s_del = client.delete("/api/saved/stocks/ZZTEST")
    assert s_del.status_code == 200 and s_del.json()["deleted"] is True

    # Saved snapshot CRUD
    sn = client.post(
        "/api/saved/snapshots",
        json={"ticker": "INTC", "price": 57.5, "overall_verdict": "Bearish Bias (Stabilizing)", "tf_4h_verdict": "Neutral", "tf_1d_verdict": "Neutral", "tf_1w_verdict": "Bearish"},
    )
    assert sn.status_code == 200
    sid = sn.json()["snapshot_id"]
    sn_del = client.delete(f"/api/saved/snapshots/{sid}")
    assert sn_del.status_code == 200 and sn_del.json()["deleted"] is True

    # Formatted HTML report rendering + traversal protection
    bad = client.get("/api/reports/render?rel=../pyproject.toml")
    assert bad.status_code == 400
    daily_url = client.get("/api/overview").json()["latest_daily_report_url"]
    assert daily_url is not None and not daily_url.endswith(".md")
    rep_resp = client.get(daily_url)
    assert rep_resp.status_code == 200
    assert "text/html" in rep_resp.headers.get("content-type", "")


def test_gemini_store_validation_immutability_and_evaluation(tmp_path):
    import sqlite3
    import numpy as np
    import pandas as pd
    import pytest
    from datetime import date
    from web.backend.gemini_store import GeminiResearchStore

    test_db = tmp_path / "test_gemini.db"
    store = GeminiResearchStore(db_path=test_db)

    base_payload = {
        "report_type": "stock_research",
        "ticker": "TEST",
        "company_name": "Test Corp",
        "sector": "Technology",
        "horizon": "swing",
        "market_data_as_of": "2026-10-01",
        "reference_price": 100.0,
        "market_direction": "Bullish",
        "final_conclusion": "BULLISH SETUP",
        "summary": "Constructive pullback above rising EMA 20 with verified revenue acceleration and solid cash flow.",
        "key_support": 95.0,
        "key_resistance": 105.0,
        "target_price": 108.0,
        "invalidation_price": 94.0,
        "supporting_evidence": ["Revenue +18% YoY"],
        "opposing_evidence": ["Macro rate risk"],
        "main_risks": ["Earnings volatility"],
        "data_sources": [{"name": "Test Filing", "url": "https://example.com/filing", "published": "2026-10-01"}],
        "research_origin": "gemini_manual",
        "quant_direction_at_time": "Bearish",
        "quant_conclusion_at_time": "BEARISH SETUP",
    }

    # Reject non-Gemini origin, short summary, and missing sources
    for bad_patch in (
        {"research_origin": "python_template"},
        {"summary": "Too short"},
        {"data_sources": []},
    ):
        bad = dict(base_payload, **bad_patch)
        with pytest.raises(ValueError):
            store.submit_gemini_research(bad, lookup_quant=False)

    res = store.submit_gemini_research(base_payload, lookup_quant=False)
    rep = res["report"]
    assert rep["agreement_status"] == "Conflicting"
    assert len(res["evaluations_created"]) == 4
    assert [e["horizon_days"] for e in res["evaluations_created"]] == [1, 5, 10, 20]

    # Verify SQLite immutability triggers block UPDATE and DELETE
    conn = sqlite3.connect(str(test_db))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "UPDATE gemini_research_reports SET market_direction = 'Bearish' WHERE research_id = ?",
            (rep["research_id"],),
        )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "DELETE FROM gemini_research_reports WHERE research_id = ?",
            (rep["research_id"],),
        )
    conn.close()

    # Evaluate 1D..20D using synthetic price path hitting target ($108+)
    bdays = pd.bdate_range("2026-10-01", periods=30)
    closes = np.linspace(100.0, 112.0, len(bdays))
    synth_df = pd.DataFrame(
        {"Open": closes - 0.5, "High": closes + 1.0, "Low": closes - 1.0, "Close": closes, "Volume": np.full(len(bdays), 1_000_000)},
        index=bdays,
    )
    spy_closes = np.linspace(500.0, 510.0, len(bdays))
    spy_df = pd.DataFrame(
        {"Open": spy_closes, "High": spy_closes + 1.0, "Low": spy_closes - 1.0, "Close": spy_closes, "Volume": np.full(len(bdays), 5_000_000)},
        index=bdays,
    )
    ev = store.evaluate_gemini_research(as_of_date=date(2026, 11, 20), price_map={"TEST": synth_df}, spy_df=spy_df)
    assert ev["matured_found"] == 4
    assert ev["evaluated"] == 4
    perf = store.get_performance_summary()
    assert perf["gemini_overall"]["directional_accuracy_pct"] == 100.0
    assert perf["gemini_overall"]["spy_avg_return_pct"] is not None


def test_gemini_api_endpoints_and_automations_timezone_metadata():
    # Live INTC genuine Gemini research & AAPL honest pending state
    intc = client.get("/api/gemini-research/latest/INTC")
    assert intc.status_code == 200
    ij = intc.json()
    assert ij["has_research"] is True
    assert ij["report"]["ticker"] == "INTC"
    assert ij["report"]["research_origin"] in ("gemini_manual", "gemini_scheduled_automation")
    assert ij["comparison"]["agreement_status"] in ("Aligned", "Mixed", "Conflicting")

    aapl = client.get("/api/gemini-research/latest/AAPL")
    assert aapl.status_code == 200
    aj = aapl.json()
    assert aj["has_research"] is False
    assert aj["status_message"] == "AI research pending."

    gr = client.get("/api/gemini-research")
    assert gr.status_code == 200
    gj = gr.json()
    assert gj["counts_by_type"]["stock_research"] >= 1
    assert "performance" in gj

    gp = client.get("/api/gemini-research/performance")
    assert gp.status_code == 200
    assert set(gp.json()["by_horizon"].keys()) == {"1D", "5D", "10D", "20D"}

    auto = client.get("/api/automations")
    assert auto.status_code == 200
    au = auto.json()
    assert len(au["schedules"]) == 4
    assert au["environment_status"]["market_timezone"] == "America/New_York"
    assert au["environment_status"]["user_timezone"] == "Asia/Phnom_Penh"
    assert au["environment_status"]["runs_when_pc_off"] is False
    for s in au["schedules"]:
        assert s["schedule_market_et"] and s["schedule_cambodia"]
        assert s["next_execution_cambodia"] is not None


def test_schedule_gates_and_dst_conversion():
    import sys
    from datetime import datetime
    from zoneinfo import ZoneInfo

    skill_dir = str(ROOT / ".agents" / "skills" / "stock-analyst" / "scripts")
    if skill_dir not in sys.path:
        sys.path.insert(0, skill_dir)
    from automation_gate import evaluate_gate

    # NYSE holiday closed
    assert evaluate_gate("pre_market", target_date="2026-12-25")["should_run"] is False
    # Early close Christmas Eve
    ec = evaluate_gate("post_market", target_date="2026-12-24")
    assert ec["should_run"] is True and ec["early_close"] is True
    # Monthly first-Sunday rule
    assert evaluate_gate("monthly", target_date="2027-01-03")["should_run"] is True
    assert evaluate_gate("monthly", target_date="2027-01-10")["should_run"] is False
    # EST vs EDT to Asia/Phnom_Penh
    ny = ZoneInfo("America/New_York")
    kh = ZoneInfo("Asia/Phnom_Penh")
    assert datetime(2026, 12, 30, 8, 30, tzinfo=ny).astimezone(kh).hour == 20  # EST -> 8:30 PM ICT
    assert datetime(2026, 7, 15, 8, 30, tzinfo=ny).astimezone(kh).hour == 19   # EDT -> 7:30 PM ICT


def test_analyst_cli_analyze_json_smoke():
    import json
    import subprocess

    proc = subprocess.run(
        [sys.executable, str(ROOT / "analyst.py"), "analyze", "INTC", "--horizon", "swing"],
        capture_output=True,
        text=True,
        timeout=90,
        cwd=str(ROOT),
    )
    assert proc.returncode == 0, f"stderr: {proc.stderr}"
    obj = json.loads(proc.stdout)
    assert obj["command"] == "analyze"
    assert obj["ticker"] == "INTC"
    assert obj["current_price"] is not None
    assert "quant_final_conclusion" in obj
    assert "existing_gemini_research" in obj


def test_15m_normalize_duplicate_close_and_day_trading_endpoint():
    import pandas as pd
    skill_dir = str(ROOT / ".agents" / "skills" / "stock-analyst" / "scripts")
    if skill_dir not in sys.path:
        sys.path.insert(0, skill_dir)
    from market_data import _normalize_yf_ohlcv

    idx = pd.date_range("2026-12-29 09:30", periods=5, freq="15min", tz="America/New_York")
    # Simulate yfinance returning BOTH 'Adj Close' and 'Close' columns
    raw_dup = pd.DataFrame(
        {
            "Adj Close": [57.1, 57.2, 57.3, 57.4, 57.5],
            "Close": [57.1, 57.2, 57.3, 57.4, 57.5],
            "High": [57.4, 57.5, 57.6, 57.7, 57.8],
            "Low": [56.9, 57.0, 57.1, 57.2, 57.3],
            "Open": [57.0, 57.1, 57.2, 57.3, 57.4],
            "Volume": [100000, 110000, 120000, 130000, 140000],
        },
        index=idx,
    )
    norm = _normalize_yf_ohlcv(raw_dup, "INTC")
    assert list(norm.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert len(norm) == 5

    # Simulate MultiIndex columns
    mi_cols = pd.MultiIndex.from_tuples(
        [("Adj Close", "INTC"), ("Close", "INTC"), ("High", "INTC"), ("Low", "INTC"), ("Open", "INTC"), ("Volume", "INTC")]
    )
    raw_mi = pd.DataFrame(raw_dup.to_numpy(), index=idx, columns=mi_cols)
    norm_mi = _normalize_yf_ohlcv(raw_mi, "INTC")
    assert list(norm_mi.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert len(norm_mi) == 5

    # Endpoint check: must never return 500 (200 with data, or honest 404 if feed unavailable)
    r1 = client.get("/api/stock/INTC?timeframe=15M&include_forecast=false")
    assert r1.status_code in (200, 404), f"Unexpected 15M status: {r1.status_code} {r1.text}"
    r2 = client.get("/api/stock/INTC/analysis-v2?timeframe=15M&horizon=day")
    assert r2.status_code in (200, 404), f"Unexpected 15M v2 status: {r2.status_code} {r2.text}"


def test_data_trader_detectors_and_structure_keys():
    """Verify FVG, RSI/MACD divergence, candlestick patterns, and Heikin Ashi."""
    import numpy as np
    import pandas as pd
    import sys
    from pathlib import Path

    scripts_dir = str(Path(__file__).resolve().parents[2] / ".agents" / "skills" / "stock-analyst" / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from indicators import (
        compute_all_indicators,
        compute_heikin_ashi,
        detect_candlestick_patterns,
        detect_divergences,
        detect_fair_value_gaps,
    )

    dates = pd.date_range("2026-01-01", periods=60, freq="B")
    # Build synthetic series with a clear bullish FVG around bar 45 and bullish engulfing at bar 58
    closes = np.linspace(100.0, 108.0, 60)
    opens = closes - 0.3
    highs = np.maximum(opens, closes) + 0.5
    lows = np.minimum(opens, closes) - 0.5
    vols = np.full(60, 1_000_000.0)
    # Create explicit bullish 3-candle FVG: low[46] > high[44]
    highs[44] = 105.0
    opens[45], closes[45], lows[45], highs[45] = 105.2, 110.0, 105.1, 110.2
    opens[46], closes[46], lows[46], highs[46] = 110.0, 111.0, 108.0, 111.5
    # Keep bars after 46 above 108.0 so the FVG stays unfilled
    for j in range(47, 60):
        opens[j], closes[j], lows[j], highs[j] = 110.5, 111.2, 109.5, 112.0
    # Create explicit Bullish Engulfing at bar 58
    opens[57], closes[57], lows[57], highs[57] = 111.0, 110.0, 109.8, 111.2
    opens[58], closes[58], lows[58], highs[58] = 109.7, 112.2, 109.6, 112.5

    df = pd.DataFrame(
        {"Open": opens, "High": highs, "Low": lows, "Close": closes, "Volume": vols},
        index=dates,
    )
    ind = compute_all_indicators(df)

    fvgs = detect_fair_value_gaps(ind)
    assert any(g["kind"] == "bullish" and g["status"] == "unfilled" for g in fvgs), f"Expected unfilled bullish FVG, got {fvgs}"

    pats = detect_candlestick_patterns(ind)
    assert any(p["name"] == "Bullish Engulfing" for p in pats), f"Expected Bullish Engulfing, got {pats}"

    divs = detect_divergences(ind)
    assert isinstance(divs, list)

    ha = compute_heikin_ashi(df)
    assert len(ha) == len(df)
    assert np.isclose(ha["Close"].iloc[-1], (opens[-1] + highs[-1] + lows[-1] + closes[-1]) / 4.0)

    # Verify API endpoint includes the three new additive structure fields
    resp = client.get("/api/stock/INTC?timeframe=1D&include_forecast=false")
    assert resp.status_code == 200
    st = resp.json().get("structure") or {}
    assert "fair_value_gaps" in st and isinstance(st["fair_value_gaps"], list)
    assert "divergences" in st and isinstance(st["divergences"], list)
    assert "candlestick_patterns" in st and isinstance(st["candlestick_patterns"], list)


def test_strategy_automation_endpoint_and_cli():
    """Verify Auto Strategy returns 7 evidence-tiered playbooks & excludes Tier 3 from Auto."""
    resp = client.get("/api/stock/INTC?timeframe=1D&include_forecast=false")
    assert resp.status_code == 200
    sa = resp.json().get("strategy_automation")
    assert sa is not None, "Missing strategy_automation on /api/stock/INTC"
    keys = {p["key"] for p in sa["playbooks"]}
    expected = {"squeeze", "breakout", "smc", "trend_fib", "divergence", "reversal", "heikin_trend"}
    assert keys == expected, f"Expected {expected}, got {keys}"
    assert sa["recommended_key"] in expected
    rec_pb = next(p for p in sa["playbooks"] if p["key"] == sa["recommended_key"])
    assert rec_pb["evidence_tier"] in (1, 2) and rec_pb["auto_eligible"] is True
    assert isinstance(sa["reason"], str) and len(sa["reason"]) > 5
    for p in sa["playbooks"]:
        assert 0 <= p["match_score"] <= 100
        assert isinstance(p["signal_count"], int)
        assert p["bias"] in ("Bullish", "Bearish", "Neutral")
        assert isinstance(p["layers"], list) and len(p["layers"]) > 0
        assert p["evidence_tier"] in (1, 2, 3)
        if p["evidence_tier"] == 3:
            assert p["auto_eligible"] is False

    # 3 Orthogonal Factors check
    orth = sa.get("orthogonal_factors")
    assert orth is not None
    assert set(("regime", "volatility", "liquidity_flow", "independent_count", "agreement", "collinearity_note")).issubset(orth.keys())
    assert 0 <= orth["independent_count"] <= 3

    v2_resp = client.get("/api/stock/INTC/analysis-v2?timeframe=1D&horizon=swing")
    assert v2_resp.status_code == 200
    v2_sa = v2_resp.json().get("strategy_automation")
    assert v2_sa is not None and v2_sa["recommended_key"] in expected


def test_empirical_upgrades_mfi_amt_friction_and_5gates():
    """Verify MFI(14), Vol Z-Score, Tier 3 Auto-exclusion, AMT stability, Friction p*, and 5-Gate Validator."""
    import numpy as np
    import pandas as pd

    scripts_dir = str(ROOT / ".agents" / "skills" / "stock-analyst" / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from indicators import compute_all_indicators, compute_mfi, compute_volume_zscore
    from web.backend.market_structure import compute_strategy_automation, compute_volume_profile
    from web.backend.trade_planner import calculate_position_size

    # 1. MFI(14) & Volume Z-Score(20) causal unit checks
    dates = pd.date_range("2026-01-01", periods=100, freq="B")
    closes = np.linspace(100.0, 140.0, 100)  # Steady uptrend -> high MFI & positive HA streak
    opens = closes - 0.6
    highs = closes + 0.4
    lows = opens - 0.4
    vols = np.full(100, 1_000_000.0)
    vols[-1] = 2_500_000.0  # Clear volume spike on final bar
    df = pd.DataFrame({"Open": opens, "High": highs, "Low": lows, "Close": closes, "Volume": vols}, index=dates)
    mfi = compute_mfi(df, 14)
    vz = compute_volume_zscore(df["Volume"], 20)
    assert float(mfi.iloc[-1]) >= 90.0
    assert float(vz.iloc[-1]) > 1.0 or np.isnan(vz.iloc[-1])  # Constant prior std is NaN if zero variance
    vols2 = 1_000_000.0 + np.sin(np.arange(100)) * 100_000.0
    vols2[-1] = 2_000_000.0
    df["Volume"] = vols2
    ind = compute_all_indicators(df)
    assert "mfi_14" in ind.columns and "vol_zscore_20" in ind.columns
    assert float(ind["vol_zscore_20"].iloc[-1]) > 3.0

    # Tier 3 exclusion even on a huge bullish Heikin Ashi streak
    sa = compute_strategy_automation(ind, {"structure_regime": "Uptrend (HH/HL)"}, ema_info={"alignment": "bullish_aligned"})
    rec = next(p for p in sa["playbooks"] if p["key"] == sa["recommended_key"])
    assert rec["auto_eligible"] is True and rec["evidence_tier"] in (1, 2)
    ha_pb = next(p for p in sa["playbooks"] if p["key"] == "heikin_trend")
    assert ha_pb["auto_eligible"] is False and ha_pb["evidence_tier"] == 3

    # 2. Contextual AMT Volume Profile + 50/60/70 stability + gap flag
    vp = compute_volume_profile(df, bins=24, timeframe="1D")
    assert vp["vah"] >= vp["poc_price"] >= vp["val"]
    assert vp["poc_50"] is not None and vp["poc_60"] is not None and vp["poc_70"] is not None
    assert vp["poc_drift_pct"] is not None and isinstance(vp["poc_stable"], bool)
    assert "overnight_gap_pct" in vp

    # 3. Risk-Survival & Friction Cliff p* formula check
    ps_high = calculate_position_size(100.0, 95.0, risk_budget_usd=350.0, account_size_usd=10000.0)
    assert ps_high["risk_pct_of_account"] == 3.5 and ps_high["risk_cap_exceeded"] is True
    ps_ok = calculate_position_size(100.0, 95.0, risk_budget_usd=100.0, account_size_usd=10000.0)
    assert ps_ok["risk_pct_of_account"] == 1.0 and ps_ok["risk_cap_exceeded"] is False

    v2_1d = client.get("/api/stock/INTC/analysis-v2?timeframe=1D&horizon=swing")
    assert v2_1d.status_code == 200
    tp_1d = v2_1d.json()["trade_plan"]
    er = tp_1d.get("execution_reality")
    assert er is not None
    rr1 = tp_1d["rr_ratios"]["tp1"]
    if rr1 > 0:
        expected_p = round(((1.0 + er["c_r"]) / (rr1 + 1.0)) * 100.0, 1)
        assert abs(er["p_star_tp1_pct"] - expected_p) <= 0.2
    assert er["dynamic_trailing_exit"]["ema_20"] is not None
    assert er["dynamic_trailing_exit"]["sma_20"] is not None

    v2_15m = client.get("/api/stock/INTC/analysis-v2?timeframe=15M&horizon=day")
    if v2_15m.status_code == 200:
        assert v2_15m.json()["trade_plan"]["execution_reality"]["friction_cliff_warning"] is True

    # 4. 5-Gate Pre-Live Backtest Validator API
    val_resp = client.get("/api/backtest/INTC/validate?years=5")
    assert val_resp.status_code == 200, val_resp.text
    vj = val_resp.json()
    vg = vj.get("validation_gates")
    assert vg is not None and vg["total_gates"] == 5 and len(vg["gates"]) == 5
    gate_ids = {g["id"] for g in vg["gates"]}
    assert gate_ids == {
        "standard_ohlc",
        "full_cost_accounting",
        "sample_depth_and_dsr",
        "parameter_stability",
        "null_baseline_benchmark",
    }
    assert all(g["status"] in ("PASS", "WARN", "FAIL") for g in vg["gates"])
    assert 0.0 <= vg["dsr"]["dsr_probability"] <= 1.0
    assert len(vg["parameter_stability"]["neighbors"]) == 5
    assert vg["null_benchmark"]["n_simulations"] == 200


def test_humbled_trader_5gate_checklist_extended_hours_and_funnel():
    """Verify PMH/HOD session splitting, 5-gate checklist clock/price rules, true daily PDH, and 2-stage funnel."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import pandas as pd

    from web.backend.market_structure import compute_first_look_checklist
    from web.backend.services import _split_intraday_sessions

    et = ZoneInfo("America/New_York")

    # 1. Synthetic intraday frame spanning Premarket (08:00), RTH (09:30..11:00), After-Hours (16:30)
    ts = pd.to_datetime(
        [
            "2026-12-29 08:00",
            "2026-12-29 09:00",
            "2026-12-29 09:30",
            "2026-12-29 10:15",
            "2026-12-29 11:00",
            "2026-12-29 16:30",
        ]
    ).tz_localize(et)
    df_intra = pd.DataFrame(
        {
            "Open": [100.0, 101.0, 101.5, 102.0, 103.5, 104.0],
            "High": [101.2, 102.5, 102.0, 103.8, 104.5, 106.0],  # PMH = 102.5, RTH HOD = 104.5 (prior_hod = 103.8), AH = 106.0
            "Low": [99.5, 100.5, 101.0, 101.8, 103.0, 103.8],
            "Close": [101.0, 102.0, 101.8, 103.6, 104.4, 105.0],
            "Volume": [50000, 60000, 200000, 250000, 300000, 40000],
        },
        index=ts,
    )
    rth_df, eth_df, eth_flags, anchors = _split_intraday_sessions(df_intra)
    assert len(rth_df) == 3  # Only 09:30, 10:15, 11:00
    assert len(eth_df) == 6
    assert eth_flags == [True, True, False, False, False, True]
    assert anchors["pmh"] == 102.5
    assert anchors["hod"] == 104.5
    assert anchors["prior_hod"] == 103.8

    # 2. Evaluate 5-gate checklist during active 10:30 AM ET window vs 09:45 AM ET chop vs Weekend standby
    levels = {
        "pdh": 103.0,
        "pdl": 98.0,
        "prev_day_close": 101.0,
        "sma_200_daily": 95.0,
        "pmh": 102.5,
        "pml": 99.5,
        "hod": 104.5,
        "lod": 101.0,
        "prior_hod": 103.8,
        "gap_pct": 3.4,
        "rvol_daily": 2.3,
    }
    active_1030 = datetime(2026, 12, 29, 10, 30, tzinfo=et)  # Tuesday 10:30 ET
    ck_pass = compute_first_look_checklist(104.4, levels, catalyst_count=2, now_utc=active_1030)
    assert ck_pass["passed_count"] == 5
    assert ck_pass["price_gates_passed"] == 4
    assert ck_pass["scanner_a"]["in_play"] is True

    chop_0945 = datetime(2026, 12, 29, 9, 45, tzinfo=et)  # Tuesday 09:45 ET (opening chop)
    ck_chop = compute_first_look_checklist(104.4, levels, catalyst_count=2, now_utc=chop_0945)
    assert ck_chop["gates"][0]["status"] == "wait" and ck_chop["passed_count"] == 4

    wknd = datetime(2026, 12, 27, 12, 0, tzinfo=et)  # Sunday
    ck_wknd = compute_first_look_checklist(90.0, levels, catalyst_count=0, now_utc=wknd)
    assert ck_wknd["gates"][0]["status"] == "standby"
    assert ck_wknd["price_gates_passed"] == 1  # Only prev_day_close (101) > sma_200 (95) passes; px=90 fails PDH/PMH/HOD

    # 3. API payload verification (1D & 15M RTH vs Extended + true daily PDH)
    st_1d = client.get("/api/stock/INTC?timeframe=1D&include_forecast=false")
    assert st_1d.status_code == 200
    j1d = st_1d.json()
    assert "first_look_checklist" in j1d and len(j1d["first_look_checklist"]["gates"]) == 5
    assert j1d["session_levels"]["pdh"] is not None
    assert j1d["session_levels"]["sma_200_daily"] is not None

    st_15_rth = client.get("/api/stock/INTC?timeframe=15M&include_forecast=false&include_extended=false")
    st_15_eth = client.get("/api/stock/INTC?timeframe=15M&include_forecast=false&include_extended=true")
    if st_15_rth.status_code == 200 and st_15_eth.status_code == 200:
        jr = st_15_rth.json()
        je = st_15_eth.json()
        # True daily PDH must match 1D session_levels PDH on 15M chart!
        assert jr["structure"]["pdh"] == j1d["session_levels"]["pdh"]
        assert all(x is False for x in jr["ohlcv"]["is_extended"])
        assert len(je["ohlcv"]["dates"]) >= len(jr["ohlcv"]["dates"])

    # 4. 2-Stage Funnel in AI Screener (Scanner A & Scanner B)
    sa_resp = client.post("/api/screener/ai", json={"prompt": "scanner a stocks in play"})
    assert sa_resp.status_code == 200
    saj = sa_resp.json()
    assert saj["mapped"] is True
    assert any(c["key"] == "gap_pct" for c in saj["columns"])
    assert any(c["type"] == "gates" for c in saj["columns"])

    sb_resp = client.post("/api/screener/ai", json={"prompt": "scanner b 5-gate trend join"})
    assert sb_resp.status_code == 200
    sbj = sb_resp.json()
    assert sbj["mapped"] is True
    assert "market_session" in sbj
    assert any(c["type"] == "gates" for c in sbj["columns"])
    assert any(c["key"] == "pmh" for c in sbj["columns"])
    if sbj["rows"]:
        assert len(sbj["rows"][0]["gates_detail"]) == 5
        assert sbj["rows"][0]["prev_above_sma_200"] is True
