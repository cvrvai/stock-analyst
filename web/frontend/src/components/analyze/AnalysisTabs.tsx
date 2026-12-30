export type AnalyzeTab = "overview" | "chart" | "technical" | "fundamentals" | "gemini" | "history";

interface Props {
  active: AnalyzeTab;
  onChange: (tab: AnalyzeTab) => void;
  hasGemini?: boolean;
}

const TABS: { key: AnalyzeTab; label: string }[] = [
  { key: "overview", label: "Overview" },
  { key: "chart", label: "Chart" },
  { key: "technical", label: "Technical" },
  { key: "fundamentals", label: "Fundamentals" },
  { key: "gemini", label: "Gemini Research" },
  { key: "history", label: "History" },
];

export function AnalysisTabs({ active, onChange, hasGemini }: Props) {
  return (
    <div
      className="underline-tabs-bar is-sticky"
      role="tablist"
      aria-label="Stock analysis sections"
    >
      {TABS.map((t) => {
        const selected = active === t.key;
        return (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={selected}
            className="u-tab"
            onClick={(e) => {
              onChange(t.key);
              e.currentTarget.scrollIntoView({ block: "nearest", inline: "nearest" });
            }}
          >
            <span>{t.label}</span>
            {t.key === "gemini" && hasGemini === false && (
              <span className="u-tab-count">Pending</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
