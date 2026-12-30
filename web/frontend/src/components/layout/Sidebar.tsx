import {
  Activity,
  BarChart3,
  Bell,
  Bookmark,
  Clock,
  FileText,
  Home,
  LineChart,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { ThemeToggle } from "../ThemeToggle";
import type { NavPage, ResolvedTheme } from "../../types";

interface Props {
  page: NavPage;
  collapsed: boolean;
  mobileOpen: boolean;
  savedCount: number;
  alertCount: number;
  recentTickers: string[];
  activeTicker: string;
  onNavigate: (page: NavPage) => void;
  onSelectTicker: (ticker: string) => void;
  onOpenSearch: () => void;
  onToggleCollapse: () => void;
  onThemeChange: (theme: ResolvedTheme) => void;
}

const WORKSPACE_ITEMS: { key: NavPage; label: string; icon: React.ReactNode }[] = [
  { key: "screener", label: "AI Screener", icon: <SlidersHorizontal size={16} strokeWidth={1.7} aria-hidden="true" /> },
  { key: "analyze", label: "Analyze", icon: <LineChart size={16} strokeWidth={1.7} aria-hidden="true" /> },
  { key: "ai-research", label: "Gemini Research", icon: <FileText size={16} strokeWidth={1.7} aria-hidden="true" /> },
];

const MONITORING_ITEMS: { key: NavPage; label: string; icon: React.ReactNode }[] = [
  { key: "saved", label: "Watchlist", icon: <Bookmark size={16} strokeWidth={1.7} aria-hidden="true" /> },
  { key: "alerts", label: "Alerts", icon: <Bell size={16} strokeWidth={1.7} aria-hidden="true" /> },
  { key: "automations", label: "Automations", icon: <Clock size={16} strokeWidth={1.7} aria-hidden="true" /> },
];

export function Sidebar({
  page,
  collapsed,
  mobileOpen,
  savedCount,
  alertCount,
  recentTickers,
  activeTicker,
  onNavigate,
  onSelectTicker,
  onOpenSearch,
  onToggleCollapse,
  onThemeChange,
}: Props) {
  const showLabels = !collapsed || mobileOpen;

  return (
    <aside className="ws-sidebar" aria-label="Workspace navigation">
      <div className="ws-brand">
        <div className="ws-brand-mark" aria-hidden="true">
          <Activity size={14} strokeWidth={2} />
        </div>
        {showLabels && (
          <div className="ws-brand-text">
            <span className="ws-brand-name">Stock Analyst</span>
            <span className="ws-brand-sub">Research Workspace</span>
          </div>
        )}
      </div>

      <button
        type="button"
        className="ws-search-trigger"
        onClick={onOpenSearch}
        title="Search stocks and pages (Ctrl+K)"
        aria-label="Search stocks and pages"
      >
        <Search size={15} strokeWidth={1.75} aria-hidden="true" />
        {showLabels && (
          <>
            <span>Search</span>
            <kbd className="ws-kbd">Ctrl K</kbd>
          </>
        )}
      </button>

      <nav className="ws-nav-scroll" aria-label="Primary">
        <div className="ws-nav-group">
          <button
            type="button"
            className="ws-nav-item"
            aria-current={page === "home" ? "page" : undefined}
            title="Home"
            onClick={() => onNavigate("home")}
          >
            <Home size={16} strokeWidth={1.7} aria-hidden="true" />
            {showLabels && <span className="ws-nav-label">Home</span>}
          </button>
        </div>

        <div className="ws-nav-group">
          {showLabels && <div className="ws-nav-group-label">Workspace</div>}
          {WORKSPACE_ITEMS.map((item) => (
            <button
              key={item.key}
              type="button"
              className="ws-nav-item"
              aria-current={page === item.key ? "page" : undefined}
              title={item.label}
              onClick={() => onNavigate(item.key)}
            >
              {item.icon}
              {showLabels && <span className="ws-nav-label">{item.label}</span>}
            </button>
          ))}
        </div>

        <div className="ws-nav-group">
          {showLabels && <div className="ws-nav-group-label">Monitoring</div>}
          {MONITORING_ITEMS.map((item) => {
            const count = item.key === "saved" ? savedCount : item.key === "alerts" ? alertCount : 0;
            return (
              <button
                key={item.key}
                type="button"
                className="ws-nav-item"
                aria-current={page === item.key ? "page" : undefined}
                title={item.label}
                onClick={() => onNavigate(item.key)}
              >
                {item.icon}
                {showLabels && (
                  <>
                    <span className="ws-nav-label">{item.label}</span>
                    {count > 0 && <span className="ws-nav-count">{count}</span>}
                  </>
                )}
              </button>
            );
          })}
        </div>

        <div className="ws-nav-group">
          {showLabels && <div className="ws-nav-group-label">Performance</div>}
          <button
            type="button"
            className="ws-nav-item"
            aria-current={page === "track" ? "page" : undefined}
            title="Track Record"
            onClick={() => onNavigate("track")}
          >
            <BarChart3 size={16} strokeWidth={1.7} aria-hidden="true" />
            {showLabels && <span className="ws-nav-label">Track Record</span>}
          </button>
        </div>

        {showLabels && recentTickers.length > 0 && (
          <div className="ws-nav-group">
            <div className="ws-nav-group-label">Recent</div>
            {recentTickers.map((tkr) => (
              <button
                key={tkr}
                type="button"
                className="ws-nav-item ws-recent-item"
                aria-current={page === "analyze" && activeTicker === tkr ? "page" : undefined}
                onClick={() => onSelectTicker(tkr)}
              >
                <span className="ws-recent-dot" aria-hidden="true" />
                <span className="ws-nav-label tabular">{tkr}</span>
              </button>
            ))}
          </div>
        )}
      </nav>

      <div className="ws-sidebar-footer">
        <ThemeToggle compact={!showLabels} onResolvedChange={onThemeChange} />
        <button
          type="button"
          className="ws-collapse-btn"
          onClick={onToggleCollapse}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed && !mobileOpen ? (
            <PanelLeftOpen size={15} strokeWidth={1.7} aria-hidden="true" />
          ) : (
            <>
              <PanelLeftClose size={15} strokeWidth={1.7} aria-hidden="true" />
              <span>Collapse sidebar</span>
            </>
          )}
        </button>
      </div>
    </aside>
  );
}
