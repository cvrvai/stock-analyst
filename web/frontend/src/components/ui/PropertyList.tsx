import type { ReactNode } from "react";

export interface PropertyRow {
  label: string;
  value: ReactNode;
  tone?: "positive" | "negative" | "warning" | "neutral";
  hint?: string;
}

interface Props {
  rows: PropertyRow[];
  ariaLabel?: string;
}

export function PropertyList({ rows, ariaLabel }: Props) {
  return (
    <div className="prop-list" role="list" aria-label={ariaLabel}>
      {rows.map((r) => {
        const toneCls =
          r.tone === "positive"
            ? "pos"
            : r.tone === "negative"
            ? "neg"
            : r.tone === "warning"
            ? "warn"
            : "";
        return (
          <div key={r.label} className="prop-row" role="listitem" title={r.hint}>
            <span className="prop-label">{r.label}</span>
            <span className={`prop-value ${toneCls}`}>{r.value}</span>
          </div>
        );
      })}
    </div>
  );
}
