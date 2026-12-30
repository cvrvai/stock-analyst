import { useEffect, useState } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import type { ResolvedTheme, ThemePref } from "../types";

function getSystemTheme(): ResolvedTheme {
  if (typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    return "dark";
  }
  return "light";
}

function getStoredPref(): ThemePref {
  try {
    const val = localStorage.getItem("color-scheme");
    if (val === "light") return "light";
    if (val === "dark") return "dark";
  } catch {
    /* ignore */
  }
  return "system";
}

function applyPref(pref: ThemePref): ResolvedTheme {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const content = pref === "system" ? "light dark" : pref;
  if (meta) meta.setAttribute("content", content);
  try {
    if (pref === "system") localStorage.removeItem("color-scheme");
    else localStorage.setItem("color-scheme", pref);
  } catch {
    /* ignore */
  }
  return pref === "system" ? getSystemTheme() : pref;
}

interface Props {
  onResolvedChange: (theme: ResolvedTheme) => void;
}

export function ThemeToggle({ onResolvedChange }: Props) {
  const [pref, setPref] = useState<ThemePref>(() => {
    try {
      const val = localStorage.getItem("color-scheme");
      if (val === "light" || val === "dark") return val;
    } catch {
      /* ignore */
    }
    return "light";
  });

  useEffect(() => {
    const resolved = applyPref(pref);
    onResolvedChange(resolved);
  }, [pref, onResolvedChange]);

  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === "color-scheme") {
        setPref(getStoredPref());
      }
    };
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onMq = () => {
      if (pref === "system") onResolvedChange(getSystemTheme());
    };
    window.addEventListener("storage", onStorage);
    mq.addEventListener("change", onMq);
    return () => {
      window.removeEventListener("storage", onStorage);
      mq.removeEventListener("change", onMq);
    };
  }, [pref, onResolvedChange]);

  return (
    <div className="theme-control" role="group" aria-label="Color theme">
      <button
        type="button"
        className="theme-btn"
        aria-pressed={pref === "light"}
        onClick={() => setPref("light")}
        title="Light theme"
      >
        <Sun size={13} aria-hidden="true" />
        <span>Light</span>
      </button>
      <button
        type="button"
        className="theme-btn"
        aria-pressed={pref === "dark"}
        onClick={() => setPref("dark")}
        title="Dark theme"
      >
        <Moon size={13} aria-hidden="true" />
        <span>Dark</span>
      </button>
      <button
        type="button"
        className="theme-btn"
        aria-pressed={pref === "system"}
        onClick={() => setPref("system")}
        title="Follow system theme"
      >
        <Monitor size={13} aria-hidden="true" />
        <span className="sr-only">System</span>
      </button>
    </div>
  );
}
