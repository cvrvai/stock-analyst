import { forwardRef, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { EvidenceDetails } from "./EvidenceDetails";
import type { AnalysisEvidence } from "../../types";

interface Props {
  item: AnalysisEvidence;
  isHovered: boolean;
  isLocked: boolean;
  onHover: (id: string | null) => void;
  onToggleLock: (id: string) => void;
  onJumpToChart?: (id: string) => void;
}

function sourceTag(item: AnalysisEvidence): { label: string; cls: string } {
  if (item.source === "gemini") return { label: "Gemini interpretation", cls: "is-gemini" };
  if (item.status === "observed") return { label: "Measured data", cls: "is-observed" };
  if (item.status === "conditional") return { label: "Conditional scenario", cls: "is-conditional" };
  if (item.status === "unverified") return { label: "Unverified", cls: "is-unverified" };
  return { label: "Technical interpretation", cls: "is-interpreted" };
}

export const AnalysisObservation = forwardRef<HTMLDivElement, Props>(function AnalysisObservation(
  { item, isHovered, isLocked, onHover, onToggleLock, onJumpToChart },
  ref
) {
  const [whyOpen, setWhyOpen] = useState(false);
  const tag = sourceTag(item);

  return (
    <div
      ref={ref}
      id={`obs-${item.id}`}
      className={`ia-row${isHovered ? " is-hovered" : ""}${isLocked ? " is-locked" : ""}`}
      onMouseEnter={() => {
        if (item.chartAvailable) onHover(item.id);
      }}
      onMouseLeave={() => {
        if (item.chartAvailable) onHover(null);
      }}
      onClick={() => {
        if (item.chartAvailable) onToggleLock(item.id);
      }}
      role={item.chartAvailable ? "button" : undefined}
      tabIndex={item.chartAvailable ? 0 : undefined}
      aria-pressed={item.chartAvailable ? isLocked : undefined}
      onKeyDown={(e) => {
        if (!item.chartAvailable) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onToggleLock(item.id);
        }
      }}
    >
      <div className="ia-row-num tabular">{item.orderLabel}</div>

      <div className="ia-row-body">
        <div className="ia-row-head">
          <span className="ia-row-title">{item.title}</span>
          <span className={`ia-tag ${tag.cls}`}>{tag.label}</span>
          {isLocked && <span className="ia-locked-pill">Pinned on chart</span>}
        </div>

        <p className="ia-row-obs">{item.observation}</p>

        <div className="ia-row-actions">
          {item.chartAvailable && item.actionLabel ? (
            <button
              type="button"
              className="ia-action-link"
              onClick={(e) => {
                e.stopPropagation();
                onToggleLock(item.id);
                onJumpToChart?.(item.id);
              }}
            >
              <ArrowUpRight size={13} strokeWidth={1.8} aria-hidden="true" />
              <span>{isLocked ? "Clear from chart" : item.actionLabel}</span>
            </button>
          ) : (
            <span className="muted" style={{ fontSize: 12.5 }}>
              {item.sourceReferences?.length ? "Source-linked research" : "Supporting evidence unavailable."}
            </span>
          )}

          <span className="ia-dot-sep" aria-hidden="true">·</span>

          <button
            type="button"
            className="ia-inline-link"
            aria-expanded={whyOpen}
            onClick={(e) => {
              e.stopPropagation();
              setWhyOpen((v) => !v);
            }}
          >
            {whyOpen ? "Hide details" : "Why?"}
          </button>

          {item.invalidation && !whyOpen && (
            <>
              <span className="ia-dot-sep" aria-hidden="true">·</span>
              <button
                type="button"
                className="ia-inline-link"
                onClick={(e) => {
                  e.stopPropagation();
                  setWhyOpen(true);
                }}
              >
                What would invalidate this?
              </button>
            </>
          )}
        </div>

        {whyOpen && <EvidenceDetails item={item} />}
      </div>
    </div>
  );
});
