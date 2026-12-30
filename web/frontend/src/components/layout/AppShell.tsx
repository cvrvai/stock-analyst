import { useEffect, type ReactNode } from "react";
import { Sidebar } from "./Sidebar";
import { TopHeader } from "./TopHeader";
import { CommandPalette } from "./CommandPalette";
import type { DropdownMenuItem } from "../ui/DropdownMenu";
import type { NavPage, ResolvedTheme } from "../../types";

interface Props {
  page: NavPage;
  activeTicker: string;
  isSaved: boolean;
  snapshotLabel: string | null;
  moreItems: DropdownMenuItem[];
  savedCount: number;
  alertCount: number;
  recentTickers: string[];
  collapsed: boolean;
  mobileOpen: boolean;
  paletteOpen: boolean;
  onNavigate: (page: NavPage) => void;
  onSelectTicker: (ticker: string) => void;
  onToggleCollapse: () => void;
  onSetMobileOpen: (open: boolean) => void;
  onSetPaletteOpen: (open: boolean) => void;
  onThemeChange: (theme: ResolvedTheme) => void;
  onToggleSave?: () => void;
  onSaveSnapshot?: () => void;
  children: ReactNode;
}

export function AppShell({
  page,
  activeTicker,
  isSaved,
  snapshotLabel,
  moreItems,
  savedCount,
  alertCount,
  recentTickers,
  collapsed,
  mobileOpen,
  paletteOpen,
  onNavigate,
  onSelectTicker,
  onToggleCollapse,
  onSetMobileOpen,
  onSetPaletteOpen,
  onThemeChange,
  onToggleSave,
  onSaveSnapshot,
  children,
}: Props) {
  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onSetMobileOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [mobileOpen, onSetMobileOpen]);

  const shellCls = `ws-shell${collapsed ? " is-collapsed" : ""}${mobileOpen ? " is-mobile-open" : ""}`;

  return (
    <div className={shellCls}>
      {mobileOpen && (
        <div
          className="ws-drawer-backdrop"
          aria-hidden="true"
          onClick={() => onSetMobileOpen(false)}
        />
      )}

      <Sidebar
        page={page}
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        savedCount={savedCount}
        alertCount={alertCount}
        recentTickers={recentTickers}
        activeTicker={activeTicker}
        onNavigate={(p) => {
          onNavigate(p);
          onSetMobileOpen(false);
        }}
        onSelectTicker={(t) => {
          onSelectTicker(t);
          onSetMobileOpen(false);
        }}
        onOpenSearch={() => {
          onSetMobileOpen(false);
          onSetPaletteOpen(true);
        }}
        onToggleCollapse={onToggleCollapse}
        onThemeChange={onThemeChange}
      />

      <div className="ws-main-col">
        <TopHeader
          page={page}
          activeTicker={activeTicker}
          isSaved={isSaved}
          snapshotLabel={snapshotLabel}
          moreItems={moreItems}
          onNavigate={onNavigate}
          onOpenMobileNav={() => onSetMobileOpen(true)}
          onOpenSearch={() => onSetPaletteOpen(true)}
          onToggleSave={onToggleSave}
          onSaveSnapshot={onSaveSnapshot}
        />

        <main className="ws-content">{children}</main>
      </div>

      <CommandPalette
        open={paletteOpen}
        recentTickers={recentTickers}
        onClose={() => onSetPaletteOpen(false)}
        onSelectTicker={onSelectTicker}
        onNavigate={onNavigate}
      />
    </div>
  );
}
