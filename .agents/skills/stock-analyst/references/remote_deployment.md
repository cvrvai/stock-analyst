# Remote Automation & Persistent Storage Architecture

This guide documents how the `stock-analyst` skill executes across two
supported deployment modes without relying on a local GPU, hardcoded `F:\` paths,
or ephemeral conversation memory.

## 1. Deployment Modes Compared

| Capability | Mode A: Local Windows Host (Antigravity Sidecars) | Mode B: Cloud / Stateless Runner (GitHub Actions, Cloud Run, VM) |
|---|---|---|
| Uptime | Requires host PC awake during ticks | 24/7 cloud uptime (no PC dependency) |
| Compute | CPU-first (optional RTX GPU unused unless enabled) | CPU-only Linux container |
| Database | Local SQLite WAL (`data/stock_analyst.db`) | **PostgreSQL / Supabase** via `STOCK_ANALYST_DB_URL` |
| Chart Storage | Local `reports/charts/` (read-only + SHA-256) | Artifact bucket / S3 / Supabase Storage + SHA-256 |
| Paths | Relative via `STOCK_ANALYST_DATA_DIR` / `STOCK_ANALYST_REPORTS_DIR` | Relative workspace paths or `/app/data` |
| Secrets | Local `.env` (gitignored) | Cloud Secret Manager / GitHub Secrets |

> **Important:** Antigravity `"builtin": "schedule"` sidecars execute on your
> local Windows Language Server host — they are **not** hosted on an external
> cloud VM. If you require unattended execution while your Windows PC is off,
> deploy **Mode B** with PostgreSQL / Supabase.

## 2. Zero-Code PostgreSQL / Supabase Cutover

`psycopg2-binary` and SQLAlchemy 2.0 are already installed. To switch from local
SQLite to PostgreSQL or Supabase, set a single environment variable:

```env
STOCK_ANALYST_DB_URL=postgresql+psycopg2://postgres:<PASSWORD>@<HOST>:5432/postgres?sslmode=require
SEC_EDGAR_USER_AGENT=AIStockAnalyst/1.0 (your-email@domain.com)
```

### PostgreSQL Immutability Trigger DDL (Run Once After Schema Init)

```sql
CREATE OR REPLACE FUNCTION prevent_immutable_mutation()
RETURNS TRIGGER AS $$
BEGIN
  RAISE EXCEPTION 'Immutable prediction record in % cannot be modified or deleted', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_predictions_immutable ON predictions;
CREATE TRIGGER trg_predictions_immutable
  BEFORE UPDATE OR DELETE ON predictions
  FOR EACH ROW EXECUTE FUNCTION prevent_immutable_mutation();

DROP TRIGGER IF EXISTS trg_forecast_price_points_immutable ON forecast_price_points;
CREATE TRIGGER trg_forecast_price_points_immutable
  BEFORE UPDATE OR DELETE ON forecast_price_points
  FOR EACH ROW EXECUTE FUNCTION prevent_immutable_mutation();

DROP TRIGGER IF EXISTS trg_forecast_technical_indicators_immutable ON forecast_technical_indicators;
CREATE TRIGGER trg_forecast_technical_indicators_immutable
  BEFORE UPDATE OR DELETE ON forecast_technical_indicators
  FOR EACH ROW EXECUTE FUNCTION prevent_immutable_mutation();
```

## 3. Failure Notification & Delivery Reliability
- Every run records an `automation_runs` entry with unique `idempotency_key`
  (`{job_type}:{YYYY-MM-DD}`).
- On exception, `complete_run(status="failed", error_message=...)` logs the
  failure and emits a structured JSON alert payload suitable for piping to
  email/Slack/Discord/Telegram webhooks via CI or Antigravity notification.
- `cli.py gate --check-freshness` checks output age against SLAs (`30h` daily,
  `192h` weekly, `840h` monthly).
- `cli.py verify-remote` executes an authentic two-session isolated CPU-only
  persistence test confirming Session 2 reads back Session 1's exact immutable
  prediction ID and SHA-256 chart hashes.
