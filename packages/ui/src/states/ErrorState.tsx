"use client";

import type { ReactNode } from "react";

import { Rosette } from "../craft/Rosette";
import { Button } from "../primitives/Button";
import { cn } from "../primitives/cn";

export interface ErrorStateProps {
  /** What failed, naming the thing: "Organisations couldn't be loaded". */
  title: string;
  /** Why (if known) and what to do (microcopy §3.5 — no codes alone, no blame, never "Oops"). */
  body?: ReactNode;
  retryLabel: string;
  onRetry: () => void;
  /** "Report a problem": sends the reference to support (A-07/U-06); omitted → hidden. */
  reportLabel?: string;
  onReport?: () => void;
  /** Support reference (request id / Sentry event), shown so support can find it. */
  reference?: string;
  /** e.g. (ref) → "Reference: 7f3c2a10". */
  referenceLabel?: (reference: string) => string;
  retrying?: boolean;
  headingLevel?: 2 | 3;
  className?: string;
}

/** Error state (A-10-T12): a load failed — say what, offer Try again and a way to report it. */
export function ErrorState({
  title,
  body,
  retryLabel,
  onRetry,
  reportLabel,
  onReport,
  reference,
  referenceLabel,
  retrying = false,
  headingLevel = 2,
  className,
}: ErrorStateProps) {
  const Heading = `h${headingLevel}` as const;
  return (
    <div
      role="alert"
      data-state="error"
      data-tone="rose"
      className={cn(
        "relative flex flex-col items-start gap-3 overflow-hidden rounded-[1.375rem] bg-tone-tint px-7 py-8 text-start text-tone-ink",
        className,
      )}
    >
      <Rosette className="-end-20 -bottom-36 size-96 opacity-60" />
      <Heading className="figure relative flex items-center gap-3 text-xl leading-tight">
        <span
          aria-hidden="true"
          className="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-surface text-lg text-fg-danger"
        >
          !
        </span>
        {title}
      </Heading>
      {body ? <div className="relative max-w-[52ch] text-sm">{body}</div> : null}
      <div className="relative mt-1 flex flex-wrap gap-2">
        <Button variant="primary" onClick={onRetry} loading={retrying}>
          {retryLabel}
        </Button>
        {reportLabel && onReport ? <Button onClick={onReport}>{reportLabel}</Button> : null}
      </div>
      {reference && referenceLabel ? (
        <p className="relative font-mono text-xs select-all">{referenceLabel(reference)}</p>
      ) : null}
    </div>
  );
}
