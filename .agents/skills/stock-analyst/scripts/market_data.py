"""Modular market data, SEC EDGAR filings, and FRED macro data providers.

Zero-key free default stack:
- yfinance: OHLCV (1D, 1W, 1H + 4H RTH aggregation), basic fundamentals, news, benchmarks
- SEC EDGAR REST: official XBRL company facts (free with compliant User-Agent)
- FRED public CSV endpoints: macro rates, CPI, yield curve, WTI spot

Abstract base interfaces make future paid API adapters (Polygon, FMP, Alpaca,
Finnhub) drop-in replacements without modifying downstream engines.
"""

from __future__ import annotations

import io
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import yfinance as yf
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from common import (
    CACHE_DIR,
    ensure_runtime_dirs,
    get_automation_config,
    get_logger,
    get_sectors_config,
    get_universes_config,
    stable_hash,
    utc_now,
)

logger = get_logger("stock_analyst.market_data")


class DataUnavailableError(RuntimeError):
    """Raised when verified market data cannot be retrieved (never fabricate data)."""


@dataclass
class DataPacket:
    """Verified OHLCV bundle with explicit provenance, freshness, and limitations."""

    ticker: str
    timeframe: str
    df: pd.DataFrame
    source: str
    freshness: str  # "real-time" | "delayed" | "end-of-day"
    fetched_at: datetime
    data_as_of: date
    data_hash: str
    limitations: list[str] = field(default_factory=list)


class BaseMarketDataProvider(ABC):
    @abstractmethod
    def get_ohlcv(
        self,
        ticker: str,
        timeframe: str = "1D",
        period: str = "3y",
        end_date: date | None = None,
    ) -> DataPacket:
        """Fetch verified OHLCV data normalized to columns Open, High, Low, Close, Volume."""

    @abstractmethod
    def get_ticker_info(self, ticker: str) -> dict[str, Any]:
        """Fetch metadata, fundamentals snapshot, and earnings dates."""

    @abstractmethod
    def get_news(self, ticker: str, limit: int = 8) -> list[dict[str, Any]]:
        """Fetch recent news items with source and timestamps."""


class BaseFundamentalProvider(ABC):
    @abstractmethod
    def get_sec_facts(self, ticker: str) -> dict[str, Any]:
        """Fetch verified filing-derived fundamental metrics."""


class BaseMacroProvider(ABC):
    @abstractmethod
    def get_series(self, series_id: str, limit: int = 60) -> pd.DataFrame:
        """Fetch a macro time series with columns ['date', 'value']."""


