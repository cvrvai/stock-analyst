"""Service layer bridging FastAPI routes to the deterministic `stock-analyst` skill."""

from __future__ import annotations

import csv
import json
import math
import os
import re
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import select

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SKILL_SCRIPTS_DIR = PROJECT_ROOT / ".agents" / "skills" / "stock-analyst" / "scripts"
REPORTS_DIR = PROJECT_ROOT / "reports"
DATA_DIR = PROJECT_ROOT / "data"

if str(SKILL_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS_DIR))

from automation_gate import check_output_freshness, evaluate_gate  # noqa: E402
from charts import generate_stock_forecast_chart  # noqa: E402
from common import (  # noqa: E402
    get_automation_config,
    load_yaml_config,
)
from dashboard import build_prediction_dashboard  # noqa: E402
from evaluation import compute_segregated_performance, evaluate_pending_predictions  # noqa: E402
from forecasting import generate_multi_horizon_forecast  # noqa: E402
from fundamentals import analyze_fundamentals, apply_sector_peer_comparison  # noqa: E402
from indicators import (  # noqa: E402
    analyze_ema_conditions,
    analyze_multi_timeframe,
    analyze_sma_conditions,
    compute_all_indicators,
    detect_patterns,
)
from market_data import (  # noqa: E402
    DataUnavailableError,
    FredMacroProvider,
    SECEdgarProvider,
    YFinanceMarketDataProvider,
    _normalize_yf_ohlcv,
    resolve_universe,
)
from .market_structure import (  # noqa: E402
    compute_first_look_checklist,
    compute_market_structure,
    compute_strategy_automation,
    compute_volume_profile,
    get_market_session_status,
)
from market_intelligence import collect_market_intelligence  # noqa: E402
from reporting import _md_to_html, render_stock_report  # noqa: E402
from .user_store import user_store  # noqa: E402
from screener import score_stock  # noqa: E402
from storage import (  # noqa: E402
    ActualMarketOutcome,
    AutomationRun,
    BreakoutEventEvaluation,
    BreakoutEventPrediction,
    ForecastPricePoint,
    ForecastTechnicalIndicator,
    HistoricalReport,
    ModelVersion,
    Prediction,
    PredictionEvaluation,
    PredictionRepository,
)

TICKER_RE = re.compile(r"^[A-Z0-9.\-\^]{1,12}$")
VALID_TIMEFRAMES = {"1M", "5M", "15M", "30M", "1H", "4H", "1D", "1W", "1MO"}
INTRADAY_TIMEFRAMES = {"1M", "5M", "15M", "30M", "1H", "4H"}


def _split_intraday_sessions(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, list[bool], dict[str, Any]]:
    """Split prepost intraday DataFrame into RTH-only bars, full ETH bars, `is_extended` flags & PMH/HOD anchors."""
    from zoneinfo import ZoneInfo

    et_tz = ZoneInfo("America/New_York")
    if df.empty:
        return df, df, [], {"pmh": None, "pml": None, "hod": None, "lod": None, "prior_hod": None, "session_date": None}

    idx = pd.to_datetime(df.index)
    if idx.tz is not None:
        idx_et = idx.tz_convert(et_tz)
    else:
        idx_et = idx.tz_localize("UTC").tz_convert(et_tz)

    mins = idx_et.hour * 60 + idx_et.minute
    date_strs = idx_et.strftime("%Y-%m-%d")

    is_pm = (mins >= 4 * 60) & (mins < 9 * 60 + 30)
    is_rth = (mins >= 9 * 60 + 30) & (mins < 16 * 60)
    is_ah = (mins >= 16 * 60) & (mins <= 20 * 60)
    keep_eth = is_pm | is_rth | is_ah

    eth_df = df.loc[keep_eth].copy()
    eth_mins = mins[keep_eth]
    eth_is_ext = [bool(m < 9 * 60 + 30 or m >= 16 * 60) for m in eth_mins]

    rth_df = df.loc[is_rth].copy()
    if rth_df.empty:
        rth_df = eth_df.copy()

    # Determine latest active date (prefer latest date with RTH or PM bars)
    valid_dates = list(dict.fromkeys(date_strs[keep_eth]))
    rth_dates = list(dict.fromkeys(date_strs[is_rth]))
    target_date = valid_dates[-1] if valid_dates else None
    rth_target_date = rth_dates[-1] if rth_dates else target_date

    pmh = pml = hod = lod = prior_hod = None
    if target_date is not None:
        pm_slice = df.loc[is_pm & (date_strs == target_date)]
        if pm_slice.empty and rth_target_date and rth_target_date != target_date:
            pm_slice = df.loc[is_pm & (date_strs == rth_target_date)]
        if not pm_slice.empty:
            pmh = round(float(pm_slice["High"].max()), 2)
            pml = round(float(pm_slice["Low"].min()), 2)

    if rth_target_date is not None:
        rth_slice = df.loc[is_rth & (date_strs == rth_target_date)]
        if not rth_slice.empty:
            hod = round(float(rth_slice["High"].max()), 2)
            lod = round(float(rth_slice["Low"].min()), 2)
            prior_hod = round(float(rth_slice["High"].iloc[:-1].max()), 2) if len(rth_slice) >= 2 else hod

    anchors = {
        "pmh": pmh,
        "pml": pml,
        "hod": hod,
        "lod": lod,
        "prior_hod": prior_hod,
        "session_date": rth_target_date or target_date,
    }
    return rth_df, eth_df, eth_is_ext, anchors


def _fetch_extended_ohlcv(
    ticker: str,
    tf: str,
    include_extended: bool = False,
) -> tuple[pd.DataFrame, date, str, str, list[str], list[bool], dict[str, Any]]:
    """Fetch 1M/5M/15M/30M/1H/1MO OHLCV cleanly from yfinance (with prepost=True on intraday for PMH/PML)."""
    import yfinance as yf

    spec_map = {
        "1M": ("1m", "5d", "Free yfinance 1M feed limited to ~5 trading days (delayed)."),
        "5M": ("5m", "30d", "Free yfinance 5M feed limited to ~30 days (delayed)."),
        "15M": ("15m", "60d", "Free yfinance 15M feed limited to ~60 days (delayed)."),
        "30M": ("30m", "60d", "Free yfinance 30M feed limited to ~60 days (delayed)."),
        "1H": ("60m", "60d", "Free yfinance 1H extended-hours feed covers ~60 days (delayed)."),
        "1MO": ("1mo", "10y", "Monthly bars cover up to 10 years (end-of-day/delayed)."),
    }
    interval, period, lim_note = spec_map[tf]
    is_intra = tf != "1MO"
    ck = f"ext_yf_v2:{ticker}:{tf}"
    cached = _cache_get(ck, ttl_seconds=120.0 if tf in ("1M", "5M") else 300.0)
    if cached is None:
        raw = yf.download(
            ticker,
            period=period,
            interval=interval,
            prepost=is_intra,
            progress=False,
            auto_adjust=False,
        )
        df_all = _normalize_yf_ohlcv(raw, ticker)
        if df_all.empty:
            raise DataUnavailableError(f"No verified {tf} data available for {ticker}")
        if is_intra:
            rth_df, eth_df, eth_flags, anchors = _split_intraday_sessions(df_all)
        else:
            rth_df, eth_df, eth_flags, anchors = df_all, df_all, [False] * len(df_all), {}
        cached = (rth_df, eth_df, eth_flags, anchors)
        _cache_set(ck, cached)

    rth_df, eth_df, eth_flags, anchors = cached
    chosen_df = eth_df if (is_intra and include_extended) else rth_df
    chosen_flags = eth_flags if (is_intra and include_extended) else [False] * len(chosen_df)
    if chosen_df.empty:
        raise DataUnavailableError(f"No verified {tf} session bars available for {ticker}")
    as_of = pd.Timestamp(chosen_df.index[-1]).date()
    freshness = "delayed" if tf in ("1M", "5M", "15M", "30M", "1H") else "end-of-day"
    lims = [lim_note]
    if is_intra and include_extended:
        lims.append("Extended Hours (04:00–20:00 ET) enabled.")
    return chosen_df, as_of, "yfinance", freshness, lims, chosen_flags, anchors


