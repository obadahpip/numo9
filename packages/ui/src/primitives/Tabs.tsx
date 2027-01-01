"use client";

import * as RadixTabs from "@radix-ui/react-tabs";
import { useState, type ReactNode } from "react";

import { useGlide } from "../craft/useGlide";
import { cn } from "./cn";

export interface TabItem {
  value: string;
  label: ReactNode;
  /** Optional count shown after the label, e.g. contacts per role. */
  count?: number;
  content: ReactNode;
  disabled?: boolean;
}

export interface TabsProps {
  items: TabItem[];
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
  /** Accessible name of the tab list. */
  label: string;
  className?: string;
}

/** The look of a row of tabs, shared with `TabStrip` (tabs that are not Radix panels). */
export const TAB_LIST =
  "n9-tabs group/tabs relative -mx-1 flex gap-0.5 overflow-x-auto px-1 py-1 [scrollbar-width:none]";
export const TAB_PILL = "n9-glide rounded-[0.75rem] bg-tone-note";
export const TAB =
  "relative z-[1] inline-flex min-h-touch-target shrink-0 items-center gap-1.5 rounded-[0.75rem] px-4 " +
  "text-sm font-medium whitespace-nowrap text-fg-muted transition-colors hover:text-fg " +
  "disabled:cursor-not-allowed disabled:opacity-50 lg:pointer-fine:min-h-control-md";

/**
 * Tabs (A-10-T06, Radix): ←/→ move between tabs, Home/End jump; each panel is labelled by its
 * tab. Use for views of one record or list (contact roles), not for navigation between modules.
 * The pill in the page's tone glides to the chosen tab (Z-03).
 */
export function Tabs({ items, value, defaultValue, onValueChange, label, className }: TabsProps) {
  const [own, setOwn] = useState(defaultValue ?? items[0]?.value);
  const chosen = value ?? own;
  const { list, pill } = useGlide<HTMLDivElement>({
    selector: '[role="tab"][data-state="active"]',
    watch: `${chosen}|${items.length}`,
  });
  return (
    <RadixTabs.Root
      value={chosen}
      onValueChange={(next) => {
        setOwn(next);
        onValueChange?.(next);
      }}
      className={className}
    >
      <RadixTabs.List ref={list} aria-label={label} className={TAB_LIST}>
        <span ref={pill} aria-hidden="true" className={TAB_PILL} />
        {items.map((item) => (
          <RadixTabs.Trigger
            key={item.value}
            value={item.value}
            disabled={item.disabled}
            className={cn(
              TAB,
              "data-[state=active]:font-semibold data-[state=active]:text-fg",
              "group-[:not([data-glide-ready])]/tabs:data-[state=active]:bg-tone-note",
            )}
          >
            {item.label}
            {item.count !== undefined ? (
              <span className="text-xs font-medium text-fg-muted tabular-nums">{item.count}</span>
            ) : null}
          </RadixTabs.Trigger>
        ))}
      </RadixTabs.List>
      {items.map((item) => (
        <RadixTabs.Content key={item.value} value={item.value} className="pt-4 outline-none">
          {item.content}
        </RadixTabs.Content>
      ))}
    </RadixTabs.Root>
  );
}
