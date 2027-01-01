import type { ReactNode } from "react";

import { Rosette } from "../craft/Rosette";
import { cn } from "../primitives/cn";
import { Illustration, type IllustrationName } from "./illustrations";

export interface EmptyStateProps {
  title: string;
  /** What the list will hold and how to start; one or two sentences. */
  body?: ReactNode;
  /** Built-in illustration name or your own decorative node. */
  illustration?: IllustrationName | ReactNode;
  /** 1–3 actions (Buttons or links), the primary first. More than 3 are not shown. */
  actions?: ReactNode[];
  headingLevel?: 1 | 2 | 3;
  /** Less padding, for small panels. */
  compact?: boolean;
  className?: string;
}

export const MAX_EMPTY_STATE_ACTIONS = 3;

/**
 * Empty state (A-10-T12): the one "nothing here yet" design for every list — illustration, what
 * belongs here, and 1–3 ways to start (e.g. "New contact", "Import contacts"). Z-03: a blank note
 * in the page's colour, engraved and ready to be written on, instead of a hole in the page.
 */
export function EmptyState({
  title,
  body,
  illustration,
  actions = [],
  headingLevel = 2,
  compact = false,
  className,
}: EmptyStateProps) {
  const Heading = `h${headingLevel}` as const;
  if (actions.length > MAX_EMPTY_STATE_ACTIONS && process.env.NODE_ENV !== "production") {
    console.warn(
      `EmptyState "${title}": at most ${MAX_EMPTY_STATE_ACTIONS} actions; the rest are hidden.`,
    );
  }
  return (
    <div
      data-state="empty"
      className={cn(
        "relative flex flex-col items-start justify-center overflow-hidden text-start text-tone-ink",
        compact
          ? "min-h-32 gap-1.5 rounded-[1.125rem] bg-tone-wash px-6 py-6"
          : "min-h-64 gap-3 rounded-[1.375rem] bg-tone-tint px-7 py-10 md:px-10",
        className,
      )}
    >
      <Rosette
        className={
          compact ? "-end-16 -bottom-24 size-60 opacity-60" : "-end-24 -bottom-40 size-[28rem]"
        }
      />
      {illustration ? (
        <div className="relative mb-1">
          {typeof illustration === "string" ? (
            <Illustration name={illustration as IllustrationName} />
          ) : (
            illustration
          )}
        </div>
      ) : null}
      <Heading
        className={cn(
          "figure relative max-w-[26ch] text-balance",
          compact ? "text-lg" : "text-2xl leading-tight",
        )}
      >
        {title}
      </Heading>
      {body ? <div className="relative max-w-[52ch] text-sm">{body}</div> : null}
      {actions.length ? (
        <div className="relative mt-2 flex flex-wrap gap-2">
          {actions.slice(0, MAX_EMPTY_STATE_ACTIONS)}
        </div>
      ) : null}
    </div>
  );
}
