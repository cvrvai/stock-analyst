# Gemini as AI Analyst — Architecture & Automation Audit Report

**Audit Date:** 2026-12-30 (`Asia/Phnom_Penh`)  
**Workspace:** `F:\projects\trading bot`  
**Live Local Server:** `http://127.0.0.1:8000` (FastAPI + React/Vite/TS)  
**Database:** `data/stock_analyst.db` (Local SQLite, WAL mode, trigger-protected immutable tables)

> [!IMPORTANT]
> This report records **verified live capabilities** inspected via read-only Antigravity Language Server RPCs (`GetSidecars`, `GetSidecarEvents`, `GetSidecarLogs`) and the four `sidecar.json` configurations. Nothing is assumed or fabricated.

---

## 1. Audit of Existing 4 Antigravity Scheduled Automations

All four existing automations are **already registered**, **`enabled: true`**, and **`SIDECAR_STATUS_RUNNING`** with `lastError: null` (started `2026-12-30T11:04:34+07:00`, `0` scheduled events fired yet today). No duplicate automations were created.

| Sidecar ID | Display Name | Model | Cron Expression | Market Time (`America/New_York`) | Cambodia Time (`Asia/Phnom_Penh`) | Live Status | Next Confirmed Tick (UTC) | Monthly / Holiday Rule |
|---|---|---|---|---|---|---|---|---|
| `stock-analyst-daily-premarket` | Stock Analyst Daily Pre-Market Intelligence | `flash` | `CRON_TZ=America/New_York 30 8 * * 1-5` | Mon–Fri 8:30 AM ET (1 hr pre-open) | Winter (EST): 8:30 PM ICT · Summer (EDT): 7:30 PM ICT | `enabled: true` · `RUNNING` | `2026-12-30 13:30:00 UTC` | XNYS trading days via `automation_gate.py` |
| `stock-analyst-daily-postmarket` | Stock Analyst Daily Post-Market Review | `flash` | `CRON_TZ=America/New_York 30 16 * * 1-5` | Mon–Fri 4:30 PM ET (30 min post-close) | Winter (EST): 4:30 AM (+1d) ICT · Summer (EDT): 3:30 AM (+1d) ICT | `enabled: true` · `RUNNING` | `2026-12-30 21:30:00 UTC` | XNYS trading days + 1:00 PM ET early-close flag |
| `stock-analyst-weekly-outlook` | Stock Analyst Weekly Market Outlook | `flash` | `CRON_TZ=Asia/Phnom_Penh 0 19 * * 0` | Winter (EST): Sun 7:00 AM ET · Summer (EDT): Sun 8:00 AM ET | Sun 7:00 PM ICT | `enabled: true` · `RUNNING` | `2027-01-03 12:00:00 UTC` | Sunday check in `Asia/Phnom_Penh` |
| `stock-analyst-monthly-evaluation` | Stock Analyst Monthly Model Evaluation | `pro` | `CRON_TZ=Asia/Phnom_Penh 0 10 * * 0` | Winter (EST): Sat 10:00 PM ET · Summer (EDT): Sat 11:00 PM ET | 1st Sun 10:00 AM ICT | `enabled: true` · `RUNNING` | `2027-01-03 03:00:00 UTC` | **1st Sunday only** (`weekday == 6 and 1 <= day <= 7`) via `automation_gate.py` (avoids POSIX cron DOM-OR-DOW pitfall) |

### Prior Access Grants (Before This Update)
- `workspace_uris`: `["file:///F:/projects/trading%20bot"]`
- `access_grants`: `command(python .agents/skills/stock-analyst/scripts/cli.py gate|run-job|evaluate|dashboard)`
- **Key Gap Found:** Previously, none of the four automations persisted Gemini's qualitative reasoning into SQLite (it stayed only inside ephemeral sidecar chat transcripts), nor did they have command grants for `python analyst.py`. This upgrade adds `analyst.py` plus immutable `gemini_research_reports` and `gemini_research_evaluations` tables to close that gap cleanly.

---

## 2. Capability Verification Matrix

