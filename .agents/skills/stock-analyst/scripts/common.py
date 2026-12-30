"""Shared paths, YAML config loaders, logging setup, and calendar utilities."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import exchange_calendars as xcals
import yaml
from dotenv import load_dotenv

SKILL_DIR = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = SKILL_DIR.parent.parent.parent
CONFIG_DIR = SKILL_DIR / "config"
REFERENCES_DIR = SKILL_DIR / "references"
TEMPLATES_DIR = SKILL_DIR / "templates"

load_dotenv(WORKSPACE_ROOT / ".env", override=False)

DATA_DIR = Path(os.getenv("STOCK_ANALYST_DATA_DIR", str(WORKSPACE_ROOT / "data")))
CACHE_DIR = DATA_DIR / "cache"
REPORTS_DIR = Path(os.getenv("STOCK_ANALYST_REPORTS_DIR", str(WORKSPACE_ROOT / "reports")))
CHARTS_DIR = REPORTS_DIR / "charts"
DASHBOARD_DIR = REPORTS_DIR / "dashboard"


def ensure_runtime_dirs() -> None:
    """Create local runtime directories for data, cache, reports, and charts."""
    for d in (
        DATA_DIR,
        CACHE_DIR,
        REPORTS_DIR / "daily",
        REPORTS_DIR / "weekly",
        REPORTS_DIR / "monthly",
        REPORTS_DIR / "stocks",
        REPORTS_DIR / "backtest",
        REPORTS_DIR / "qa",
        CHARTS_DIR / "forecasts",
        CHARTS_DIR / "comparisons",
        DASHBOARD_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)


def portable_relpath(target_path: str | Path | None, base_dir: Path) -> str:
    """Return a POSIX-style relative path (portable across Windows/Linux/CI/HTTP) when possible."""
    if not target_path:
        return ""
    try:
        rel = os.path.relpath(Path(target_path).resolve(), base_dir.resolve())
        return rel.replace("\\", "/")
    except Exception:
        return str(target_path).replace("\\", "/")


def file_sha256(path: str | Path | None) -> str | None:
    """Compute SHA-256 hex digest of a file on disk for immutable chart integrity checks."""
    if not path:
        return None
    p = Path(path)
    if not p.exists() or not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """Return a structured console logger without duplicating handlers."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        fmt = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger


def load_yaml_config(filename: str) -> dict[str, Any]:
    """Load a YAML file from the skill's config/ directory."""
    path = CONFIG_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def get_indicators_config() -> dict[str, Any]:
    return load_yaml_config("indicators.yaml")


def get_screening_config() -> dict[str, Any]:
    return load_yaml_config("screening_rules.yaml")


def get_sectors_config() -> dict[str, Any]:
    return load_yaml_config("sectors.yaml")


def get_universes_config() -> dict[str, Any]:
    return load_yaml_config("universes.yaml")


def get_automation_config() -> dict[str, Any]:
    return load_yaml_config("automation.yaml")


def stable_hash(payload: Any) -> str:
    """Compute a deterministic SHA-256 hex digest of any JSON-serializable object."""
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().isoformat()


def get_db_url_override() -> str | None:
    """Return configured remote/custom DB URL if set via env var."""
    val = os.getenv("STOCK_ANALYST_DB_URL", "").strip()
    return val or None


@lru_cache(maxsize=2)
def get_exchange_calendar(code: str = "XNYS"):
    """Load and cache the US exchange calendar (XNYS by default)."""
    return xcals.get_calendar(code)


def as_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def compute_trading_dates(start_date: date | datetime | str, horizon_days: int, cal_code: str = "XNYS") -> list[date]:
    """Return the next `horizon_days` exchange trading sessions strictly AFTER `start_date`."""
    if horizon_days <= 0:
        return []
    cal = get_exchange_calendar(cal_code)
    start = as_date(start_date)
    # Build enough buffer for weekends + long holiday stretches
    end_buf = start + timedelta(days=max(horizon_days * 3, 21))
    sessions = cal.sessions_in_range(start, end_buf)
    future_dates = [s.date() for s in sessions if s.date() > start]
    if len(future_dates) < horizon_days:
        end_buf = start + timedelta(days=horizon_days * 5 + 30)
        sessions = cal.sessions_in_range(start, end_buf)
        future_dates = [s.date() for s in sessions if s.date() > start]
    return future_dates[:horizon_days]


def latest_closed_trading_session(ref_dt: datetime | None = None, cal_code: str = "XNYS") -> date:
    """Return the most recent XNYS session whose regular close has already occurred."""
    cal = get_exchange_calendar(cal_code)
    now_utc = ref_dt or utc_now()
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    start = (now_utc - timedelta(days=14)).date()
    end = now_utc.date()
    sessions = cal.sessions_in_range(start, end)
    closed: list[date] = []
    for s in sessions:
        close_ts = cal.session_close(s).to_pydatetime()
        if close_ts <= now_utc:
            closed.append(s.date())
    if not closed:
        return as_date(cal.previous_session(sessions[0]))
    return closed[-1]


def is_trading_day(day: date | datetime | str, cal_code: str = "XNYS") -> bool:
    cal = get_exchange_calendar(cal_code)
    return bool(cal.is_session(as_date(day).isoformat()))


def is_early_close_day(day: date | datetime | str, cal_code: str = "XNYS") -> bool:
    cal = get_exchange_calendar(cal_code)
    d = as_date(day)
    if not cal.is_session(d.isoformat()):
        return False
    close_et = cal.session_close(d.isoformat()).tz_convert("America/New_York")
    return bool(close_et.hour < 16)


def trading_days_between(start_date: date | datetime | str, end_date: date | datetime | str, cal_code: str = "XNYS") -> int:
    """Count XNYS sessions strictly after start_date up to and including end_date."""
    cal = get_exchange_calendar(cal_code)
    s, e = as_date(start_date), as_date(end_date)
    if e < s:
        return -len(cal.sessions_in_range(e, s)) + 1
    sessions = cal.sessions_in_range(s, e)
    return sum(1 for sess in sessions if sess.date() > s)
