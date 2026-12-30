import { fmtUsd } from "../../api";
import { PropertyList } from "../ui/PropertyList";
import type { ScenarioKey, TradePlan } from "../../types";

interface Props {
  tradePlan: TradePlan | null;
  activeScenario: ScenarioKey | null;
  mostConsistent?: ScenarioKey;
  onSelectScenario: (key: ScenarioKey | null) => void;
}

export function ScenarioExplorer({
  tradePlan,
  activeScenario,
  mostConsistent = "neutral",
  onSelectScenario,
}: Props) {
  if (!tradePlan) return null;
  const sc = tradePlan.scenarios;
  const cond = tradePlan.conditional_plan;

  const cards: {
    key: ScenarioKey;
    title: string;
    toneCls: string;
    rows: { label: string; value: string }[];
  }[] = [
    {
      key: "bullish",
      title: "Bullish scenario",
      toneCls: "pos",
      rows: [
        { label: "Trigger", value: sc.bullish.confirmation_level || sc.bullish.confirmation },
        { label: "Required confirmation", value: cond?.bullish?.required_rvol ? `Close + ${cond.bullish.required_rvol} volume` : "Closing price + volume" },
        { label: "Supporting evidence", value: tradePlan.supporting_evidence?.[0] || "Awaiting upside break" },
        { label: "Potential objective", value: tradePlan.has_valid_setup ? fmtUsd(tradePlan.take_profit_1) : (sc.bullish.next_resistance || "N/A") },
        { label: "Invalidation", value: sc.bullish.invalidation },
      ],
    },
    {
      key: "bearish",
      title: "Bearish scenario",
      toneCls: "neg",
      rows: [
        { label: "Trigger", value: sc.bearish.breakdown_level || sc.bearish.confirmation },
        { label: "Required confirmation", value: cond?.bearish?.confirmation_requirement || "Close below support with volume" },
        { label: "Supporting evidence", value: tradePlan.opposing_evidence?.[0] || "Downside break risk" },
        { label: "Potential objective", value: sc.bearish.next_support || "N/A" },
        { label: "Invalidation", value: sc.bearish.invalidation },
      ],
    },
    {
      key: "neutral",
      title: "Continued consolidation",
      toneCls: "warn",
      rows: [
        { label: "Range", value: sc.neutral.trading_range || cond?.neutral?.current_range || "Current range" },
        { label: "Why wait", value: sc.neutral.reason_to_wait || "Awaiting decisive break" },
        { label: "Confirmation needed", value: sc.neutral.confirmation_required || sc.neutral.confirmation },
        { label: "Key risk", value: "False breakouts inside low-volume chop" },
      ],
    },
  ];

  return (
    <section className="sc-explorer" aria-label="What could happen next">
      <div className="ia-header">
        <div>
          <h2 className="ws-section-title">What could happen next?</h2>
          <div className="az-meta">
            Select a scenario to plot conditional levels (dashed lines) on the chart. Hypothetical scenarios are not guaranteed.
          </div>
        </div>
        {activeScenario && (
          <button type="button" className="btn btn-sm" onClick={() => onSelectScenario(null)}>
            Hide scenario overlay
          </button>
        )}
      </div>

      <div className="sc-grid">
        {cards.map((c) => {
          const isSelected = activeScenario === c.key;
          return (
            <div
              key={c.key}
              className={`sc-col${isSelected ? " is-selected" : ""}${mostConsistent === c.key ? " is-baseline" : ""}`}
            >
              <button
                type="button"
                className="sc-head-btn"
                aria-pressed={isSelected}
                onClick={() => onSelectScenario(isSelected ? null : c.key)}
              >
                <span className={c.toneCls} style={{ fontWeight: 600 }}>{c.title}</span>
                <span className="az-meta">
                  {isSelected ? "Showing on chart" : mostConsistent === c.key ? "Most consistent" : "Show dashed"}
                </span>
              </button>
              <PropertyList rows={c.rows} />
            </div>
          );
        })}
      </div>
    </section>
  );
}
