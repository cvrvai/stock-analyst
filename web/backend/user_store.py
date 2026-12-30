"""Separate mutable SQLite store for user-saved watchlist stocks and analysis snapshots.

Strictly isolated from the immutable trigger-protected prediction audit tables.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "stock_analyst.db"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class UserStore:
    """Thread-safe CRUD store for `saved_watchlist` and `saved_snapshots`."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS saved_watchlist (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker VARCHAR(20) UNIQUE NOT NULL,
                    company_name VARCHAR(160) DEFAULT '',
                    sector VARCHAR(80) DEFAULT '',
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS saved_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    snapshot_id VARCHAR(64) UNIQUE NOT NULL,
                    ticker VARCHAR(20) NOT NULL,
                    company_name VARCHAR(160) DEFAULT '',
                    price REAL,
                    overall_verdict VARCHAR(64) DEFAULT '',
                    tf_4h_verdict VARCHAR(48) DEFAULT '',
                    tf_1d_verdict VARCHAR(48) DEFAULT '',
                    tf_1w_verdict VARCHAR(48) DEFAULT '',
                    note TEXT DEFAULT '',
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS price_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alert_id VARCHAR(64) UNIQUE NOT NULL,
                    ticker VARCHAR(20) NOT NULL,
                    condition VARCHAR(32) NOT NULL,
                    target_price REAL NOT NULL,
                    note TEXT DEFAULT '',
                    timeframe VARCHAR(12) DEFAULT '1D',
                    confirmation_type VARCHAR(32) DEFAULT 'price_cross',
                    min_rvol REAL,
                    status VARCHAR(24) DEFAULT 'active',
                    triggered_at TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            # Non-destructive migration for existing price_alerts tables
            existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(price_alerts)").fetchall()}
            if "timeframe" not in existing_cols:
                conn.execute("ALTER TABLE price_alerts ADD COLUMN timeframe VARCHAR(12) DEFAULT '1D'")
            if "confirmation_type" not in existing_cols:
                conn.execute("ALTER TABLE price_alerts ADD COLUMN confirmation_type VARCHAR(32) DEFAULT 'price_cross'")
            if "min_rvol" not in existing_cols:
                conn.execute("ALTER TABLE price_alerts ADD COLUMN min_rvol REAL")
            conn.commit()

    def list_saved_stocks(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT ticker, company_name, sector, note, created_at, updated_at "
                "FROM saved_watchlist ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def upsert_saved_stock(
        self,
        ticker: str,
        company_name: str = "",
        sector: str = "",
        note: str = "",
    ) -> dict[str, Any]:
        tkr = ticker.strip().upper()
        now = _utc_now_iso()
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT company_name, sector, note FROM saved_watchlist WHERE ticker = ?",
                (tkr,),
            ).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO saved_watchlist (ticker, company_name, sector, note, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (tkr, company_name.strip(), sector.strip(), note.strip(), now, now),
                )
            else:
                new_cn = company_name.strip() or existing["company_name"]
                new_sec = sector.strip() or existing["sector"]
                new_note = note.strip() if note is not None else existing["note"]
                conn.execute(
                    "UPDATE saved_watchlist SET company_name = ?, sector = ?, note = ?, updated_at = ? "
                    "WHERE ticker = ?",
                    (new_cn, new_sec, new_note, now, tkr),
                )
            conn.commit()
            row = conn.execute(
                "SELECT ticker, company_name, sector, note, created_at, updated_at "
                "FROM saved_watchlist WHERE ticker = ?",
                (tkr,),
            ).fetchone()
        return dict(row)

    def delete_saved_stock(self, ticker: str) -> bool:
        tkr = ticker.strip().upper()
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM saved_watchlist WHERE ticker = ?", (tkr,))
            conn.commit()
            return cur.rowcount > 0

    def list_saved_snapshots(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT snapshot_id, ticker, company_name, price, overall_verdict, "
                "tf_4h_verdict, tf_1d_verdict, tf_1w_verdict, note, payload_json, created_at "
                "FROM saved_snapshots ORDER BY created_at DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["payload"] = json.loads(d.pop("payload_json") or "{}")
            except Exception:
                d["payload"] = {}
            out.append(d)
        return out

    def create_saved_snapshot(self, data: dict[str, Any]) -> dict[str, Any]:
        sid = str(uuid.uuid4())
        now = _utc_now_iso()
        tkr = str(data.get("ticker", "")).strip().upper()
        payload_str = json.dumps(data.get("payload") or {}, default=str)
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO saved_snapshots "
                "(snapshot_id, ticker, company_name, price, overall_verdict, tf_4h_verdict, tf_1d_verdict, tf_1w_verdict, note, payload_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    sid,
                    tkr,
                    str(data.get("company_name") or ""),
                    data.get("price"),
                    str(data.get("overall_verdict") or ""),
                    str(data.get("tf_4h_verdict") or ""),
                    str(data.get("tf_1d_verdict") or ""),
                    str(data.get("tf_1w_verdict") or ""),
                    str(data.get("note") or ""),
                    payload_str,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT snapshot_id, ticker, company_name, price, overall_verdict, "
                "tf_4h_verdict, tf_1d_verdict, tf_1w_verdict, note, created_at "
                "FROM saved_snapshots WHERE snapshot_id = ?",
                (sid,),
            ).fetchone()
        return dict(row)

    def delete_saved_snapshot(self, snapshot_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM saved_snapshots WHERE snapshot_id = ?", (snapshot_id,))
            conn.commit()
            return cur.rowcount > 0

    def list_alerts(self, ticker: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if ticker:
                rows = conn.execute(
                    "SELECT alert_id, ticker, condition, target_price, note, timeframe, confirmation_type, min_rvol, status, triggered_at, created_at "
                    "FROM price_alerts WHERE ticker = ? ORDER BY created_at DESC",
                    (ticker.strip().upper(),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT alert_id, ticker, condition, target_price, note, timeframe, confirmation_type, min_rvol, status, triggered_at, created_at "
                    "FROM price_alerts ORDER BY created_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def create_alert(
        self,
        ticker: str,
        condition: str,
        target_price: float,
        note: str = "",
        timeframe: str = "1D",
        confirmation_type: str = "price_cross",
        min_rvol: float | None = None,
    ) -> dict[str, Any]:
        aid = str(uuid.uuid4())
        now = _utc_now_iso()
        tkr = ticker.strip().upper()
        cond = condition.strip().lower()
        if cond not in ("above", "below", "cross_above", "cross_below"):
            cond = "above"
        tf = timeframe.strip().upper() or "1D"
        conf = confirmation_type.strip().lower()
        if conf not in ("price_cross", "candle_close", "volume_confirm", "breakout_retest"):
            conf = "price_cross"
        rv = float(min_rvol) if min_rvol is not None else None
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO price_alerts (alert_id, ticker, condition, target_price, note, timeframe, confirmation_type, min_rvol, status, triggered_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', NULL, ?)",
                (aid, tkr, cond, round(float(target_price), 4), note.strip(), tf, conf, rv, now),
            )
            conn.commit()
            row = conn.execute(
                "SELECT alert_id, ticker, condition, target_price, note, timeframe, confirmation_type, min_rvol, status, triggered_at, created_at "
                "FROM price_alerts WHERE alert_id = ?",
                (aid,),
            ).fetchone()
        return dict(row)

    def update_alert_status(self, alert_id: str, status: str) -> dict[str, Any] | None:
        st = status.strip().lower()
        if st not in ("active", "triggered", "paused", "dismissed"):
            st = "active"
        trig = _utc_now_iso() if st == "triggered" else None
        with self._lock, self._connect() as conn:
            if trig:
                conn.execute(
                    "UPDATE price_alerts SET status = ?, triggered_at = ? WHERE alert_id = ?",
                    (st, trig, alert_id),
                )
            else:
                conn.execute(
                    "UPDATE price_alerts SET status = ? WHERE alert_id = ?",
                    (st, alert_id),
                )
            conn.commit()
            row = conn.execute(
                "SELECT alert_id, ticker, condition, target_price, note, status, triggered_at, created_at "
                "FROM price_alerts WHERE alert_id = ?",
                (alert_id,),
            ).fetchone()
        return dict(row) if row else None

    def delete_alert(self, alert_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM price_alerts WHERE alert_id = ?", (alert_id,))
            conn.commit()
            return cur.rowcount > 0


user_store = UserStore()
