"use client";

import * as Popover from "@radix-ui/react-popover";
import type { ReactNode } from "react";

import { cn } from "./cn";

/** A document language as the chip shows it: `en-ca`, `fr-ca`, or a bilingual pair. */
export interface ChipLanguage {
  primary: string;
  secondary?: string | null;
}

/** "EN", "FR" or "FR/EN" (primary first) — language codes, the same in every UI language. */
export function languageChipText({ primary, secondary }: ChipLanguage): string {
  const code = (value: string) => value.slice(0, 2).toUpperCase();
  return secondary ? `${code(primary)}/${code(secondary)}` : code(primary);
}

export interface LanguageChipProps {
  language: ChipLanguage;
  /** Accessible name of the chip button, e.g. "Document language: French — change". */
  label: string;
  /** The popover ("Change for this document", renditions…); without it the chip is static. */
  children?: ReactNode;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  className?: string;
}

const CHIP =
  "inline-flex min-h-6 items-center gap-1 rounded-full border border-border-strong bg-surface px-2 text-xs font-semibold tracking-wide text-fg";

/**
 * LanguageChip (X-02-T25): the language a document prints and emails in — EN, FR or a bilingual
 * pair — in every document editor. With `children` it opens a popover ("Change for this
 * document"); the code is text, never colour alone.
 */
export function LanguageChip({
  language,
  label,
  children,
  open,
  onOpenChange,
  className,
}: LanguageChipProps) {
  const text = languageChipText(language);
  if (!children) {
    return (
      <span
        className={cn(CHIP, className)}
        title={label}
        aria-label={label}
        data-language-chip={text}
      >
        <GlobeIcon />
        {text}
      </span>
    );
  }
  return (
    <Popover.Root open={open} onOpenChange={onOpenChange}>
      <Popover.Trigger
        type="button"
        aria-label={label}
        className={cn(CHIP, "min-h-touch-target hover:bg-surface-muted", className)}
        data-language-chip={text}
      >
        <GlobeIcon />
        {text}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="start"
          sideOffset={4}
          aria-label={label}
          className="z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-3 rounded-lg border border-border bg-surface p-3 text-fg shadow-elevation-3"
        >
          {children}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function GlobeIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 16 16"
      className="size-3.5"
      fill="none"
      stroke="currentColor"
    >
      <circle cx="8" cy="8" r="6.25" strokeWidth="1.5" />
      <path
        d="M1.75 8h12.5M8 1.75c1.8 1.9 2.6 4 2.6 6.25S9.8 12.35 8 14.25C6.2 12.35 5.4 10.25 5.4 8S6.2 3.65 8 1.75Z"
        strokeWidth="1.2"
      />
    </svg>
  );
}
