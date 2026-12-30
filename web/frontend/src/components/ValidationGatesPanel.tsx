import { useEffect, useState } from "react";
import { api, fmtPct } from "../api";
import type { BacktestValidationPayload } from "../types";

interface Props {
  ticker: string;
  autoLoad?: boolean;
  allowTickerPicker?: boolean;
}

const QUICK_TICKERS = ["INTC", "AAPL", "NVDA", "MSFT", "SPY"];

function gateColor(status: string): string {
  if (status === "PASS") return "var(--positive)";
  if (status === "WARN") return "var(--warning)";
  return "var(--negative)";
}

export function ValidationGatesPanel({
  ticker: initialTicker,
  autoLoad = false,
  allowTickerPicker = false,
}: Props) {
  const [ticker, setTicker] = useState(initialTicker.toUpperCase());
  const [inputVal, setInputVal] = useState(initialTicker.toUpperCase());
  const [years, setYears] = useState(5);
  const [data, setData] = useState<BacktestValidationPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setTicker(initialTicker.toUpperCase());
    setInputVal(initialTicker.toUpperCase());
    if (!allowTickerPicker) {
      setData(null);
      setError(null);
    }
  }, [initialTicker, allowTickerPicker]);

  async function runValidation(targetTicker: string, yrs: number) {
    const clean = targetTicker.trim().toUpperCase();
    if (!clean) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.backtestValidate(clean, yrs);
      setData(res);
    } catch (e) {
      setError(String(e).replace(/^(Error:\s*)+/i, ""));
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (autoLoad) {
      runValidation(ticker, years);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoLoad, ticker, years]);

  const vg = data?.validation_gates;
  const stab = vg?.parameter_stability;
  const nb = vg?.null_benchmark;

  return (
    <section className="ws-section" aria-label="5-Gate Pre-Live Validation">
      <div className="ws-section-head" style={{ flexWrap: "wrap", gap: 10 }}>
        <div>
          <h2 className="ws-section-title">5-Gate Pre-Live Backtest Validator</h2>
          <div className="az-meta">
            Raw OHLC execution · full cost accounting · Deflated Sharpe (DSR) · parameter neighborhood sweep · 200-run randomized-entry null test.
          </div>
        </div>
        <div className="toolbar" style={{ gap: 6, flexWrap: "wrap" }}>
          {allowTickerPicker && (
            <>
              <form
                style={{ display: "inline-flex", gap: 4 }}
                onSubmit={(e) => {
                  e.preventDefault();
                  setTicker(inputVal.trim().toUpperCase());
                }}
              >
                <input
                  className="input mono"
                  value={inputVal}
                  onChange={(e) => setInputVal(e.target.value.toUpperCase())}
                  placeholder="Ticker"
                  aria-label="Validation ticker"
                  style={{ width: 84, padding: "4px 8px", fontSize: 12 }}
                />
              </form>
              {QUICK_TICKERS.map((tk) => (
                <button
                  key={tk}
                  type="button"
                  className="btn-chip mono"
                  aria-pressed={ticker === tk}
                  onClick={() => {
                    setInputVal(tk);
                    setTicker(tk);
                  }}
                >
                  {tk}
                </button>
              ))}
            </>
          )}
          <select
            className="select"
            value={years}
            aria-label="Backtest years"
            onChange={(e) => setYears(Number(e.target.value) || 5)}
            style={{ width: 82, fontSize: 12 }}
          >
            <option value={3}>3Y</option>
            <option value={5}>5Y</option>
            <option value={10}>10Y</option>
          </select>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={loading}
            onClick={() => runValidation(ticker, years)}
          >
            {loading ? "Validating…" : data ? "Re-run Gates" : "Run 5-Gate Validation"}
          </button>
        </div>
      </div>

      {error && (
        <div className="banner banner-warning" style={{ marginTop: 8 }}>
          {error}
        </div>
      )}

      {data?.error && (
        <div className="banner banner-warning" style={{ marginTop: 8 }}>
          {data.error}
        </div>
      )}

      {!data && !loading && !error && (
        <div className="az-meta" style={{ marginTop: 8 }}>
          Click <strong>Run 5-Gate Validation</strong> to test {ticker} ({years}Y raw OHLC) against institutional overfitting safeguards. Results are never inflated.
        </div>
      )}

      {vg && (
        <div style={{ display: "flex", flexDirection: "column", gap: 18, marginTop: 12 }}>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 10,
              padding: "10px 14px",
              borderRadius: 6,
              border: "1px solid var(--divider)",
              background: "var(--bg-elevated)",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <strong
                style={{
                  fontSize: 12.5,
                  color: vg.passed_count === 5 ? "var(--positive)" : "var(--warning)",
                }}
              >
                {vg.overall_verdict}
              </strong>
              <span className="az-meta tabular">
                {vg.passed_count}/{vg.total_gates} gates passed · {data.ticker} ({data.sample_period})
              </span>
            </div>
            <div className="az-meta tabular">
              {data.total_trades} trades · Return {fmtPct(data.total_return_pct, true)} · Win {data.win_rate_pct}% · PF {data.profit_factor} · Max DD {fmtPct(data.max_drawdown_pct)}
            </div>
          </div>

          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Gate</th>
                  <th>Status</th>
                  <th>Metric</th>
                  <th>Assessment</th>
                </tr>
              </thead>
              <tbody>
                {vg.gates.map((g) => (
                  <tr key={g.id}>
                    <td style={{ fontWeight: 500, whiteSpace: "nowrap" }}>{g.name}</td>
                    <td style={{ fontWeight: 600, color: gateColor(g.status), whiteSpace: "nowrap" }}>
                      {g.status}
                    </td>
                    <td className="tabular" style={{ whiteSpace: "nowrap" }}>{g.metric}</td>
                    <td className="secondary">{g.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid-2" style={{ gap: 20 }}>
            {stab && stab.neighbors.length > 0 && (
              <div>
                <h3 style={{ fontSize: 13.5, fontWeight: 600, marginBottom: 6 }}>
                  Parameter Neighborhood Sweep (±1 / ±10% EMA)
                </h3>
                <div className="table-wrapper">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>EMA Pair</th>
                        <th className="num">Trades</th>
                        <th className="num">Win %</th>
                        <th className="num">PF</th>
                        <th className="num">Net Ret</th>
                      </tr>
                    </thead>
                    <tbody>
                      {stab.neighbors.map((n) => (
                        <tr key={`${n.ema_fast}-${n.ema_slow}`}>
                          <td className="mono">
                            {n.ema_fast} / {n.ema_slow}
                            {n.is_base ? " (base)" : ""}
                          </td>
                          <td className="num">{n.n_trades}</td>
                          <td className="num">{n.win_rate_pct}%</td>
                          <td className="num">{n.profit_factor}</td>
                          <td className={`num ${n.total_return_pct > 0 ? "pos" : "neg"}`}>
                            {fmtPct(n.total_return_pct, true)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {nb && (
              <div>
                <h3 style={{ fontSize: 13.5, fontWeight: 600, marginBottom: 6 }}>
                  {nb.n_simulations}-Run Randomized-Entry Null Benchmark
                </h3>
                <div className="table-wrapper">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Benchmark</th>
                        <th className="num">Return</th>
                        <th>Note</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td style={{ fontWeight: 500 }}>Strategy (net of costs)</td>
                        <td className={`num ${nb.strategy_return_pct >= 0 ? "pos" : "neg"}`}>
                          {fmtPct(nb.strategy_return_pct, true)}
                        </td>
                        <td className="secondary">{nb.percentile_rank.toFixed(1)}th pctile (p={nb.p_value.toFixed(3)})</td>
                      </tr>
                      <tr>
                        <td>Random-Entry Median</td>
                        <td className="num">{fmtPct(nb.random_median_return_pct, true)}</td>
                        <td className="secondary">Identical stop/target/cost rules</td>
                      </tr>
                      <tr>
                        <td>Random-Entry 95th Pctile</td>
                        <td className="num">{fmtPct(nb.random_p95_return_pct, true)}</td>
                        <td className="secondary">{nb.beats_random_p95 ? "Cleared" : "Not cleared"}</td>
                      </tr>
                      <tr>
                        <td>Buy &amp; Hold ({data.ticker})</td>
                        <td className={`num ${nb.buy_and_hold_return_pct >= 0 ? "pos" : "neg"}`}>
                          {fmtPct(nb.buy_and_hold_return_pct, true)}
                        </td>
                        <td className="secondary">Sharpe {nb.buy_and_hold_sharpe.toFixed(2)}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
