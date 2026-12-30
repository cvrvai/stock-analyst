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
