import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api, fmtUsd } from "../api";
import { EmptyState } from "../components/ui/EmptyState";
import { SkeletonLoader } from "../components/ui/SkeletonLoader";
import { StatusIndicator } from "../components/ui/StatusIndicator";
import type { PriceAlert } from "../types";

interface Props {
  onSelectTicker: (ticker: string) => void;
  onAlertsChanged?: (count: number) => void;
  refreshToken?: number;
}

export function AlertsView({ onSelectTicker, onAlertsChanged, refreshToken = 0 }: Props) {
  const [alerts, setAlerts] = useState<PriceAlert[]>([]);
  const [loading, setLoading] = useState(true);
  const [ticker, setTicker] = useState("");
  const [condition, setCondition] = useState("cross_above");
  const [targetPrice, setTargetPrice] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    try {
      const rows = await api.alerts();
      setAlerts(rows);
      onAlertsChanged?.(rows.length);
    } catch (e) {
      setError(String(e).replace(/^Error:\s*/i, ""));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [refreshToken]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const t = ticker.trim().toUpperCase();
    const p = Number(targetPrice);
    if (!t || !Number.isFinite(p) || p <= 0) {
      setError("Enter a valid ticker and target price.");
      return;
    }
    try {
      await api.createAlert({ ticker: t, condition, target_price: p, note });
      setTicker("");
      setTargetPrice("");
      setNote("");
      await load();
    } catch (err) {
      setError(String(err).replace(/^Error:\s*/i, ""));
    }
  }

  async function handleDelete(id: string) {
    await api.deleteAlert(id);
    await load();
  }

  return (
    <div className="page-stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Alerts</h1>
          <p className="page-desc">
            {alerts.length} configured · Stored in local SQLite.
          </p>
        </div>
      </div>

      <form onSubmit={handleCreate} className="toolbar" style={{ gap: 8 }}>
        <input className="input" placeholder="Ticker (e.g. INTC)" value={ticker} onChange={(e) => setTicker(e.target.value)} style={{ width: 140 }} />
        <select className="select" value={condition} onChange={(e) => setCondition(e.target.value)}>
          <option value="cross_above">Cross above</option>
          <option value="cross_below">Cross below</option>
          <option value="above">Above</option>
          <option value="below">Below</option>
        </select>
        <input className="input tabular" type="number" step="0.01" placeholder="Price ($)" value={targetPrice} onChange={(e) => setTargetPrice(e.target.value)} style={{ width: 120 }} />
        <input className="input" placeholder="Note…" value={note} onChange={(e) => setNote(e.target.value)} style={{ flex: "1 1 200px" }} />
        <button type="submit" className="btn btn-primary btn-sm">
          <Plus size={13} aria-hidden="true" /> Add alert
        </button>
      </form>

      {error && <div className="banner banner-warning">{error}</div>}

      {loading ? (
        <SkeletonLoader variant="table" />
      ) : alerts.length === 0 ? (
        <EmptyState
          title="No alerts configured"
          description="Add an alert above or use Create alert on any stock analysis page."
        />
      ) : (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Ticker</th>
                <th>TF</th>
                <th>Condition</th>
                <th>Confirmation</th>
                <th className="num">Target</th>
                <th>Note</th>
                <th>Status</th>
                <th>Created</th>
                <th className="num" />
              </tr>
            </thead>
            <tbody>
              {alerts.map((a) => (
                <tr key={a.alert_id}>
                  <td>
                    <button type="button" className="btn-link" onClick={() => onSelectTicker(a.ticker)}>
                      {a.ticker}
                    </button>
                  </td>
                  <td className="secondary">{a.timeframe || "1D"}</td>
                  <td className="secondary">{a.condition.replace("_", " ")}</td>
                  <td className="secondary">
                    {(a.confirmation_type || "price_cross").replace("_", " ")}
                    {a.min_rvol ? ` (>= ${a.min_rvol}x)` : ""}
                  </td>
                  <td className="num" style={{ fontWeight: 500 }}>{fmtUsd(a.target_price)}</td>
                  <td className="secondary">{a.note || "—"}</td>
                  <td>
                    <StatusIndicator
                      tone={a.status === "triggered" ? "warning" : "positive"}
                      label={a.status}
                    />
                  </td>
                  <td className="tabular muted">{a.created_at.slice(0, 10)}</td>
                  <td className="num">
                    <button
                      type="button"
                      className="btn-icon"
                      title={`Delete alert for ${a.ticker}`}
                      aria-label={`Delete alert for ${a.ticker}`}
                      onClick={() => handleDelete(a.alert_id)}
                    >
                      <Trash2 size={14} aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
