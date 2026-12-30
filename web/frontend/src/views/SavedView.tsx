import { useEffect, useState } from "react";
import { BookmarkPlus, FileText, Trash2, LineChart, Save } from "lucide-react";
import { api, fmtUsd } from "../api";
import type { FormattedReport, SavedSnapshot, SavedStock } from "../types";

interface Props {
  onSelectTicker: (ticker: string) => void;
  onSavedChanged: () => void;
}

function pillClass(label: string | null | undefined): string {
  const low = String(label || "").toLowerCase();
  if (low.includes("bullish") && !low.includes("neutral")) return "badge-positive";
  if (low.includes("bearish")) return "badge-negative";
  return "badge-neutral";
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
      await api.saveStock({
        ticker: tkr,
        company_name: match?.company_name || tkr,
        sector: match?.sector || "",
      });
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
      await api.saveStock({
        ticker: s.ticker,
        company_name: s.company_name,
        sector: s.sector,
        note: noteDrafts[s.ticker] || "",
      });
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
    <>
      <div className="page-head">
        <div>
          <h1 className="page-title">Saved</h1>
          <div className="card-sub">Your saved stocks, snapshots, and formatted reports in one place.</div>
        </div>
      </div>

      {error && <div className="banner banner-warning">{error}</div>}

      {/* My Saved Stocks */}
      <section className="card">
        <div className="card-header">
          <h2 className="card-title">My Stocks ({stocks.length})</h2>
          <form onSubmit={handleAdd} style={{ display: "flex", gap: 6 }}>
            <label htmlFor="add-saved-stock" className="sr-only">Add stock or company name</label>
            <input
              id="add-saved-stock"
              className="input"
              value={addInput}
              onChange={(e) => setAddInput(e.target.value)}
              placeholder="Add ticker or name (e.g. Intel)"
              style={{ width: 220 }}
            />
            <button type="submit" className="btn btn-primary btn-sm">
              <BookmarkPlus size={13} aria-hidden="true" /> Save
            </button>
          </form>
        </div>

        {loading ? (
          <div className="loading-box">Loading saved items…</div>
        ) : stocks.length === 0 ? (
          <div className="empty-state">No saved stocks yet. Click ★ Save on any stock or add one above.</div>
        ) : (
          <div className="watchlist-grid">
            {stocks.map((s) => (
              <div key={s.ticker} className="kpi-card" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 6 }}>
                  <div>
                    <strong style={{ fontSize: 16 }}>{s.ticker}</strong>
                    <div className="card-sub">{s.company_name || s.sector}</div>
                  </div>
                  <strong className="mono" style={{ fontSize: 15 }}>{fmtUsd(s.price)}</strong>
                </div>
                {(s.overall_verdict || s.ema_alignment) && (
                  <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                    {s.overall_verdict && (
                      <span className={`badge ${pillClass(s.overall_verdict)}`}>{s.overall_verdict}</span>
                    )}
                    {s.tf_4h && <span className={`badge ${pillClass(s.tf_4h)}`}>4H</span>}
                    {s.tf_1d && <span className={`badge ${pillClass(s.tf_1d)}`}>1D</span>}
                    {s.tf_1w && <span className={`badge ${pillClass(s.tf_1w)}`}>1W</span>}
                    {!s.overall_verdict && s.ema_alignment && (
                      <span className="badge badge-neutral">{s.ema_alignment}</span>
                    )}
                  </div>
                )}
                <div style={{ display: "flex", gap: 6 }}>
                  <input
                    className="input"
                    style={{ flex: 1, fontSize: 12, padding: "4px 8px" }}
                    placeholder="Personal note…"
                    aria-label={`Note for ${s.ticker}`}
                    value={noteDrafts[s.ticker] ?? ""}
                    onChange={(e) => setNoteDrafts((prev) => ({ ...prev, [s.ticker]: e.target.value }))}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => handleSaveNote(s)}
                    disabled={savingNote === s.ticker}
                    aria-label={`Save note for ${s.ticker}`}
                  >
                    <Save size={12} aria-hidden="true" />
                  </button>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 6 }}>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => onSelectTicker(s.ticker)}>
                    <LineChart size={12} aria-hidden="true" /> Analyze
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => handleRemoveStock(s.ticker)}
                    aria-label={`Remove ${s.ticker}`}
                  >
                    <Trash2 size={12} aria-hidden="true" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Saved Analysis Snapshots */}
      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Saved Snapshots ({snapshots.length})</h2>
          <span className="card-sub">Point-in-time checks you bookmarked from Analyze</span>
        </div>
        {snapshots.length === 0 ? (
          <div className="empty-state">No snapshots saved yet. Use “Save Snapshot” on any stock in Analyze.</div>
        ) : (
          <div tabIndex={0} role="region" aria-label="Saved snapshots" className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Stock</th>
                  <th className="num">Price</th>
                  <th>Overall</th>
                  <th>4H / 1D / 1W</th>
                  <th>Note</th>
                  <th className="num">Actions</th>
                </tr>
              </thead>
              <tbody>
                {snapshots.map((sn) => (
                  <tr key={sn.snapshot_id}>
                    <td className="mono">{sn.created_at.slice(0, 10)}</td>
                    <td><strong>{sn.ticker}</strong></td>
                    <td className="num mono">{fmtUsd(sn.price)}</td>
                    <td><span className={`badge ${pillClass(sn.overall_verdict)}`}>{sn.overall_verdict || "—"}</span></td>
                    <td className="card-sub">{sn.tf_4h_verdict || "—"} / {sn.tf_1d_verdict || "—"} / {sn.tf_1w_verdict || "—"}</td>
                    <td className="card-sub">{sn.note || "—"}</td>
                    <td className="num">
                      <div style={{ display: "inline-flex", gap: 6 }}>
                        <button type="button" className="btn btn-sm" onClick={() => onSelectTicker(sn.ticker)}>Open</button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => handleRemoveSnapshot(sn.snapshot_id)}
                          aria-label={`Delete snapshot ${sn.ticker}`}
                        >
                          <Trash2 size={12} aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Formatted Reports Library */}
      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Reports Library</h2>
          <span className="card-sub">Styled HTML &amp; PDF reports (never raw Markdown)</span>
        </div>
        {reports.length === 0 ? (
          <div className="empty-state">No reports generated yet.</div>
        ) : (
          <div className="grid-3">
            {reports.map((rp, i) => (
              <div key={`${rp.type}-${rp.title}-${i}`} className="kpi-card" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="badge badge-neutral">{rp.type}</span>
                  <span className="card-sub mono">{rp.updated_at.slice(0, 10)}</span>
                </div>
                <strong style={{ fontSize: 13 }}>{rp.title}</strong>
                <div style={{ display: "flex", gap: 6, marginTop: "auto" }}>
                  {rp.html_url && (
                    <a className="btn btn-primary btn-sm" href={rp.html_url} target="_blank" rel="noreferrer">
                      <FileText size={12} aria-hidden="true" /> Read
                    </a>
                  )}
                  {rp.pdf_url && (
                    <a className="btn btn-sm" href={rp.pdf_url} target="_blank" rel="noreferrer">
                      PDF
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  );
}
