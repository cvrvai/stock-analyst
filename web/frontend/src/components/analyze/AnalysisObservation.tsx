import { forwardRef, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { EvidenceDetails } from "./EvidenceDetails";
import type { AnalysisEvidence, StrategyAutomationMode } from "../../types";

interface Props {
  item: AnalysisEvidence;
  isHovered: boolean;
  isLocked: boolean;
  strategyMode?: StrategyAutomationMode;
  onSelectStrategyMode?: (mode: StrategyAutomationMode) => void;
  onHover: (id: string | null) => void;
  onToggleLock: (id: string) => void;
  onJumpToChart?: (id: string) => void;
}

function sourceTag(item: AnalysisEvidence): { label: string; cls: string } {
  if (item.category === "checklist") return { label: "Checklist gate", cls: "is-conditional" };
  if (item.category === "strategy") return { label: "Auto strategy", cls: "is-gemini" };
  if (item.source === "gemini") return { label: "Gemini interpretation", cls: "is-gemini" };
  if (item.status === "observed") return { label: "Measured data", cls: "is-observed" };
  if (item.status === "conditional") return { label: "Conditional scenario", cls: "is-conditional" };
  if (item.status === "unverified") return { label: "Unverified", cls: "is-unverified" };
  return { label: "Technical interpretation", cls: "is-interpreted" };
}

export const AnalysisObservation = forwardRef<HTMLDivElement, Props>(function AnalysisObservation(
  { item, isHovered, isLocked, strategyMode = "auto", onSelectStrategyMode, onHover, onToggleLock, onJumpToChart },
  ref
) {
  const [whyOpen, setWhyOpen] = useState(false);
  const tag = sourceTag(item);
  const isStrategyRow = item.category === "strategy" && Boolean(item.strategyPlaybooks?.length);

  return (
    <div
      ref={ref}
      id={`obs-${item.id}`}
      className={`ia-row${isHovered ? " is-hovered" : ""}${isLocked ? " is-locked" : ""}`}
      style={{ scrollMarginTop: 24 }}
      onMouseEnter={() => {
        if (item.chartAvailable && !isStrategyRow) onHover(item.id);
      }}
      onMouseLeave={() => {
        if (item.chartAvailable && !isStrategyRow) onHover(null);
      }}
      onClick={() => {
        if (!item.chartAvailable) return;
        if (isStrategyRow) {
          onSelectStrategyMode?.("auto");
          return;
        }
        onToggleLock(item.id);
      }}
      role={item.chartAvailable ? "button" : undefined}
      tabIndex={item.chartAvailable ? 0 : undefined}
      aria-pressed={item.chartAvailable ? (isStrategyRow ? strategyMode !== "off" : isLocked) : undefined}
      onKeyDown={(e) => {
        if (!item.chartAvailable) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          if (isStrategyRow) onSelectStrategyMode?.("auto");
          else onToggleLock(item.id);
        }
      }}
    >
      <div className="ia-row-num tabular">{item.orderLabel}</div>

      <div className="ia-row-body">
        <div className="ia-row-head">
          <span className="ia-row-title">{item.title}</span>
          <span className={`ia-tag ${tag.cls}`}>{tag.label}</span>
          {isStrategyRow && strategyMode !== "off" && (
            <span className="ia-locked-pill">
              {strategyMode === "auto" ? "Auto-applied on chart" : "Pinned on chart"}
            </span>
          )}
          {!isStrategyRow && isLocked && <span className="ia-locked-pill">Pinned on chart</span>}
        </div>

        <p className="ia-row-obs">{item.observation}</p>

        {item.category === "checklist" && item.checklistGates && item.checklistGates.length > 0 && (
          <div
            style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 2, marginBottom: 4 }}
            role="list"
            aria-label="5-gate first-look checklist"
          >
            {item.checklistGates.map((g) => {
              const icon = g.status === "pass" ? "✓" : g.status === "fail" ? "✗" : g.status === "na" ? "—" : "⏸";
              const col =
                g.status === "pass"
                  ? "var(--positive)"
                  : g.status === "fail"
                  ? "var(--negative)"
                  : "var(--text-secondary)";
              return (
                <span
                  key={g.id}
                  role="listitem"
                  className="tabular"
                  title={`${g.rule}: ${g.value}`}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 4,
                    fontSize: 11.5,
                    fontWeight: 500,
                    padding: "2px 7px",
                    borderRadius: 4,
                    border: "1px solid var(--divider)",
                    background: "var(--bg-elevated)",
                    color: col,
                  }}
                >
                  <span aria-hidden="true">{icon}</span>
                  <span>{g.short_label}</span>
                </span>
              );
            })}
          </div>
        )}

        {isStrategyRow && onSelectStrategyMode && (
          <div
            style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 2, marginBottom: 4 }}
            role="group"
            aria-label="Switch active chart strategy"
          >
            <button
              type="button"
              className="tv-ind-chip"
              aria-pressed={strategyMode === "auto"}
              onClick={(e) => {
                e.stopPropagation();
                onSelectStrategyMode("auto");
              }}
            >
              Auto (Best Fit)
            </button>
            {item.strategyPlaybooks!.map((pb) => {
              const tierShort = pb.evidence_tier ? `T${pb.evidence_tier}` : "";
              const tip = `${pb.tier_label || "Tier 2"}${pb.exit_style ? ` · ${pb.exit_style}` : ""}`;
              return (
                <button
                  key={pb.key}
                  type="button"
                  className="tv-ind-chip tabular"
                  aria-pressed={strategyMode === pb.key}
                  title={tip}
                  style={pb.evidence_tier === 3 ? { opacity: 0.78 } : undefined}
                  onClick={(e) => {
                    e.stopPropagation();
                    onSelectStrategyMode(pb.key);
                  }}
                >
                  {tierShort ? `${tierShort} ` : ""}{pb.short_name} {pb.match_score}
                </button>
              );
            })}
            <button
              type="button"
              className="tv-ind-chip"
              aria-pressed={strategyMode === "off"}
              onClick={(e) => {
                e.stopPropagation();
                onSelectStrategyMode("off");
              }}
            >
              Off
            </button>
          </div>
        )}

        <div className="ia-row-actions">
          {item.chartAvailable && item.actionLabel ? (
            <button
              type="button"
              className="ia-action-link"
              onClick={(e) => {
                e.stopPropagation();
                if (isStrategyRow) {
                  onSelectStrategyMode?.("auto");
                  document.getElementById("cf-chart-anchor")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
                } else {
                  onToggleLock(item.id);
                  onJumpToChart?.(item.id);
                }
              }}
            >
              <ArrowUpRight size={13} strokeWidth={1.8} aria-hidden="true" />
              <span>{isStrategyRow ? item.actionLabel : isLocked ? "Clear from chart" : item.actionLabel}</span>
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
