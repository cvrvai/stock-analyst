import { Menu, Search } from "lucide-react";
import type { DropdownMenuItem } from "../ui/DropdownMenu";
import type { NavPage } from "../../types";

const PAGE_LABELS: Record<NavPage, string> = {
  home: "Home",
  screener: "AI Screener",
  analyze: "Analyze",
  "ai-research": "Gemini Research",
  automations: "Automations",
  saved: "Watchlist",
  alerts: "Alerts",
  track: "Track Record",
};

interface Props {
  page: NavPage;
  activeTicker: string;
  isSaved?: boolean;
  snapshotLabel?: string | null;
  moreItems?: DropdownMenuItem[];
  onNavigate: (page: NavPage) => void;
  onOpenMobileNav: () => void;
  onOpenSearch: () => void;
  onToggleSave?: () => void;
  onSaveSnapshot?: () => void;
}

export function TopHeader({
  page,
  activeTicker,
  onNavigate,
  onOpenMobileNav,
  onOpenSearch,
}: Props) {
  return (
    <header className="ws-topbar">
      <div className="ws-topbar-left">
        <button
          type="button"
          className="btn-icon ws-mobile-menu-btn"
          aria-label="Open navigation menu"
          title="Open navigation menu"
          onClick={onOpenMobileNav}
        >
          <Menu size={18} strokeWidth={1.7} aria-hidden="true" />
        </button>

        <nav className="ws-breadcrumbs" aria-label="Breadcrumb">
          <button type="button" className="ws-crumb-btn" onClick={() => onNavigate("home")}>
            Workspace
          </button>
          <span className="ws-crumb-sep" aria-hidden="true">/</span>
          {page === "analyze" ? (
            <>
              <span className="secondary">{PAGE_LABELS[page]}</span>
              <span className="ws-crumb-sep" aria-hidden="true">/</span>
              <span className="ws-crumb-current tabular">{activeTicker}</span>
            </>
          ) : (
            <span className="ws-crumb-current">{PAGE_LABELS[page]}</span>
          )}
        </nav>
      </div>

      <div className="ws-topbar-right">
        <button
          type="button"
          className="btn-icon"
          onClick={onOpenSearch}
          title="Search (Ctrl+K)"
          aria-label="Search stocks and pages"
        >
          <Search size={16} strokeWidth={1.7} aria-hidden="true" />
        </button>
      </div>
    </header>
  );
}
