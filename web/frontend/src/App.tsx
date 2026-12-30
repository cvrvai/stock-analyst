import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { AppShell } from "./components/layout/AppShell";
import { JobToastBar } from "./components/JobToastBar";
import type { DropdownMenuItem } from "./components/ui/DropdownMenu";
import { AiResearchView } from "./views/AiResearchView";
import { AlertsView } from "./views/AlertsView";
import { AutomationsView } from "./views/AutomationsView";
import { HomeView } from "./views/HomeView";
import { SavedView } from "./views/SavedView";
import { ScreenerView } from "./views/ScreenerView";
import { StockExplorerView, type AnalyzeTab } from "./views/StockExplorerView";
import { TrackRecordView } from "./views/TrackRecordView";
import type { JobRecord, NavPage, ResolvedTheme } from "./types";

const RECENT_KEY = "stock-analyst-recent-tickers";
const COLLAPSE_KEY = "stock-analyst-sidebar-collapsed";
const DEFAULT_RECENT = ["INTC", "AAPL", "NVDA", "MSFT"];

function loadRecent(): string[] {
  try {
    const raw = window.localStorage.getItem(RECENT_KEY);
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr) && arr.length > 0) return arr.slice(0, 6);
    }
  } catch {
    /* ignore */
  }
  return DEFAULT_RECENT;
}

