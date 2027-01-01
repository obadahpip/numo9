"use client";

/**
 * Top-bar language switcher (X-01-T11, Phase 6 §3.1): `EN | FR`, one click, next to the
 * notifications. Each option names its language in that language (`lang` on the option, so screen
 * readers pronounce "Français" in French) and is a toggle button (`aria-pressed`). The app does
 * the switching (saves the profile, re-renders without a page load) and passes `busy` meanwhile.
 */
import { useGlide } from "../craft/useGlide";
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
  const { list, pill } = useGlide<HTMLDivElement>({ watch: value });
  return (
    <div
      ref={list}
      role="group"
      aria-label={label}
      aria-busy={busy || undefined}
      title={shortcut ? `${label} (${shortcut})` : label}
      data-shell="language"
      className="group relative inline-flex shrink-0 items-center rounded-[0.75rem] bg-tone-tint p-[3px]"
    >
      <span ref={pill} aria-hidden="true" className="n9-glide rounded-[0.5625rem] bg-surface" />
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            lang={option.value}
            aria-pressed={active}
            data-glide={active ? "on" : undefined}
            disabled={busy && !active}
            onClick={() => {
              if (!active) onChange(option.value);
            }}
            className={cn(
              "relative min-h-[2.125rem] min-w-[2.375rem] rounded-[0.5625rem] px-2 text-xs font-semibold text-fg",
              active
                ? "group-[:not([data-glide-ready])]:bg-surface"
                : "opacity-75 hover:opacity-100 disabled:opacity-50",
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
