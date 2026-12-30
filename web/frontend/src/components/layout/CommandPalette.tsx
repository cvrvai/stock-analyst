import { useEffect, useMemo, useRef, useState } from "react";
import {
  BarChart3,
  Bell,
  Bookmark,
  Clock,
  FileText,
  Home,
  LineChart,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { api } from "../../api";
import type { NavPage, SearchHit } from "../../types";

interface Props {
  open: boolean;
  recentTickers: string[];
  onClose: () => void;
  onSelectTicker: (ticker: string) => void;
  onNavigate: (page: NavPage) => void;
}

interface CmdItem {
  id: string;
  group: "Stocks" | "Recent" | "Navigate";
  label: string;
  sub?: string;
  icon: React.ReactNode;
  run: () => void;
}

const NAV_COMMANDS: { key: NavPage; label: string; sub: string; icon: React.ReactNode }[] = [
  { key: "home", label: "Home", sub: "Workspace overview", icon: <Home size={15} strokeWidth={1.7} /> },
  { key: "screener", label: "AI Screener", sub: "Natural-language scans (Shift+A)", icon: <SlidersHorizontal size={15} strokeWidth={1.7} /> },
  { key: "analyze", label: "Analyze", sub: "Research document & chart", icon: <LineChart size={15} strokeWidth={1.7} /> },
  { key: "ai-research", label: "Gemini Research", sub: "Published briefings & notes", icon: <FileText size={15} strokeWidth={1.7} /> },
  { key: "saved", label: "Watchlist", sub: "Saved stocks, snapshots & reports", icon: <Bookmark size={15} strokeWidth={1.7} /> },
  { key: "alerts", label: "Alerts", sub: "Price & confirmation alerts", icon: <Bell size={15} strokeWidth={1.7} /> },
  { key: "automations", label: "Automations", sub: "Schedules & execution logs", icon: <Clock size={15} strokeWidth={1.7} /> },
  { key: "track", label: "Track Record", sub: "Predictions & model evaluation", icon: <BarChart3 size={15} strokeWidth={1.7} /> },
];

export function CommandPalette({ open, recentTickers, onClose, onSelectTicker, onNavigate }: Props) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [activeIdx, setActiveIdx] = useState(0);

  // Manage native modal <dialog> cleanly
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open) {
      setQuery("");
      setHits([]);
      setActiveIdx(0);
      if (!dlg.open) dlg.showModal();
      window.setTimeout(() => inputRef.current?.focus(), 0);
    } else if (dlg.open) {
      dlg.close();
    }
  }, [open]);

  // Light-dismiss fallback for browsers without closedBy (Safari)
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    const outside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let downOut = false;
    const onDown = (e: PointerEvent) => {
      downOut = outside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (downOut && outside(e)) dlg.close();
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const q = query.trim();
    if (!q) {
      setHits([]);
      return;
    }
    const timer = window.setTimeout(() => {
      api
        .search(q)
        .then((res) => setHits(res.slice(0, 8)))
        .catch(() => setHits([]));
    }, 120);
    return () => window.clearTimeout(timer);
  }, [open, query]);

  const items = useMemo<CmdItem[]>(() => {
    const q = query.trim().toLowerCase();
    const out: CmdItem[] = [];

    if (q) {
      for (const h of hits) {
        out.push({
          id: `stk-${h.ticker}`,
          group: "Stocks",
          label: `${h.ticker}  —  ${h.company_name}`,
          sub: h.sector,
          icon: <LineChart size={15} strokeWidth={1.7} />,
          run: () => {
            onSelectTicker(h.ticker);
            onClose();
          },
        });
      }
      // Allow jumping directly to an arbitrary typed ticker symbol
      if (/^[a-z]{1,6}([.-][a-z])?$/i.test(query.trim()) && !hits.some((h) => h.ticker.toLowerCase() === q)) {
        const up = query.trim().toUpperCase();
        out.push({
          id: `direct-${up}`,
          group: "Stocks",
          label: `Open ${up}`,
          sub: "Analyze symbol",
          icon: <LineChart size={15} strokeWidth={1.7} />,
          run: () => {
            onSelectTicker(up);
            onClose();
          },
        });
      }
    } else {
      for (const tkr of recentTickers.slice(0, 5)) {
        out.push({
          id: `rec-${tkr}`,
          group: "Recent",
          label: tkr,
          sub: "Recently analyzed",
          icon: <LineChart size={15} strokeWidth={1.7} />,
          run: () => {
            onSelectTicker(tkr);
            onClose();
          },
        });
      }
    }

    for (const n of NAV_COMMANDS) {
      if (!q || n.label.toLowerCase().includes(q) || n.sub.toLowerCase().includes(q)) {
        out.push({
          id: `nav-${n.key}`,
          group: "Navigate",
          label: n.label,
          sub: n.sub,
          icon: n.icon,
          run: () => {
            onNavigate(n.key);
            onClose();
          },
        });
      }
    }
    return out;
  }, [query, hits, recentTickers, onSelectTicker, onNavigate, onClose]);

  useEffect(() => {
    setActiveIdx(0);
  }, [query, hits.length]);

  function onInputKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIdx((i) => (items.length ? (i + 1) % items.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIdx((i) => (items.length ? (i - 1 + items.length) % items.length : 0));
    } else if (e.key === "Enter" && items[activeIdx]) {
      e.preventDefault();
      items[activeIdx].run();
    }
  }

  const groups = useMemo(() => {
    const map = new Map<string, { item: CmdItem; idx: number }[]>();
    items.forEach((item, idx) => {
      const list = map.get(item.group) || [];
      list.push({ item, idx });
      map.set(item.group, list);
    });
    return [...map.entries()];
  }, [items]);

  return (
    <dialog
      ref={dialogRef}
      className="cmd-dialog"
      aria-label="Search stocks and navigate workspace"
      onClose={onClose}
      {...({ closedby: "any" } as any)}
    >
      <div className="cmd-search-row">
        <Search size={16} className="muted" aria-hidden="true" />
        <input
          ref={inputRef}
          className="cmd-input"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onInputKeyDown}
          placeholder="Search ticker, company, or page…"
          autoComplete="off"
        />
        <kbd className="ws-kbd">Esc</kbd>
      </div>

      <div className="cmd-list" role="listbox" aria-label="Search results">
        {groups.length === 0 ? (
          <div className="empty-state" style={{ padding: "18px 12px" }}>
            <span className="secondary">No matching stocks or pages.</span>
          </div>
        ) : (
          groups.map(([gName, rows]) => (
            <div key={gName}>
              <div className="cmd-group-label">{gName}</div>
              {rows.map(({ item, idx }) => (
                <button
                  key={item.id}
                  type="button"
                  role="option"
                  aria-selected={idx === activeIdx}
                  className={`cmd-item${idx === activeIdx ? " is-active" : ""}`}
                  onMouseEnter={() => setActiveIdx(idx)}
                  onClick={item.run}
                >
                  <span className="cmd-item-left">
                    <span className="muted">{item.icon}</span>
                    <span>{item.label}</span>
                  </span>
                  {item.sub && <span className="cmd-item-sub">{item.sub}</span>}
                </button>
              ))}
            </div>
          ))
        )}
      </div>

      <div className="cmd-footer">
        <span>↑↓ Navigate</span>
        <span>↵ Open</span>
        <span>Esc Close</span>
      </div>
    </dialog>
  );
}
