import { useCallback, useEffect, useState } from "react";
import { Activity, Bookmark, Home, LineChart, ShieldCheck, Sparkles } from "lucide-react";
import { api } from "./api";
import { ThemeToggle } from "./components/ThemeToggle";
import { JobToastBar } from "./components/JobToastBar";
import { HomeView } from "./views/HomeView";
import { ScreenerView } from "./views/ScreenerView";
import { StockExplorerView } from "./views/StockExplorerView";
import { SavedView } from "./views/SavedView";
import { TrackRecordView } from "./views/TrackRecordView";
import type { JobRecord, NavPage, ResolvedTheme } from "./types";

const NAV_ITEMS: { key: NavPage; label: string; icon: React.ReactNode; kbd?: string }[] = [
  { key: "home", label: "Home", icon: <Home size={16} aria-hidden="true" /> },
  { key: "screener", label: "AI Screener", icon: <Sparkles size={16} aria-hidden="true" />, kbd: "⇧A" },
  { key: "analyze", label: "Analyze", icon: <LineChart size={16} aria-hidden="true" /> },
  { key: "saved", label: "Saved", icon: <Bookmark size={16} aria-hidden="true" /> },
  { key: "track", label: "Track Record", icon: <ShieldCheck size={16} aria-hidden="true" /> },
];

export default function App() {
  const [page, setPage] = useState<NavPage>("home");
  const [selectedTicker, setSelectedTicker] = useState("INTC");
  const [theme, setTheme] = useState<ResolvedTheme>("light");
  const [savedTickers, setSavedTickers] = useState<Set<string>>(new Set());
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [dismissedIds, setDismissedIds] = useState<Set<string>>(new Set());
  const [refreshToken, setRefreshToken] = useState(0);
  const [screenerFocusToken, setScreenerFocusToken] = useState(0);

  // Global TradingView shortcut: Shift + A opens AI Screener and focuses prompt input
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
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

  const syncSaved = useCallback(async () => {
    try {
      const res = await api.saved();
      setSavedTickers(new Set(res.stocks.map((s) => s.ticker)));
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    syncSaved();
  }, [syncSaved]);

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

  const handleSelectTicker = useCallback((tkr: string) => {
    setSelectedTicker(tkr.toUpperCase());
    setPage("analyze");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const visibleJobs = jobs.filter((j) => !dismissedIds.has(j.job_id)).slice(0, 3);

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Activity size={16} aria-hidden="true" />
          </div>
          <div>
            <div>Stock Analyst</div>
            <div className="brand-sub">Research App</div>
          </div>
        </div>

        <nav className="sidebar-nav" aria-label="Primary">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.key}
              type="button"
              className="side-nav-btn"
              aria-current={page === item.key ? "page" : undefined}
              onClick={() => setPage(item.key)}
            >
              {item.icon}
              <span>{item.label}</span>
              {item.kbd && <span className="nav-count mono">{item.kbd}</span>}
              {item.key === "saved" && savedTickers.size > 0 && (
                <span className="nav-count">{savedTickers.size}</span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <ThemeToggle onResolvedChange={setTheme} />
          <div className="card-sub sidebar-disclaimer" style={{ fontSize: 11 }}>
            Research only · Not financial advice · Free delayed data
          </div>
        </div>
      </aside>

      <div className="workspace-area">
        <main className="workspace-main">
          {page === "home" && (
            <HomeView
              theme={theme}
              savedTickers={savedTickers}
              onToggleSave={handleToggleSave}
              onSelectTicker={handleSelectTicker}
            />
          )}
          {page === "screener" && (
            <ScreenerView
              savedTickers={savedTickers}
              onToggleSave={handleToggleSave}
              onSelectTicker={handleSelectTicker}
              focusToken={screenerFocusToken}
            />
          )}
          {page === "analyze" && (
            <StockExplorerView
              ticker={selectedTicker}
              theme={theme}
              savedTickers={savedTickers}
              onToggleSave={handleToggleSave}
              onTickerChange={setSelectedTicker}
              onJobStarted={handleJobStarted}
            />
          )}
          {page === "saved" && (
            <SavedView onSelectTicker={handleSelectTicker} onSavedChanged={syncSaved} />
          )}
          {page === "track" && (
            <TrackRecordView
              theme={theme}
              onSelectTicker={handleSelectTicker}
              onJobStarted={handleJobStarted}
              refreshToken={refreshToken}
            />
          )}
        </main>
      </div>

      <JobToastBar
        jobs={visibleJobs}
        onDismiss={(id) => setDismissedIds((prev) => new Set(prev).add(id))}
      />
    </div>
  );
}
