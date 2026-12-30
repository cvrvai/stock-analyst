import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { AnalysisObservation } from "./AnalysisObservation";
import { EmptyState } from "../ui/EmptyState";
import type { AnalysisEvidence, StrategyAutomationMode } from "../../types";

interface Props {
  evidences: AnalysisEvidence[];
  timeframe: string;
  asOf?: string;
  freshness?: string;
  hoveredId: string | null;
  lockedId: string | null;
  scrollTargetId: string | null;
  strategyMode?: StrategyAutomationMode;
  onSelectStrategyMode?: (mode: StrategyAutomationMode) => void;
  onHover: (id: string | null) => void;
  onToggleLock: (id: string) => void;
  onClearLock: () => void;
  onJumpToChart?: (id: string) => void;
  onScrollHandled?: () => void;
}

export function InteractiveAnalysis({
  evidences,
  timeframe,
  asOf,
  freshness,
  hoveredId,
  lockedId,
  scrollTargetId,
  strategyMode = "auto",
  onSelectStrategyMode,
  onHover,
  onToggleLock,
  onClearLock,
  onJumpToChart,
  onScrollHandled,
}: Props) {
  const [filter, setFilter] = useState<"all" | "quantitative" | "gemini">("all");
  const rowRefs = useRef<Map<string, HTMLDivElement>>(new Map());

  useEffect(() => {
    if (!scrollTargetId) return;
    const el = rowRefs.current.get(scrollTargetId);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
    onScrollHandled?.();
  }, [scrollTargetId, onScrollHandled]);

  const hasGemini = evidences.some((e) => e.source === "gemini");
  const visible = evidences.filter((e) => (filter === "all" ? true : e.source === filter));

  return (
    <section className="ia-section" aria-label="Gemini Analysis">
      <div className="ia-header">
        <div>
          <h2 className="ws-section-title">Gemini Analysis</h2>
          <div className="az-meta">
            {[
              asOf ? `Updated ${asOf}` : null,
              `${timeframe} timeframe`,
              freshness || "delayed data",
              "Strategy first · Hover to preview · Click to lock on chart",
            ]
              .filter(Boolean)
              .join(" · ")}
          </div>
        </div>

        <div className="toolbar" style={{ gap: 8 }}>
          {hasGemini && (
            <div className="mode-switch" role="group" aria-label="Filter evidence source">
              <button type="button" aria-pressed={filter === "all"} onClick={() => setFilter("all")}>
                All
              </button>
              <button type="button" aria-pressed={filter === "quantitative"} onClick={() => setFilter("quantitative")}>
                Quant
              </button>
              <button type="button" aria-pressed={filter === "gemini"} onClick={() => setFilter("gemini")}>
                Gemini
              </button>
            </div>
          )}
          {lockedId && (
            <button type="button" className="btn btn-sm" onClick={onClearLock}>
              <X size={13} aria-hidden="true" />
              <span>Clear overlay</span>
            </button>
          )}
        </div>
      </div>

      {visible.length === 0 ? (
        <EmptyState
          title="Supporting evidence unavailable."
          description="Not enough verified market data is available for this symbol and timeframe to anchor interactive explanations."
        />
      ) : (
        <div className="ia-list">
          {visible.map((ev) => (
            <AnalysisObservation
              key={ev.id}
              ref={(el) => {
                if (el) rowRefs.current.set(ev.id, el);
                else rowRefs.current.delete(ev.id);
              }}
              item={ev}
              isHovered={hoveredId === ev.id}
              isLocked={lockedId === ev.id}
              strategyMode={strategyMode}
              onSelectStrategyMode={onSelectStrategyMode}
              onHover={onHover}
              onToggleLock={onToggleLock}
              onJumpToChart={onJumpToChart}
            />
          ))}
        </div>
      )}
    </section>
  );
}
