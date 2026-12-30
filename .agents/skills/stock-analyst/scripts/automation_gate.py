"""Deterministic calendar, holiday, early-close, first-Sunday, idempotency, and freshness gate."""

from __future__ import annotations

import glob
import json
import time
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from common import (
    REPORTS_DIR,
    as_date,
    get_automation_config,
    is_early_close_day,
    is_trading_day,
)
from storage import PredictionRepository


def evaluate_gate(
    job_type: str,
    target_date: date | datetime | str | None = None,
    repo: PredictionRepository | None = None,
) -> dict[str, Any]:
    """Check whether a scheduled automation job should execute on target_date.

    Enforces:
    - XNYS US exchange holidays & weekends (pre_market, post_market)
    - Early-close detection (1:00 PM ET)
    - Weekly Sunday check (Asia/Phnom_Penh)
    - Monthly FIRST Sunday check (day <= 7 and weekday == 6) — avoids cron OR pitfall!
    - Duplicate-run prevention via persistent `automation_runs.idempotency_key`
    """
    job = job_type.lower().strip()
    if job in ("pre_market", "post_market"):
        tz = ZoneInfo("America/New_York")
        ref_d = as_date(target_date) if target_date else datetime.now(tz).date()
        trading = is_trading_day(ref_d, "XNYS")
        early = is_early_close_day(ref_d, "XNYS") if trading else False
        if not trading:
            return {
                "job_type": job,
                "date": ref_d.isoformat(),
                "should_run": False,
                "early_close": False,
                "reason": f"{ref_d.isoformat()} is not an XNYS trading day (weekend or NYSE holiday).",
            }
        reason = f"{ref_d.isoformat()} is a valid XNYS trading day"
        if early:
            reason += " (EARLY CLOSE at 1:00 PM ET)."
    elif job == "weekly":
        tz = ZoneInfo("Asia/Phnom_Penh")
        ref_d = as_date(target_date) if target_date else datetime.now(tz).date()
        if ref_d.weekday() != 6:
            return {
                "job_type": job,
                "date": ref_d.isoformat(),
                "should_run": False,
                "early_close": False,
                "reason": f"{ref_d.isoformat()} is not Sunday in Asia/Phnom_Penh.",
            }
        early = False
        reason = f"{ref_d.isoformat()} is Sunday (weekly outlook window)."
    elif job == "monthly":
        tz = ZoneInfo("Asia/Phnom_Penh")
        ref_d = as_date(target_date) if target_date else datetime.now(tz).date()
        is_first_sunday = (ref_d.weekday() == 6) and (1 <= ref_d.day <= 7)
        if not is_first_sunday:
            return {
                "job_type": job,
                "date": ref_d.isoformat(),
                "should_run": False,
                "early_close": False,
                "reason": f"{ref_d.isoformat()} is NOT the first Sunday of the month (day={ref_d.day}, weekday={ref_d.weekday()}).",
            }
        early = False
        reason = f"{ref_d.isoformat()} is the first Sunday of the month."
    else:
        raise ValueError(f"Unsupported job_type: {job_type}. Use pre_market, post_market, weekly, or monthly.")

    # Duplicate-run check against persistent DB if provided
    idem_key = f"{job}:{ref_d.isoformat()}"
    if repo is not None:
        from sqlalchemy import select
        from storage import AutomationRun

        with repo.session() as sess:
            existing = sess.scalar(
                select(AutomationRun).where(AutomationRun.idempotency_key == idem_key)
            )
            if existing is not None:
                return {
                    "job_type": job,
                    "date": ref_d.isoformat(),
                    "should_run": False,
                    "early_close": early,
                    "idempotency_key": idem_key,
                    "reason": f"Duplicate run prevented: {idem_key} already recorded with status={existing.status}.",
                }

    return {
        "job_type": job,
        "date": ref_d.isoformat(),
        "should_run": True,
        "early_close": early,
        "idempotency_key": idem_key,
        "reason": reason,
    }


def check_output_freshness() -> dict[str, Any]:
    """Zero-token freshness check verifying latest reports meet configured SLAs."""
    cfg = get_automation_config().get("schedules", {})
    checks = {
        "daily": (str(REPORTS_DIR / "daily" / "*.md"), float(cfg.get("pre_market", {}).get("freshness_sla_hours", 30))),
        "weekly": (str(REPORTS_DIR / "weekly" / "*.md"), float(cfg.get("weekly", {}).get("freshness_sla_hours", 192))),
        "monthly": (str(REPORTS_DIR / "monthly" / "*.md"), float(cfg.get("monthly", {}).get("freshness_sla_hours", 840))),
    }
    report: dict[str, Any] = {}
    for name, (pattern, max_h) in checks.items():
        files = glob.glob(pattern)
        if not files:
            report[name] = {"fresh": False, "age_hours": None, "max_hours": max_h, "newest": None}
            continue
        newest = max(files, key=lambda p: __import__("os").path.getmtime(p))
        age_h = (time.time() - __import__("os").path.getmtime(newest)) / 3600.0
        report[name] = {
            "fresh": age_h <= max_h,
            "age_hours": round(age_h, 2),
            "max_hours": max_h,
            "newest": newest,
        }
    return report


def format_gate_json(res: dict[str, Any]) -> str:
    return json.dumps(res, indent=2)