export default function App() {
  const [page, setPage] = useState<NavPage>("analyze");
  const [selectedTicker, setSelectedTicker] = useState("INTC");
  const [analyzeInitialTab, setAnalyzeInitialTab] = useState<AnalyzeTab>("overview");
  const [theme, setTheme] = useState<ResolvedTheme>("light");
  const [savedTickers, setSavedTickers] = useState<Set<string>>(new Set());
  const [alertCount, setAlertCount] = useState(0);
  const [alertRefresh, setAlertRefresh] = useState(0);
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [dismissedIds, setDismissedIds] = useState<Set<string>>(new Set());
  const [refreshToken, setRefreshToken] = useState(0);
  const [screenerFocusToken, setScreenerFocusToken] = useState(0);

  const [recentTickers, setRecentTickers] = useState<string[]>(loadRecent);
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(COLLAPSE_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  // Header action state bridged from Analyze page
  const [headerMeta, setHeaderMeta] = useState<{
    company_name: string;
    sector: string;
    snapshotLabel: string | null;
    onSnapshot?: () => void;
    onRefresh?: () => void;
    onRunQuant?: (persist: boolean, showSma: boolean) => void;
  }>({ company_name: "", sector: "", snapshotLabel: null });

  const pushRecent = useCallback((tkr: string) => {
    const up = tkr.toUpperCase();
    setRecentTickers((prev) => {
      const next = [up, ...prev.filter((x) => x !== up)].slice(0, 6);
      try {
        window.localStorage.setItem(RECENT_KEY, JSON.stringify(next));
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  const syncAlerts = useCallback(async () => {
    try {
      const list = await api.alerts();
      setAlertCount(list.length);
      setAlertRefresh((n) => n + 1);
    } catch {
      /* ignore */
    }
  }, []);

  const syncSaved = useCallback(async () => {
    try {
      const res = await api.saved();
      setSavedTickers(new Set(res.stocks.map((s) => s.ticker)));
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    syncAlerts();
    syncSaved();
  }, [syncAlerts, syncSaved]);

  // Global keyboard shortcuts: Ctrl/Cmd+K (Command Palette), Shift+A (AI Screener)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
        return;
      }
      if (!e.shiftKey || e.ctrlKey || e.metaKey || e.altKey || e.key.toLowerCase() !== "a") return;
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toUpperCase();
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target?.isContentEditable) return;
      e.preventDefault();
      setPage("screener");
      setScreenerFocusToken((n) => n + 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const handleToggleCollapse = useCallback(() => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(COLLAPSE_KEY, next ? "1" : "0");
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  const handleToggleSave = useCallback(
    async (item: { ticker: string; company_name?: string; sector?: string }) => {
      const tkr = item.ticker.toUpperCase();
      if (savedTickers.has(tkr)) {
        await api.removeSavedStock(tkr);
      } else {
        await api.saveStock({
          ticker: tkr,
          company_name: item.company_name || tkr,
          sector: item.sector || "",
        });
      }
      await syncSaved();
    },
    [savedTickers, syncSaved]
  );

  const hasActiveJobs = jobs.some((j) => j.status === "queued" || j.status === "running");

  useEffect(() => {
    if (!hasActiveJobs) return;
    const timer = window.setInterval(async () => {
      try {
        const list = await api.jobs();
        setJobs((prev) => {
          const prevActive = new Set(
            prev.filter((j) => j.status === "queued" || j.status === "running").map((j) => j.job_id)
          );
          const finishedNow = list.some(
            (j) => prevActive.has(j.job_id) && (j.status === "completed" || j.status === "failed")
          );
          if (finishedNow) setRefreshToken((n) => n + 1);
          return list;
        });
      } catch {
        /* ignore */
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [hasActiveJobs]);

  const handleJobStarted = useCallback((job: JobRecord) => {
    setJobs((prev) => [job, ...prev.filter((p) => p.job_id !== job.job_id)]);
  }, []);

  const handleSelectTicker = useCallback(
    (tkr: string, tab: AnalyzeTab = "overview") => {
      const up = tkr.toUpperCase();
      setSelectedTicker(up);
      setAnalyzeInitialTab(tab);
      pushRecent(up);
      setPage("analyze");
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    [pushRecent]
  );

  const handleAnalyzeTickerChange = useCallback(
    (t: string) => {
      const up = t.toUpperCase();
      setSelectedTicker(up);
      pushRecent(up);
    },
    [pushRecent]
  );

  const moreItems = useMemo<DropdownMenuItem[]>(() => {
    if (page !== "analyze") return [];
    const items: DropdownMenuItem[] = [];
    if (headerMeta.onRefresh) {
      items.push({
        id: "refresh",
        label: "Refresh market data",
        description: "Reload latest quote & analysis",
        onSelect: headerMeta.onRefresh,
      });
    }
    items.push({
      id: "gemini",
      label: "Open Gemini Research",
      description: `Read ${selectedTicker} research document`,
      onSelect: () => handleSelectTicker(selectedTicker, "gemini"),
    });
    if (headerMeta.onRunQuant) {
      items.push({
        id: "quant",
        label: "Run quantitative report",
        description: "Generate preview HTML/PNG report",
        onSelect: () => headerMeta.onRunQuant?.(false, false),
      });
      items.push({
        id: "quant-persist",
        label: "Log prediction to Track Record",
        description: "Save immutable forecast snapshot",
        onSelect: () => headerMeta.onRunQuant?.(true, false),
      });
    }
    return items;
  }, [page, headerMeta, selectedTicker, handleSelectTicker]);

  const visibleJobs = jobs.filter((j) => !dismissedIds.has(j.job_id)).slice(0, 3);

  return (
    <>
      <AppShell
        page={page}
        activeTicker={selectedTicker}
        isSaved={savedTickers.has(selectedTicker)}
        snapshotLabel={headerMeta.snapshotLabel}
        moreItems={moreItems}
        savedCount={savedTickers.size}
        alertCount={alertCount}
        recentTickers={recentTickers}
        collapsed={sidebarCollapsed}
        mobileOpen={mobileOpen}
        paletteOpen={paletteOpen}
        onNavigate={(p) => {
          setPage(p);
          window.scrollTo({ top: 0 });
        }}
        onSelectTicker={(t) => handleSelectTicker(t)}
        onToggleCollapse={handleToggleCollapse}
        onSetMobileOpen={setMobileOpen}
        onSetPaletteOpen={setPaletteOpen}
        onThemeChange={setTheme}
        onToggleSave={() =>
          handleToggleSave({
            ticker: selectedTicker,
            company_name: headerMeta.company_name,
            sector: headerMeta.sector,
          })
        }
        onSaveSnapshot={headerMeta.onSnapshot}
      >
        {page === "home" && (
          <HomeView
            theme={theme}
            recentTickers={recentTickers}
            alertCount={alertCount}
            savedCount={savedTickers.size}
            savedTickers={savedTickers}
            onToggleSave={handleToggleSave}
            onSelectTicker={(t) => handleSelectTicker(t)}
            onNavigate={setPage}
          />
        )}
        {page === "screener" && (
          <ScreenerView
            savedTickers={savedTickers}
            onToggleSave={handleToggleSave}
            onSelectTicker={(t) => handleSelectTicker(t)}
            focusToken={screenerFocusToken}
          />
        )}
        {page === "analyze" && (
          <StockExplorerView
            ticker={selectedTicker}
            initialTab={analyzeInitialTab}
            theme={theme}
            isSaved={savedTickers.has(selectedTicker)}
            onToggleSave={handleToggleSave}
            onTickerChange={handleAnalyzeTickerChange}
            onJobStarted={handleJobStarted}
            onAlertChanged={syncAlerts}
          />
        )}
        {page === "ai-research" && (
          <AiResearchView onSelectTicker={(t) => handleSelectTicker(t, "gemini")} />
        )}
        {page === "automations" && (
          <AutomationsView onJobStarted={handleJobStarted} refreshToken={refreshToken} />
        )}
        {page === "saved" && (
          <SavedView
            onSelectTicker={(t) => handleSelectTicker(t)}
            onSavedChanged={syncSaved}
          />
        )}
        {page === "alerts" && (
          <AlertsView
            onSelectTicker={(t) => handleSelectTicker(t)}
            onAlertsChanged={(c) => setAlertCount(c)}
            refreshToken={alertRefresh}
          />
        )}
        {page === "track" && (
          <TrackRecordView
            theme={theme}
            onSelectTicker={(t) => handleSelectTicker(t)}
            onJobStarted={handleJobStarted}
            refreshToken={refreshToken}
          />
        )}
      </AppShell>

      <JobToastBar
        jobs={visibleJobs}
        onDismiss={(id) => setDismissedIds((prev) => new Set(prev).add(id))}
      />
    </>
  );
}
