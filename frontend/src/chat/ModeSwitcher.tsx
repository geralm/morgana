import { useI18n } from "../shared/i18n/I18n";
import type { Mode } from "../types/api";

const MODES: Mode[] = ["planning", "pilot", "automatic"];

/** Planning / Pilot / Automatic in the chat header (FR-MOD-1). The server enforces the mode (NFR-1). */
export function ModeSwitcher({ mode, disabled, onChange }: {
  mode: Mode;
  disabled: boolean;
  onChange: (mode: Mode) => void;
}) {
  const i18n = useI18n();
  return (
    <div className="mode-switcher" role="radiogroup" aria-label={i18n.t("mode.label")}>
      {MODES.map((value) => (
        <button key={value} type="button" role="radio" aria-checked={mode === value} disabled={disabled}
          className={mode === value ? "selected" : ""} title={i18n.t(`mode.${value}.hint`)}
          onClick={() => mode !== value && onChange(value)}>
          {i18n.t(`mode.${value}`)}
        </button>
      ))}
    </div>
  );
}