| Capability | Verified Status | Notes |
|---|---|---|
| Access local project files (`F:\projects\trading bot`) | **YES** | Granted via `workspace_uris`. |
| Execute Python scripts | **YES** | Strictly allowlisted `command(...)` entries in `agent_permissions.access_grants`; unapproved commands are auto-denied. |
| Reach market data providers (`yfinance`, SEC EDGAR, FRED) | **YES** | Executed locally via host network inside granted Python scripts. |
| Read & write SQLite (`data/stock_analyst.db`) | **YES** | Direct local disk access (WAL mode + filelock), even when `http://127.0.0.1:8000` is stopped. |
| Reach `http://127.0.0.1:8000` backend API | **CONDITIONAL (Not Required)** | Only reachable while Uvicorn is running locally. Direct SQLite writes via `analyst.py submit-research` avoid depending on the web server being open. |
| Run when PC is turned off | **NO** | Antigravity sidecars run inside the local desktop Antigravity Language Server on Windows. |
| Requires Antigravity desktop app to remain open | **YES** | Sidecar scheduler runs only while the Antigravity Language Server is active. |
| Supports genuine Gemini reasoning | **YES** | Each cron tick launches `agentapi new-conversation --model=flash|pro`. |
| Results persist after execution | **YES** | Reports persist under `reports/`; immutable quantitative & Gemini research records persist in `data/stock_analyst.db`. |

---

## 3. Existing Database & Run History Baseline

- **Tables (pre-update):** 15 tables including immutable `predictions` (`96` rows, `96/96` SHA-256 verified), `breakout_event_predictions` (`20` rows), and `8` existing SQLite `BEFORE UPDATE`/`BEFORE DELETE` immutability triggers.
- **Recent `automation_runs` rows verified:**
  - `pre_market` (`2026-12-29`): `completed` (`2026-12-30 01:00:34` -> `01:03:20` UTC, duration `~165s`), scanned `45` stocks, selected `10`, created `40` predictions.
  - `manual_scan` (`2026-12-29`): `completed` (`2026-12-29 23:49:44` -> `23:52:27` UTC, duration `~163s`), scanned `45` stocks, selected `10`, created `40` predictions.
- **New tables added (strictly additive — zero modifications to existing tables/triggers):**
  - `gemini_research_reports` (immutable append-only with `BEFORE UPDATE` & `BEFORE DELETE` triggers + SHA-256 `content_hash`)
  - `gemini_research_evaluations` (separate `1D / 5D / 10D / 20D` XNYS-calendar outcome tracking vs SPY buy-and-hold)

---

## 4. Local vs. Remote Execution Architecture (Section 7)

### Current Recommended Architecture (Immediate, Zero Public Exposure)
```text
Antigravity Gemini (Manual or Scheduled Sidecar)
    -> python analyst.py <scan|analyze|premarket|postmarket|weekly|monthly|backtest>  (deterministic JSON)
    -> Gemini synthesizes evidence + web/news citations (no fabricated values)
    -> python analyst.py submit-research --file <payload.json>                        (validated immutable SQLite write)
    -> Local Web App http://127.0.0.1:8000 reads data/stock_analyst.db immediately
```

Why this is safest right now:
1. Does **not** expose `http://127.0.0.1:8000` publicly.
2. Works even if Uvicorn is temporarily closed during a scheduled run.
3. Keeps deterministic math in Python and qualitative synthesis strictly in Gemini.
4. Never relabels rule-based Python templates as Gemini analysis (`AI research pending.` appears whenever no genuine Gemini report exists).
5. Preserves immutable prediction history and production `v1.0.0` weights/flags.

### Future Options If 24/7 PC-Off Execution Is Required Later
| Option | How It Works | Tradeoffs |
|---|---|---|
| **A. Local Windows Task Scheduler Fallback** | Runs `cli.py run-job` / `analyst.py` automatically when PC boots or on schedule without Antigravity open. | Free & private, still requires PC on; deterministic Python only unless calling an approved Gemini API. |
| **B. Shared Cloud PostgreSQL / Supabase** | Point `STOCK_ANALYST_DB_URL` (already supported by `storage.py`) to managed Postgres; cloud cron (e.g., GitHub Actions) writes quantitative runs & evaluations. | Accessible 24/7; requires API key management & migration of `user_store`/`gemini_store` to SQLAlchemy/Postgres. |
| **C. Authenticated Remote API + Report Import** | Deploy FastAPI behind TLS + bearer token auth for remote writes while keeping local read/review UI. | Cleanest multi-device access; adds hosting/auth maintenance burden and requires explicit user approval before deployment. |

---

## 5. Honest Governance & Safety Guarantees

- No separate AI chatbot or paid AI API added.
- No rule-based Python template is ever stored or labeled as Gemini research.
- Existing `v1.0.0` scoring weights (`25/20/15/15/10/10/5`) and `is_production=True` (`v1.0.0-cpu-ensemble`) remain untouched.
- Real-money trading and public server exposure remain disabled.
- All timestamps in the UI are converted explicitly using `America/New_York` (US exchange schedules, DST-aware) and `Asia/Phnom_Penh` (user local time).
