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
