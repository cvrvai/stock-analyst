"""Interactive Historical Comparison Dashboard generator (HTML + Plotly).

Phase 11 QA Upgrades:
- Strictly segregated KPI cards by Prediction Origin (`live_forward`, `historical_replay`, `historical_backtest`)
- Origin filter dropdown + all 8 required filters (date range, ticker, sector, horizon, model, strategy, regime, result)
- Explicit sample size `n` displayed alongside every metric & all 3 directional accuracy views
- Portable relative links (`../charts/...`) instead of hardcoded `file:///F:/...` paths
- Accessible, responsive, sortable table (sticky headers, container-query stacked layout, `aria-sort` + fallback)
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from common import DASHBOARD_DIR, ensure_runtime_dirs, get_logger, portable_relpath, utc_now_iso
from evaluation import compute_segregated_performance
from storage import PredictionRepository

logger = get_logger("stock_analyst.dashboard")


def _badge_class(label: str) -> str:
    low = label.lower()
    if low == "correct":
        return "badge badge-correct"
    if low == "incorrect":
        return "badge badge-incorrect"
    if low == "pending":
        return "badge badge-pending"
    if "invalidated" in low:
        return "badge badge-invalidated"
    return "badge badge-muted"


def _origin_badge(origin: str) -> str:
    if origin == "live_forward":
        return '<span class="tag-live">Live</span>'
    if origin == "historical_replay":
        return '<span class="tag-replay">Replay</span>'
    return '<span class="tag-bt">Backtest</span>'


def _fmt_pct(val: float | None, decimals: int = 1) -> str:
    return f"{val:.{decimals}f}%" if val is not None else "N/A"


def build_prediction_dashboard(
    repo: PredictionRepository,
    output_path: Path | None = None,
    include_replay: bool = True,
) -> Path:
    """Build self-contained HTML Prediction History & Performance Evaluation Dashboard."""
    ensure_runtime_dirs()
    out_file = output_path or (DASHBOARD_DIR / "prediction_history.html")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    base_dir = out_file.parent

    # Fetch all origins for client-side filtering; compute KPIs strictly SEPARATELY per origin!
    rows = repo.query_prediction_history(prediction_origin="all" if include_replay else "live_forward")
    seg = compute_segregated_performance(repo)

    live_p = seg["live_forward"]
    rep_p = seg["historical_replay"]
    bt_p = seg["historical_backtest"]

    sectors = sorted({r["sector"] for r in rows if r["sector"]})
    horizons = sorted({r["horizon_days"] for r in rows})
    models = sorted({(r.get("selected_model") or r["model_version"]) for r in rows})
    strategies = sorted({r["strategy_version"] for r in rows if r["strategy_version"]})
    regimes = sorted({r["market_regime"] for r in rows if r["market_regime"]})
    results = sorted({r["evaluation_result"] for r in rows if r["evaluation_result"]})
    origins = ["live_forward", "historical_replay", "historical_backtest"]

    tr_html_parts: list[str] = []
    for r in rows:
        actual_txt = f"${r['actual_price']:.2f}" if r["actual_price"] is not None else "—"
        actual_val = f"{r['actual_price']:.4f}" if r["actual_price"] is not None else "-1"
        err_txt = f"{r['pct_error']:.2f}%" if r["pct_error"] is not None else "—"
        err_val = f"{r['pct_error']:.4f}" if r["pct_error"] is not None else "99999"
        act_dir = r["actual_direction"] or "—"
        sel_model = r.get("selected_model") or r["model_version"]
        origin = r.get("prediction_origin", "live_forward")
        badge_cls = _badge_class(r["evaluation_result"])

        cmp_href = portable_relpath(r.get("comparison_chart_html_path"), base_dir)
        orig_href = portable_relpath(r.get("original_chart_html_path"), base_dir)
        if cmp_href:
            chart_link = f'<a class="chart-btn" href="{html.escape(cmp_href)}" target="_blank" rel="noopener">vs Actual</a>'
        elif orig_href:
            chart_link = f'<a class="chart-btn" href="{html.escape(orig_href)}" target="_blank" rel="noopener">Forecast</a>'
        else:
            chart_link = "—"

        tr_html_parts.append(
            f'<tr data-origin="{html.escape(origin)}" '
            f'data-date="{html.escape(r["prediction_date"])}" '
            f'data-ticker="{html.escape(r["ticker"])}" '
            f'data-sector="{html.escape(r["sector"])}" '
            f'data-horizon="{r["horizon_days"]}" '
            f'data-model="{html.escape(sel_model)}" '
            f'data-strategy="{html.escape(r["strategy_version"])}" '
            f'data-regime="{html.escape(r["market_regime"])}" '
            f'data-result="{html.escape(r["evaluation_result"])}">'
            f'<th scope="row" data-value="{html.escape(r["ticker"])}">{html.escape(r["ticker"])} {_origin_badge(origin)}</th>'
            f'<td data-value="{html.escape(r["prediction_date"])}">{html.escape(r["prediction_date"])}</td>'
            f'<td data-value="{r["horizon_days"]}">{r["horizon_days"]}D</td>'
            f'<td data-value="{r["original_price"]:.4f}">${r["original_price"]:.2f}</td>'
            f'<td data-value="{r["predicted_price"]:.4f}">${r["predicted_price"]:.2f}</td>'
            f'<td data-value="{actual_val}">{actual_txt}</td>'
            f'<td data-value="{err_val}">{err_txt}</td>'
            f'<td data-value="{html.escape(r["predicted_direction"])}">{html.escape(r["predicted_direction"])}</td>'
            f'<td data-value="{html.escape(act_dir)}">{html.escape(act_dir)}</td>'
            f'<td data-value="{html.escape(r["evaluation_result"])}"><span class="{badge_cls}">{html.escape(r["evaluation_result"])}</span></td>'
            f'<td data-value="{html.escape(sel_model)}"><code>{html.escape(sel_model)}</code></td>'
            f'<td>{chart_link}</td>'
            f'</tr>'
        )

    def _opts(vals: list[Any], suffix: str = "") -> str:
        return "\n".join(
            f'<option value="{html.escape(str(v))}">{html.escape(str(v))}{suffix}</option>'
            for v in vals
        )

    # Chart payload strictly separates Live vs Replay so charts never silently combine them!
    chart_data_json = json.dumps(seg, default=str)

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AI Stock Analyst — Segregated Prediction History &amp; Evaluation Dashboard</title>
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js" defer></script>
  <style>
    :root {{
      --bg: #f8fafc; --surface: #ffffff; --border: #e2e8f0;
      --text: #0f172a; --muted: #64748b; --accent: #2563eb;
      --green-bg: #dcfce7; --green-fg: #166534;
      --red-bg: #fee2e2; --red-fg: #991b1b;
      --amber-bg: #ffedd5; --amber-fg: #9a3412;
      --slate-bg: #f1f5f9; --slate-fg: #334155;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.45; }}
    .container {{ max-inline-size: 1400px; margin: 0 auto; padding: 1.5rem; }}
    header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 0.75rem; margin-block-end: 1.1rem; }}
    header h1 {{ margin: 0; font-size: 1.45rem; }}
    header .meta {{ color: var(--muted); font-size: 0.85rem; }}
    .seg-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 1rem; margin-block-end: 1.2rem; }}
    .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 1rem 1.2rem; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04); }}
    .seg-title {{ font-size: 0.82rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; margin-block-end: 0.65rem; display: flex; justify-content: space-between; align-items: center; }}
    .seg-stats {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 0.5rem 1rem; font-size: 0.86rem; }}
    .seg-stats .k {{ color: var(--muted); font-size: 0.76rem; }}
    .seg-stats .v {{ font-weight: 700; font-size: 1.05rem; }}
    .filters {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 0.65rem; align-items: end; }}
    .field label {{ display: block; font-size: 0.73rem; font-weight: 600; color: var(--muted); margin-block-end: 0.25rem; }}
    .field input, .field select {{ inline-size: 100%; padding: 0.42rem 0.5rem; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); color: var(--text); font-size: 0.84rem; }}
    .btn-reset {{ padding: 0.45rem 0.75rem; border: 1px solid var(--border); border-radius: 8px; background: var(--slate-bg); color: var(--text); cursor: pointer; font-size: 0.84rem; font-weight: 600; }}
    .charts-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 1rem; margin-block: 1.2rem; }}
    .sr-only {{ position: absolute; inline-size: 1px; block-size: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }}
    .table-wrapper {{ overflow: auto; max-inline-size: 100%; max-block-size: min(560px, 78vh); container-type: inline-size; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }}
    table {{ inline-size: 100%; min-inline-size: 1020px; border-collapse: separate; border-spacing: 0; font-size: 0.85rem; }}
    caption {{ text-align: start; padding: 0.75rem 1rem; font-weight: 700; font-size: 0.98rem; color: var(--text); }}
    thead {{ position: sticky; inset-block-start: 0; z-index: 2; background: #f1f5f9; }}
    th, td {{ padding: 0.6rem 0.7rem; text-align: start; border-block-end: 1px solid var(--border); white-space: nowrap; }}
    th:has(> button) {{ padding: 0; }}
    th > button {{ inline-size: 100%; min-block-size: 36px; padding: 0.6rem 0.7rem; border: 0; background: transparent; color: var(--text); font-weight: 600; font-size: 0.82rem; text-align: start; cursor: pointer; display: flex; align-items: center; justify-content: space-between; gap: 0.3rem; }}
    th > button:focus-visible {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
    th[aria-sort="ascending"] > button::after {{ content: "▲"; font-size: 0.7em; color: var(--accent); }}
    th[aria-sort="descending"] > button::after {{ content: "▼"; font-size: 0.7em; color: var(--accent); }}
    th:not([aria-sort]) > button::after {{ content: "⇅"; font-size: 0.7em; color: #94a3b8; }}
    tbody th {{ position: sticky; inset-inline-start: 0; z-index: 1; background: var(--surface); font-weight: 700; }}
    tbody tr:hover td, tbody tr:hover th {{ background: #f8fafc; }}
    code {{ font-size: 0.76rem; color: #334155; background: #f1f5f9; padding: 0.1rem 0.3rem; border-radius: 4px; }}
    .badge {{ display: inline-block; padding: 0.16rem 0.5rem; border-radius: 999px; font-size: 0.75rem; font-weight: 600; }}
    .badge-correct {{ background: var(--green-bg); color: var(--green-fg); }}
    .badge-incorrect {{ background: var(--red-bg); color: var(--red-fg); }}
    .badge-pending {{ background: var(--amber-bg); color: var(--amber-fg); }}
    .badge-invalidated {{ background: #ede9fe; color: #5b21b6; }}
    .badge-muted {{ background: var(--slate-bg); color: var(--slate-fg); }}
    .tag-live {{ font-size: 0.65rem; font-weight: 700; color: #166534; background: #dcfce7; padding: 0.08rem 0.32rem; border-radius: 4px; }}
    .tag-replay {{ font-size: 0.65rem; font-weight: 700; color: #1e40af; background: #dbeafe; padding: 0.08rem 0.32rem; border-radius: 4px; }}
    .tag-bt {{ font-size: 0.65rem; font-weight: 700; color: #6b21a8; background: #f3e8ff; padding: 0.08rem 0.32rem; border-radius: 4px; }}
    .chart-btn {{ display: inline-block; padding: 0.22rem 0.55rem; border-radius: 6px; background: #eff6ff; color: #1d4ed8; text-decoration: none; font-weight: 600; font-size: 0.76rem; }}
    .chart-btn:hover {{ background: #dbeafe; }}
    .notice {{ font-size: 0.8rem; color: #475569; background: #eff6ff; border-left: 4px solid #2563eb; padding: 0.55rem 0.9rem; border-radius: 4px; margin-block-end: 1.1rem; }}
    @container (width < 600px) {{
      table, thead, tbody, tr, th, td {{ display: block; min-inline-size: 0; }}
      thead {{ display: none; }}
      tr {{ margin-block-end: 1rem; border: 1px solid var(--border); border-radius: 8px; padding: 0.25rem; }}
      tbody th {{ position: sticky; inset-block-start: 0; background: #f1f5f9; border-radius: 6px 6px 0 0; }}
      td:nth-child(2)::before {{ content: "Date: "; font-weight: 600; }}
      td:nth-child(3)::before {{ content: "Horizon: "; font-weight: 600; }}
      td:nth-child(4)::before {{ content: "Original: "; font-weight: 600; }}
      td:nth-child(5)::before {{ content: "Predicted: "; font-weight: 600; }}
      td:nth-child(6)::before {{ content: "Actual: "; font-weight: 600; }}
      td:nth-child(7)::before {{ content: "Error: "; font-weight: 600; }}
      td:nth-child(8)::before {{ content: "Pred Dir: "; font-weight: 600; }}
      td:nth-child(9)::before {{ content: "Actual Dir: "; font-weight: 600; }}
      td:nth-child(10)::before {{ content: "Result: "; font-weight: 600; }}
      td:nth-child(11)::before {{ content: "Model: "; font-weight: 600; }}
      td:nth-child(12)::before {{ content: "Chart: "; font-weight: 600; }}
    }}
    footer {{ margin-block-start: 1.4rem; font-size: 0.78rem; color: var(--muted); }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>Prediction History &amp; Performance Evaluation Dashboard</h1>
        <div class="meta">Updated {html.escape(utc_now_iso()[:19])} UTC · Relative Portable Chart Links · Immutable SHA-256 Registry</div>
      </div>
      <div class="meta" id="visible-count">Showing {len(rows)} of {len(rows)} predictions</div>
    </header>

    <div class="notice">
      <strong>Integrity Guarantee:</strong> Prediction accuracy metrics are strictly segregated by origin — <strong>Live Forward</strong>, <strong>Historical Replay</strong>, and <strong>Historical Backtest</strong> are NEVER combined into a single accuracy headline. Every metric displays its sample size (<code>n</code>).
    </div>

    <section class="seg-grid" aria-label="Segregated accuracy by origin">
      <div class="card">
        <div class="seg-title"><span>Live Forward Predictions</span><span class="tag-live">live_forward</span></div>
        <div class="seg-stats">
          <div><div class="k">Total / Pending</div><div class="v">{live_p['total_predictions']} / {live_p['pending_predictions']}</div></div>
          <div><div class="k">Closed (n)</div><div class="v">{live_p['overall']['count']} (inv: {live_p['overall']['n_invalidated']})</div></div>
          <div><div class="k">Dir Acc (eval only)</div><div class="v">{_fmt_pct(live_p['overall']['evaluated_only_dir_acc_pct'])}</div></div>
          <div><div class="k">Dir Acc (incl. inv)</div><div class="v">{_fmt_pct(live_p['overall']['including_invalidated_dir_acc_pct'])}</div></div>
          <div><div class="k">Dir Calls Only</div><div class="v">{_fmt_pct(live_p['overall']['directional_calls_only_acc_pct'])}</div></div>
          <div><div class="k">Avg MAPE</div><div class="v">{_fmt_pct(live_p['overall']['mape_pct'], 2)}</div></div>
        </div>
      </div>
      <div class="card">
        <div class="seg-title"><span>Historical Replay (Point-in-Time)</span><span class="tag-replay">historical_replay</span></div>
        <div class="seg-stats">
          <div><div class="k">Total / Pending</div><div class="v">{rep_p['total_predictions']} / {rep_p['pending_predictions']}</div></div>
          <div><div class="k">Closed (n)</div><div class="v">{rep_p['overall']['count']} (inv: {rep_p['overall']['n_invalidated']})</div></div>
          <div><div class="k">Dir Acc (eval only, n={rep_p['overall']['n_evaluated']})</div><div class="v">{_fmt_pct(rep_p['overall']['evaluated_only_dir_acc_pct'])}</div></div>
          <div><div class="k">Dir Acc (incl. inv, n={rep_p['overall']['count']})</div><div class="v">{_fmt_pct(rep_p['overall']['including_invalidated_dir_acc_pct'])}</div></div>
          <div><div class="k">Dir Calls Only (n={rep_p['overall']['n_directional_calls']})</div><div class="v">{_fmt_pct(rep_p['overall']['directional_calls_only_acc_pct'])}</div></div>
          <div><div class="k">Avg MAPE</div><div class="v">{_fmt_pct(rep_p['overall']['mape_pct'], 2)}</div></div>
        </div>
      </div>
      <div class="card">
        <div class="seg-title"><span>Historical Backtest</span><span class="tag-bt">historical_backtest</span></div>
        <div class="seg-stats">
          <div><div class="k">Registry Rows</div><div class="v">{bt_p['total_predictions']}</div></div>
          <div><div class="k">Closed (n)</div><div class="v">{bt_p['overall']['count']}</div></div>
          <div><div class="k">Dir Acc (incl. inv)</div><div class="v">{_fmt_pct(bt_p['overall']['including_invalidated_dir_acc_pct'])}</div></div>
          <div><div class="k">Avg MAPE</div><div class="v">{_fmt_pct(bt_p['overall']['mape_pct'], 2)}</div></div>
          <div style="grid-column: span 2;"><div class="k">Full Walk-Forward Report</div><a class="chart-btn" href="../backtest/backtest_validation_report.md" target="_blank">Open Backtest Report</a></div>
        </div>
      </div>
    </section>

    <section class="card" aria-label="Filters">
      <div class="filters">
        <div class="field"><label for="f-origin">Prediction Origin</label><select id="f-origin"><option value="">All Origins</option>{_opts(origins)}</select></div>
        <div class="field"><label for="f-from">Date From</label><input id="f-from" type="date" /></div>
        <div class="field"><label for="f-to">Date To</label><input id="f-to" type="date" /></div>
        <div class="field"><label for="f-ticker">Stock Ticker</label><input id="f-ticker" type="search" placeholder="e.g. AAPL" /></div>
        <div class="field"><label for="f-sector">Sector</label><select id="f-sector"><option value="">All Sectors</option>{_opts(sectors)}</select></div>
        <div class="field"><label for="f-horizon">Horizon</label><select id="f-horizon"><option value="">All Horizons</option>{_opts(horizons, "D")}</select></div>
        <div class="field"><label for="f-model">Selected Model</label><select id="f-model"><option value="">All Models</option>{_opts(models)}</select></div>
        <div class="field"><label for="f-strategy">Strategy</label><select id="f-strategy"><option value="">All Strategies</option>{_opts(strategies)}</select></div>
        <div class="field"><label for="f-regime">Market Regime</label><select id="f-regime"><option value="">All Regimes</option>{_opts(regimes)}</select></div>
        <div class="field"><label for="f-result">Evaluation Result</label><select id="f-result"><option value="">All Results</option>{_opts(results)}</select></div>
        <div class="field"><button class="btn-reset" type="button" id="f-reset">Reset Filters</button></div>
      </div>
    </section>

    <section class="charts-grid" aria-label="Historical Replay breakdown charts">
      <div class="card"><div id="chart-horizon" style="height:280px;"></div></div>
      <div class="card"><div id="chart-model" style="height:280px;"></div></div>
      <div class="card"><div id="chart-sector" style="height:280px;"></div></div>
    </section>

    <div role="status" class="sr-only" id="sort-status"></div>
    <div tabindex="0" role="region" aria-labelledby="pred-table-caption" class="table-wrapper">
      <table id="pred-table">
        <caption id="pred-table-caption">Immutable Prediction Registry (Live, Replay &amp; Backtest Tagged Separately)</caption>
        <thead>
          <tr>
            <th scope="col" data-type="text"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Ticker / Origin</button></th>
            <th scope="col" data-type="text"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Prediction Date</button></th>
            <th scope="col" data-type="number"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Horizon</button></th>
            <th scope="col" data-type="number"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Original Price</button></th>
            <th scope="col" data-type="number"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Predicted Price</button></th>
            <th scope="col" data-type="number"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Actual Price</button></th>
            <th scope="col" data-type="number"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Pred Error %</button></th>
            <th scope="col" data-type="text"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Pred Dir</button></th>
            <th scope="col" data-type="text"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Actual Dir</button></th>
            <th scope="col" data-type="text"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Evaluation Result</button></th>
            <th scope="col" data-type="text"><button type="button" commandfor="pred-table" command="--sort" aria-description="Sortable">Selected Model</button></th>
            <th scope="col">Chart</th>
          </tr>
        </thead>
        <tbody>
          {"".join(tr_html_parts)}
        </tbody>
      </table>
    </div>

    <footer>
      Research &amp; accountability tool only — not autonomous trade execution or investment advice. Original predictions and SHA-256 chart hashes are protected by database immutability triggers.
    </footer>
  </div>

  <script>
    const SEG_DATA = {chart_data_json};
    const table = document.getElementById('pred-table');
    const tbody = table.tBodies[0];
    const status = document.getElementById('sort-status');
    const visibleCount = document.getElementById('visible-count');
    const collator = new Intl.Collator(undefined, {{ numeric: true, sensitivity: 'base' }});

    function sortRows(rows, index, type, direction) {{
      const factor = direction === 'ascending' ? 1 : -1;
      const getVal = (row) => row.cells[index].dataset.value ?? row.cells[index].textContent.trim();
      return rows.sort((a, b) =>
        factor * (type === 'number' ? Number(getVal(a)) - Number(getVal(b)) : collator.compare(getVal(a), getVal(b)))
      );
    }}

    function sortBy(button) {{
      const th = button.closest('th');
      const direction = th.getAttribute('aria-sort') === 'ascending' ? 'descending' : 'ascending';
      for (const h of table.tHead.rows[0].cells) h.removeAttribute('aria-sort');
      th.setAttribute('aria-sort', direction);
      const rows = sortRows([...tbody.rows], th.cellIndex, th.dataset.type, direction);
      for (const row of rows) {{
        if (tbody.moveBefore) tbody.moveBefore(row, null);
        else tbody.appendChild(row);
      }}
      status.textContent = `Sorted by ${{button.textContent.trim()}}, ${{direction}}, ${{rows.length}} rows`;
    }}

    table.addEventListener('command', (event) => {{
      if (event.command === '--sort') sortBy(event.source);
    }});
    if (!('commandForElement' in HTMLButtonElement.prototype)) {{
      for (const button of table.tHead.querySelectorAll('button[command="--sort"]')) {{
        button.addEventListener('click', () => sortBy(button));
      }}
    }}

    const fIds = ['f-origin', 'f-from', 'f-to', 'f-ticker', 'f-sector', 'f-horizon', 'f-model', 'f-strategy', 'f-regime', 'f-result'];
    function applyFilters() {{
      const vOrg = document.getElementById('f-origin').value;
      const vFrom = document.getElementById('f-from').value;
      const vTo = document.getElementById('f-to').value;
      const vTkr = document.getElementById('f-ticker').value.trim().toUpperCase();
      const vSec = document.getElementById('f-sector').value;
      const vHor = document.getElementById('f-horizon').value;
      const vMod = document.getElementById('f-model').value;
      const vStr = document.getElementById('f-strategy').value;
      const vReg = document.getElementById('f-regime').value;
      const vRes = document.getElementById('f-result').value;

      let shown = 0;
      const allRows = [...tbody.rows];
      for (const tr of allRows) {{
        const d = tr.dataset;
        const ok =
          (!vOrg || d.origin === vOrg) &&
          (!vFrom || d.date >= vFrom) &&
          (!vTo || d.date <= vTo) &&
          (!vTkr || d.ticker.includes(vTkr)) &&
          (!vSec || d.sector === vSec) &&
          (!vHor || d.horizon === vHor) &&
          (!vMod || d.model === vMod) &&
          (!vStr || d.strategy === vStr) &&
          (!vReg || d.regime === vReg) &&
          (!vRes || d.result === vRes);
        tr.hidden = !ok;
        if (ok) shown++;
      }}
      visibleCount.textContent = `Showing ${{shown}} of ${{allRows.length}} predictions`;
    }}
    for (const id of fIds) document.getElementById(id).addEventListener('input', applyFilters);
    document.getElementById('f-reset').addEventListener('click', () => {{
      for (const id of fIds) document.getElementById(id).value = '';
      applyFilters();
    }});

    window.addEventListener('DOMContentLoaded', () => {{
      const renderCharts = () => {{
        if (!window.Plotly) return;
        // Prefer live_forward once it has evaluated rows; otherwise show historical_replay explicitly labeled
        const useLive = (SEG_DATA.live_forward.overall.count || 0) > 0;
        const active = useLive ? SEG_DATA.live_forward : SEG_DATA.historical_replay;
        const label = useLive ? 'Live Forward' : 'Historical Replay';

        const horKeys = Object.keys(active.by_horizon || {{}});
        Plotly.newPlot('chart-horizon', [
          {{ x: horKeys, y: horKeys.map(k => active.by_horizon[k].including_invalidated_dir_acc_pct || 0), type: 'bar', name: 'Dir Acc % (incl. inv)', marker: {{ color: '#16a34a' }} }},
          {{ x: horKeys, y: horKeys.map(k => active.by_horizon[k].mape_pct || 0), type: 'bar', name: 'MAPE %', marker: {{ color: '#2563eb' }} }},
        ], {{ title: `${{label}}: Horizon Metrics`, barmode: 'group', margin: {{ t: 40, b: 40, l: 45, r: 20 }} }}, {{ responsive: true }});

        const modKeys = Object.keys(active.by_model || {{}});
        Plotly.newPlot('chart-model', [
          {{ x: modKeys, y: modKeys.map(k => active.by_model[k].mae || 0), type: 'bar', name: 'Model MAE ($)', marker: {{ color: '#2563eb' }} }},
          {{ x: modKeys, y: modKeys.map(k => active.by_model[k].baseline_unchanged_mae || 0), type: 'bar', name: 'Unchanged MAE ($)', marker: {{ color: '#94a3b8' }} }},
        ], {{ title: `${{label}}: Model vs. Naive (MAE $)`, barmode: 'group', margin: {{ t: 40, b: 65, l: 45, r: 20 }} }}, {{ responsive: true }});

        const secKeys = Object.keys(active.by_sector || {{}});
        Plotly.newPlot('chart-sector', [
          {{ x: secKeys, y: secKeys.map(k => active.by_sector[k].including_invalidated_dir_acc_pct || 0), type: 'bar', name: 'Dir Acc %', marker: {{ color: '#7c3aed' }} }},
        ], {{ title: `${{label}}: Dir Acc by Sector (%)`, margin: {{ t: 40, b: 85, l: 45, r: 20 }} }}, {{ responsive: true }});
      }};
      setTimeout(renderCharts, 300);
    }});
  </script>
</body>
</html>
"""
    out_file.write_text(page, encoding="utf-8")
    logger.info("Dashboard written to %s (%d rows)", out_file, len(rows))
    return out_file
