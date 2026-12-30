import { useState } from "react";
import { PredictionsView } from "./PredictionsView";
import { ResearchView } from "./ResearchView";
import { AutomationsView } from "./AutomationsView";
import type { JobRecord, ResolvedTheme } from "../types";

interface Props {
  theme: ResolvedTheme;
  onSelectTicker: (ticker: string) => void;
  onJobStarted: (job: JobRecord) => void;
  refreshToken: number;
}

const SUB_TABS = [
  { key: "predictions", label: "Predictions vs. Actual" },
  { key: "research", label: "Engine B (Shadow)" },
  { key: "automations", label: "Automations" },
] as const;

export function TrackRecordView({ theme, onSelectTicker, onJobStarted, refreshToken }: Props) {
  const [tab, setTab] = useState<(typeof SUB_TABS)[number]["key"]>("predictions");

  return (
    <div className="page-stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Track Record</h1>
          <p className="page-desc">Audit immutable predictions, shadow ML benchmarks, and execution logs.</p>
        </div>
      </div>

      <div className="underline-tabs-bar" role="tablist" aria-label="Track record sections">
        {SUB_TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            className="u-tab"
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "predictions" && <PredictionsView theme={theme} />}
      {tab === "research" && <ResearchView theme={theme} onSelectTicker={onSelectTicker} />}
      {tab === "automations" && <AutomationsView onJobStarted={onJobStarted} refreshToken={refreshToken} />}
    </div>
  );
}
