"""Immutable SQLite storage and continuous evaluation engine for Gemini AI Research.

Strictly separated from the existing quantitative prediction tables and triggers.
Never alters existing tables or existing triggers. Enforces append-only immutability
on `gemini_research_reports` via SQLite BEFORE UPDATE / BEFORE DELETE triggers and
a canonical SHA-256 `content_hash`.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import threading
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "stock_analyst.db"
SKILL_SCRIPTS = PROJECT_ROOT / ".agents" / "skills" / "stock-analyst" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from common import compute_trading_dates, latest_closed_trading_session  # noqa: E402

VALID_REPORT_TYPES = (
    "morning_briefing",
    "stock_research",
    "post_market_review",
    "weekly_outlook",
    "monthly_evaluation",
)
VALID_ORIGINS = ("gemini_manual", "gemini_scheduled_automation")
VALID_DIRECTIONS = ("Bullish", "Neutral", "Bearish")
VALID_HORIZONS = ("day", "swing", "investing", "market")
EVAL_HORIZONS = (1, 5, 10, 20)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso_date(val: str) -> date:
    s = str(val).strip()
    if "T" in s:
        s = s.split("T", 1)[0]
    return date.fromisoformat(s[:10])


def _canonical_content_hash(record: dict[str, Any]) -> str:
    keys = (
        "research_id",
        "report_type",
        "ticker",
        "horizon",
        "generated_at_utc",
        "market_data_as_of",
        "reference_price",
        "market_direction",
        "final_conclusion",
        "summary",
        "technical_outlook",
        "fundamental_outlook",
        "news_catalysts",
        "main_opportunity",
        "biggest_risk",
        "what_would_change",
        "supporting_evidence_json",
        "opposing_evidence_json",
        "key_support",
        "key_resistance",
        "target_price",
        "invalidation_price",
        "next_confirmation",
        "main_risks_json",
        "data_sources_json",
        "research_origin",
        "strategy_version",
        "model_name",
    )
    payload = {k: record.get(k) for k in keys}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _normalize_dir(val: str | None) -> str | None:
    if not val:
        return None
    low = val.strip().lower()
    if "bull" in low:
        return "Bullish"
    if "bear" in low:
        return "Bearish"
    if "neut" in low or "sideways" in low or "wait" in low:
        return "Neutral"
    return val.strip().title()


def compute_agreement(
    quant_direction: str | None,
    gemini_direction: str | None,
    quant_conclusion: str | None = None,
    gemini_conclusion: str | None = None,
    quant_reason: str = "",
    gemini_reason: str = "",
) -> dict[str, str]:
    """Compare Quantitative Engine vs Gemini Research honestly without forcing agreement."""
    qd = _normalize_dir(quant_direction)
    gd = _normalize_dir(gemini_direction)
    if not qd or not gd:
        return {
            "agreement_status": "N/A",
            "disagreement_reason": "Comparison unavailable because one engine did not provide a directional bias.",
        }

    q_confirmed = bool(quant_conclusion and "SETUP" in quant_conclusion.upper() and "NO VALID" not in quant_conclusion.upper() and "WAIT" not in quant_conclusion.upper())
    g_confirmed = bool(gemini_conclusion and "SETUP" in gemini_conclusion.upper() and "NO VALID" not in gemini_conclusion.upper() and "WAIT" not in gemini_conclusion.upper())

    if qd == gd:
        if q_confirmed != g_confirmed and (quant_conclusion and gemini_conclusion):
            return {
                "agreement_status": "Mixed",
                "disagreement_reason": (
                    f"Both engines lean {qd}, but actionability differs "
                    f"(Quantitative: {quant_conclusion}; Gemini: {gemini_conclusion})."
                ),
            }
        return {
            "agreement_status": "Aligned",
            "disagreement_reason": f"Both engines agree on a {qd} directional view.",
        }

    if (qd == "Bullish" and gd == "Bearish") or (qd == "Bearish" and gd == "Bullish"):
        detail = []
        if quant_reason:
            detail.append(f"Quantitative ({qd}): {quant_reason}")
        if gemini_reason:
            detail.append(f"Gemini ({gd}): {gemini_reason}")
        tail = " | ".join(detail) if detail else "Quantitative technical rules oppose Gemini's qualitative synthesis."
        return {
            "agreement_status": "Conflicting",
            "disagreement_reason": f"Direct conflict — Quantitative Engine is {qd} while Gemini Research is {gd}. {tail}",
        }

    # One is Neutral and the other is Bullish/Bearish
    detail = []
    if quant_reason:
        detail.append(f"Quantitative ({qd}): {quant_reason}")
    if gemini_reason:
        detail.append(f"Gemini ({gd}): {gemini_reason}")
    tail = " | ".join(detail) if detail else "One engine sees directional bias while the other treats evidence as balanced/unconfirmed."
    return {
        "agreement_status": "Mixed",
        "disagreement_reason": f"Mixed view — Quantitative Engine is {qd} while Gemini Research is {gd}. {tail}",
    }


def _row_to_report(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for jkey, outkey in (
        ("supporting_evidence_json", "supporting_evidence"),
        ("opposing_evidence_json", "opposing_evidence"),
        ("main_risks_json", "main_risks"),
        ("data_sources_json", "data_sources"),
    ):
        raw = d.pop(jkey, "[]")
        try:
            d[outkey] = json.loads(raw or "[]")
        except Exception:
            d[outkey] = []
    return d


def _round_opt(val: Any, digits: int = 4) -> float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return round(f, digits) if f == f else None
    except Exception:
        return None


class GeminiResearchStore:
    """Thread-safe immutable store for Gemini-authored research reports and evaluations."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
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
                CREATE TABLE IF NOT EXISTS gemini_research_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    research_id VARCHAR(64) UNIQUE NOT NULL,
                    report_type VARCHAR(32) NOT NULL,
                    ticker VARCHAR(20),
                    company_name VARCHAR(160) DEFAULT '',
                    sector VARCHAR(80) DEFAULT '',
                    horizon VARCHAR(24) DEFAULT 'swing',
                    generated_at_utc TEXT NOT NULL,
                    market_data_as_of TEXT NOT NULL,
                    reference_price REAL,
                    market_direction VARCHAR(24) NOT NULL,
                    final_conclusion VARCHAR(64) NOT NULL,
                    summary TEXT NOT NULL,
                    technical_outlook TEXT DEFAULT '',
                    fundamental_outlook TEXT DEFAULT '',
                    news_catalysts TEXT DEFAULT '',
                    main_opportunity TEXT DEFAULT '',
                    biggest_risk TEXT DEFAULT '',
                    what_would_change TEXT DEFAULT '',
                    supporting_evidence_json TEXT NOT NULL,
                    opposing_evidence_json TEXT NOT NULL,
                    key_support REAL,
                    key_resistance REAL,
                    target_price REAL,
                    invalidation_price REAL,
                    next_confirmation TEXT DEFAULT '',
                    main_risks_json TEXT NOT NULL,
                    data_sources_json TEXT NOT NULL,
                    research_origin VARCHAR(40) NOT NULL,
                    strategy_version VARCHAR(40) DEFAULT 'v1.0.0',
                    model_name VARCHAR(64) DEFAULT 'gemini-antigravity',
                    market_regime VARCHAR(80) DEFAULT 'Unknown',
                    quant_direction_at_time VARCHAR(24),
                    quant_conclusion_at_time VARCHAR(64),
                    agreement_status VARCHAR(24),
                    disagreement_reason TEXT DEFAULT '',
                    content_hash VARCHAR(64) NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_gemini_reports_type_date "
                "ON gemini_research_reports (report_type, generated_at_utc)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_gemini_reports_ticker_date "
                "ON gemini_research_reports (ticker, generated_at_utc)"
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_gemini_research_reports_no_update
                BEFORE UPDATE ON gemini_research_reports
                BEGIN
                    SELECT RAISE(ABORT, 'gemini_research_reports is immutable and cannot be updated');
                END
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_gemini_research_reports_no_delete
                BEFORE DELETE ON gemini_research_reports
                BEGIN
                    SELECT RAISE(ABORT, 'gemini_research_reports is immutable and cannot be deleted');
                END
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS gemini_research_evaluations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    research_id VARCHAR(64) NOT NULL,
                    ticker VARCHAR(20) NOT NULL,
                    horizon_days INTEGER NOT NULL,
                    expiration_date TEXT NOT NULL,
                    status VARCHAR(24) NOT NULL DEFAULT 'pending',
                    reference_price REAL,
                    actual_price REAL,
                    return_pct REAL,
                    direction_correct INTEGER,
                    target_hit INTEGER,
                    invalidated INTEGER,
                    max_adverse_excursion_pct REAL,
                    benchmark_spy_return_pct REAL,
                    market_regime VARCHAR(80),
                    evaluated_at_utc TEXT,
                    UNIQUE(research_id, horizon_days)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_gemini_eval_status_exp "
                "ON gemini_research_evaluations (status, expiration_date)"
            )
            conn.commit()

    def _validate_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Research payload must be a JSON object.")

        report_type = str(payload.get("report_type", "")).strip()
        if report_type not in VALID_REPORT_TYPES:
            raise ValueError(f"Invalid report_type '{report_type}'. Must be one of {VALID_REPORT_TYPES}.")

        research_origin = str(payload.get("research_origin", "")).strip()
        if research_origin not in VALID_ORIGINS:
            raise ValueError(
                f"Invalid research_origin '{research_origin}'. Only genuine Gemini origins {VALID_ORIGINS} are accepted."
            )

        market_direction = str(payload.get("market_direction", "")).strip().title()
        if market_direction not in VALID_DIRECTIONS:
            raise ValueError(f"Invalid market_direction '{market_direction}'. Must be one of {VALID_DIRECTIONS}.")

        final_conclusion = str(payload.get("final_conclusion", "")).strip()
        if not final_conclusion:
            raise ValueError("final_conclusion is required and cannot be empty.")

        summary = str(payload.get("summary", "")).strip()
        if len(summary) < 30:
            raise ValueError("summary must contain genuine reasoning (at least 30 characters).")

        market_data_as_of = str(payload.get("market_data_as_of", "")).strip()
        if not market_data_as_of:
            raise ValueError("market_data_as_of timestamp/date is required.")
        as_of_date = _parse_iso_date(market_data_as_of)

        raw_sources = payload.get("data_sources")
        if not isinstance(raw_sources, list) or len(raw_sources) == 0:
            raise ValueError("data_sources must be a non-empty list of verified sources.")
        norm_sources: list[dict[str, str]] = []
        for s in raw_sources:
            if isinstance(s, str) and s.strip():
                norm_sources.append({"name": s.strip(), "url": "", "published": "", "detail": ""})
            elif isinstance(s, dict) and str(s.get("name", "")).strip():
                norm_sources.append(
                    {
                        "name": str(s.get("name", "")).strip(),
                        "url": str(s.get("url", "") or "").strip(),
                        "published": str(s.get("published", "") or "").strip(),
                        "detail": str(s.get("detail", "") or "").strip(),
                    }
                )
        if not norm_sources:
            raise ValueError("data_sources must contain at least one named source.")

        raw_ticker = payload.get("ticker")
        ticker = str(raw_ticker).strip().upper() if raw_ticker else None
        if report_type == "stock_research" and not ticker:
            raise ValueError("ticker is required when report_type is 'stock_research'.")

        horizon = str(payload.get("horizon", "swing" if ticker else "market")).strip().lower()
        if horizon not in VALID_HORIZONS:
            horizon = "swing" if ticker else "market"

        sup_ev = [str(x).strip() for x in (payload.get("supporting_evidence") or []) if str(x).strip()]
        opp_ev = [str(x).strip() for x in (payload.get("opposing_evidence") or []) if str(x).strip()]
        risks = [str(x).strip() for x in (payload.get("main_risks") or []) if str(x).strip()]

        return {
            "report_type": report_type,
            "ticker": ticker,
            "company_name": str(payload.get("company_name", "") or "").strip(),
            "sector": str(payload.get("sector", "") or "").strip(),
            "horizon": horizon,
            "market_data_as_of": market_data_as_of,
            "as_of_date": as_of_date,
            "reference_price": _round_opt(payload.get("reference_price"), 4),
            "market_direction": market_direction,
            "final_conclusion": final_conclusion,
            "summary": summary,
            "technical_outlook": str(payload.get("technical_outlook", "") or "").strip(),
            "fundamental_outlook": str(payload.get("fundamental_outlook", "") or "").strip(),
            "news_catalysts": str(payload.get("news_catalysts", "") or "").strip(),
            "main_opportunity": str(payload.get("main_opportunity", "") or "").strip(),
            "biggest_risk": str(payload.get("biggest_risk", "") or "").strip(),
            "what_would_change": str(payload.get("what_would_change", "") or "").strip(),
            "supporting_evidence": sup_ev,
            "opposing_evidence": opp_ev,
            "key_support": _round_opt(payload.get("key_support"), 4),
            "key_resistance": _round_opt(payload.get("key_resistance"), 4),
            "target_price": _round_opt(payload.get("target_price"), 4),
            "invalidation_price": _round_opt(payload.get("invalidation_price"), 4),
            "next_confirmation": str(payload.get("next_confirmation", "") or "").strip(),
            "main_risks": risks,
            "data_sources": norm_sources,
            "research_origin": research_origin,
            "strategy_version": str(payload.get("strategy_version", "v1.0.0") or "v1.0.0").strip(),
            "model_name": str(payload.get("model_name", "gemini-antigravity") or "gemini-antigravity").strip(),
            "market_regime": str(payload.get("market_regime", "Unknown") or "Unknown").strip(),
            "quant_direction_at_time": _normalize_dir(payload.get("quant_direction_at_time")),
            "quant_conclusion_at_time": str(payload.get("quant_conclusion_at_time", "") or "").strip() or None,
            "quant_reason": str(payload.get("quant_reason", "") or "").strip(),
            "disagreement_reason": str(payload.get("disagreement_reason", "") or "").strip(),
        }

    def submit_gemini_research(self, payload: dict[str, Any], lookup_quant: bool = True) -> dict[str, Any]:
        """Validate and immutably persist a genuine Gemini research report."""
        clean = self._validate_payload(payload)
        research_id = f"gem-{uuid.uuid4().hex[:16]}"
        generated_at_utc = _utc_now_iso()

        q_dir = clean["quant_direction_at_time"]
        q_conc = clean["quant_conclusion_at_time"]
        q_reason = clean["quant_reason"]
        ref_price = clean["reference_price"]

        # Capture Quantitative Engine snapshot automatically when ticker present & omitted
        if clean["ticker"] and (q_dir is None or q_conc is None or ref_price is None) and lookup_quant:
            try:
                from .trade_planner import build_v2_research_report

                rep = build_v2_research_report(
                    clean["ticker"],
                    horizon=clean["horizon"] if clean["horizon"] in ("day", "swing", "investing") else "swing",
                )
                fc = rep.get("final_conclusion") or {}
                if q_dir is None:
                    q_dir = _normalize_dir(fc.get("market_direction"))
                if q_conc is None:
                    q_conc = fc.get("label")
                if not q_reason:
                    q_reason = fc.get("explanation", "")
                if ref_price is None:
                    ref_price = _round_opt(rep.get("current_price"), 4)
                if not clean["company_name"]:
                    clean["company_name"] = str(rep.get("company_name") or "")
                if not clean["sector"]:
                    clean["sector"] = str(rep.get("sector") or "")
            except Exception:
                pass

        cmp = compute_agreement(
            quant_direction=q_dir,
            gemini_direction=clean["market_direction"],
            quant_conclusion=q_conc,
            gemini_conclusion=clean["final_conclusion"],
            quant_reason=q_reason,
            gemini_reason=clean["summary"][:180],
        )
        disagreement_reason = clean["disagreement_reason"] or cmp["disagreement_reason"]

        record = {
            "research_id": research_id,
            "report_type": clean["report_type"],
            "ticker": clean["ticker"],
            "company_name": clean["company_name"],
            "sector": clean["sector"],
            "horizon": clean["horizon"],
            "generated_at_utc": generated_at_utc,
            "market_data_as_of": clean["market_data_as_of"],
            "reference_price": ref_price,
            "market_direction": clean["market_direction"],
            "final_conclusion": clean["final_conclusion"],
            "summary": clean["summary"],
            "technical_outlook": clean["technical_outlook"],
            "fundamental_outlook": clean["fundamental_outlook"],
            "news_catalysts": clean["news_catalysts"],
            "main_opportunity": clean["main_opportunity"],
            "biggest_risk": clean["biggest_risk"],
            "what_would_change": clean["what_would_change"],
            "supporting_evidence_json": json.dumps(clean["supporting_evidence"]),
            "opposing_evidence_json": json.dumps(clean["opposing_evidence"]),
            "key_support": clean["key_support"],
            "key_resistance": clean["key_resistance"],
            "target_price": clean["target_price"],
            "invalidation_price": clean["invalidation_price"],
            "next_confirmation": clean["next_confirmation"],
            "main_risks_json": json.dumps(clean["main_risks"]),
            "data_sources_json": json.dumps(clean["data_sources"]),
            "research_origin": clean["research_origin"],
            "strategy_version": clean["strategy_version"],
            "model_name": clean["model_name"],
            "market_regime": clean["market_regime"],
            "quant_direction_at_time": q_dir,
            "quant_conclusion_at_time": q_conc,
            "agreement_status": cmp["agreement_status"],
            "disagreement_reason": disagreement_reason,
        }
        record["content_hash"] = _canonical_content_hash(record)

        eval_horizons_created: list[dict[str, Any]] = []
        with self._lock, self._connect() as conn:
            cols = list(record.keys())
            placeholders = ", ".join("?" for _ in cols)
            conn.execute(
                f"INSERT INTO gemini_research_reports ({', '.join(cols)}) VALUES ({placeholders})",
                [record[c] for c in cols],
            )
            if clean["report_type"] == "stock_research" and clean["ticker"] and ref_price is not None:
                future_dates = compute_trading_dates(clean["as_of_date"], max(EVAL_HORIZONS))
                for h in EVAL_HORIZONS:
                    if h - 1 < len(future_dates):
                        exp_d = future_dates[h - 1].isoformat()
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO gemini_research_evaluations
                            (research_id, ticker, horizon_days, expiration_date, status, reference_price, market_regime)
                            VALUES (?, ?, ?, ?, 'pending', ?, ?)
                            """,
                            (research_id, clean["ticker"], h, exp_d, ref_price, clean["market_regime"]),
                        )
                        eval_horizons_created.append({"horizon_days": h, "expiration_date": exp_d, "status": "pending"})
            conn.commit()
            row = conn.execute(
                "SELECT * FROM gemini_research_reports WHERE research_id = ?",
                (research_id,),
            ).fetchone()

        return {
            "report": _row_to_report(row),
            "evaluations_created": eval_horizons_created,
        }

    def list_gemini_research(
        self,
        report_type: str | None = None,
        ticker: str | None = None,
        origin: str | None = None,
        direction: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if report_type and report_type.lower() not in ("all", "history"):
            clauses.append("report_type = ?")
            params.append(report_type.strip())
        if ticker:
            clauses.append("ticker = ?")
            params.append(ticker.strip().upper())
        if origin and origin.lower() != "all":
            clauses.append("research_origin = ?")
            params.append(origin.strip())
        if direction and direction.lower() != "all":
            clauses.append("market_direction = ?")
            params.append(direction.strip().title())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM gemini_research_reports {where_sql} ORDER BY generated_at_utc DESC LIMIT ?"
        params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            out = [_row_to_report(r) for r in rows]
            if out:
                rids = [r["research_id"] for r in out]
                marks = ", ".join("?" for _ in rids)
                ev_rows = conn.execute(
                    f"SELECT * FROM gemini_research_evaluations WHERE research_id IN ({marks}) ORDER BY horizon_days ASC",
                    rids,
                ).fetchall()
                ev_map: dict[str, list[dict[str, Any]]] = {}
                for ev in ev_rows:
                    ev_map.setdefault(ev["research_id"], []).append(dict(ev))
                for r in out:
                    r["evaluations"] = ev_map.get(r["research_id"], [])
        return out

    def counts_by_type(self) -> dict[str, int]:
        counts = {rt: 0 for rt in VALID_REPORT_TYPES}
        with self._connect() as conn:
            for r in conn.execute("SELECT report_type, COUNT(*) AS c FROM gemini_research_reports GROUP BY report_type"):
                counts[r["report_type"]] = int(r["c"])
        counts["all"] = sum(counts.values())
        return counts

    def get_latest_gemini_for_ticker(
        self,
        ticker: str,
        current_quant_direction: str | None = None,
        current_quant_conclusion: str | None = None,
        current_quant_reason: str = "",
    ) -> dict[str, Any]:
        tkr = ticker.strip().upper()
        reports = self.list_gemini_research(report_type="stock_research", ticker=tkr, limit=1)
        if not reports:
            return {
                "has_research": False,
                "status_message": "AI research pending.",
                "ticker": tkr,
                "report": None,
                "comparison": None,
                "evaluations": [],
            }
        rep = reports[0]
        q_dir = _normalize_dir(current_quant_direction) or rep.get("quant_direction_at_time")
        q_conc = current_quant_conclusion or rep.get("quant_conclusion_at_time")
        if current_quant_direction is not None:
            cmp = compute_agreement(
                quant_direction=q_dir,
                gemini_direction=rep.get("market_direction"),
                quant_conclusion=q_conc,
                gemini_conclusion=rep.get("final_conclusion"),
                quant_reason=current_quant_reason,
                gemini_reason=rep.get("summary", "")[:180],
            )
            disagree_reason = rep.get("disagreement_reason") if cmp["agreement_status"] == rep.get("agreement_status") else cmp["disagreement_reason"]
        else:
            cmp = {"agreement_status": rep.get("agreement_status") or "N/A"}
            disagree_reason = rep.get("disagreement_reason") or ""

        return {
            "has_research": True,
            "status_message": "Gemini research available",
            "ticker": tkr,
            "report": rep,
            "comparison": {
                "quant_direction": q_dir or "Unknown",
                "quant_conclusion": q_conc or "Unknown",
                "gemini_direction": rep.get("market_direction") or "Unknown",
                "gemini_conclusion": rep.get("final_conclusion") or "Unknown",
                "agreement_status": cmp["agreement_status"],
                "disagreement_reason": disagree_reason,
            },
            "evaluations": rep.get("evaluations", []),
        }

    def evaluate_gemini_research(
        self,
        as_of_date: date | None = None,
        price_map: dict[str, Any] | None = None,
        spy_df: Any | None = None,
    ) -> dict[str, Any]:
        """Evaluate matured pending Gemini stock research horizons (1D, 5D, 10D, 20D) vs SPY."""
        import pandas as pd

        cutoff = as_of_date or latest_closed_trading_session()
        now_iso = _utc_now_iso()

        with self._connect() as conn:
            pending = conn.execute(
                """
                SELECT e.*, r.market_direction, r.market_data_as_of, r.target_price, r.invalidation_price
                FROM gemini_research_evaluations e
                JOIN gemini_research_reports r ON r.research_id = e.research_id
                WHERE e.status = 'pending' AND e.expiration_date <= ?
                ORDER BY e.expiration_date ASC
                """,
                (cutoff.isoformat(),),
            ).fetchall()

        if not pending:
            with self._connect() as conn:
                still_pending = conn.execute(
                    "SELECT COUNT(*) FROM gemini_research_evaluations WHERE status = 'pending'"
                ).fetchone()[0]
            return {
                "as_of_date": cutoff.isoformat(),
                "matured_found": 0,
                "evaluated": 0,
                "invalidated": 0,
                "data_unavailable": 0,
                "pending_remaining": int(still_pending),
            }

        def _load_df(sym: str):
            if price_map is not None and sym in price_map:
                return price_map[sym]
            if sym == "SPY" and spy_df is not None:
                return spy_df
            try:
                from market_data import YFinanceMarketDataProvider

                md = YFinanceMarketDataProvider()
                return md.get_ohlcv(sym, timeframe="1D", period="2y").df
            except Exception:
                return None

        spy_frame = _load_df("SPY")
        frame_cache: dict[str, Any] = {}
        stats = {"evaluated": 0, "invalidated": 0, "data_unavailable": 0}

        with self._lock, self._connect() as conn:
            for row in pending:
                tkr = row["ticker"]
                if tkr not in frame_cache:
                    frame_cache[tkr] = _load_df(tkr)
                df = frame_cache[tkr]
                as_of_d = _parse_iso_date(row["market_data_as_of"])
                exp_d = _parse_iso_date(row["expiration_date"])
                ref_p = row["reference_price"]

                if df is None or getattr(df, "empty", True) or not ref_p:
                    conn.execute(
                        "UPDATE gemini_research_evaluations SET status='data_unavailable', evaluated_at_utc=? WHERE id=?",
                        (now_iso, row["id"]),
                    )
                    stats["data_unavailable"] += 1
                    continue

                idx_dates = pd.to_datetime(df.index).date
                mask_win = (idx_dates > as_of_d) & (idx_dates <= exp_d)
                win = df.loc[mask_win]
                if win.empty:
                    conn.execute(
                        "UPDATE gemini_research_evaluations SET status='data_unavailable', evaluated_at_utc=? WHERE id=?",
                        (now_iso, row["id"]),
                    )
                    stats["data_unavailable"] += 1
                    continue

                actual_close = float(win["Close"].iloc[-1])
                ret_pct = round(((actual_close - float(ref_p)) / float(ref_p)) * 100.0, 2)
                g_dir = row["market_direction"]

                dir_correct: int | None = None
                if g_dir == "Bullish":
                    dir_correct = 1 if ret_pct > 0 else 0
                    mae_pct = round(((float(win["Low"].min()) - float(ref_p)) / float(ref_p)) * 100.0, 2)
                    target_hit = (1 if float(win["High"].max()) >= float(row["target_price"]) else 0) if row["target_price"] else None
                    invalidated = (1 if float(win["Low"].min()) <= float(row["invalidation_price"]) else 0) if row["invalidation_price"] else None
                elif g_dir == "Bearish":
                    dir_correct = 1 if ret_pct < 0 else 0
                    mae_pct = round(((float(ref_p) - float(win["High"].max())) / float(ref_p)) * 100.0, 2)
                    target_hit = (1 if float(win["Low"].min()) <= float(row["target_price"]) else 0) if row["target_price"] else None
                    invalidated = (1 if float(win["High"].max()) >= float(row["invalidation_price"]) else 0) if row["invalidation_price"] else None
                else:
                    # Neutral call: tracked for range/MAE without penalizing directional miss unless invalidated
                    mae_pct = round(((float(win["Low"].min()) - float(ref_p)) / float(ref_p)) * 100.0, 2)
                    target_hit = (1 if float(win["High"].max()) >= float(row["target_price"]) else 0) if row["target_price"] else None
                    invalidated = (1 if float(win["Low"].min()) <= float(row["invalidation_price"]) else 0) if row["invalidation_price"] else None

                spy_ret: float | None = None
                if spy_frame is not None and not getattr(spy_frame, "empty", True):
                    s_dates = pd.to_datetime(spy_frame.index).date
                    s_base = spy_frame.loc[s_dates <= as_of_d]
                    s_win = spy_frame.loc[(s_dates > as_of_d) & (s_dates <= exp_d)]
                    if not s_base.empty and not s_win.empty:
                        sb = float(s_base["Close"].iloc[-1])
                        se = float(s_win["Close"].iloc[-1])
                        if sb > 0:
                            spy_ret = round(((se - sb) / sb) * 100.0, 2)

                new_status = "invalidated" if invalidated == 1 else "evaluated"
                conn.execute(
                    """
                    UPDATE gemini_research_evaluations
                    SET status=?, actual_price=?, return_pct=?, direction_correct=?,
                        target_hit=?, invalidated=?, max_adverse_excursion_pct=?,
                        benchmark_spy_return_pct=?, evaluated_at_utc=?
                    WHERE id=?
                    """,
                    (
                        new_status,
                        round(actual_close, 4),
                        ret_pct,
                        dir_correct,
                        target_hit,
                        invalidated,
                        mae_pct,
                        spy_ret,
                        now_iso,
                        row["id"],
                    ),
                )
                if new_status == "invalidated":
                    stats["invalidated"] += 1
                else:
                    stats["evaluated"] += 1

            conn.commit()
            still_pending = conn.execute(
                "SELECT COUNT(*) FROM gemini_research_evaluations WHERE status = 'pending'"
            ).fetchone()[0]

        return {
            "as_of_date": cutoff.isoformat(),
            "matured_found": len(pending),
            **stats,
            "pending_remaining": int(still_pending),
        }

    def get_performance_summary(self) -> dict[str, Any]:
        """Aggregate 1D/5D/10D/20D Gemini metrics and compare vs Quant Engine & SPY buy-and-hold."""
        with self._connect() as conn:
            ev_rows = conn.execute(
                """
                SELECT e.*, r.agreement_status
                FROM gemini_research_evaluations e
                JOIN gemini_research_reports r ON r.research_id = e.research_id
                """
            ).fetchall()
            total_reports = int(conn.execute("SELECT COUNT(*) FROM gemini_research_reports").fetchone()[0])

        def _agg(rows: list[sqlite3.Row]) -> dict[str, Any]:
            matured = [r for r in rows if r["status"] in ("evaluated", "invalidated")]
            dir_rows = [r for r in matured if r["direction_correct"] is not None]
            tgt_rows = [r for r in matured if r["target_hit"] is not None]
            inv_rows = [r for r in matured if r["invalidated"] is not None]
            rets = [float(r["return_pct"]) for r in matured if r["return_pct"] is not None]
            maes = [float(r["max_adverse_excursion_pct"]) for r in matured if r["max_adverse_excursion_pct"] is not None]
            spys = [float(r["benchmark_spy_return_pct"]) for r in matured if r["benchmark_spy_return_pct"] is not None]
            return {
                "total": len(rows),
                "pending": sum(1 for r in rows if r["status"] == "pending"),
                "evaluated": len(matured),
                "data_unavailable": sum(1 for r in rows if r["status"] == "data_unavailable"),
                "directional_accuracy_pct": round((sum(int(r["direction_correct"]) for r in dir_rows) / len(dir_rows)) * 100.0, 2) if dir_rows else None,
                "directional_sample_n": len(dir_rows),
                "target_hit_rate_pct": round((sum(int(r["target_hit"]) for r in tgt_rows) / len(tgt_rows)) * 100.0, 2) if tgt_rows else None,
                "invalidation_rate_pct": round((sum(int(r["invalidated"]) for r in inv_rows) / len(inv_rows)) * 100.0, 2) if inv_rows else None,
                "avg_return_pct": round(sum(rets) / len(rets), 2) if rets else None,
                "avg_mae_pct": round(sum(maes) / len(maes), 2) if maes else None,
                "spy_avg_return_pct": round(sum(spys) / len(spys), 2) if spys else None,
            }

        by_horizon: dict[str, Any] = {}
        for h in EVAL_HORIZONS:
            by_horizon[f"{h}D"] = _agg([r for r in ev_rows if int(r["horizon_days"]) == h])

        regimes = sorted({str(r["market_regime"] or "Unknown") for r in ev_rows})
        by_regime = {reg: _agg([r for r in ev_rows if str(r["market_regime"] or "Unknown") == reg]) for reg in regimes}

        gemini_overall = _agg(list(ev_rows))
        combined_aligned = _agg([r for r in ev_rows if r["agreement_status"] == "Aligned"])

        # Read comparable Quantitative Engine metrics from predictions + prediction_evaluations (never mutated)
        quant_live: dict[str, Any] = {"total": 0, "pending": 0, "evaluated": 0, "directional_accuracy_pct": None, "avg_mape_pct": None}
        quant_replay: dict[str, Any] = {"total": 0, "pending": 0, "evaluated": 0, "directional_accuracy_pct": None, "avg_mape_pct": None}
        try:
            with self._connect() as conn:
                for origin, bucket in (("live_forward", quant_live), ("historical_replay", quant_replay)):
                    rows_q = conn.execute(
                        """
                        SELECT pe.status, pe.direction_correct, pe.pct_error
                        FROM predictions p
                        LEFT JOIN prediction_evaluations pe ON pe.prediction_id = p.prediction_id
                        WHERE p.prediction_origin = ?
                        """,
                        (origin,),
                    ).fetchall()
                    ev_q = [x for x in rows_q if x["status"] in ("evaluated", "invalidated")]
                    dc_q = [x for x in ev_q if x["direction_correct"] is not None]
                    mp_q = [abs(float(x["pct_error"])) for x in ev_q if x["pct_error"] is not None]
                    bucket["total"] = len(rows_q)
                    bucket["pending"] = sum(1 for x in rows_q if x["status"] is None or x["status"] == "pending")
                    bucket["evaluated"] = len(ev_q)
                    bucket["directional_accuracy_pct"] = round((sum(int(x["direction_correct"]) for x in dc_q) / len(dc_q)) * 100.0, 2) if dc_q else None
                    bucket["avg_mape_pct"] = round(sum(mp_q) / len(mp_q), 2) if mp_q else None
        except Exception:
            pass

        recommendations: list[str] = []
        if gemini_overall["evaluated"] == 0:
            recommendations.append(
                "No Gemini research evaluations have reached maturity yet (all records remain pending on the XNYS calendar). Continue logging live forward reports before judging accuracy."
            )
        else:
            if (gemini_overall["directional_accuracy_pct"] or 0) < 50:
                recommendations.append(
                    "Gemini directional accuracy is currently below 50% on matured samples. Inspect disagreement cases vs Quantitative Engine before adjusting research guidance."
                )
            if (gemini_overall["invalidation_rate_pct"] or 0) > 40:
                recommendations.append(
                    "Invalidation frequency exceeds 40%. Review stop/invalidation buffers relative to ATR volatility."
                )
        recommendations.append(
            "Governance rule: Production scoring weights (v1.0.0) and model promotion flags are NEVER modified automatically."
        )

        return {
            "total_gemini_reports": total_reports,
            "gemini_overall": gemini_overall,
            "combined_aligned": combined_aligned,
            "by_horizon": by_horizon,
            "by_regime": by_regime,
            "quantitative_engine": {
                "live_forward": quant_live,
                "historical_replay": quant_replay,
            },
            "recommendations": recommendations,
        }


gemini_store = GeminiResearchStore()