def _normalize_yf_ohlcv(raw: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Normalize yfinance output (including MultiIndex columns in yfinance >= 0.2.50)."""
    if raw is None or raw.empty:
        return pd.DataFrame()
    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        lvl0 = [str(x) for x in df.columns.get_level_values(0)]
        lvl1 = [str(x) for x in df.columns.get_level_values(1)]
        if ticker.upper() in [x.upper() for x in lvl1]:
            df.columns = [c[0] for c in df.columns]
        elif ticker.upper() in [x.upper() for x in lvl0]:
            df.columns = [c[1] for c in df.columns]
        else:
            df.columns = [c[0] for c in df.columns]

    has_literal_close = any(str(c).strip().lower() == "close" for c in df.columns)
    col_map = {}
    for c in df.columns:
        low = str(c).strip().lower()
        if low == "open":
            if "Open" not in col_map.values():
                col_map[c] = "Open"
        elif low == "high":
            if "High" not in col_map.values():
                col_map[c] = "High"
        elif low == "low":
            if "Low" not in col_map.values():
                col_map[c] = "Low"
        elif low == "close":
            if "Close" not in col_map.values():
                col_map[c] = "Close"
        elif low == "adj close" and not has_literal_close:
            if "Close" not in col_map.values():
                col_map[c] = "Close"
        elif low == "volume":
            if "Volume" not in col_map.values():
                col_map[c] = "Volume"

    df = df.rename(columns=col_map)
    df = df.loc[:, ~df.columns.duplicated(keep="first")]
    required = ["Open", "High", "Low", "Close", "Volume"]
    if not all(col in df.columns for col in required):
        return pd.DataFrame()
    df = df[required].copy()
    for col in required:
        series = df[col]
        if isinstance(series, pd.DataFrame):
            series = series.iloc[:, 0]
        df[col] = pd.to_numeric(series, errors="coerce")
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    df["Volume"] = df["Volume"].fillna(0.0)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def aggregate_1h_to_4h_rth(df_1h: pd.DataFrame) -> pd.DataFrame:
    """Aggregate 1H bars into US Regular Trading Hours (09:30–13:30 and 13:30–16:00 ET) 4H bars."""
    if df_1h.empty:
        return pd.DataFrame()
    work = df_1h.copy()
    idx = pd.to_datetime(work.index)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    idx_et = idx.tz_convert("America/New_York")
    work.index = idx_et

    # Filter RTH only (09:30 <= t < 16:00 ET)
    minutes = work.index.hour * 60 + work.index.minute
    work = work[(minutes >= 9 * 60 + 30) & (minutes < 16 * 60)]
    if work.empty:
        return pd.DataFrame()

    # Session buckets: morning (09:30-13:30) and afternoon (13:30-16:00)
    bar_mins = work.index.hour * 60 + work.index.minute
    bucket_hour = pd.Series(
        [9 if m < 13 * 60 + 30 else 13 for m in bar_mins],
        index=work.index,
    )
    bucket_key = [
        pd.Timestamp(year=ts.year, month=ts.month, day=ts.day, hour=h, minute=30, tz="America/New_York")
        for ts, h in zip(work.index, bucket_hour)
    ]
    work = work.assign(_bucket=bucket_key)
    agg = work.groupby("_bucket").agg(
        Open=("Open", "first"),
        High=("High", "max"),
        Low=("Low", "min"),
        Close=("Close", "last"),
        Volume=("Volume", "sum"),
    )
    agg.index.name = "Datetime"
    return agg.sort_index()


def aggregate_daily_to_weekly(df_1d: pd.DataFrame) -> pd.DataFrame:
    """Resample daily OHLCV into Friday-ending market weeks."""
    if df_1d.empty:
        return pd.DataFrame()
    work = df_1d.copy()
    idx = pd.to_datetime(work.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    work.index = idx
    weekly = work.resample("W-FRI").agg(
        Open=("Open", "first"),
        High=("High", "max"),
        Low=("Low", "min"),
        Close=("Close", "last"),
        Volume=("Volume", "sum"),
    )
    return weekly.dropna(subset=["Open", "High", "Low", "Close"]).sort_index()


class YFinanceMarketDataProvider(BaseMarketDataProvider):
    """Zero-key Yahoo Finance provider with Parquet caching, retry logic, and freshness disclosure."""

    def __init__(self, cache_dir: Path | None = None, use_cache: bool = True):
        ensure_runtime_dirs()
        self.cache_dir = cache_dir or CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.use_cache = use_cache
        cfg = get_automation_config().get("reliability", {})
        self.rate_sleep = float(cfg.get("rate_limit_sleep_seconds", 0.12))
        self.ttl_daily = timedelta(minutes=int(cfg.get("cache_ttl_minutes_daily", 60)))
        self.ttl_intraday = timedelta(minutes=int(cfg.get("cache_ttl_minutes_intraday", 15)))

    def _cache_path(self, ticker: str, tf: str, period: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in ticker.upper())
        return self.cache_dir / f"yf_{safe}_{tf}_{period}.parquet"

    def _read_cache(self, path: Path, ttl: timedelta) -> pd.DataFrame | None:
        if not self.use_cache or not path.exists():
            return None
        age = datetime.now(timezone.utc) - datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        if age > ttl:
            return None
        try:
            df = pd.read_parquet(path)
            return df if not df.empty else None
        except Exception:
            return None

    def _write_cache(self, path: Path, df: pd.DataFrame) -> None:
        if not self.use_cache or df.empty:
            return
        try:
            df.to_parquet(path)
        except Exception as exc:
            logger.debug("Cache write skipped for %s: %s", path.name, exc)

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=6.0),
        retry=retry_if_exception_type((requests.RequestException, ConnectionError, TimeoutError)),
    )
    def _download_yf(self, ticker: str, period: str, interval: str) -> pd.DataFrame:
        time.sleep(self.rate_sleep)
        tkr = yf.Ticker(ticker)
        raw = tkr.history(period=period, interval=interval, auto_adjust=True)
        return _normalize_yf_ohlcv(raw, ticker)

    def get_ohlcv(
        self,
        ticker: str,
        timeframe: str = "1D",
        period: str = "3y",
        end_date: date | None = None,
    ) -> DataPacket:
        tf = timeframe.upper()
        limitations: list[str] = [
            "Free Yahoo Finance feed: adjusted OHLCV, end-of-day / ~15-min delayed (not exchange tick real-time)."
        ]

        if tf == "4H":
            base_1h = self.get_ohlcv(ticker, timeframe="1H", period="2y" if period in ("3y", "5y") else period)
            df = aggregate_1h_to_4h_rth(base_1h.df)
            limitations.append(
                "4H bars aggregated from RTH 1H sessions (09:30-13:30 ET and shorter 13:30-16:00 ET bar)."
            )
            limitations.append("History capped by Yahoo Finance 1H limit (~730 calendar days).")
            freshness = "delayed"
        elif tf == "1W":
            base_1d = self.get_ohlcv(ticker, timeframe="1D", period="5y" if period == "3y" else period)
            df = aggregate_daily_to_weekly(base_1d.df)
            freshness = "end-of-day"
        elif tf == "1H":
            yf_period = "730d" if period in ("3y", "5y", "2y", "730d") else period
            cache_p = self._cache_path(ticker, "1H", yf_period)
            cached = self._read_cache(cache_p, self.ttl_intraday)
            df = cached if cached is not None else self._download_yf(ticker, yf_period, "60m")
            if cached is None and not df.empty:
                self._write_cache(cache_p, df)
            limitations.append("Yahoo Finance 1H history is capped at ~730 calendar days.")
            freshness = "delayed"
        elif tf == "1D":
            cache_p = self._cache_path(ticker, "1D", period)
            cached = self._read_cache(cache_p, self.ttl_daily)
            df = cached if cached is not None else self._download_yf(ticker, period, "1d")
            if cached is None and not df.empty:
                self._write_cache(cache_p, df)
            freshness = "end-of-day"
        else:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        if df.empty:
            raise DataUnavailableError(f"No verified {tf} OHLCV data returned for {ticker}")

        if end_date is not None:
            idx_dates = pd.to_datetime(df.index)
            if idx_dates.tz is not None:
                idx_dates = idx_dates.tz_convert("America/New_York").tz_localize(None)
            mask = idx_dates.date <= end_date
            df = df.loc[mask].copy()
            if df.empty:
                raise DataUnavailableError(f"No {tf} data for {ticker} on or before {end_date}")

        last_ts = pd.to_datetime(df.index[-1])
        data_as_of = last_ts.date()
        hash_payload = {
            "ticker": ticker.upper(),
            "tf": tf,
            "rows": len(df),
            "first": str(df.index[0]),
            "last": str(df.index[-1]),
            "last_close": round(float(df["Close"].iloc[-1]), 6),
        }
        return DataPacket(
            ticker=ticker.upper(),
            timeframe=tf,
            df=df,
            source="yfinance",
            freshness=freshness,
            fetched_at=utc_now(),
            data_as_of=data_as_of,
            data_hash=stable_hash(hash_payload),
            limitations=limitations,
        )

    def get_ticker_info(self, ticker: str) -> dict[str, Any]:
        """Fetch company metadata, fundamental ratios, and upcoming earnings date."""
        try:
            time.sleep(self.rate_sleep)
            tkr = yf.Ticker(ticker)
            info = dict(tkr.info or {})
            # Try to extract upcoming earnings date cleanly
            earnings_date = None
            try:
                cal = tkr.calendar
                if isinstance(cal, dict) and cal.get("Earnings Date"):
                    ed = cal["Earnings Date"]
                    earnings_date = str(ed[0])[:10] if isinstance(ed, (list, tuple)) and ed else str(ed)[:10]
            except Exception:
                pass
            if earnings_date:
                info["_next_earnings_date"] = earnings_date

            # Recent earnings surprise if available
            try:
                ed_df = tkr.earnings_dates
                if ed_df is not None and not ed_df.empty:
                    past = ed_df.dropna(subset=["Surprise(%)"]) if "Surprise(%)" in ed_df.columns else pd.DataFrame()
                    if not past.empty:
                        info["_last_earnings_surprise_pct"] = float(past["Surprise(%)"].iloc[0])
            except Exception:
                pass

            info["_data_source"] = "yfinance"
            return info
        except Exception as exc:
            logger.warning("Failed to fetch yfinance info for %s: %s", ticker, exc)
            return {"symbol": ticker.upper(), "_data_source": "yfinance", "_error": str(exc)}

    def get_news(self, ticker: str, limit: int = 8) -> list[dict[str, Any]]:
        """Fetch recent news items and label confirmation status explicitly."""
        items: list[dict[str, Any]] = []
        try:
            time.sleep(self.rate_sleep)
            raw_news = yf.Ticker(ticker).news or []
            for entry in raw_news[:limit]:
                content = entry.get("content", entry) if isinstance(entry, dict) else {}
                title = content.get("title") or entry.get("title") or ""
                if not title:
                    continue
                provider = ""
                if isinstance(content.get("provider"), dict):
                    provider = content["provider"].get("displayName", "")
                else:
                    provider = str(entry.get("publisher", ""))
                pub_date = content.get("pubDate") or entry.get("providerPublishTime") or ""
                url = ""
                if isinstance(content.get("canonicalUrl"), dict):
                    url = content["canonicalUrl"].get("url", "")
                else:
                    url = str(entry.get("link", ""))

                low_title = title.lower()
                confirmed_keywords = (
                    "earnings", "q1", "q2", "q3", "q4", "guidance", "sec", "8-k",
                    "10-k", "10-q", "dividend", "acquisition", "merger", "fda", "approval",
                    "reports", "announces", "launches",
                )
                status = (
                    "Confirmed Event"
                    if any(kw in low_title for kw in confirmed_keywords)
                    else "Market Commentary / Unconfirmed"
                )
                items.append(
                    {
                        "title": title,
                        "publisher": provider,
                        "published": str(pub_date),
                        "url": url,
                        "classification": status,
                    }
                )
        except Exception as exc:
            logger.debug("News fetch failed for %s: %s", ticker, exc)
        return items


class SECEdgarProvider(BaseFundamentalProvider):
    """Official SEC EDGAR REST XBRL companyfacts adapter (free, requires User-Agent)."""

    TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
    FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

    def __init__(self, user_agent: str | None = None):
        self.user_agent = (
            user_agent
            or os.getenv("SEC_EDGAR_USER_AGENT", "").strip()
            or "AIStockAnalyst/1.0 (research@localhost.local)"
        )
        self._cik_map: dict[str, str] | None = None
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.user_agent, "Accept": "application/json"})

    def _load_cik_map(self) -> dict[str, str]:
        if self._cik_map is not None:
            return self._cik_map
        cache_file = CACHE_DIR / "sec_company_tickers.json"
        if cache_file.exists():
            age_h = (time.time() - cache_file.stat().st_mtime) / 3600
            if age_h < 24 * 7:
                import json

                self._cik_map = json.loads(cache_file.read_text(encoding="utf-8"))
                return self._cik_map
        try:
            resp = self.session.get(self.TICKERS_URL, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            mapping = {
                str(v["ticker"]).upper(): str(v["cik_str"]).zfill(10)
                for v in data.values()
                if "ticker" in v and "cik_str" in v
            }
            import json

            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(mapping), encoding="utf-8")
            self._cik_map = mapping
            return mapping
        except Exception as exc:
            logger.debug("SEC CIK map fetch skipped: %s", exc)
            self._cik_map = {}
            return {}

    @staticmethod
    def _latest_annual_fact(us_gaap: dict[str, Any], tags: list[str], unit: str = "USD") -> tuple[float | None, str | None]:
        for tag in tags:
            node = us_gaap.get(tag, {})
            entries = node.get("units", {}).get(unit, [])
            annual = [e for e in entries if e.get("form") in ("10-K", "20-F") and e.get("fp") == "FY"]
            if annual:
                annual.sort(key=lambda x: x.get("end", ""), reverse=True)
                return float(annual[0]["val"]), str(annual[0].get("end"))
        return None, None

    def get_sec_facts(self, ticker: str) -> dict[str, Any]:
        cik = self._load_cik_map().get(ticker.upper())
        if not cik:
            return {"_source": "sec_edgar", "_available": False}
        try:
            time.sleep(0.15)
            resp = self.session.get(self.FACTS_URL.format(cik=cik), timeout=15)
            resp.raise_for_status()
            facts = resp.json().get("facts", {}).get("us-gaap", {})
            rev, rev_end = self._latest_annual_fact(
                facts, ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]
            )
            ni, ni_end = self._latest_annual_fact(facts, ["NetIncomeLoss"])
            ocf, _ = self._latest_annual_fact(facts, ["NetCashProvidedByUsedInOperatingActivities"])
            capex, _ = self._latest_annual_fact(facts, ["PaymentsToAcquirePropertyPlantAndEquipment"])
            fcf = (ocf - capex) if (ocf is not None and capex is not None) else None
            return {
                "_source": "sec_edgar",
                "_available": True,
                "cik": cik,
                "sec_revenue_fy": rev,
                "sec_revenue_end": rev_end,
                "sec_net_income_fy": ni,
                "sec_net_income_end": ni_end,
                "sec_fcf_fy": fcf,
            }
        except Exception as exc:
            logger.debug("SEC EDGAR facts fetch failed for %s: %s", ticker, exc)
            return {"_source": "sec_edgar", "_available": False, "_error": str(exc)}

    def get_sec_historical_facts(self, ticker: str) -> pd.DataFrame:
        """Return strictly point-in-time historical SEC XBRL facts keyed by `filed` date.

        Ensures no financial report can ever leak backward before its actual SEC filing date.
        Returns empty DataFrame gracefully if CIK missing or EDGAR rate-limited.
        """
        cik = self._load_cik_map().get(ticker.upper())
        if not cik:
            return pd.DataFrame()
        try:
            time.sleep(0.15)
            resp = self.session.get(self.FACTS_URL.format(cik=cik), timeout=15)
            resp.raise_for_status()
            facts = resp.json().get("facts", {}).get("us-gaap", {})

            def _extract_series(tags: list[str]) -> pd.DataFrame:
                for tag in tags:
                    entries = facts.get(tag, {}).get("units", {}).get("USD", [])
                    rows = [
                        {"filed": e.get("filed"), "end": e.get("end"), "val": float(e["val"])}
                        for e in entries
                        if e.get("form") in ("10-K", "10-Q") and e.get("filed") and e.get("val") is not None
                    ]
                    if rows:
                        df_s = pd.DataFrame(rows)
                        df_s["filed"] = pd.to_datetime(df_s["filed"], errors="coerce")
                        df_s = df_s.dropna(subset=["filed"]).sort_values(["filed", "end"]).drop_duplicates(subset=["filed"], keep="last")
                        return df_s[["filed", "val"]]
                return pd.DataFrame(columns=["filed", "val"])

            rev_df = _extract_series(["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]).rename(columns={"val": "sec_rev"})
            op_df = _extract_series(["OperatingIncomeLoss"]).rename(columns={"val": "sec_op_inc"})
            if rev_df.empty:
                return pd.DataFrame()
            merged = rev_df.merge(op_df, on="filed", how="left").sort_values("filed").reset_index(drop=True)
            merged["sec_rev_growth_pit"] = merged["sec_rev"].pct_change(4)
            merged["sec_op_margin_pit"] = merged["sec_op_inc"] / merged["sec_rev"].replace(0.0, float("nan"))
            return merged[["filed", "sec_rev_growth_pit", "sec_op_margin_pit"]]
        except Exception as exc:
            logger.debug("SEC historical PIT facts unavailable for %s: %s", ticker, exc)
            return pd.DataFrame()


class FredMacroProvider(BaseMacroProvider):
    """Zero-key FRED public CSV endpoint provider for macro economic indicators."""

    CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"

    def __init__(self, use_cache: bool = True):
        self.use_cache = use_cache
        ensure_runtime_dirs()

    def get_series(self, series_id: str, limit: int = 60) -> pd.DataFrame:
        cache_file = CACHE_DIR / f"fred_{series_id}.parquet"
        if self.use_cache and cache_file.exists():
            age_h = (time.time() - cache_file.stat().st_mtime) / 3600
            if age_h < 12:
                try:
                    cached = pd.read_parquet(cache_file)
                    return cached.tail(limit).reset_index(drop=True)
                except Exception:
                    pass
        try:
            resp = requests.get(self.CSV_URL.format(series_id=series_id), timeout=15)
            resp.raise_for_status()
            df = pd.read_csv(io.StringIO(resp.text))
            df.columns = ["date", "value"]
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df["value"] = pd.to_numeric(df["value"], errors="coerce")
            df = df.dropna().sort_values("date").reset_index(drop=True)
            if self.use_cache and not df.empty:
                df.to_parquet(cache_file)
            return df.tail(limit).reset_index(drop=True)
        except Exception as exc:
            logger.debug("FRED series %s unavailable: %s", series_id, exc)
            return pd.DataFrame(columns=["date", "value"])


def resolve_universe(universe_name: str = "core_multi_sector", custom_tickers: list[str] | None = None) -> list[dict[str, str]]:
    """Return list of {'ticker': ..., 'sector': ...} dicts for a configured universe."""
    if custom_tickers:
        return [{"ticker": t.strip().upper(), "sector": "Custom"} for t in custom_tickers if t.strip()]

    cfg = get_universes_config().get("universes", {})
    if universe_name not in cfg:
        raise ValueError(f"Unknown universe '{universe_name}'. Available: {list(cfg.keys())}")

    entry = cfg[universe_name]
    raw_list = entry.get("tickers", [])
    result: list[dict[str, str]] = []
    for item in raw_list:
        if isinstance(item, dict):
            result.append({"ticker": str(item["ticker"]).upper(), "sector": str(item.get("sector", "Unknown"))})
        else:
            result.append({"ticker": str(item).upper(), "sector": "Unknown"})

    # Optional dynamic loader for sp500 when static list is empty
    if not result and entry.get("source") == "wikipedia_sp500":
        try:
            tables = pd.read_html("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies")
            sp_df = tables[0]
            for _, row in sp_df.iterrows():
                sym = str(row["Symbol"]).replace(".", "-").upper()
                sec = str(row.get("GICS Sector", "Unknown"))
                result.append({"ticker": sym, "sector": sec})
        except Exception as exc:
            logger.warning("Dynamic S&P 500 fetch failed (%s); falling back to core_multi_sector", exc)
            return resolve_universe("core_multi_sector")

    return result


def get_sector_etf_map() -> dict[str, str]:
    """Return mapping of sector name -> benchmark ETF ticker."""
    sectors = get_sectors_config().get("sectors", [])
    return {s["name"]: s["etf"] for s in sectors}
