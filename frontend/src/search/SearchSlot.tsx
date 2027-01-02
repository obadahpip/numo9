"use client";

import { SearchIcon } from "@numo9/ui";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { CommandPalette, isPaletteShortcut } from "./CommandPalette";
import { m } from "./messages";
import { quickCreateUrl } from "./quickCreate";
import { anotherDialogOpen, isTypingTarget, shortcutFor } from "./shortcuts";
import { ShortcutSheet } from "./ShortcutSheet";

/**
 * Top bar search slot inside an organisation (A-09-T07/T08): the "Search or jump to… Ctrl+K"
 * button and the command palette, plus the organisation's keyboard shortcuts — Ctrl/⌘+K toggles
 * the palette (unless another dialog is open), `?` opens the shortcut sheet, `N` then a letter
 * opens a quick-create action (`shortcuts.ts`). The Create corner (`CreateMenu`, F-01-T13) lists
 * the same actions; it has its own place in the shell (Z-03). On a phone the field is its icon.
 */
export function SearchSlot({ org }: { org: string }) {
  const t = useFormatMessage();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [sheet, setSheet] = useState(false);
  const pending = useRef<number | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isPaletteShortcut(event)) {
        if (!open && anotherDialogOpen()) return;
        event.preventDefault();
        setOpen(!open);
        return;
      }
      if (event.defaultPrevented || isTypingTarget(event.target) || anotherDialogOpen()) return;
      const action = shortcutFor(event, pending.current, Date.now());
      pending.current = action.kind === "pending" ? Date.now() : null;
      if (action.kind === "sheet") {
        event.preventDefault();
        setSheet(true);
      } else if (action.kind === "create") {
        event.preventDefault();
        router.push(quickCreateUrl(org, action.entry));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, org, router]);

  return (
    <>
      <CommandPalette
        org={org}
        open={open}
        onOpenChange={setOpen}
        navigate={(href) => router.push(href)}
        trigger={
          <button
            type="button"
            aria-keyshortcuts="Control+K Meta+K"
            className="n9-press flex h-11 w-11 items-center gap-2.5 overflow-hidden rounded-[0.8125rem] px-3.5 text-start text-base whitespace-nowrap text-fg-subtle hover:text-fg-muted md:w-56 md:bg-surface lg:w-52 xl:w-[20.5rem]"
          >
            <span className="inline-flex shrink-0 text-fg">
              <SearchIcon />
            </span>
            <span className="truncate max-md:sr-only">{t(m.button)}</span>
            <kbd className="ms-auto hidden font-sans text-xs text-fg-subtle xl:inline">
              {t(m.keys)}
            </kbd>
          </button>
        }
      />
      <ShortcutSheet open={sheet} onOpenChange={setSheet} />
    </>
  );
}
