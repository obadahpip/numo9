"use client";

/**
 * Top-bar language switcher (X-01-T11, Phase 6 §3.1): `EN | FR`, one click, next to the
 * notifications. Each option names its language in that language (`lang` on the option, so screen
 * readers pronounce "Français" in French) and is a toggle button (`aria-pressed`). The app does
 * the switching (saves the profile, re-renders without a page load) and passes `busy` meanwhile.
 */
import { cn } from "../primitives/cn";

export interface LanguageOption {
  /** Locale code, e.g. `fr-CA`. */
  value: string;
  /** Short label shown in the bar: `EN`, `FR`. */
  short: string;
  /** Full name in its own language: `English (Canada)`, `Français (Canada)`. */
  name: string;
}

export interface LanguageSwitcherProps {
  /** Accessible name of the group, e.g. "Language" / "Langue". */
  label: string;
  options: LanguageOption[];
  value: string;
  onChange: (value: string) => void;
  busy?: boolean;
  /** Shortcut hint added to the group's title, e.g. "Alt+L". */
  shortcut?: string;
}

export function LanguageSwitcher({
  label,
  options,
  value,
  onChange,
  busy = false,
  shortcut,
}: LanguageSwitcherProps) {
  return (
    <div
      role="group"
      aria-label={label}
      aria-busy={busy || undefined}
      title={shortcut ? `${label} (${shortcut})` : label}
      data-shell="language"
      className="inline-flex shrink-0 items-center rounded-md border border-border bg-surface-subtle p-0.5"
    >
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            lang={option.value}
            aria-pressed={active}
            disabled={busy && !active}
            onClick={() => {
              if (!active) onChange(option.value);
            }}
            className={cn(
              "min-h-8 min-w-9 rounded px-2 text-sm font-medium transition-colors",
              active
                ? "bg-surface-inverse text-fg-inverse"
                : "text-fg-muted hover:bg-surface-muted hover:text-fg disabled:opacity-60",
            )}
          >
            {/* The name is the language's full name; the short code is what shows. No aria-label,
                so the visible text never contradicts the accessible name (axe
                label-content-name-mismatch, WCAG 2.5.3). */}
            <span aria-hidden="true">{option.short}</span>
            <span className="sr-only">{option.name}</span>
          </button>
        );
      })}
    </div>
  );
}
