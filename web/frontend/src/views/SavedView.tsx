import { useEffect, useState } from "react";
import { BookmarkPlus, FileText, Save, Trash2 } from "lucide-react";
import { api, fmtUsd } from "../api";
import { EmptyState } from "../components/ui/EmptyState";
import { SkeletonLoader } from "../components/ui/SkeletonLoader";
import { StatusIndicator } from "../components/ui/StatusIndicator";
import type { FormattedReport, SavedSnapshot, SavedStock } from "../types";

interface Props {
  onSelectTicker: (ticker: string) => void;
  onSavedChanged: () => void;
}

function verdictTone(label: string | null | undefined): "positive" | "negative" | "warning" | "neutral" {
  const low = String(label || "").toLowerCase();
  if (low.includes("bullish") && !low.includes("neutral")) return "positive";
  if (low.includes("bearish")) return "negative";
  if (low.includes("neutral") || low.includes("wait")) return "warning";
  return "neutral";
}

export function SavedView({ onSelectTicker, onSavedChanged }: Props) {
  const [stocks, setStocks] = useState<SavedStock[]>([]);
  const [snapshots, setSnapshots] = useState<SavedSnapshot[]>([]);
  const [reports, setReports] = useState<FormattedReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [addInput, setAddInput] = useState("");
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  const [savingNote, setSavingNote] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const res = await api.saved();
      setStocks(res.stocks);
      setSnapshots(res.snapshots);
      setReports(res.reports);
      const drafts: Record<string, string> = {};
      for (const s of res.stocks) drafts[s.ticker] = s.note || "";
      setNoteDrafts(drafts);
    } catch (e) {
      setError(String(e).replace(/^Error:\s*/i, ""));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    const q = addInput.trim();
    if (!q) return;
    try {
      const hits = await api.search(q);
      const match = hits[0];
      const tkr = match ? match.ticker : q.toUpperCase();
      await api.saveStock({ ticker: tkr, company_name: match?.company_name || tkr, sector: match?.sector || "" });
      setAddInput("");
      await load();
      onSavedChanged();
    } catch (err) {
      setError(String(err).replace(/^Error:\s*/i, ""));
    }
  }

  async function handleSaveNote(s: SavedStock) {
    setSavingNote(s.ticker);
    try {
      await api.saveStock({ ticker: s.ticker, company_name: s.company_name, sector: s.sector, note: noteDrafts[s.ticker] || "" });
    } finally {
      setSavingNote(null);
    }
  }

  async function handleRemoveStock(ticker: string) {
    await api.removeSavedStock(ticker);
    await load();
    onSavedChanged();
  }

  async function handleRemoveSnapshot(snapshotId: string) {
    await api.removeSnapshot(snapshotId);
    await load();
  }

  return (
    <div className="page-stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Watchlist</h1>
          <p className="page-desc">Saved stocks, analysis snapshots, and generated reports.</p>
        </div>
        <form onSubmit={handleAdd} className="toolbar" style={{ gap: 6 }}>
          <label htmlFor="add-saved-stock" className="sr-only">Add ticker or company</label>
          <input
            id="add-saved-stock"
            className="input"
            value={addInput}
            onChange={(e) => setAddInput(e.target.value)}
            placeholder="Add ticker or company…"
            style={{ width: 200 }}
          />
          <button type="submit" className="btn btn-primary btn-sm">
            <BookmarkPlus size={13} aria-hidden="true" /> Add
          </button>
        </form>
      </div>

      {error && <div className="banner banner-warning">{error}</div>}

      <section className="ws-section">
        <div className="ws-section-head">
          <h2 className="ws-section-title">Saved stocks ({stocks.length})</h2>
        </div>
        {loading ? (
          <SkeletonLoader variant="table" />
        ) : stocks.length === 0 ? (
          <EmptyState title="No saved stocks yet" description="Save any stock from Analyze or add a ticker above." />
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Ticker</th>
                  <th>Company</th>
                  <th className="num">Price</th>
                  <th>Trend</th>
                  <th>Note</th>
                  <th className="num">Actions</th>
                </tr>
              </thead>
              <tbody>
                {stocks.map((s) => (
                  <tr key={s.ticker}>
                    <td>
                      <button type="button" className="btn-link" onClick={() => onSelectTicker(s.ticker)}>
                        {s.ticker}
                      </button>
                    </td>
                    <td className="secondary">{s.company_name || s.sector || "—"}</td>
                    <td className="num">{fmtUsd(s.price)}</td>
                    <td>
                      <StatusIndicator
                        tone={verdictTone(s.overall_verdict || s.ema_alignment)}
                        label={s.overall_verdict || s.ema_alignment?.replace(/_/g, " ") || "—"}
                      />
                    </td>
                    <td style={{ minWidth: 180 }}>
                      <div style={{ display: "flex", gap: 4 }}>
                        <input
                          className="input"
                          style={{ flex: 1, fontSize: 12.5, padding: "4px 8px" }}
                          placeholder="Add note…"
                          aria-label={`Note for ${s.ticker}`}
                          value={noteDrafts[s.ticker] ?? ""}
                          onChange={(e) => setNoteDrafts((p) => ({ ...p, [s.ticker]: e.target.value }))}
                        />
                        <button
                          type="button"
                          className="btn-icon"
                          title="Save note"
                          aria-label={`Save note for ${s.ticker}`}
                          disabled={savingNote === s.ticker}
                          onClick={() => handleSaveNote(s)}
                        >
                          <Save size={13} aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                    <td className="num">
                      <button
                        type="button"
                        className="btn-icon"
                        title={`Remove ${s.ticker}`}
                        aria-label={`Remove ${s.ticker}`}
                        onClick={() => handleRemoveStock(s.ticker)}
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
      </section>

      <hr className="ws-divider" />

      <section className="ws-section">
        <div className="ws-section-head">
          <h2 className="ws-section-title">Saved snapshots ({snapshots.length})</h2>
        </div>
        {snapshots.length === 0 ? (
          <EmptyState title="No snapshots yet" description="Use Snapshot in the top bar while analyzing any stock." />
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Ticker</th>
                  <th className="num">Price</th>
                  <th>Status</th>
                  <th>Timeframes</th>
                  <th className="num">Actions</th>
                </tr>
              </thead>
              <tbody>
                {snapshots.map((sn) => (
                  <tr key={sn.snapshot_id}>
                    <td className="tabular muted">{sn.created_at.slice(0, 10)}</td>
                    <td>
                      <button type="button" className="btn-link" onClick={() => onSelectTicker(sn.ticker)}>
                        {sn.ticker}
                      </button>
                    </td>
                    <td className="num">{fmtUsd(sn.price)}</td>
                    <td>
                      <StatusIndicator tone={verdictTone(sn.overall_verdict)} label={sn.overall_verdict || "—"} />
                    </td>
                    <td className="secondary" style={{ fontSize: 12.5 }}>
                      {sn.tf_4h_verdict || "—"} / {sn.tf_1d_verdict || "—"} / {sn.tf_1w_verdict || "—"}
                    </td>
                    <td className="num">
                      <button
                        type="button"
                        className="btn-icon"
                        title={`Delete snapshot ${sn.ticker}`}
                        aria-label={`Delete snapshot ${sn.ticker}`}
                        onClick={() => handleRemoveSnapshot(sn.snapshot_id)}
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
      </section>

      <hr className="ws-divider" />

      <section className="ws-section">
        <div className="ws-section-head">
          <h2 className="ws-section-title">Reports library</h2>
          <span className="ws-section-meta">Formatted HTML &amp; PDF exports</span>
        </div>
        {reports.length === 0 ? (
          <EmptyState title="No reports generated yet" />
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Report</th>
                  <th>Updated</th>
                  <th className="num">Open</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((rp, i) => (
                  <tr key={`${rp.type}-${rp.title}-${i}`}>
                    <td><span className="badge badge-neutral">{rp.type}</span></td>
                    <td style={{ fontWeight: 500 }}>{rp.title}</td>
                    <td className="tabular muted">{rp.updated_at.slice(0, 10)}</td>
                    <td className="num">
                      <div style={{ display: "inline-flex", gap: 6 }}>
                        {rp.html_url && (
                          <a className="btn btn-sm" href={rp.html_url} target="_blank" rel="noreferrer">
                            <FileText size={12} aria-hidden="true" /> HTML
                          </a>
                        )}
                        {rp.pdf_url && (
                          <a className="btn btn-ghost btn-sm" href={rp.pdf_url} target="_blank" rel="noreferrer">
                            PDF
                          </a>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
