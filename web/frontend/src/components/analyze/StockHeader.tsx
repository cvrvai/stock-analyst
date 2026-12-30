import { Bell, BookmarkPlus, Check, MoreHorizontal, Star } from "lucide-react";
import { fmtPct, fmtUsd } from "../../api";
import { DropdownMenu, type DropdownMenuItem } from "../ui/DropdownMenu";
import type { InvestmentHorizon, MarketSessionInfo, ResearchViewMode, SmartAlertPreset } from "../../types";

interface Props {
  ticker: string;
  companyName: string;
  price: number | null;
  changePct: number | null;
  session?: MarketSessionInfo;
  dataAsOf?: string;
  dataFreshness?: string;
  horizon: InvestmentHorizon;
  onHorizonChange: (h: InvestmentHorizon) => void;
  viewMode: ResearchViewMode;
  onViewModeChange: (m: ResearchViewMode) => void;
  isSaved: boolean;
  onToggleSave?: () => void;
  snapshotLabel: string | null;
  onSnapshot?: () => void;
  alertPresets?: SmartAlertPreset[];
  onSelectAlertPreset?: (preset: SmartAlertPreset) => void;
  moreItems?: DropdownMenuItem[];
}

const HORIZONS: { key: InvestmentHorizon; label: string; hint: string }[] = [
  { key: "day", label: "Day", hint: "5M / 15M / 1H" },
  { key: "swing", label: "Swing", hint: "4H / 1D / 1W" },
  { key: "investing", label: "Investing", hint: "1D / 1W / 1MO" },
];

export function StockHeader({
  ticker,
  companyName,
  price,
  changePct,
  session,
  dataAsOf,
  dataFreshness,
  horizon,
  onHorizonChange,
  viewMode,
  onViewModeChange,
  isSaved,
  onToggleSave,
  snapshotLabel,
  onSnapshot,
  alertPresets = [],
  onSelectAlertPreset,
  moreItems = [],
}: Props) {
  const alertMenuItems: DropdownMenuItem[] = alertPresets.map((p) => ({
    id: p.id,
    label: p.label,
    description: `${fmtUsd(p.target_price)} · ${p.timeframe}`,
    onSelect: () => onSelectAlertPreset?.(p),
  }));

  return (
    <header className="cf-header">
      <div className="cf-header-left">
        <div className="cf-title-row">
          <h1 className="cf-ticker">{ticker}</h1>
          {companyName && <span className="cf-company">{companyName}</span>}
          <span className="cf-price tabular">{fmtUsd(price)}</span>
          {changePct !== null && (
            <span className={`cf-change tabular ${changePct >= 0 ? "pos" : "neg"}`}>
              {fmtPct(changePct, true)}
            </span>
          )}
        </div>
        <div className="cf-meta-row">
          {[
            session?.session || "US Equities",
            dataAsOf ? `Updated ${dataAsOf}` : null,
            dataFreshness ? (dataFreshness.includes("delayed") ? "Delayed" : "EOD") : null,
          ]
            .filter(Boolean)
            .join(" · ")}
        </div>
      </div>

      <div className="cf-header-right">
        <div className="cf-seg" role="group" aria-label="Trading mode">
          {HORIZONS.map((h) => (
            <button
              key={h.key}
              type="button"
              aria-pressed={horizon === h.key}
              title={`Timeframes: ${h.hint}`}
              onClick={() => onHorizonChange(h.key)}
            >
              {h.label}
            </button>
          ))}
        </div>

        <div className="cf-seg cf-view-seg" role="group" aria-label="Layout mode">
          <button
            type="button"
            aria-pressed={viewMode === "standard"}
            title="Standard chart-first layout"
            onClick={() => onViewModeChange("standard")}
          >
            Standard
          </button>
          <button
            type="button"
            aria-pressed={viewMode === "research"}
            title="Sticky chart with resizable splitter"
            onClick={() => onViewModeChange("research")}
          >
            Research
          </button>
        </div>

        <div className="cf-actions">
          {onToggleSave && (
            <button
              type="button"
              className="star-btn"
              aria-pressed={isSaved}
              onClick={onToggleSave}
              title={isSaved ? `Remove ${ticker} from Watchlist` : `Save ${ticker} to Watchlist`}
              aria-label={isSaved ? `Remove ${ticker} from Watchlist` : `Save ${ticker} to Watchlist`}
            >
              <Star size={14} strokeWidth={1.7} fill={isSaved ? "currentColor" : "none"} aria-hidden="true" />
              <span className="cf-btn-text">{isSaved ? "Saved" : "Save"}</span>
            </button>
          )}

          {alertMenuItems.length > 0 && onSelectAlertPreset && (
            <DropdownMenu
              variant="ghost"
              align="right"
              label="Alert"
              ariaLabel="Create alert"
              showCaret
              icon={<Bell size={14} strokeWidth={1.7} aria-hidden="true" />}
              items={alertMenuItems}
            />
          )}

          {onSnapshot && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={onSnapshot}
              title={`Save ${ticker} snapshot`}
              aria-label={`Save ${ticker} snapshot`}
            >
              {snapshotLabel ? (
                <Check size={14} strokeWidth={1.8} aria-hidden="true" />
              ) : (
                <BookmarkPlus size={14} strokeWidth={1.7} aria-hidden="true" />
              )}
              <span className="cf-btn-text">{snapshotLabel || "Snapshot"}</span>
            </button>
          )}

          {moreItems.length > 0 && (
            <DropdownMenu
              variant="icon"
              align="right"
              ariaLabel="More actions"
              showCaret={false}
              icon={<MoreHorizontal size={16} strokeWidth={1.7} aria-hidden="true" />}
              items={moreItems}
            />
          )}
        </div>
      </div>
    </header>
  );
}