def get_daily_and_session_levels(
    ticker: str,
    md: YFinanceMarketDataProvider | None = None,
    intraday_anchors: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return true Daily PDH, PDL, Prev Close, 200D SMA, Gap % + Intraday PMH/PML/HOD/LOD."""
    ck = f"sess_lvls:{ticker}"
    base = _cache_get(ck, ttl_seconds=300.0)
    if base is None:
        provider = md or YFinanceMarketDataProvider()
        pdh = pdl = prev_close = today_open = sma_200 = gap_pct = rvol_d = daily_hod = daily_lod = None
        try:
            pkt_1d = provider.get_ohlcv(ticker, timeframe="1D", period="3y")
            if not pkt_1d.df.empty:
                ind_1d = compute_all_indicators(pkt_1d.df)
                last_d = ind_1d.iloc[-1]
                prev_d = ind_1d.iloc[-2] if len(ind_1d) >= 2 else last_d
                pdh = round(float(prev_d["High"]), 2)
                pdl = round(float(prev_d["Low"]), 2)
                prev_close = round(float(prev_d["Close"]), 2)
                today_open = round(float(last_d["Open"]), 2)
                daily_hod = round(float(last_d["High"]), 2)
                daily_lod = round(float(last_d["Low"]), 2)
                if "sma_200" in ind_1d.columns and pd.notna(prev_d.get("sma_200")):
                    sma_200 = round(float(prev_d["sma_200"]), 2)
                elif "sma_200" in ind_1d.columns and pd.notna(last_d.get("sma_200")):
                    sma_200 = round(float(last_d["sma_200"]), 2)
                if pd.notna(last_d.get("rvol_20")):
                    rvol_d = round(float(last_d["rvol_20"]), 2)
                if prev_close and prev_close > 0 and today_open:
                    gap_pct = round(((today_open - prev_close) / prev_close) * 100.0, 2)
        except Exception:
            pass

        # Best-effort 15m extended-hours fetch for PMH / HOD if not already supplied
        pm_anchors: dict[str, Any] = {}
        try:
            _, _, _, _, _, _, pm_anchors = _fetch_extended_ohlcv(ticker, "15M", include_extended=False)
        except Exception:
            pm_anchors = {}

        base = {
            "pdh": pdh,
            "pdl": pdl,
            "prev_day_close": prev_close,
            "today_open": today_open,
            "sma_200_daily": sma_200,
            "gap_pct": gap_pct,
            "rvol_daily": rvol_d,
            "pmh": pm_anchors.get("pmh"),
            "pml": pm_anchors.get("pml"),
            "hod": pm_anchors.get("hod") if pm_anchors.get("hod") is not None else daily_hod,
            "lod": pm_anchors.get("lod") if pm_anchors.get("lod") is not None else daily_lod,
            "prior_hod": pm_anchors.get("prior_hod") if pm_anchors.get("prior_hod") is not None else daily_hod,
            "session_date": pm_anchors.get("session_date"),
        }
        _cache_set(ck, base)

    out = dict(base)
    if intraday_anchors:
        for k in ("pmh", "pml", "hod", "lod", "prior_hod", "session_date"):
            if intraday_anchors.get(k) is not None:
                out[k] = intraday_anchors[k]
    return out

_CACHE_LOCK = threading.Lock()
_TTL_CACHE: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str, ttl_seconds: float = 300.0) -> Any | None:
    with _CACHE_LOCK:
        entry = _TTL_CACHE.get(key)
        if entry is None:
            return None
        ts, val = entry
        if (time.time() - ts) > ttl_seconds:
            _TTL_CACHE.pop(key, None)
            return None
        return val


def _cache_set(key: str, val: Any) -> None:
    with _CACHE_LOCK:
        _TTL_CACHE[key] = (time.time(), val)


def _clean_json(val: Any) -> Any:
    """Recursively convert numpy/pandas/date objects and replace NaN/Inf with None."""
    if val is None or isinstance(val, (bool, str)):
        return val
    if isinstance(val, (int, np.integer)):
        return int(val)
    if isinstance(val, (float, np.floating)):
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(val, (datetime, date, pd.Timestamp)):
        return val.isoformat()
    if isinstance(val, Path):
        return str(val)
    if isinstance(val, dict):
        return {str(k): _clean_json(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_clean_json(x) for x in val]
    if isinstance(val, np.ndarray):
        return [_clean_json(x) for x in val.tolist()]
    if pd.isna(val):
        return None
    return val


def _to_reports_url(path_str: str | None) -> str | None:
    """Convert a local path inside `reports/` into a safe relative `/reports/...` URL."""
    if not path_str:
        return None
    try:
        p = Path(path_str).resolve()
        rel = p.relative_to(REPORTS_DIR.resolve())
        return "/reports/" + rel.as_posix()
    except Exception:
        return None


def _read_csv_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            parsed: dict[str, Any] = {}
            for k, v in row.items():
                if v is None or v == "":
                    parsed[k] = None
                    continue
                try:
                    if "." in v or "e" in v.lower():
                        fv = float(v)
                        parsed[k] = None if (math.isnan(fv) or math.isinf(fv)) else fv
                    else:
                        parsed[k] = int(v)
                except ValueError:
                    parsed[k] = v
            rows.append(parsed)
    return rows


def _to_formatted_report_url(path_str: str | None) -> str | None:
    """Always return a styled HTML viewer URL (never raw .md)."""
    if not path_str:
        return None
    try:
        p = Path(path_str).resolve()
        rel = p.relative_to(REPORTS_DIR.resolve())
        if p.suffix.lower() == ".html":
            return "/reports/" + rel.as_posix()
        # Prefer sibling .html if it exists
        sib_html = p.with_suffix(".html")
        if sib_html.exists():
            return "/reports/" + sib_html.relative_to(REPORTS_DIR.resolve()).as_posix()
        return f"/api/reports/render?rel={rel.as_posix()}"
    except Exception:
        return None


def render_report_html(rel_path: str) -> str:
    """Safely render a report file inside `reports/` as styled HTML (rejects traversal)."""
    cleaned = rel_path.replace("\\", "/").lstrip("/")
    if ".." in cleaned.split("/"):
        raise ValueError("Invalid report path")
    target = (REPORTS_DIR / cleaned).resolve()
    root_res = REPORTS_DIR.resolve()
    if not str(target).startswith(str(root_res)) or not target.is_file():
        raise ValueError(f"Report not found: {rel_path}")
    if target.suffix.lower() == ".html":
        return target.read_text(encoding="utf-8", errors="replace")
    if target.suffix.lower() == ".md":
        md_text = target.read_text(encoding="utf-8", errors="replace")
        return _md_to_html(md_text, target.stem.replace("_", " ").title())
    raise ValueError(f"Unsupported report format: {target.suffix}")


COMPANY_ALIAS_MAP: dict[str, str] = {
    "INTEL": "INTC",
    "INTEL CORP": "INTC",
    "INTEL CORPORATION": "INTC",
    "APPLE": "AAPL",
    "APPLE INC": "AAPL",
    "NVIDIA": "NVDA",
    "MICROSOFT": "MSFT",
    "GOOGLE": "GOOGL",
    "ALPHABET": "GOOGL",
    "AMAZON": "AMZN",
    "TESLA": "TSLA",
    "META": "META",
    "FACEBOOK": "META",
    "NETFLIX": "NFLX",
    "BROADCOM": "AVGO",
    "COCA-COLA": "KO",
    "COCA COLA": "KO",
    "COKE": "KO",
    "PEPSI": "PEP",
    "PEPSICO": "PEP",
    "MCDONALDS": "MCD",
    "MCDONALD'S": "MCD",
    "WALMART": "WMT",
    "COSTCO": "COST",
    "EXXON": "XOM",
    "EXXONMOBIL": "XOM",
    "CHEVRON": "CVX",
    "JPMORGAN": "JPM",
    "JP MORGAN": "JPM",
    "GOLDMAN": "GS",
    "GOLDMAN SACHS": "GS",
    "VISA": "V",
    "MASTERCARD": "MA",
    "LILLY": "LLY",
    "ELI LILLY": "LLY",
    "PFIZER": "PFE",
    "BOEING": "BA",
    "DISNEY": "DIS",
    "ORACLE": "ORCL",
    "ADOBE": "ADBE",
    "SALESFORCE": "CRM",
    "PALANTIR": "PLTR",
    "COINBASE": "COIN",
    "TSMC": "TSM",
    "QUALCOMM": "QCOM",
    "MICRON": "MU",
    "HONEYWELL": "HON",
    "EQUINIX": "EQIX",
    "AMD": "AMD",
    "ADVANCED MICRO": "AMD",
    "BERKSHIRE": "BRK-B",
    "JOHNSON": "JNJ",
    "ABBVIE": "ABBV",
    "STARBUCKS": "SBUX",
    "MONSTER": "MNST",
    "PROCTER": "PG",
    "CATERPILLAR": "CAT",
    "S&P 500": "SPY",
    "S&P": "SPY",
    "NASDAQ": "QQQ",
}

KNOWN_COMPANY_NAMES: dict[str, str] = {
    "INTC": "Intel Corporation",
    "AAPL": "Apple Inc.",
    "NVDA": "NVIDIA Corporation",
    "MSFT": "Microsoft Corporation",
    "GOOGL": "Alphabet Inc.",
    "AMZN": "Amazon.com, Inc.",
    "TSLA": "Tesla, Inc.",
    "META": "Meta Platforms, Inc.",
    "NFLX": "Netflix, Inc.",
    "AVGO": "Broadcom Inc.",
    "AMD": "Advanced Micro Devices, Inc.",
    "KO": "The Coca-Cola Company",
    "PEP": "PepsiCo, Inc.",
    "MCD": "McDonald's Corporation",
    "WMT": "Walmart Inc.",
    "COST": "Costco Wholesale Corporation",
    "XOM": "Exxon Mobil Corporation",
    "CVX": "Chevron Corporation",
    "JPM": "JPMorgan Chase & Co.",
    "GS": "The Goldman Sachs Group, Inc.",
    "V": "Visa Inc.",
    "MA": "Mastercard Incorporated",
    "LLY": "Eli Lilly and Company",
    "PFE": "Pfizer Inc.",
    "BA": "The Boeing Company",
    "DIS": "The Walt Disney Company",
    "ORCL": "Oracle Corporation",
    "ADBE": "Adobe Inc.",
    "CRM": "Salesforce, Inc.",
    "PLTR": "Palantir Technologies Inc.",
    "COIN": "Coinbase Global, Inc.",
    "TSM": "Taiwan Semiconductor Manufacturing",
    "QCOM": "QUALCOMM Incorporated",
    "MU": "Micron Technology, Inc.",
    "HON": "Honeywell International Inc.",
    "EQIX": "Equinix, Inc.",
    "PG": "The Procter & Gamble Company",
    "ABBV": "AbbVie Inc.",
    "MNST": "Monster Beverage Corporation",
    "CAT": "Caterpillar Inc.",
    "GE": "GE Aerospace",
    "JNJ": "Johnson & Johnson",
    "ISRG": "Intuitive Surgical, Inc.",
    "NEM": "Newmont Corporation",
    "SPY": "SPDR S&P 500 ETF Trust",
    "QQQ": "Invesco QQQ Trust",
}


def search_symbols(query: str, limit: int = 8) -> list[dict[str, str]]:
    """Fast local alias + universe search with graceful yfinance fallback."""
    q = query.strip()
    if not q:
        return []
    qu = q.upper()
    results: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(ticker: str, name: str, sector: str = "") -> None:
        tu = ticker.upper()
        if tu in seen or not TICKER_RE.match(tu):
            return
        seen.add(tu)
        results.append({"ticker": tu, "company_name": name or KNOWN_COMPANY_NAMES.get(tu, tu), "sector": sector})

    # 1. Exact alias match (e.g. "INTEL" -> "INTC")
    if qu in COMPANY_ALIAS_MAP:
        t_al = COMPANY_ALIAS_MAP[qu]
        _add(t_al, KNOWN_COMPANY_NAMES.get(t_al, t_al))

    # 2. Local universe & known company directory
    univ = {u["ticker"]: u["sector"] for u in get_universe_tickers()}
    for tkr, sec in univ.items():
        cn = KNOWN_COMPANY_NAMES.get(tkr, "")
        if tkr == qu or tkr.startswith(qu) or (cn and qu in cn.upper()):
            _add(tkr, cn or tkr, sec)
    for alias, tkr in COMPANY_ALIAS_MAP.items():
        if qu in alias:
            _add(tkr, KNOWN_COMPANY_NAMES.get(tkr, tkr), univ.get(tkr, ""))

    # 3. Online yfinance Search fallback when local hits are sparse
    if len(results) < 4 and len(qu) >= 2:
        try:
            import yfinance as yf
            sr = yf.Search(q, max_results=6)
            for item in getattr(sr, "quotes", []) or []:
                qt = str(item.get("quoteType", "")).upper()
                if qt and qt not in ("EQUITY", "ETF"):
                    continue
                sym = str(item.get("symbol", "")).upper()
                name = str(item.get("shortname") or item.get("longname") or sym)
                sec = str(item.get("sector") or "")
                _add(sym, name, sec)
        except Exception:
            pass

    return results[:limit]


def resolve_symbol(raw: str) -> tuple[str, str | None]:
    """Resolve user input (company name or ticker) to a verified ticker symbol.

    Returns (resolved_ticker, resolved_from_or_None).
    """
    cleaned = raw.strip().upper()
    if not cleaned:
        raise ValueError("Ticker or company name cannot be empty.")
    if cleaned in COMPANY_ALIAS_MAP:
        mapped = COMPANY_ALIAS_MAP[cleaned]
        return mapped, (cleaned if mapped != cleaned else None)
    # Check partial company alias / name lookup if raw contains spaces or is >5 alpha chars
    if " " in cleaned or (cleaned.isalpha() and len(cleaned) >= 5):
        hits = search_symbols(cleaned, limit=3)
        if hits:
            top = hits[0]["ticker"]
            return top, (cleaned if top != cleaned else None)
    return validate_ticker(cleaned), None


def _get_repo() -> PredictionRepository:
    return PredictionRepository()


def validate_ticker(ticker: str) -> str:
    t = ticker.strip().upper()
    if not TICKER_RE.match(t):
        raise ValueError(f"Invalid ticker symbol: '{ticker}'")
    return t


def validate_timeframe(timeframe: str) -> str:
    tf = timeframe.strip().upper()
    if tf not in VALID_TIMEFRAMES:
        raise ValueError(f"Invalid timeframe: '{timeframe}'. Expected one of {sorted(VALID_TIMEFRAMES)}")
    return tf


def get_health() -> dict[str, Any]:
    repo = _get_repo()
    mv, sv = repo.get_production_versions()
    with repo.session() as sess:
        ea_count = sess.execute(select(Prediction.id)).all()
        eb_count = sess.execute(select(BreakoutEventPrediction.id)).all()
    return _clean_json(
        {
            "status": "ok",
            "db_backend": "sqlite" if repo.sqlite_path else "remote_sql",
            "engine_a_predictions": len(ea_count),
            "engine_b_predictions": len(eb_count),
            "production_model": mv.version_tag,
            "production_strategy": sv.version_tag,
            "cpu_only_enforced": True,
            "data_disclosure": "Free zero-key stack: yfinance (EOD / ~15m delayed), SEC EDGAR, FRED public CSV.",
        }
    )


def get_universe_tickers() -> list[dict[str, str]]:
    seen: dict[str, str] = {}
    for entry in resolve_universe("core_multi_sector"):
        seen[entry["ticker"].upper()] = entry["sector"]
    try:
        rcfg = load_yaml_config("research_discovery.yaml")
        for sec, tlist in (rcfg.get("research_75") or {}).items():
            for t in tlist:
                tu = str(t).upper()
                if tu not in seen:
                    seen[tu] = sec
    except Exception:
        pass
    return [{"ticker": k, "sector": v} for k, v in sorted(seen.items())]


def _get_market_intel_cached(refresh: bool = False) -> dict[str, Any]:
    key = "market_intel"
    if not refresh:
        cached = _cache_get(key, ttl_seconds=300.0)
        if cached is not None:
            return cached
    md = YFinanceMarketDataProvider()
    macro = FredMacroProvider()
    intel = collect_market_intelligence(md, macro)
    _cache_set(key, intel)
    return intel


def _build_latest_watchlist_from_db(repo: PredictionRepository) -> dict[str, Any]:
    """Read the latest live_forward scan cohort (horizon=10D) quickly from SQLite + cached bars."""
    rows = repo.query_prediction_history(prediction_origin="live_forward", horizon_days=10)
    if not rows:
        return {"as_of": None, "items": []}

    valid_dates = [r["prediction_date"] for r in rows if r.get("prediction_date")]
    if not valid_dates:
        return {"as_of": None, "items": []}
    latest_as_of = max(valid_dates)
    cohort = [r for r in rows if r.get("prediction_date") == latest_as_of]
    # Deduplicate by ticker keeping newest created_at
    by_ticker: dict[str, dict[str, Any]] = {}
    for r in cohort:
        tkr = r["ticker"]
        if tkr not in by_ticker or str(r.get("created_at", "")) > str(by_ticker[tkr].get("created_at", "")):
            by_ticker[tkr] = r

    md = YFinanceMarketDataProvider()
    items: list[dict[str, Any]] = []
    for tkr, r in sorted(by_ticker.items(), key=lambda kv: (kv[1].get("breakout_score") or 0), reverse=True):
        ema20 = ema50 = ema200 = sma20 = sma50 = sma200 = rsi14 = rvol20 = None
        try:
            cache_p = md._cache_path(tkr, "1D", "3y")
            if cache_p.exists():
                ind_df = compute_all_indicators(pd.read_parquet(cache_p))
                if not ind_df.empty:
                    last = ind_df.iloc[-1]
                    ema20 = float(last["ema_20"]) if pd.notna(last.get("ema_20")) else None
                    ema50 = float(last["ema_50"]) if pd.notna(last.get("ema_50")) else None
                    ema200 = float(last["ema_200"]) if pd.notna(last.get("ema_200")) else None
                    sma20 = float(last["sma_20"]) if pd.notna(last.get("sma_20")) else None
                    sma50 = float(last["sma_50"]) if pd.notna(last.get("sma_50")) else None
                    sma200 = float(last["sma_200"]) if pd.notna(last.get("sma_200")) else None
                    rsi14 = float(last["rsi_14"]) if pd.notna(last.get("rsi_14")) else None
                    rvol20 = float(last["rvol_20"]) if pd.notna(last.get("rvol_20")) else None
        except Exception:
            pass

        items.append(
            {
                "prediction_id": r["prediction_id"],
                "ticker": tkr,
                "company_name": r.get("company_name") or tkr,
                "sector": r.get("sector") or "Unknown",
                "current_price": r.get("original_price"),
                "predicted_price_10d": r.get("predicted_price"),
                "predicted_direction": r.get("predicted_direction"),
                "selected_model": r.get("selected_model"),
                "setup_category": r.get("setup_category"),
                "breakout_score": r.get("breakout_score"),
                "entry_zone_low": r.get("entry_zone_low"),
                "entry_zone_high": r.get("entry_zone_high"),
                "target_zone_low": r.get("target_zone_low"),
                "target_zone_high": r.get("target_zone_high"),
                "invalidation_level": r.get("invalidation_level"),
                "ema_20": round(ema20, 2) if ema20 is not None else None,
                "ema_50": round(ema50, 2) if ema50 is not None else None,
                "ema_200": round(ema200, 2) if ema200 is not None else None,
                "sma_20": round(sma20, 2) if sma20 is not None else None,
                "sma_50": round(sma50, 2) if sma50 is not None else None,
                "sma_200": round(sma200, 2) if sma200 is not None else None,
                "rsi_14": round(rsi14, 2) if rsi14 is not None else None,
                "rvol_20": round(rvol20, 2) if rvol20 is not None else None,
                "chart_html_url": _to_reports_url(r.get("original_chart_html_path")),
            }
        )
    return {"as_of": latest_as_of, "items": items}


def get_overview(refresh: bool = False) -> dict[str, Any]:
    intel = _get_market_intel_cached(refresh=refresh)
    repo = _get_repo()
    watchlist = _build_latest_watchlist_from_db(repo)
    segregated = compute_segregated_performance(repo)

    with repo.session() as sess:
        runs = list(
            sess.scalars(select(AutomationRun).order_by(AutomationRun.started_at.desc()).limit(6)).all()
        )
        run_rows = [
            {
                "run_id": rn.run_id,
                "job_type": rn.job_type,
                "run_date": rn.run_date.isoformat(),
                "status": rn.status,
                "market_regime": rn.market_regime,
                "data_freshness": rn.data_freshness,
                "started_at": rn.started_at.isoformat() if rn.started_at else None,
            }
            for rn in runs
        ]

    # Latest daily report link (ALWAYS formatted HTML, never raw .md!)
    daily_html = sorted((REPORTS_DIR / "daily").glob("*.html"), reverse=True) if (REPORTS_DIR / "daily").exists() else []
    daily_md = sorted((REPORTS_DIR / "daily").glob("*.md"), reverse=True) if (REPORTS_DIR / "daily").exists() else []
    if daily_html:
        latest_daily_url = _to_reports_url(str(daily_html[0]))
    elif daily_md:
        latest_daily_url = _to_formatted_report_url(str(daily_md[0]))
    else:
        latest_daily_url = None

    return _clean_json(
        {
            "market_intel": intel,
            "watchlist": watchlist,
            "segregated_performance": segregated,
            "recent_runs": run_rows,
            "latest_daily_report_url": latest_daily_url,
            "data_disclosure": "Free zero-key market data: yfinance (EOD / ~15-min delayed), SEC EDGAR, FRED.",
        }
    )


def get_stock_terminal_data(
    ticker: str,
    timeframe: str = "1D",
    include_forecast: bool = True,
    fast_forecast: bool = True,
    include_extended: bool = False,
) -> dict[str, Any]:
    tkr, resolved_from = resolve_symbol(ticker)
    tf = validate_timeframe(timeframe)
    md = YFinanceMarketDataProvider()
    ext_flags_all: list[bool] = []
    intra_anchors: dict[str, Any] = {}
    if tf in ("1M", "5M", "15M", "30M", "1MO") or (tf == "1H" and include_extended):
        raw_df, data_as_of, data_source, data_freshness, data_lims, ext_flags_all, intra_anchors = _fetch_extended_ohlcv(
            tkr, tf, include_extended=include_extended
        )
        pkt = None
    else:
        period_map = {"1D": "3y", "1W": "5y", "4H": "730d", "1H": "730d"}
        pkt = md.get_ohlcv(tkr, timeframe=tf, period=period_map[tf])
        raw_df = pkt.df
        data_as_of = pkt.data_as_of
        data_source = pkt.source
        data_freshness = pkt.freshness
        data_lims = pkt.limitations

    raw_df = raw_df.copy()
    if ext_flags_all and len(ext_flags_all) == len(raw_df):
        raw_df["_is_ext"] = ext_flags_all
    else:
        raw_df["_is_ext"] = False

    ind_df = compute_all_indicators(raw_df)
    if ind_df.empty:
        raise DataUnavailableError(f"No indicator data available for {tkr} ({tf})")
    ind_df = ind_df[~ind_df.index.duplicated(keep="last")].sort_index()

    # Additional V2 EMAs: EMA 9 & EMA 100
    ind_df["ema_9"] = ind_df["Close"].astype(float).ewm(span=9, adjust=False).mean()
    ind_df["ema_100"] = ind_df["Close"].astype(float).ewm(span=100, adjust=False).mean()

    ema_info = analyze_ema_conditions(ind_df)
    sma_info = analyze_sma_conditions(ind_df)
    patterns = detect_patterns(ind_df)

    is_intraday = tf in INTRADAY_TIMEFRAMES
    tail_n = 260 if not is_intraday else 300
    view = ind_df.tail(tail_n).copy()

    # Anchored VWAP from the visible window's lowest low
    try:
        anchor_pos = int(np.argmin(view["Low"].to_numpy(dtype=float)))
        tp_s = (view["High"].astype(float) + view["Low"].astype(float) + view["Close"].astype(float)) / 3.0
        vol_s = view["Volume"].astype(float).fillna(0.0)
        avwap_vals = [np.nan] * len(view)
        if anchor_pos < len(view):
            cum_pv = (tp_s.iloc[anchor_pos:] * vol_s.iloc[anchor_pos:]).cumsum()
            cum_v = vol_s.iloc[anchor_pos:].cumsum().replace(0.0, np.nan)
            avwap_slice = (cum_pv / cum_v).to_numpy(dtype=float)
            for k, val in enumerate(avwap_slice):
                avwap_vals[anchor_pos + k] = val
        view["anchored_vwap"] = avwap_vals
    except Exception:
        view["anchored_vwap"] = np.nan

    structure = compute_market_structure(view, timeframe=tf)
    session_levels = get_daily_and_session_levels(tkr, md=md, intraday_anchors=intra_anchors)
    # Override intraday PDH/PDL with Yesterday's TRUE Daily High/Low (fixes prior-candle bug!)
    if session_levels.get("pdh") is not None:
        structure["pdh"] = session_levels["pdh"]
    if session_levels.get("pdl") is not None:
        structure["pdl"] = session_levels["pdl"]
    structure["pmh"] = session_levels.get("pmh")
    structure["pml"] = session_levels.get("pml")
    structure["hod"] = session_levels.get("hod")
    structure["lod"] = session_levels.get("lod")
    structure["sma_200_daily"] = session_levels.get("sma_200_daily")
    structure["prev_day_close"] = session_levels.get("prev_day_close")
    structure["gap_pct"] = session_levels.get("gap_pct")

    strategy_automation = compute_strategy_automation(view, structure, ema_info=ema_info, patterns=patterns)
    volume_profile = compute_volume_profile(view, bins=24, timeframe=tf)
    market_session = get_market_session_status()

    dt_fmt = "%Y-%m-%d %H:%M" if is_intraday else "%Y-%m-%d"

    def _to_display_epoch(idx_val: Any) -> int:
        ts = pd.Timestamp(idx_val)
        if ts.tzinfo is not None:
            ts = ts.tz_convert("America/New_York").tz_localize(None)
        return int(ts.tz_localize("UTC").timestamp())

    # Deduplicate and guarantee strictly ascending integer timestamps for lightweight-charts
    keep_positions: list[int] = []
    dates: list[str] = []
    timestamps: list[int] = []
    last_epoch: int | None = None
    for pos, idx_val in enumerate(view.index):
        epoch = _to_display_epoch(idx_val)
        if last_epoch is not None and epoch <= last_epoch:
            continue
        last_epoch = epoch
        keep_positions.append(pos)
        ts = pd.Timestamp(idx_val)
        if ts.tzinfo is not None and is_intraday:
            ts = ts.tz_convert("America/New_York")
        dates.append(ts.strftime(dt_fmt))
        timestamps.append(epoch)

    if len(keep_positions) != len(view):
        view = view.iloc[keep_positions]

    def _arr(col: str) -> list[float | None]:
        if col not in view.columns:
            return [None] * len(view)
        return [None if pd.isna(v) else round(float(v), 4) for v in view[col].to_numpy()]

    ohlcv = {
        "dates": dates,
        "timestamps": timestamps,
        "is_extended": [bool(x) for x in view["_is_ext"].to_numpy()] if "_is_ext" in view.columns else [False] * len(view),
        "open": _arr("Open"),
        "high": _arr("High"),
        "low": _arr("Low"),
        "close": _arr("Close"),
        "volume": _arr("Volume"),
        "avg_vol_20": _arr("avg_vol_20"),
        "rvol_20": _arr("rvol_20"),
        "vol_zscore_20": _arr("vol_zscore_20"),
        "mfi_14": _arr("mfi_14"),
        "bb_width": _arr("bb_width"),
        "volume_spike": [bool(x) if pd.notna(x) else False for x in view["volume_spike"].to_numpy()] if "volume_spike" in view.columns else [False] * len(view),
        "ema_9": _arr("ema_9"),
        "ema_20": _arr("ema_20"),
        "ema_50": _arr("ema_50"),
        "ema_100": _arr("ema_100"),
        "ema_200": _arr("ema_200"),
        "anchored_vwap": _arr("anchored_vwap"),
        "sma_20": _arr("sma_20"),
        "sma_50": _arr("sma_50"),
        "sma_200": _arr("sma_200"),
        "rsi_14": _arr("rsi_14"),
        "macd": _arr("macd"),
        "macd_signal": _arr("macd_signal"),
        "macd_hist": _arr("macd_hist"),
        "bb_upper": _arr("bb_upper"),
        "bb_mid": _arr("bb_mid"),
        "bb_lower": _arr("bb_lower"),
        "vwap_20": _arr("vwap_20"),
        "stoch_rsi_k": _arr("stoch_rsi_k"),
        "stoch_rsi_d": _arr("stoch_rsi_d"),
        "adx_14": _arr("adx_14"),
        "plus_di_14": _arr("plus_di_14"),
        "minus_di_14": _arr("minus_di_14"),
        "atr_14": _arr("atr_14"),
        "obv": _arr("obv"),
    }

    forecast_payload: dict[str, Any] | None = None
    scored_payload: dict[str, Any] | None = None
    fund_payload: dict[str, Any] | None = None
    news_payload: list[dict[str, Any]] = []
    levels: dict[str, Any] = {
        "resistance": patterns.get("nearest_resistance"),
        "support": patterns.get("nearest_support"),
        "entry_low": None,
        "entry_high": None,
        "target_low": None,
        "target_high": None,
        "invalidation": None,
    }

    if tf == "1D" and include_forecast and pkt is not None:
        fc_key = f"fc:{tkr}:{data_as_of.isoformat()}:{fast_forecast}"
        fc = _cache_get(fc_key, ttl_seconds=600.0)
        if fc is None:
            os.environ["CUDA_VISIBLE_DEVICES"] = ""
            fc = generate_multi_horizon_forecast(tkr, raw_df, include_chronos=False, fast_mode=fast_forecast)
            _cache_set(fc_key, fc)

        info_key = f"info:{tkr}"
        info = _cache_get(info_key, ttl_seconds=900.0)
        if info is None:
            info = md.get_ticker_info(tkr)
            _cache_set(info_key, info)

        news_key = f"news:{tkr}"
        news_payload = _cache_get(news_key, ttl_seconds=600.0)
        if news_payload is None:
            news_payload = md.get_news(tkr, limit=6)
            _cache_set(news_key, news_payload)

        intel = _get_market_intel_cached(refresh=False)
        fund_payload = analyze_fundamentals(tkr, info.get("sector", "Unknown"), info, ref_date=data_as_of)
        apply_sector_peer_comparison([fund_payload])
        sec_score = intel.get("sector_score_map", {}).get(fund_payload["sector"], 50.0)
        scored_payload = score_stock(
            ticker=tkr,
            ind_df=ind_df,
            ema_info=ema_info,
            patterns=patterns,
            fund=fund_payload,
            sector_score=sec_score,
            news=news_payload,
            mtf=None,
            market_regime=intel.get("regime_label", "Sideways"),
        )
        levels.update(
            {
                "entry_low": scored_payload.get("entry_zone_low"),
                "entry_high": scored_payload.get("entry_zone_high"),
                "target_low": scored_payload.get("target_zone_low"),
                "target_high": scored_payload.get("target_zone_high"),
                "invalidation": scored_payload.get("invalidation_level"),
            }
        )

        neut_inds = [ip for ip in fc.indicator_points if ip.get("scenario") == "neutral"]
        forecast_payload = {
            "selected_model": fc.selected_model,
            "model_version_tag": fc.model_version_tag,
            "confidence_label": fc.confidence_label,
            "limitations": fc.limitations,
            "model_benchmarks": fc.model_benchmarks,
            "horizon_summaries": {str(h): v for h, v in fc.horizon_summaries.items()},
            "price_points": fc.price_points,
            "neutral_indicators": neut_inds,
        }

    last_close_val = float(view["Close"].iloc[-1]) if not view.empty else None
    first_look_checklist = compute_first_look_checklist(
        current_price=last_close_val,
        session_levels=session_levels,
        catalyst_count=len(news_payload),
    )

    return _clean_json(
        {
            "ticker": tkr,
            "resolved_from": resolved_from,
            "timeframe": tf,
            "include_extended": bool(is_intraday and include_extended),
            "data_as_of": data_as_of.isoformat(),
            "data_source": data_source,
            "data_freshness": data_freshness,
            "limitations": data_lims,
            "market_session": market_session,
            "session_levels": session_levels,
            "first_look_checklist": first_look_checklist,
            "structure": structure,
            "strategy_automation": strategy_automation,
            "volume_profile": volume_profile,
            "ohlcv": ohlcv,
            "ema_info": ema_info,
            "sma_info": sma_info,
            "patterns": {
                "structure": patterns.get("structure"),
                "detected_pattern_names": patterns.get("detected_pattern_names", []),
                "price_volume_divergence": patterns.get("price_volume_divergence"),
                "nearest_support": patterns.get("nearest_support"),
                "nearest_resistance": patterns.get("nearest_resistance"),
            },
            "levels": levels,
            "forecast": forecast_payload,
            "scored": scored_payload,
            "fundamentals": fund_payload,
            "news": news_payload,
        }
    )


def get_stock_mtf_summary(ticker: str) -> dict[str, Any]:
    """Easy at-a-glance 4H / 1D / 1W Bullish vs. Bearish verdict for any US stock."""
    tkr, resolved_from = resolve_symbol(ticker)
    cache_key = f"mtf:{tkr}"
    cached = _cache_get(cache_key, ttl_seconds=180.0)
    if cached is not None:
        return cached

    md = YFinanceMarketDataProvider()
    role_map = {
        "4H": "Short-Term / Confirmation",
        "1D": "Primary Trend",
        "1W": "Long-Term Structure",
    }
    frames: dict[str, pd.DataFrame] = {}
    lims: dict[str, list[str]] = {}
    detail_map: dict[str, dict[str, Any]] = {}

    for tf, per in (("4H", "730d"), ("1D", "3y"), ("1W", "5y")):
        try:
            pkt = md.get_ohlcv(tkr, timeframe=tf, period=per)
            if pkt.df.empty:
                continue
            frames[tf] = pkt.df
            lims[tf] = pkt.limitations
            ind = compute_all_indicators(pkt.df)
            ema = analyze_ema_conditions(ind)
            sma = analyze_sma_conditions(ind)
            pats = detect_patterns(ind)
            last = ind.iloc[-1]
            detail_map[tf] = {
                "as_of": pkt.data_as_of.isoformat(),
                "freshness": pkt.freshness,
                "bars": len(ind),
                "close": round(float(last["Close"]), 2),
                "ema_20": round(ema["ema_20"], 2),
                "ema_50": round(ema["ema_50"], 2),
                "ema_200": round(ema["ema_200"], 2),
                "ema_alignment": ema["alignment"],
                "sma_20": round(sma["sma_20"], 2) if sma["sma_20"] is not None else None,
                "sma_50": round(sma["sma_50"], 2) if sma["sma_50"] is not None else None,
                "sma_200": round(sma["sma_200"], 2) if sma["sma_200"] is not None else None,
                "sma_alignment": sma["sma_alignment"],
                "rsi_14": round(float(last["rsi_14"]), 2) if pd.notna(last.get("rsi_14")) else None,
                "macd_hist": round(float(last["macd_hist"]), 4) if pd.notna(last.get("macd_hist")) else None,
                "support": round(float(pats["nearest_support"]), 2) if pats.get("nearest_support") is not None else None,
                "resistance": round(float(pats["nearest_resistance"]), 2) if pats.get("nearest_resistance") is not None else None,
                "patterns": pats.get("detected_pattern_names", []),
                "limitations": pkt.limitations,
            }
        except Exception:
            continue

    if not frames:
        raise DataUnavailableError(f"No verified 4H/1D/1W OHLCV data available for {tkr}")

    mtf = analyze_multi_timeframe(frames, limitations=lims)
    tf_rows: list[dict[str, Any]] = []
    bearish_ema_n = 0
    bullish_ema_n = 0
    neutral_count = 0

    for tf in ("4H", "1D", "1W"):
        if tf not in detail_map:
            tf_rows.append(
                {
                    "timeframe": tf,
                    "role": role_map[tf],
                    "available": False,
                    "trend": "Unavailable",
                    "bias_label": "Unavailable",
                }
            )
            continue
        t_meta = mtf["timeframes"].get(tf, {})
        trend = t_meta.get("trend", "Neutral")
        d = detail_map[tf]
        ema_al = d["ema_alignment"]
        if ema_al == "bearish_aligned":
            bearish_ema_n += 1
        elif ema_al == "bullish_aligned":
            bullish_ema_n += 1

        if trend == "Bullish":
            bias_label = "Bullish"
        elif trend == "Bearish":
            bias_label = "Bearish"
        elif ema_al == "bearish_aligned":
            bias_label = "Neutral (Bearish Bias)"
            neutral_count += 1
        elif ema_al == "bullish_aligned":
            bias_label = "Neutral (Bullish Bias)"
            neutral_count += 1
        else:
            bias_label = "Neutral"
            neutral_count += 1

        tf_rows.append(
            {
                "timeframe": tf,
                "role": role_map[tf],
                "available": True,
                "trend": trend,
                "bias_label": bias_label,
                **d,
            }
        )

    b_cnt = int(mtf.get("bullish_count", 0))
    br_cnt = int(mtf.get("bearish_count", 0))
    if b_cnt >= 2 and br_cnt == 0:
        overall = "Bullish"
    elif br_cnt >= 2 and b_cnt == 0:
        overall = "Bearish"
    elif (br_cnt >= 1 and b_cnt == 0) or (bearish_ema_n >= 2 and b_cnt == 0):
        overall = "Bearish Bias (Stabilizing)"
    elif (b_cnt >= 1 and br_cnt == 0) or (bullish_ema_n >= 2 and br_cnt == 0):
        overall = "Bullish Bias (Consolidating)"
    else:
        overall = "Neutral / Mixed"

    d1 = detail_map.get("1D") or {}
    sr_part = ""
    if d1.get("support") is not None and d1.get("resistance") is not None:
        sr_part = f" Watch 1D support ${d1['support']:.2f} vs. resistance ${d1['resistance']:.2f}."
    plain_summary = (
        f"{tkr} shows {b_cnt} Bullish, {br_cnt} Bearish, and {neutral_count} Neutral timeframe(s) "
        f"({bearish_ema_n} bearish-aligned / {bullish_ema_n} bullish-aligned EMAs across 4H/1D/1W).{sr_part}"
    )

    payload = _clean_json(
        {
            "ticker": tkr,
            "resolved_from": resolved_from,
            "overall_verdict": overall,
            "confluence": mtf.get("confluence", "Mixed / Contradictory"),
            "plain_summary": plain_summary,
            "bullish_count": b_cnt,
            "bearish_count": br_cnt,
            "neutral_count": neutral_count,
            "timeframes": tf_rows,
        }
    )
    _cache_set(cache_key, payload)
    return payload


def run_stock_analyze_job(
    ticker: str,
    persist: bool = False,
    show_sma_in_png: bool = False,
    full_forecast: bool = False,
) -> dict[str, Any]:
    """Run full 4-timeframe analysis, SEC EDGAR lookup, forecast, HTML/PNG chart, and stock report."""
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    tkr = validate_ticker(ticker)
    md = YFinanceMarketDataProvider()
    sec = SECEdgarProvider()
    macro = FredMacroProvider()
    repo = _get_repo()
    mv, sv = repo.get_production_versions()

    pkt_1d = md.get_ohlcv(tkr, timeframe="1D", period="3y")
    frames = {"1D": pkt_1d.df}
    lims = {"1D": pkt_1d.limitations}
    for tf, per in (("1W", "5y"), ("1H", "730d"), ("4H", "730d")):
        try:
            p = md.get_ohlcv(tkr, timeframe=tf, period=per)
            frames[tf] = p.df
            lims[tf] = p.limitations
        except Exception:
            pass

    ind_df = compute_all_indicators(pkt_1d.df)
    ema_info = analyze_ema_conditions(ind_df)
    pats = detect_patterns(ind_df)
    mtf = analyze_multi_timeframe(frames, limitations=lims)
    info = md.get_ticker_info(tkr)
    sec_facts = sec.get_sec_facts(tkr)
    news = md.get_news(tkr, limit=6)
    fund = analyze_fundamentals(tkr, info.get("sector", "Unknown"), info, sec_facts=sec_facts, ref_date=pkt_1d.data_as_of)
    apply_sector_peer_comparison([fund])
    intel = collect_market_intelligence(md, macro)
    sec_score = intel.get("sector_score_map", {}).get(fund["sector"], 50.0)
    scored = score_stock(
        ticker=tkr, ind_df=ind_df, ema_info=ema_info, patterns=pats, fund=fund,
        sector_score=sec_score, news=news, mtf=mtf, market_regime=intel["regime_label"],
    )
    fc = generate_multi_horizon_forecast(
        tkr, pkt_1d.df, include_chronos=False, fast_mode=not full_forecast, model_version_tag=mv.version_tag
    )
    suffix = ("forecast" if persist else ("preview_sma" if show_sma_in_png else "preview"))
    chart_paths = generate_stock_forecast_chart(
        ticker=tkr,
        ind_df=ind_df,
        price_points=fc.price_points,
        indicator_points=fc.indicator_points,
        levels={
            "resistance": pats.get("nearest_resistance"),
            "support": pats.get("nearest_support"),
            "invalidation": scored["invalidation_level"],
            "entry_low": scored["entry_zone_low"],
            "entry_high": scored["entry_zone_high"],
            "target_low": scored["target_zone_low"],
            "target_high": scored["target_zone_high"],
        },
        output_stem=f"{tkr}_{pkt_1d.data_as_of.strftime('%Y%m%d')}_{suffix}",
        show_sma_in_png=show_sma_in_png,
    )
    rep_paths = render_stock_report(
        context={
            "scored": scored,
            "fund": fund,
            "mtf": mtf,
            "forecast": fc,
            "news": news,
            "data_as_of": pkt_1d.data_as_of.isoformat(),
            "data_source": pkt_1d.source,
            "data_freshness": pkt_1d.freshness,
            "market_regime": intel["regime_label"],
            "chart_html_path": chart_paths["html_path"],
            "chart_png_path": chart_paths["png_path"],
        },
        ticker=tkr,
        report_date=pkt_1d.data_as_of,
        repo=repo if persist else None,
    )

    persisted_count = 0
    if persist:
        from cli import _persist_forecast_bundle
        ids = _persist_forecast_bundle(
            repo, None, tkr, fund["company_name"], fund["sector"], intel["regime_label"],
            pkt_1d.freshness, pkt_1d.source, pkt_1d.data_hash, scored, fc, chart_paths,
            mv.id, sv.id, is_replay=False,
        )
        persisted_count = len(ids)

    return _clean_json(
        {
            "ticker": tkr,
            "persisted": persist,
            "persisted_predictions": persisted_count,
            "breakout_score": scored["breakout_score"],
            "setup_category": scored["setup_category_label"],
            "selected_model": fc.selected_model,
            "mtf_confluence": mtf.get("confluence"),
            "report_md_url": _to_reports_url(rep_paths.get("markdown_path")),
            "report_html_url": _to_reports_url(rep_paths.get("html_path")),
            "report_pdf_url": _to_reports_url(rep_paths.get("pdf_path")),
            "chart_html_url": _to_reports_url(chart_paths.get("html_path")),
            "chart_png_url": _to_reports_url(chart_paths.get("png_path")),
        }
    )


def get_predictions(
    origin: str = "all",
    ticker: str | None = None,
    sector: str | None = None,
    horizon: int | None = None,
    status: str | None = None,
    model: str | None = None,
    regime: str | None = None,
) -> dict[str, Any]:
    repo = _get_repo()
    all_rows = repo.query_prediction_history(prediction_origin="all")
    segregated = compute_segregated_performance(repo)

    filter_options = {
        "sectors": sorted({r["sector"] for r in all_rows if r.get("sector")}),
        "models": sorted({r["selected_model"] for r in all_rows if r.get("selected_model")}),
        "regimes": sorted({r["market_regime"] for r in all_rows if r.get("market_regime")}),
        "horizons": sorted({int(r["horizon_days"]) for r in all_rows if r.get("horizon_days") is not None}),
        "statuses": sorted({r["status"] for r in all_rows if r.get("status")}),
    }

    rows = repo.query_prediction_history(
        ticker=ticker.upper().strip() if ticker else None,
        sector=sector if sector and sector != "all" else None,
        horizon_days=horizon,
        status=status if status and status != "all" else None,
        market_regime=regime if regime and regime != "all" else None,
        prediction_origin=origin if origin and origin != "all" else "all",
    )
    if model and model != "all":
        rows = [r for r in rows if r.get("selected_model") == model]

    out_rows = []
    for r in rows:
        integ = repo.verify_chart_integrity(r["prediction_id"])
        item = dict(r)
        item["chart_sha_valid"] = bool(integ.get("valid", False))
        item["original_chart_html_url"] = _to_reports_url(r.get("original_chart_html_path"))
        item["original_chart_png_url"] = _to_reports_url(r.get("original_chart_png_path"))
        item["comparison_chart_html_url"] = _to_reports_url(r.get("comparison_chart_html_path"))
        item["comparison_chart_png_url"] = _to_reports_url(r.get("comparison_chart_png_path"))
        out_rows.append(item)

    return _clean_json(
        {
            "segregated": segregated,
            "filter_options": filter_options,
            "rows": out_rows,
        }
    )


def get_prediction_detail(prediction_id: str) -> dict[str, Any] | None:
    repo = _get_repo()
    with repo.session() as sess:
        pred = sess.scalar(select(Prediction).where(Prediction.prediction_id == prediction_id))
        if pred is None:
            return None
        _ = pred.model_version
        _ = pred.strategy_version
        p_pts = [
            {
                "step_day": p.step_day,
                "target_date": p.target_date.isoformat(),
                "neutral_price": p.neutral_price,
                "bullish_price": p.bullish_price,
                "bearish_price": p.bearish_price,
                "ci_lower_80": p.ci_lower_80,
                "ci_upper_80": p.ci_upper_80,
                "ci_lower_95": p.ci_lower_95,
                "ci_upper_95": p.ci_upper_95,
            }
            for p in pred.price_points
        ]
        i_pts = [
            {
                "step_day": ip.step_day,
                "target_date": ip.target_date.isoformat(),
                "scenario": ip.scenario,
                "ema_20": ip.ema_20,
                "ema_50": ip.ema_50,
                "ema_200": ip.ema_200,
                "sma_20": ip.sma_20,
                "sma_50": ip.sma_50,
                "sma_200": ip.sma_200,
                "rsi_14": ip.rsi_14,
                "macd": ip.macd,
            }
            for ip in pred.indicator_points
            if ip.scenario == "neutral"
        ]
        a_pts = [
            {
                "step_day": a.step_day,
                "trading_date": a.trading_date.isoformat(),
                "open_price": a.open_price,
                "high_price": a.high_price,
                "low_price": a.low_price,
                "close_price": a.close_price,
                "actual_ema_20": a.actual_ema_20,
                "actual_ema_50": a.actual_ema_50,
                "actual_ema_200": a.actual_ema_200,
                "actual_sma_20": a.actual_sma_20,
                "actual_sma_50": a.actual_sma_50,
                "actual_sma_200": a.actual_sma_200,
                "actual_rsi_14": a.actual_rsi_14,
            }
            for a in pred.actual_outcomes
        ]
        ev = pred.evaluation
        eval_dict = (
            {
                "status": ev.status,
                "evaluated_at": ev.evaluated_at.isoformat() if ev.evaluated_at else None,
                "actual_price": ev.actual_price,
                "actual_direction": ev.actual_direction,
                "price_error": ev.price_error,
                "abs_error": ev.abs_error,
                "pct_error": ev.pct_error,
                "direction_correct": ev.direction_correct,
                "target_range_hit": ev.target_range_hit,
                "in_ci_80": ev.in_ci_80,
                "notes": ev.notes,
                "comparison_chart_html_url": _to_reports_url(ev.comparison_chart_html_path),
                "comparison_chart_png_url": _to_reports_url(ev.comparison_chart_png_path),
            }
            if ev is not None
            else {"status": "pending"}
        )

        meta = {
            "prediction_id": pred.prediction_id,
            "ticker": pred.ticker,
            "company_name": pred.company_name,
            "sector": pred.sector,
            "prediction_origin": pred.prediction_origin,
            "selected_model": pred.selected_model,
            "model_version": pred.model_version.version_tag,
            "strategy_version": pred.strategy_version.version_tag,
            "data_as_of": pred.data_as_of.isoformat(),
            "expiration_date": pred.expiration_date.isoformat(),
            "horizon_days": pred.horizon_days,
            "current_price": pred.current_price,
            "predicted_price": pred.predicted_price,
            "predicted_direction": pred.predicted_direction,
            "breakout_level": pred.breakout_level,
            "invalidation_level": pred.invalidation_level,
            "breakout_score": pred.breakout_score,
            "setup_category": pred.setup_category,
            "market_regime": pred.market_regime,
            "market_data_source": pred.market_data_source,
            "data_freshness": pred.data_freshness,
            "original_chart_html_url": _to_reports_url(pred.original_chart_html_path),
            "original_chart_png_url": _to_reports_url(pred.original_chart_png_path),
            "reasons": json.loads(pred.reasons_json or "{}"),
        }

    integ = repo.verify_chart_integrity(prediction_id)

    # Fetch 45 historical bars up to data_as_of for live interactive Prediction vs Actual chart
    hist_payload: dict[str, Any] = {"dates": [], "open": [], "high": [], "low": [], "close": [], "ema_20": [], "ema_50": [], "ema_200": [], "sma_20": [], "sma_50": [], "sma_200": [], "rsi_14": []}
    try:
        md = YFinanceMarketDataProvider()
        anchor_d = date.fromisoformat(meta["data_as_of"])
        pkt = md.get_ohlcv(meta["ticker"], timeframe="1D", period="3y", end_date=anchor_d)
        ind = compute_all_indicators(pkt.df).tail(45)
        if not ind.empty:
            hist_payload = {
                "dates": [pd.Timestamp(x).strftime("%Y-%m-%d") for x in ind.index],
                "open": [None if pd.isna(v) else round(float(v), 4) for v in ind["Open"]],
                "high": [None if pd.isna(v) else round(float(v), 4) for v in ind["High"]],
                "low": [None if pd.isna(v) else round(float(v), 4) for v in ind["Low"]],
                "close": [None if pd.isna(v) else round(float(v), 4) for v in ind["Close"]],
                "ema_20": [None if pd.isna(v) else round(float(v), 4) for v in ind["ema_20"]],
                "ema_50": [None if pd.isna(v) else round(float(v), 4) for v in ind["ema_50"]],
                "ema_200": [None if pd.isna(v) else round(float(v), 4) for v in ind["ema_200"]],
                "sma_20": [None if pd.isna(v) else round(float(v), 4) for v in ind["sma_20"]] if "sma_20" in ind.columns else [],
                "sma_50": [None if pd.isna(v) else round(float(v), 4) for v in ind["sma_50"]] if "sma_50" in ind.columns else [],
                "sma_200": [None if pd.isna(v) else round(float(v), 4) for v in ind["sma_200"]] if "sma_200" in ind.columns else [],
                "rsi_14": [None if pd.isna(v) else round(float(v), 2) for v in ind["rsi_14"]],
            }
    except Exception:
        pass

    return _clean_json(
        {
            "prediction": meta,
            "chart_integrity": integ,
            "evaluation": eval_dict,
            "historical": hist_payload,
            "price_points": p_pts,
            "neutral_indicators": i_pts,
            "actual_outcomes": a_pts,
        }
    )


def get_research_summary() -> dict[str, Any]:
    repo = _get_repo()
    with repo.session() as sess:
        stmt = (
            select(BreakoutEventPrediction, ModelVersion.version_tag, BreakoutEventEvaluation)
            .join(ModelVersion, BreakoutEventPrediction.model_version_id == ModelVersion.id)
            .outerjoin(BreakoutEventEvaluation, BreakoutEventPrediction.event_pred_id == BreakoutEventEvaluation.event_pred_id)
            .order_by(BreakoutEventPrediction.data_as_of.desc(), BreakoutEventPrediction.calibrated_probability.desc())
        )
        events = []
        for p, vtag, ev in sess.execute(stmt).all():
            events.append(
                {
                    "event_pred_id": p.event_pred_id,
                    "ticker": p.ticker,
                    "sector": p.sector,
                    "data_as_of": p.data_as_of.isoformat(),
                    "horizon_days": p.horizon_days,
                    "return_threshold_pct": p.return_threshold_pct,
                    "current_price": p.current_price,
                    "breakout_level": p.breakout_level,
                    "calibrated_probability": p.calibrated_probability,
                    "is_calibrated": p.is_calibrated,
                    "lifecycle_stage": p.lifecycle_stage,
                    "cluster_label": p.cluster_label,
                    "model_version": vtag,
                    "prediction_origin": p.prediction_origin,
                    "status": ev.status if ev else "pending",
                    "event_occurred": ev.event_occurred if ev else None,
                    "actual_realized_return_pct": ev.actual_realized_return_pct if ev else None,
                }
            )

    cand_meta: dict[str, Any] = {}
    cand_path = DATA_DIR / "models" / "engine_b_candidate.joblib"
    if cand_path.exists():
        try:
            b = joblib.load(cand_path)
            cand_meta = {
                "version_tag": b.get("version_tag"),
                "model_name": b.get("model_name"),
                "feature_profile": b.get("feature_profile"),
                "include_macro": b.get("include_macro"),
                "n_features": len(b.get("feature_columns", [])),
                "excluded_macro_features": b.get("excluded_macro_features", []),
                "calibrator_type": b.get("calibrator_type"),
                "is_calibrated": b.get("is_calibrated"),
                "shadow_mode": b.get("shadow_mode", True),
                "is_production": b.get("is_production", False),
                "trained_at_utc": b.get("trained_at_utc"),
            }
        except Exception:
            pass

    rdir = REPORTS_DIR / "research"
    cdir = rdir / "charts"
    charts = {
        "sector_heatmap_png": _to_reports_url(str(cdir / "sector_rotation_heatmap.png")) if (cdir / "sector_rotation_heatmap.png").exists() else None,
        "sector_heatmap_html": _to_reports_url(str(cdir / "sector_rotation_heatmap.html")) if (cdir / "sector_rotation_heatmap.html").exists() else None,
        "cluster_png": _to_reports_url(str(cdir / "cluster_discovery.png")) if (cdir / "cluster_discovery.png").exists() else None,
        "cluster_html": _to_reports_url(str(cdir / "cluster_discovery.html")) if (cdir / "cluster_discovery.html").exists() else None,
        "calibration_png": _to_reports_url(str(cdir / "calibration_reliability.png")) if (cdir / "calibration_reliability.png").exists() else None,
        "shap_png": _to_reports_url(str(cdir / "shap_feature_importance.png")) if (cdir / "shap_feature_importance.png").exists() else None,
        "succ_example_png": _to_reports_url(str(cdir / "example_successful_prebreakout.png")) if (cdir / "example_successful_prebreakout.png").exists() else None,
        "fail_example_png": _to_reports_url(str(cdir / "example_failed_prebreakout.png")) if (cdir / "example_failed_prebreakout.png").exists() else None,
    }

    return _clean_json(
        {
            "candidate": cand_meta,
            "event_predictions": events,
            "model_comparison": _read_csv_rows(rdir / "MODEL_COMPARISON_ENGINE_B.csv"),
            "macro_ablation": _read_csv_rows(rdir / "MACRO_ABLATION_REPORT.csv"),
            "shap_features": _read_csv_rows(rdir / "FEATURE_IMPORTANCE_SHAP.csv")[:20],
            "rally_matrix": _read_csv_rows(rdir / "HISTORICAL_RALLY_MATRIX.csv"),
            "cluster_discovery": _read_csv_rows(rdir / "CLUSTER_DISCOVERY_REPORT.csv"),
            "charts": charts,
            "report_md_url": _to_formatted_report_url(str(rdir / "PREBREAKOUT_RESEARCH_REPORT.md")) if (rdir / "PREBREAKOUT_RESEARCH_REPORT.md").exists() else None,
            "ablation_md_url": _to_formatted_report_url(str(rdir / "MACRO_ABLATION_REPORT.md")) if (rdir / "MACRO_ABLATION_REPORT.md").exists() else None,
            "note": "All OBV/volume-cluster signals reflect observed accumulation-like behavior (distinct from verified SEC 13F/Form 4 filings).",
        }
    )


SIDECAR_ID_MAP = {
    "pre_market": "stock-analyst-daily-premarket",
    "post_market": "stock-analyst-daily-postmarket",
    "weekly": "stock-analyst-weekly-outlook",
    "monthly": "stock-analyst-monthly-evaluation",
}


def _fmt_tz(dt_utc: datetime | None, tz_name: str) -> str | None:
    if dt_utc is None:
        return None
    from zoneinfo import ZoneInfo

    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=ZoneInfo("UTC"))
    loc = dt_utc.astimezone(ZoneInfo(tz_name))
    return loc.strftime("%Y-%m-%d %H:%M %Z")


def _schedule_display_times(key: str) -> dict[str, str]:
    """Return DST-aware ET and Cambodia (Asia/Phnom_Penh) schedule descriptions."""
    from zoneinfo import ZoneInfo

    ny = ZoneInfo("America/New_York")
    kh = ZoneInfo("Asia/Phnom_Penh")
    now_ny = datetime.now(ny)
    is_edt = bool(now_ny.dst() and now_ny.dst().total_seconds() > 0)
    if key == "pre_market":
        return {
            "market_tz": "Mon–Fri 8:30 AM ET (1 hr pre-open)",
            "cambodia_tz": "Mon–Fri 7:30 PM ICT (EDT)" if is_edt else "Mon–Fri 8:30 PM ICT (EST)",
            "dst_note": "Winter EST = 8:30 PM ICT · Summer EDT = 7:30 PM ICT",
        }
    if key == "post_market":
        return {
            "market_tz": "Mon–Fri 4:30 PM ET (30 min post-close)",
            "cambodia_tz": "Tue–Sat 3:30 AM ICT (EDT)" if is_edt else "Tue–Sat 4:30 AM ICT (EST)",
            "dst_note": "Winter EST = 4:30 AM +1d ICT · Summer EDT = 3:30 AM +1d ICT",
        }
    if key == "weekly":
        return {
            "market_tz": "Sun 8:00 AM ET (EDT)" if is_edt else "Sun 7:00 AM ET (EST)",
            "cambodia_tz": "Every Sun 7:00 PM ICT (Asia/Phnom_Penh)",
            "dst_note": "Fixed Cambodia time; shifts 1 hr in ET across DST.",
        }
    if key == "monthly":
        return {
            "market_tz": "1st Sat 11:00 PM ET (EDT)" if is_edt else "1st Sat 10:00 PM ET (EST)",
            "cambodia_tz": "1st Sun 10:00 AM ICT (Asia/Phnom_Penh)",
            "dst_note": "First-Sunday rule enforced deterministically by automation_gate.py.",
        }
    return {"market_tz": "—", "cambodia_tz": "—", "dst_note": ""}


def _calc_next_run_utc(key: str) -> datetime | None:
    """Compute the next valid scheduled run timestamp in UTC using zoneinfo & XNYS calendar."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from common import is_trading_day

    ny = ZoneInfo("America/New_York")
    kh = ZoneInfo("Asia/Phnom_Penh")
    utc = ZoneInfo("UTC")
    now_utc = datetime.now(utc)

    if key in ("pre_market", "post_market"):
        hr, mn = (8, 30) if key == "pre_market" else (16, 30)
        now_ny = now_utc.astimezone(ny)
        for delta in range(0, 14):
            d = (now_ny + timedelta(days=delta)).date()
            if not is_trading_day(d, "XNYS"):
                continue
            cand = datetime(d.year, d.month, d.day, hr, mn, tzinfo=ny).astimezone(utc)
            if cand > now_utc:
                return cand
    elif key == "weekly":
        now_kh = now_utc.astimezone(kh)
        for delta in range(0, 14):
            d = (now_kh + timedelta(days=delta)).date()
            if d.weekday() == 6:
                cand = datetime(d.year, d.month, d.day, 19, 0, tzinfo=kh).astimezone(utc)
                if cand > now_utc:
                    return cand
    elif key == "monthly":
        now_kh = now_utc.astimezone(kh)
        for delta in range(0, 45):
            d = (now_kh + timedelta(days=delta)).date()
            if d.weekday() == 6 and 1 <= d.day <= 7:
                cand = datetime(d.year, d.month, d.day, 10, 0, tzinfo=kh).astimezone(utc)
                if cand > now_utc:
                    return cand
    return None


def _probe_live_sidecars(target_ids: list[str]) -> dict[str, Any]:
    """Best-effort read-only query of Antigravity LS RPCs if exposed in env."""
    import json as _json
    import re
    import struct
    import urllib.request

    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS")
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN")
    if not addr or not csrf:
        return {"available": False, "sidecars": {}, "reason": "Antigravity LS env vars not exposed to web backend process"}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    out: dict[str, Any] = {}
    try:
        req = urllib.request.Request(
            f"http://{addr}/exa.language_server_pb.LanguageServerService/GetSidecars",
            data=b"{}",
            headers={"Content-Type": "application/json", "x-codeium-csrf-token": csrf},
            method="POST",
        )
        with opener.open(req, timeout=1.5) as resp:
            data = _json.loads(resp.read().decode("utf-8", "replace"))
        for sc in data.get("sidecars", []):
            sid = sc.get("sidecarId")
            if sid in target_ids:
                next_utc: str | None = None
                try:
                    body = _json.dumps({"sidecarId": sid, "tailLines": 50}).encode("utf-8")
                    frame = struct.pack(">BI", 0, len(body)) + body
                    lreq = urllib.request.Request(
                        f"http://{addr}/exa.language_server_pb.LanguageServerService/GetSidecarLogs",
                        data=frame,
                        headers={"Content-Type": "application/connect+json", "x-codeium-csrf-token": csrf},
                        method="POST",
                    )
                    with opener.open(lreq, timeout=1.5) as lresp:
                        hdr = lresp.read(5)
                        if len(hdr) == 5:
                            flags, length = struct.unpack(">BI", hdr)
                            if not (flags & 0x02):
                                logs = _json.loads(lresp.read(length)).get("logs", "")
                                marker = f'=== sidecar "{sid}" started at '
                                tail = logs[logs.rfind(marker):] if marker in logs else logs
                                m = re.findall(r"Next execution scheduled.*?at (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) UTC", tail)
                                if m:
                                    next_utc = m[-1].replace(" ", "T") + "+00:00"
                except Exception:
                    pass
                out[sid] = {
                    "enabled": bool(sc.get("userConfig", {}).get("enabled", False)),
                    "status": sc.get("status"),
                    "last_error": sc.get("lastError"),
                    "next_execution_utc": next_utc,
                }
        return {"available": True, "sidecars": out, "reason": None}
    except Exception as exc:
        return {"available": False, "sidecars": {}, "reason": f"Antigravity LS unreachable ({type(exc).__name__})"}


def get_automations_status() -> dict[str, Any]:
    import json as _json
    from zoneinfo import ZoneInfo

    repo = _get_repo()
    cfg = get_automation_config().get("schedules", {})
    live_probe = _probe_live_sidecars(list(SIDECAR_ID_MAP.values()))

    with repo.session() as sess:
        runs = list(sess.scalars(select(AutomationRun).order_by(AutomationRun.started_at.desc()).limit(30)).all())
        mvs = list(sess.scalars(select(ModelVersion).order_by(ModelVersion.id.asc())).all())
        reps = list(sess.scalars(select(HistoricalReport).order_by(HistoricalReport.created_at.desc()).limit(25)).all())

        run_rows = []
        for rn in runs:
            dur_s: float | None = None
            if rn.started_at and rn.finished_at:
                try:
                    dur_s = round(max(0.0, (rn.finished_at - rn.started_at).total_seconds()), 1)
                except Exception:
                    dur_s = None
            summary_obj: dict[str, Any] = {}
            try:
                summary_obj = _json.loads(rn.summary_json or "{}")
            except Exception:
                summary_obj = {}
            scan_block = summary_obj.get("scan") if isinstance(summary_obj.get("scan"), dict) else summary_obj
            rep_block = summary_obj.get("report") if isinstance(summary_obj.get("report"), dict) else {}
            stocks_analyzed = scan_block.get("scanned") if isinstance(scan_block, dict) else None
            rep_paths = []
            for p_cand in (scan_block.get("daily_report_path"), rep_block.get("markdown_path")):
                if p_cand:
                    rep_paths.append(p_cand)
            selected_cnt = scan_block.get("selected") if isinstance(scan_block, dict) else None
            reports_generated = len(rep_paths) + (int(selected_cnt) if selected_cnt else 0) if rep_paths or selected_cnt else 0
            result_url = _to_formatted_report_url(rep_paths[0]) if rep_paths else None
            started_dt = rn.started_at.replace(tzinfo=ZoneInfo("UTC")) if (rn.started_at and rn.started_at.tzinfo is None) else rn.started_at
            finished_dt = rn.finished_at.replace(tzinfo=ZoneInfo("UTC")) if (rn.finished_at and rn.finished_at.tzinfo is None) else rn.finished_at

            run_rows.append(
                {
                    "run_id": rn.run_id,
                    "job_type": rn.job_type,
                    "run_date": rn.run_date.isoformat(),
                    "status": rn.status,
                    "started_at": started_dt.isoformat() if started_dt else None,
                    "finished_at": finished_dt.isoformat() if finished_dt else None,
                    "started_at_cambodia": _fmt_tz(started_dt, "Asia/Phnom_Penh"),
                    "finished_at_cambodia": _fmt_tz(finished_dt, "Asia/Phnom_Penh"),
                    "duration_seconds": dur_s,
                    "stocks_analyzed": stocks_analyzed,
                    "reports_generated": reports_generated,
                    "result_url": result_url,
                    "market_regime": rn.market_regime,
                    "data_freshness": rn.data_freshness,
                    "idempotency_key": rn.idempotency_key,
                    "error_message": rn.error_message,
                }
            )
        mv_rows = [
            {
                "id": m.id,
                "version_tag": m.version_tag,
                "model_family": m.model_family,
                "is_production": m.is_production,
                "cpu_compatible": m.cpu_compatible,
                "training_window": m.training_window,
                "approved_by": m.approved_by,
                "notes": m.notes,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in mvs
        ]
        rep_rows = [
            {
                "report_id": rp.report_id,
                "report_type": rp.report_type,
                "report_date": rp.report_date.isoformat(),
                "title": rp.title,
                "markdown_url": _to_reports_url(rp.markdown_path),
                "html_url": _to_reports_url(rp.html_path),
                "pdf_url": _to_reports_url(rp.pdf_path),
            }
            for rp in reps
        ]

    schedules = []
    for key, spec in cfg.items():
        gate = evaluate_gate(job_type=spec.get("gate_job", key), repo=repo)
        sid = SIDECAR_ID_MAP.get(key)
        live = live_probe["sidecars"].get(sid) if (live_probe["available"] and sid) else None
        tz_disp = _schedule_display_times(key)
        calc_next = _calc_next_run_utc(key)
        live_next_dt = None
        if live and live.get("next_execution_utc"):
            try:
                live_next_dt = datetime.fromisoformat(live["next_execution_utc"])
            except Exception:
                live_next_dt = None
        eff_next = live_next_dt or calc_next
        last_run = next((r for r in run_rows if r["job_type"] == key), None)

        schedules.append(
            {
                "key": key,
                "sidecar_id": sid,
                "display_name": spec.get("display_name", key),
                "cron": spec.get("cron"),
                "description": spec.get("description"),
                "freshness_sla_hours": spec.get("freshness_sla_hours"),
                "schedule_market_et": tz_disp["market_tz"],
                "schedule_cambodia": tz_disp["cambodia_tz"],
                "dst_note": tz_disp["dst_note"],
                "live_metadata_available": bool(live),
                "live_enabled": live["enabled"] if live else None,
                "live_status": live["status"] if live else "Unavailable (LS not exposed)",
                "live_last_error": live["last_error"] if live else None,
                "next_execution_utc": eff_next.isoformat() if eff_next else None,
                "next_execution_source": "sidecar_log" if live_next_dt else "calendar_calculated",
                "next_execution_cambodia": _fmt_tz(eff_next, "Asia/Phnom_Penh"),
                "next_execution_et": _fmt_tz(eff_next, "America/New_York"),
                "last_execution": last_run["started_at_cambodia"] if last_run else None,
                "last_status": last_run["status"] if last_run else "never_run",
                "last_duration_seconds": last_run["duration_seconds"] if last_run else None,
                "last_stocks_analyzed": last_run["stocks_analyzed"] if last_run else None,
                "last_reports_generated": last_run["reports_generated"] if last_run else None,
                "last_error": last_run["error_message"] if last_run else None,
                "last_result_url": last_run["result_url"] if last_run else None,
                "gate": gate,
            }
        )

    freshness = check_output_freshness()
    for k, v in freshness.items():
        if v.get("newest"):
            v["newest_url"] = _to_formatted_report_url(v["newest"])

    audit_path = REPORTS_DIR / "GEMINI_ARCHITECTURE_AUDIT.md"
    return _clean_json(
        {
            "schedules": schedules,
            "freshness": freshness,
            "recent_runs": run_rows,
            "model_versions": mv_rows,
            "historical_reports": rep_rows,
            "environment_status": {
                "backend_url": "http://127.0.0.1:8000",
                "database_type": "Local SQLite (WAL + Immutability Triggers)",
                "db_accessible": True,
                "runs_when_pc_off": False,
                "requires_antigravity_open": True,
                "market_timezone": "America/New_York",
                "user_timezone": "Asia/Phnom_Penh",
                "live_sidecar_probe_available": live_probe["available"],
                "live_sidecar_probe_note": live_probe["reason"],
                "audit_report_url": _to_formatted_report_url(str(audit_path)) if audit_path.exists() else None,
            },
        }
    )


def run_evaluate_job() -> dict[str, Any]:
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    repo = _get_repo()
    md = YFinanceMarketDataProvider()
    res = evaluate_pending_predictions(repo, md, generate_charts=True)
    dash = build_prediction_dashboard(repo)
    return _clean_json({"evaluation": res, "dashboard_url": _to_reports_url(str(dash))})


def get_saved_workspace() -> dict[str, Any]:
    """Return user-saved stocks, frozen snapshots, and formatted HTML/PDF reports library."""
    stocks = user_store.list_saved_stocks()
    md = YFinanceMarketDataProvider()
    enriched_stocks = []
    for s in stocks:
        tkr = s["ticker"]
        item = dict(s)
        item["price"] = None
        item["ema_alignment"] = None
        item["overall_verdict"] = None
        item["tf_4h"] = None
        item["tf_1d"] = None
        item["tf_1w"] = None
        # Attach cached MTF verdicts if already computed (keeps Saved page instant!)
        cached_mtf = _cache_get(f"mtf:{tkr}", ttl_seconds=3600.0)
        if cached_mtf:
            item["overall_verdict"] = cached_mtf.get("overall_verdict")
            for tf_obj in cached_mtf.get("timeframes", []):
                if tf_obj.get("timeframe") == "1D":
                    item["price"] = tf_obj.get("close")
                    item["ema_alignment"] = tf_obj.get("ema_alignment")
                    item["tf_1d"] = tf_obj.get("bias_label")
                elif tf_obj.get("timeframe") == "4H":
                    item["tf_4h"] = tf_obj.get("bias_label")
                elif tf_obj.get("timeframe") == "1W":
                    item["tf_1w"] = tf_obj.get("bias_label")
        else:
            try:
                cp = md._cache_path(tkr, "1D", "3y")
                if cp.exists():
                    ind = compute_all_indicators(pd.read_parquet(cp))
                    if not ind.empty:
                        item["price"] = round(float(ind["Close"].iloc[-1]), 2)
                        item["ema_alignment"] = analyze_ema_conditions(ind)["alignment"]
            except Exception:
                pass
        enriched_stocks.append(item)

    snapshots = user_store.list_saved_snapshots(limit=50)

    # Collect formatted reports library (Daily, Weekly, Monthly, Research — NEVER raw .md!)
    reports: list[dict[str, Any]] = []
    scan_dirs = [
        ("Daily", REPORTS_DIR / "daily"),
        ("Weekly", REPORTS_DIR / "weekly"),
        ("Monthly", REPORTS_DIR / "monthly"),
        ("Research", REPORTS_DIR / "research"),
        ("QA", REPORTS_DIR / "qa"),
    ]
    for rtype, dpath in scan_dirs:
        if not dpath.exists():
            continue
        files = sorted(list(dpath.glob("*.md")) + list(dpath.glob("*.html")), key=lambda p: p.stat().st_mtime, reverse=True)
        seen_stems: set[str] = set()
        for fp in files:
            if fp.stem in seen_stems:
                continue
            seen_stems.add(fp.stem)
            sib_pdf = fp.with_suffix(".pdf")
            reports.append(
                {
                    "type": rtype,
                    "title": fp.stem.replace("_", " ").title(),
                    "updated_at": datetime.fromtimestamp(fp.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "html_url": _to_formatted_report_url(str(fp)),
                    "pdf_url": _to_reports_url(str(sib_pdf)) if sib_pdf.exists() else None,
                }
            )
            if len([r for r in reports if r["type"] == rtype]) >= 6:
                break

    return _clean_json(
        {
            "stocks": enriched_stocks,
            "snapshots": snapshots,
            "reports": reports,
        }
    )


def run_scan_job(universe: str = "core_multi_sector") -> dict[str, Any]:
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    from cli import _execute_scan
    res = _execute_scan(universe=universe, report="daily", max_tickers=None, fast_forecast=True, include_chronos=False)
    res["daily_report_url"] = _to_reports_url(res.get("daily_report_path"))
    res["dashboard_url"] = _to_reports_url(res.get("dashboard_path"))
    # Clear overview cache so UI picks up fresh scan immediately
    with _CACHE_LOCK:
        _TTL_CACHE.pop("market_intel", None)
    return _clean_json(res)


def get_backtest_validation(ticker: str, years: int = 5) -> dict[str, Any]:
    """Run deterministic 5-gate pre-live backtest validation with 600s TTL cache."""
    tkr, _ = resolve_symbol(ticker)
    yrs = max(1, min(10, int(years)))
    ck = f"bt_val:{tkr}:{yrs}"
    cached = _cache_get(ck, ttl_seconds=600.0)
    if cached is not None:
        return cached
    from .copilot import run_quick_backtest
    bt = run_quick_backtest(tkr, years=yrs)
    payload = _clean_json({"ticker": tkr, "years": yrs, **bt})
    _cache_set(ck, payload)
    return payload
