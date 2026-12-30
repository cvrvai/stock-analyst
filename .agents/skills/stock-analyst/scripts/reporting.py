"""Report renderer supporting Markdown, styled HTML, and optional PDF via ReportLab."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import markdown as md_lib
from jinja2 import Environment, FileSystemLoader, select_autoescape
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from common import REPORTS_DIR, TEMPLATES_DIR, ensure_runtime_dirs, get_logger
from storage import PredictionRepository

logger = get_logger("stock_analyst.reporting")


def _get_jinja_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(enabled_extensions=("html",)),
        trim_blocks=True,
        lstrip_blocks=True,
    )


def _md_to_html(md_text: str, title: str) -> str:
    body = md_lib.markdown(md_text, extensions=["tables", "fenced_code"])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; max-width: 1120px; margin: 2rem auto; padding: 0 1.25rem; color: #0f172a; line-height: 1.5; background: #fff; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; font-size: 0.88rem; display: block; overflow-x: auto; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 0.45rem 0.6rem; text-align: left; white-space: nowrap; }}
  th {{ background: #f1f5f9; font-weight: 600; }}
  blockquote {{ border-left: 4px solid #2563eb; background: #eff6ff; padding: 0.6rem 1rem; margin: 1rem 0; }}
  code {{ background: #f1f5f9; padding: 0.1rem 0.3rem; border-radius: 4px; font-size: 0.85em; }}
  img {{ max-width: 100%; height: auto; border: 1px solid #e2e8f0; border-radius: 8px; margin: 0.75rem 0; }}
  h1, h2, h3 {{ color: #0f172a; }}
  hr {{ border: 0; border-top: 1px solid #e2e8f0; margin: 2rem 0; }}
</style>
</head>
<body>
{body}
</body>
</html>"""


def _export_pdf(md_text: str, pdf_path: Path, title: str) -> str | None:
    try:
        doc = SimpleDocTemplate(str(pdf_path), pagesize=LETTER, title=title)
        styles = getSampleStyleSheet()
        story = []
        for raw_line in md_text.splitlines():
            line = raw_line.strip()
            if not line:
                story.append(Spacer(1, 6))
                continue
            safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if line.startswith("# "):
                story.append(Paragraph(f"<b>{safe[2:]}</b>", styles["Title"]))
            elif line.startswith("## "):
                story.append(Paragraph(f"<b>{safe[3:]}</b>", styles["Heading2"]))
            elif line.startswith("### "):
                story.append(Paragraph(f"<b>{safe[4:]}</b>", styles["Heading3"]))
            elif line.startswith("!["):
                story.append(Paragraph(f"<i>[Embedded Chart Image: see HTML/MD report]</i>", styles["Italic"]))
            else:
                story.append(Paragraph(safe[:500], styles["BodyText"]))
        doc.build(story)
        return str(pdf_path)
    except Exception as exc:
        logger.warning("PDF export skipped (%s): %s", pdf_path.name, exc)
        return None


def _render_and_save(
    template_name: str,
    context: dict[str, Any],
    subdir: str,
    filename_stem: str,
    title: str,
    report_type: str,
    report_date: date,
    repo: PredictionRepository | None = None,
    run_id: str | None = None,
    export_pdf: bool = True,
) -> dict[str, str | None]:
    ensure_runtime_dirs()
    env = _get_jinja_env()
    md_text = env.get_template(template_name).render(**context)
    out_dir = REPORTS_DIR / subdir
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / f"{filename_stem}.md"
    html_path = out_dir / f"{filename_stem}.html"
    md_path.write_text(md_text, encoding="utf-8")
    html_path.write_text(_md_to_html(md_text, title), encoding="utf-8")
    pdf_path_str = _export_pdf(md_text, out_dir / f"{filename_stem}.pdf", title) if export_pdf else None

    if repo is not None:
        repo.record_report(
            report_type=report_type,
            report_date=report_date,
            title=title,
            run_id=run_id,
            markdown_path=str(md_path),
            html_path=str(html_path),
            pdf_path=pdf_path_str,
        )
    return {"markdown_path": str(md_path), "html_path": str(html_path), "pdf_path": pdf_path_str}


def render_daily_report(context: dict[str, Any], report_date: date, repo: PredictionRepository | None = None, run_id: str | None = None) -> dict[str, str | None]:
    return _render_and_save(
        "daily_report.md.j2", context, "daily",
        f"{report_date.isoformat()}_daily_report",
        f"Daily Stock Analyst Report — {report_date.isoformat()}",
        "daily", report_date, repo=repo, run_id=run_id, export_pdf=True,
    )


def render_weekly_report(context: dict[str, Any], report_date: date, repo: PredictionRepository | None = None, run_id: str | None = None) -> dict[str, str | None]:
    return _render_and_save(
        "weekly_report.md.j2", context, "weekly",
        f"{report_date.isoformat()}_weekly_report",
        f"Weekly Market Outlook — {report_date.isoformat()}",
        "weekly", report_date, repo=repo, run_id=run_id, export_pdf=True,
    )


def render_monthly_report(context: dict[str, Any], report_date: date, repo: PredictionRepository | None = None, run_id: str | None = None) -> dict[str, str | None]:
    return _render_and_save(
        "monthly_report.md.j2", context, "monthly",
        f"{report_date.isoformat()}_monthly_report",
        f"Monthly Model Evaluation — {report_date.isoformat()}",
        "monthly", report_date, repo=repo, run_id=run_id, export_pdf=True,
    )


def render_stock_report(context: dict[str, Any], ticker: str, report_date: date, repo: PredictionRepository | None = None, run_id: str | None = None) -> dict[str, str | None]:
    return _render_and_save(
        "stock_report.md.j2", context, "stocks",
        f"{report_date.isoformat()}_{ticker.upper()}_report",
        f"Stock Analysis — {ticker.upper()} ({report_date.isoformat()})",
        "stock", report_date, repo=repo, run_id=run_id, export_pdf=False,
    )
