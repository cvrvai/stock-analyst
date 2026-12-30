import { BellPlus, X } from "lucide-react";
import { fmtUsd } from "../../api";
import { DropdownMenu, type DropdownMenuItem } from "../ui/DropdownMenu";
import { PropertyList, type PropertyRow } from "../ui/PropertyList";
import { StatusIndicator } from "../ui/StatusIndicator";
import type { FinalConclusion, PriceLevelsPayload, SmartAlertPreset } from "../../types";

export interface AlertDraft {
  condition: string;
  target_price: string;
  timeframe: string;
  confirmation_type: string;
  min_rvol: string;
  note: string;
}

interface Props {
  ticker: string;
  conclusion: FinalConclusion;
  levels: PriceLevelsPayload | null;
  alertPresets: SmartAlertPreset[];
  alertDraft: AlertDraft | null;
  alertSaving: boolean;
  alertSavedMsg: string | null;
  onSelectPreset: (preset: SmartAlertPreset) => void;
  onChangeDraft: (next: AlertDraft | null) => void;
  onSaveDraft: (e: React.FormEvent) => void;
}

function trendTone(val: string | undefined): "positive" | "negative" | "warning" | "neutral" {
  const low = (val || "").toLowerCase();
  if (low.includes("bull")) return "positive";
  if (low.includes("bear")) return "negative";
  if (low.includes("unavail")) return "neutral";
  return "warning";
}

function titleCaseStatus(s: string): string {
  if (!s) return s;
  const low = s.toLowerCase();
  return low.charAt(0).toUpperCase() + low.slice(1);
}

export function AnalysisSummary({
  ticker,
  conclusion,
  levels,
  alertPresets,
  alertDraft,
  alertSaving,
  alertSavedMsg,
  onSelectPreset,
  onChangeDraft,
  onSaveDraft,
}: Props) {
  const propRows: PropertyRow[] = [
    {
      label: "Short-term trend",
      value: conclusion.short_term_outlook || "—",
      tone: trendTone(conclusion.short_term_outlook),
    },
    {
      label: "Medium-term trend",
      value: conclusion.medium_term_outlook || "—",
      tone: trendTone(conclusion.medium_term_outlook),
    },
    {
      label: "Long-term trend",
      value: conclusion.long_term_outlook || "—",
      tone: trendTone(conclusion.long_term_outlook),
    },
    {
      label: "Setup quality",
      value: `${conclusion.setup_quality.toFixed(0)} / 100${
        conclusion.setup_quality_label ? ` (${conclusion.setup_quality_label})` : ""
      }`,
      hint: "Heuristic quality score (0–100), not a win probability.",
    },
    {
      label: "Next confirmation",
      value: levels?.immediate_resistance
        ? `Above ${fmtUsd(levels.immediate_resistance)}`
        : conclusion.next_trigger,
    },
    {
      label: "Downside trigger",
      value: levels?.immediate_support
        ? `Below ${fmtUsd(levels.immediate_support)}`
        : "—",
    },
  ];

  const menuItems: DropdownMenuItem[] = alertPresets.map((p) => ({
    id: p.id,
    label: p.label,
    description: `${p.condition.replace("_", " ")} ${fmtUsd(p.target_price)}`,
    onSelect: () => onSelectPreset(p),
  }));

  return (
    <section className="az-summary-col" aria-label="Analysis summary">
      <div className="ws-section-head">
        <h2 className="ws-section-title">Analysis summary</h2>
        {conclusion.price_position_state && (
          <span className="ws-section-meta">{conclusion.price_position_state}</span>
        )}
      </div>

      <div className="az-summary-status">
        <StatusIndicator tone={conclusion.tone} label={titleCaseStatus(conclusion.label)} />
      </div>

      <p className="az-summary-copy">{conclusion.explanation}</p>

      <PropertyList rows={propRows} ariaLabel="Key analysis properties" />

      <div className="az-summary-actions">
        {menuItems.length > 0 && (
          <DropdownMenu
            label="Create alert"
            icon={<BellPlus size={14} strokeWidth={1.7} aria-hidden="true" />}
            items={menuItems}
          />
        )}
        {alertSavedMsg && (
          <span className="pos" style={{ fontSize: 13 }}>
            {alertSavedMsg}
          </span>
        )}
      </div>

      {alertDraft && (
        <form className="az-alert-drawer" onSubmit={onSaveDraft}>
          <div className="ws-section-head">
            <strong style={{ fontSize: 13.5 }}>New alert — {ticker}</strong>
            <button
              type="button"
              className="btn-icon"
              style={{ width: 24, height: 24 }}
              aria-label="Cancel alert"
              onClick={() => onChangeDraft(null)}
            >
              <X size={14} aria-hidden="true" />
            </button>
          </div>
          <div className="az-alert-fields">
            <label>
              <span>Condition</span>
              <select
                className="select"
                value={alertDraft.condition}
                onChange={(e) => onChangeDraft({ ...alertDraft, condition: e.target.value })}
              >
                <option value="cross_above">Cross above</option>
                <option value="cross_below">Cross below</option>
                <option value="above">Above</option>
                <option value="below">Below</option>
              </select>
            </label>
            <label>
              <span>Price ($)</span>
              <input
                className="input tabular"
                type="number"
                step="0.01"
                value={alertDraft.target_price}
                onChange={(e) => onChangeDraft({ ...alertDraft, target_price: e.target.value })}
              />
            </label>
            <label>
              <span>Timeframe</span>
              <select
                className="select"
                value={alertDraft.timeframe}
                onChange={(e) => onChangeDraft({ ...alertDraft, timeframe: e.target.value })}
              >
                {["5M", "15M", "1H", "4H", "1D", "1W", "1MO"].map((tf) => (
                  <option key={tf} value={tf}>
                    {tf}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span>Confirmation</span>
              <select
                className="select"
                value={alertDraft.confirmation_type}
                onChange={(e) =>
                  onChangeDraft({ ...alertDraft, confirmation_type: e.target.value })
                }
              >
                <option value="price_cross">Price crossing</option>
                <option value="candle_close">Candle close</option>
                <option value="volume_confirm">Volume confirmation</option>
                <option value="breakout_retest">Breakout &amp; retest</option>
              </select>
            </label>
            <label>
              <span>Min RVOL</span>
              <input
                className="input tabular"
                type="number"
                step="0.1"
                placeholder="1.2"
                value={alertDraft.min_rvol}
                onChange={(e) => onChangeDraft({ ...alertDraft, min_rvol: e.target.value })}
              />
            </label>
          </div>
          <div className="toolbar" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => onChangeDraft(null)}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={alertSaving}>
              {alertSaving ? "Saving…" : "Save alert"}
            </button>
          </div>
        </form>
      )}

      {conclusion.evidence_table && conclusion.evidence_table.length > 0 && (
        <details className="disclosure">
          <summary>Why this conclusion?</summary>
          <div className="disclosure-body">
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Factor</th>
                    <th>Status</th>
                    <th>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {conclusion.evidence_table.map((ev) => {
                    const cls =
                      ev.status === "Positive"
                        ? "pos"
                        : ev.status === "Negative"
                        ? "neg"
                        : ev.status === "Neutral"
                        ? "warn"
                        : "muted";
                    return (
                      <tr key={ev.factor} title={ev.tooltip}>
                        <td style={{ fontWeight: 500, whiteSpace: "nowrap" }}>{ev.factor}</td>
                        <td className={cls} style={{ whiteSpace: "nowrap", fontSize: 13 }}>
                          {ev.status}
                        </td>
                        <td className="secondary">{ev.explanation}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </details>
      )}
    </section>
  );
}
