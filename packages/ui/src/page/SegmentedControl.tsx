"use client";

import {
  useCallback,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import { cn } from "../primitives/cn";

/**
 * Segmented control (Z-02-T03, "tap pill glide"): one choice among 2–5 short options — report
 * period, accounting / tax book, monthly / annual, list / grid. A radio group: Tab enters it on the
 * chosen option, ←/→ (and ↑/↓) move and choose, Home/End jump. The pill glides to the chosen
 * option (`prefers-reduced-motion` turns the movement off globally).
 *
 * For views of one record use `Tabs`; for module navigation the sidebar.
 */

export interface SegmentedOption<V extends string = string> {
  value: V;
  label: string;
  disabled?: boolean;
}

export interface SegmentedControlProps<V extends string = string> {
  /** Accessible name of the group, e.g. "Book". */
  label: string;
  options: SegmentedOption<V>[];
  value: V;
  onChange: (value: V) => void;
  size?: "sm" | "md";
  className?: string;
}

export function SegmentedControl<V extends string = string>({
  label,
  options,
  value,
  onChange,
  size = "md",
  className,
}: SegmentedControlProps<V>) {
  const refs = useRef(new Map<V, HTMLButtonElement>());
  const [pill, setPill] = useState<{ x: number; width: number } | null>(null);

  const measure = useCallback(() => {
    const button = refs.current.get(value);
    if (button) setPill({ x: button.offsetLeft, width: button.offsetWidth });
  }, [value]);

  useLayoutEffect(() => {
    measure();
    const root = refs.current.get(value)?.parentElement;
    if (!root || typeof ResizeObserver === "undefined") return;
    // Labels change width with the language and the font loading: follow them.
    const observer = new ResizeObserver(measure);
    observer.observe(root);
    return () => observer.disconnect();
  }, [measure, value]);

  const enabled = options.filter((option) => !option.disabled);

  const onKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    const index = enabled.findIndex((option) => option.value === value);
    const rtl = getComputedStyle(event.currentTarget).direction === "rtl";
    let next: number | null = null;
    switch (event.key) {
      case "ArrowRight":
        next = index + (rtl ? -1 : 1);
        break;
      case "ArrowLeft":
        next = index + (rtl ? 1 : -1);
        break;
      case "ArrowDown":
        next = index + 1;
        break;
      case "ArrowUp":
        next = index - 1;
        break;
      case "Home":
        next = 0;
        break;
      case "End":
        next = enabled.length - 1;
        break;
      default:
        return;
    }
    event.preventDefault();
    const option = enabled[(next + enabled.length) % enabled.length];
    if (!option) return;
    onChange(option.value);
    refs.current.get(option.value)?.focus();
  };

  return (
    <div
      role="radiogroup"
      aria-label={label}
      data-component="segmented-control"
      onKeyDown={onKeyDown}
      className={cn(
        "relative inline-flex max-w-full items-center overflow-x-auto rounded-[0.8125rem] bg-tone-tint p-[3px] [scrollbar-width:none]",
        className,
      )}
    >
      {pill ? (
        <span
          aria-hidden="true"
          data-segmented-pill=""
          className="pointer-events-none absolute inset-y-[3px] rounded-[0.625rem] bg-surface shadow-elevation-1 transition-[transform,width] duration-[var(--n9-motion-duration-glide)] ease-standard"
          style={{ left: 0, width: pill.width, transform: `translateX(${pill.x}px)` }}
        />
      ) : null}
      {options.map((option) => {
        const checked = option.value === value;
        return (
          <button
            key={option.value}
            ref={(node) => {
              if (node) refs.current.set(option.value, node);
              else refs.current.delete(option.value);
            }}
            type="button"
            role="radio"
            aria-checked={checked}
            tabIndex={checked ? 0 : -1}
            disabled={option.disabled}
            data-value={option.value}
            onClick={() => {
              if (!checked) onChange(option.value);
            }}
            className={cn(
              "relative z-10 rounded-[0.625rem] px-3.5 font-medium whitespace-nowrap transition-colors duration-[var(--n9-motion-duration-fast)]",
              size === "sm" ? "h-7 text-xs" : "h-[2.125rem] text-sm max-lg:h-10",
              checked ? "text-fg" : "text-fg-muted hover:text-fg",
              // Before the first measurement the chosen option has its own background.
              checked && !pill && "bg-surface",
              "disabled:cursor-not-allowed disabled:opacity-50",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
