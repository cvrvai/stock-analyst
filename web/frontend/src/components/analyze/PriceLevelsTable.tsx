import { fmtPct, fmtUsd } from "../../api";
import type { PriceLevelsPayload } from "../../types";

interface Props {
  levels: PriceLevelsPayload | null;
}

const FRIENDLY_LABEL: Record<string, string> = {
  second_resistance: "Resistance 3",
  major_resistance: "Resistance 2",
  immediate_resistance: "Resistance 1",
  current_price: "Current price",
  immediate_support: "Support 1",
  major_support: "Support 2",
  second_support: "Support 3",
};

export function PriceLevelsTable({ levels }: Props) {
  const rows = levels?.ladder || [];

  return (
    <section className="ws-section" aria-label="Price levels">
      <div className="ws-section-head">
        <h2 className="ws-section-title">Price levels</h2>
        {levels?.near_resistance && <span className="neg" style={{ fontSize: 12.5 }}>Near resistance</span>}
        {levels?.near_support && <span className="pos" style={{ fontSize: 12.5 }}>Near support</span>}
      </div>

      {rows.length === 0 ? (
        <div className="muted" style={{ fontSize: 14 }}>No verified historical price levels available.</div>
      ) : (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Level</th>
                <th className="num">Price</th>
                <th className="num">Distance</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const isCur = r.kind === "current";
                const distCls = r.kind === "resistance" ? "neg" : r.kind === "support" ? "pos" : "muted";
                return (
                  <tr key={r.id} className={isCur ? "is-current" : undefined}>
                    <td style={{ fontWeight: isCur ? 600 : 400 }}>
                      {FRIENDLY_LABEL[r.id] || r.label}
                    </td>
                    <td className="num" style={{ fontWeight: isCur ? 600 : 500 }}>
                      {fmtUsd(r.price)}
                    </td>
                    <td className={`num ${distCls}`}>
                      {isCur ? "—" : fmtPct(r.distance_pct, true)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="az-meta">
        {levels?.note || "Distances represent historical support/resistance levels, not forecast returns."}
      </div>
    </section>
  );
}
