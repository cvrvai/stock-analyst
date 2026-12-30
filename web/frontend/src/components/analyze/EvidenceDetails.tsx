import { useState } from "react";
import { ExternalLink } from "lucide-react";
import type { AnalysisEvidence } from "../../types";

interface Props {
  item: AnalysisEvidence;
}

export function EvidenceDetails({ item }: Props) {
  const [showCalc, setShowCalc] = useState(false);

  return (
    <div className="ia-details">
      <div className="ia-detail-grid">
        <div>
          <span className="ia-detail-label">Observation</span>
          <p className="ia-detail-text">{item.observation}</p>
        </div>
        <div>
          <span className="ia-detail-label">Evidence</span>
          <p className="ia-detail-text">{item.evidence}</p>
        </div>
        <div>
          <span className="ia-detail-label">Interpretation</span>
          <p className="ia-detail-text">{item.interpretation}</p>
        </div>
        {item.invalidation && (
          <div>
            <span className="ia-detail-label">Invalidation</span>
            <p className="ia-detail-text">{item.invalidation}</p>
          </div>
        )}
      </div>

      {item.orthogonal_factors && (
        <div
          style={{
            marginTop: 10,
            padding: "8px 10px",
            borderRadius: 6,
            border: "1px solid var(--divider)",
            background: "var(--bg-elevated)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 6 }}>
            <span className="ia-detail-label" style={{ margin: 0 }}>3 Orthogonal Factors</span>
            <span className="tabular muted" style={{ fontSize: 11.5 }}>{item.orthogonal_factors.agreement}</span>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 8 }}>
            {[
              { f: item.orthogonal_factors.regime, val: item.orthogonal_factors.regime.direction },
              { f: item.orthogonal_factors.volatility, val: item.orthogonal_factors.volatility.state },
              { f: item.orthogonal_factors.liquidity_flow, val: item.orthogonal_factors.liquidity_flow.direction },
            ].map(({ f, val }) => (
              <div key={f.label} style={{ fontSize: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 6 }}>
                  <span style={{ fontWeight: 500 }}>{f.label}</span>
                  <span style={{ color: f.confirmed ? "var(--positive)" : "var(--text-muted)", fontWeight: 500 }}>
                    {val}
                  </span>
                </div>
                <div className="muted" style={{ fontSize: 11.2, marginTop: 1 }}>{f.summary}</div>
              </div>
            ))}
          </div>
          <div className="muted" style={{ fontSize: 11, marginTop: 6 }}>
            {item.orthogonal_factors.collinearity_note}
          </div>
        </div>
      )}

      {item.calculation && (
        <div className="ia-calc-wrap">
          <button
            type="button"
            className="ia-inline-link"
            onClick={(e) => {
              e.stopPropagation();
              setShowCalc((v) => !v);
            }}
          >
            {showCalc ? "Hide calculation method" : "How was this calculated?"}
          </button>
          {showCalc && <p className="ia-calc-text">{item.calculation}</p>}
        </div>
      )}

      {item.sourceReferences && item.sourceReferences.length > 0 && (
        <div className="ia-sources">
          <span className="ia-detail-label">Sources</span>
          <ul className="ia-source-list">
            {item.sourceReferences.map((s, i) => (
              <li key={i}>
                {s.url ? (
                  <a
                    href={s.url}
                    target="_blank"
                    rel="noreferrer"
                    className="rdoc-link"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {s.name} <ExternalLink size={11} aria-hidden="true" style={{ verticalAlign: "middle" }} />
                  </a>
                ) : (
                  <span>{s.name}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
