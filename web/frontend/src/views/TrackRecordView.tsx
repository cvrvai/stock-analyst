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
    <>
      <div className="page-head">
        <div>
          <h1 className="page-title">Track Record</h1>
          <div className="card-sub">Audit past predictions, shadow ML research, and scheduled runs.</div>
        </div>
        <div className="toolbar" role="group" aria-label="Track record sections">
          {SUB_TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              className="btn-chip"
              aria-pressed={tab === t.key}
              onClick={() => setTab(t.key)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {tab === "predictions" && <PredictionsView theme={theme} />}
      {tab === "research" && <ResearchView theme={theme} onSelectTicker={onSelectTicker} />}
      {tab === "automations" && <AutomationsView onJobStarted={onJobStarted} refreshToken={refreshToken} />}
    </>
  );
}
