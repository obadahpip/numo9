"use client";

import type { KeyboardEvent, ReactNode } from "react";

import { useGlide } from "../craft/useGlide";
import { cn } from "./cn";
import { TAB, TAB_LIST, TAB_PILL } from "./Tabs";

export interface TabStripItem<V extends string = string> {
  value: V;
  label: ReactNode;
  /** Shown after the label in a quieter weight, e.g. how many invoices the tab holds. */
  count?: ReactNode;
  /** Something in this tab needs attention (overdue): the label takes the danger colour. */
  attention?: boolean;
  disabled?: boolean;
}

export interface TabStripProps<V extends string = string> {
  /** Accessible name of the tab list. */
  label: string;
  items: TabStripItem<V>[];
  value: V;
  onChange: (value: V) => void;
  /** Ids for the pairing with the panel: tabs are `<idBase>-tab-<value>`. */
  idBase: string;
  /** Id of the panel the tabs control. */
  panelId: string;
  className?: string;
}

/**
 * A row of tabs over one panel the caller draws (Z-03) — a list that reloads per status, for
 * instance. Same look and the same gliding pill as `Tabs`; ←/→, Home and End move and choose.
 */
export function TabStrip<V extends string = string>({
  label,
  items,
  value,
  onChange,
  idBase,
  panelId,
  className,
}: TabStripProps<V>) {
  const { list, pill } = useGlide<HTMLDivElement>({
    selector: '[role="tab"][aria-selected="true"]',
    watch: `${value}|${items.length}`,
  });
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const open = items.filter((item) => !item.disabled);
    const at = open.findIndex((item) => item.value === value);
    const rtl = getComputedStyle(event.currentTarget).direction === "rtl";
    const moves: Record<string, number> = {
      ArrowRight: at + (rtl ? -1 : 1),
      ArrowLeft: at + (rtl ? 1 : -1),
      Home: 0,
      End: open.length - 1,
    };
    if (!(event.key in moves)) return;
    event.preventDefault();
    const next = open[(moves[event.key]! + open.length) % open.length];
    if (!next) return;
    onChange(next.value);
    document.getElementById(`${idBase}-tab-${next.value}`)?.focus();
  };
  return (
    <div
      ref={list}
      role="tablist"
      aria-label={label}
      onKeyDown={onKeyDown}
      className={cn(TAB_LIST, className)}
    >
      <span ref={pill} aria-hidden="true" className={TAB_PILL} />
      {items.map((item) => {
        const chosen = item.value === value;
        return (
          <button
            key={item.value}
            type="button"
            role="tab"
            id={`${idBase}-tab-${item.value}`}
            aria-selected={chosen}
            aria-controls={panelId}
            tabIndex={chosen ? 0 : -1}
            disabled={item.disabled}
            data-tab={item.value}
            onClick={() => onChange(item.value)}
            className={cn(
              TAB,
              chosen && "font-semibold text-fg",
              chosen && "group-[:not([data-glide-ready])]/tabs:bg-tone-note",
              item.attention && "text-fg-danger hover:text-fg-danger",
            )}
          >
            {item.label}
            {item.count !== undefined ? (
              <span className="text-xs font-medium tabular-nums opacity-80">{item.count}</span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
