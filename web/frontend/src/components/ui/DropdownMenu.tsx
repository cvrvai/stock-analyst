import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";

export interface DropdownMenuItem {
  id: string;
  label: string;
  description?: string;
  danger?: boolean;
  onSelect: () => void;
}

interface Props {
  label?: string;
  icon?: ReactNode;
  items: DropdownMenuItem[];
  align?: "left" | "right";
  variant?: "default" | "ghost" | "icon";
  ariaLabel?: string;
  showCaret?: boolean;
  disabled?: boolean;
}

export function DropdownMenu({
  label,
  icon,
  items,
  align = "left",
  variant = "default",
  ariaLabel,
  showCaret = true,
  disabled = false,
}: Props) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const itemRefs = useRef<(HTMLButtonElement | null)[]>([]);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function onMenuKeyDown(e: React.KeyboardEvent, idx: number) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      itemRefs.current[(idx + 1) % items.length]?.focus();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      itemRefs.current[(idx - 1 + items.length) % items.length]?.focus();
    }
  }

  const triggerCls =
    variant === "icon"
      ? "btn-icon"
      : variant === "ghost"
      ? "btn btn-ghost btn-sm"
      : "btn btn-sm";

  return (
    <div ref={wrapRef} className="dd-wrap">
      <button
        ref={triggerRef}
        type="button"
        className={triggerCls}
        disabled={disabled}
        aria-label={ariaLabel}
        aria-haspopup="menu"
        aria-expanded={open}
        title={ariaLabel}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setOpen(true);
            window.setTimeout(() => itemRefs.current[0]?.focus(), 0);
          }
        }}
      >
        {icon}
        {label && <span>{label}</span>}
        {showCaret && variant !== "icon" && <ChevronDown size={13} aria-hidden="true" />}
      </button>

      {open && (
        <div className={`dd-panel is-${align}`} role="menu" aria-label={ariaLabel || label}>
          {items.map((it, idx) => (
            <button
              key={it.id}
              ref={(el) => {
                itemRefs.current[idx] = el;
              }}
              type="button"
              role="menuitem"
              className={`dd-item${it.danger ? " is-danger" : ""}`}
              onKeyDown={(e) => onMenuKeyDown(e, idx)}
              onClick={() => {
                setOpen(false);
                it.onSelect();
              }}
            >
              <span>{it.label}</span>
              {it.description && <span className="dd-item-desc">{it.description}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
