import { StatusIndicator } from "../ui/StatusIndicator";

interface Props {
  quantDirection: string | null | undefined;
  quantAction: string | null | undefined;
  geminiDirection: string | null | undefined;
  geminiAction: string | null | undefined;
  agreement: "Aligned" | "Mixed" | "Conflicting" | "N/A" | "Pending";
  explanation?: string;
  onOpenGemini?: () => void;
}

function dirTone(val: string | null | undefined): "positive" | "negative" | "warning" | "neutral" {
  const low = (val || "").toLowerCase();
  if (low.includes("bull")) return "positive";
  if (low.includes("bear")) return "negative";
  if (low.includes("neut")) return "warning";
  return "neutral";
}

function agreeTone(a: string): "positive" | "negative" | "warning" | "neutral" {
  if (a === "Aligned") return "positive";
  if (a === "Conflicting") return "negative";
  if (a === "Mixed") return "warning";
  return "neutral";
}

function niceAction(s: string | null | undefined): string {
  if (!s) return "—";
  const low = s.toLowerCase();
  return low.charAt(0).toUpperCase() + low.slice(1);
}

export function AnalysisComparison({
  quantDirection,
  quantAction,
  geminiDirection,
  geminiAction,
  agreement,
  explanation,
  onOpenGemini,
}: Props) {
  return (
    <div className="cmp-wrap">
      <div className="table-wrapper">
        <table className="data-table">
          <thead>
            <tr>
              <th>Analysis source</th>
              <th>Outlook</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td style={{ fontWeight: 500 }}>Quantitative Engine</td>
              <td>
                <StatusIndicator tone={dirTone(quantDirection)} label={quantDirection || "—"} />
              </td>
              <td className="secondary">{niceAction(quantAction)}</td>
            </tr>
            <tr>
              <td style={{ fontWeight: 500 }}>Gemini Research</td>
              <td>
                {geminiDirection ? (
                  <StatusIndicator tone={dirTone(geminiDirection)} label={geminiDirection} />
                ) : (
                  <span className="muted">Pending</span>
                )}
              </td>
              <td className="secondary">{geminiAction ? niceAction(geminiAction) : "AI research pending."}</td>
            </tr>
            <tr className="is-current">
              <td style={{ fontWeight: 600 }}>Agreement</td>
              <td colSpan={2}>
                <StatusIndicator tone={agreeTone(agreement)} label={agreement} />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      {explanation && <p className="cmp-note">{explanation}</p>}

      {onOpenGemini && (
        <div>
          <button type="button" className="btn-link" style={{ fontSize: 13.5 }} onClick={onOpenGemini}>
            Open full Gemini Research document →
          </button>
        </div>
      )}
    </div>
  );
}
