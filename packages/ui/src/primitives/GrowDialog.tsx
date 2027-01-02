"use client";

import * as RadixDialog from "@radix-ui/react-dialog";
import { useCallback, useRef, type ReactNode } from "react";

import { cn } from "./cn";

export interface GrowDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The control that grows: a field or a button (rendered as the Radix trigger, `asChild`). */
  trigger: ReactNode;
  /** Names the dialog for screen readers; the sheet itself shows no title. */
  title: string;
  children: ReactNode;
  className?: string;
}

/**
 * A control that grows into its own panel (Z-03): the sheet opens exactly over its trigger and the
 * clip widens from there, so the eye follows one element instead of losing it to a new one. Give
 * the sheet a first row that looks like the trigger. Focus is trapped inside and returns to the
 * trigger; Esc and a click on the page close it (Radix dialog).
 */
export function GrowDialog({
  open,
  onOpenChange,
  trigger,
  title,
  children,
  className,
}: GrowDialogProps) {
  const anchor = useRef<HTMLSpanElement>(null);

  /** Before the first paint: put the sheet on the trigger, inside the screen. */
  const place = useCallback((sheet: HTMLDivElement | null) => {
    const from = anchor.current?.firstElementChild?.getBoundingClientRect();
    if (!sheet || !from || from.width === 0) return;
    const rtl = getComputedStyle(sheet).direction === "rtl";
    const gap = 12;
    const width = Math.min(640, window.innerWidth - gap * 2);
    const wanted = rtl ? window.innerWidth - from.right : from.left;
    const start = Math.max(gap, Math.min(wanted, window.innerWidth - width - gap));
    sheet.style.setProperty("--from-top", `${Math.max(gap, from.top)}px`);
    sheet.style.setProperty("--from-start", `${start}px`);
    sheet.style.setProperty("--from-offset", `${Math.max(0, wanted - start)}px`);
    sheet.style.setProperty("--from-inline", `${from.width}px`);
    sheet.style.setProperty("--from-block", `${from.height}px`);
  }, []);

  return (
    <RadixDialog.Root open={open} onOpenChange={onOpenChange}>
      <span ref={anchor} className="contents">
        <RadixDialog.Trigger asChild>{trigger}</RadixDialog.Trigger>
      </span>
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="n9-veil fixed inset-0 z-50" />
        <RadixDialog.Content
          ref={place}
          aria-describedby={undefined}
          className={cn("n9-grow-sheet", className)}
        >
          <RadixDialog.Title className="sr-only">{title}</RadixDialog.Title>
          {children}
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}
