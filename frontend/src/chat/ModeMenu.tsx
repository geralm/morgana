import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Icon } from "../shared/Icon";
import { useI18n } from "../shared/i18n/I18n";
import type { Mode } from "../types/api";

const MODES: Mode[] = ["planning", "pilot", "automatic"];

/** Planning / Pilot / Automatic, picked from the message box's toolbar (FR-MOD-1, DL-175): a plain button with the
 * current mode opens a menu upward, each mode with what it means. The server enforces the mode (NFR-1). */
export function ModeMenu({ mode, disabled, onChange }: {
  mode: Mode;
  disabled: boolean;
  onChange: (mode: Mode) => void;
}) {
  const i18n = useI18n();
  const [open, setOpen] = useState(false);
  const holder = useRef<HTMLDivElement>(null);
  const items = useRef<(HTMLButtonElement | null)[]>([]);

  useEffect(() => {
    if (!open) return;
    items.current[MODES.indexOf(mode)]?.focus();
    const away = (event: PointerEvent) => {
      if (!holder.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open, mode]);

  function pick(next: Mode) {
    setOpen(false);
    if (next !== mode) onChange(next);
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const at = items.current.findIndex((item) => item === document.activeElement);
    if (event.key === "Escape") {
      setOpen(false);
      holder.current?.querySelector<HTMLButtonElement>(".mode-button")?.focus();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : MODES.length - 1;
      items.current[(Math.max(at, 0) + step) % MODES.length]?.focus();
    }
  }

  return (
    <div className="mode-menu" ref={holder} onKeyDown={onKeyDown}>
      <button type="button" className="mode-button" aria-haspopup="menu" aria-expanded={open} disabled={disabled}
        aria-label={`${i18n.t("mode.label")}: ${i18n.t(`mode.${mode}`)}`} onClick={() => setOpen(!open)}>
        {i18n.t(`mode.${mode}`)}
        <span className={`chevron ${open ? "up" : ""}`} aria-hidden="true">▾</span>
      </button>
      {open && (
        <div className="mode-list" role="menu" aria-label={i18n.t("mode.label")}>
          {MODES.map((value, i) => (
            <button key={value} ref={(el) => { items.current[i] = el; }} type="button" role="menuitemradio"
              aria-checked={mode === value} className={mode === value ? "current" : ""} onClick={() => pick(value)}>
              <span className="mode-name">{i18n.t(`mode.${value}`)}</span>
              <small>{i18n.t(`mode.${value}.hint`)}</small>
              {mode === value && <span className="mode-check"><Icon name="check" size={18} /></span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
