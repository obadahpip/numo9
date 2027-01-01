import type { ReactNode } from "react";

import { cn } from "../primitives/cn";

/**
 * Record building blocks (Z-02-T03): the important figures of a record, its details as a
 * description list, and its activity timeline. Amounts arrive already formatted by the caller
 * (`formatMoney`), so precision and currency stay the caller's; the figures use tabular numerals.
 */

export interface KeyFigure {
  id: string;
  label: string;
  value: ReactNode;
  /** A short line under the value ("Due in 12 days", "of $4,250.00"). */
  hint?: ReactNode;
  /**
   * `attention` for a figure that needs action (overdue balance): drawn in the danger colour —
   * the caller still says why in `hint`, so the meaning never rests on colour alone.
   */
  tone?: "default" | "attention" | "positive";
}

export interface KeyFiguresProps {
  figures: KeyFigure[];
  /** Accessible name of the group, e.g. "Invoice amounts". */
  label: string;
  className?: string;
}

/**
 * A row of a record's key figures (total, paid, balance due …); wraps on narrow screens. Z-03: one
 * note in the page's tone with the figures printed on it.
 */
export function KeyFigures({ figures, label, className }: KeyFiguresProps) {
  return (
    <dl
      aria-label={label}
      data-component="key-figures"
      className={cn(
        "relative grid grid-cols-2 overflow-hidden rounded-[1.125rem] bg-tone-note text-tone-ink md:grid-cols-[repeat(auto-fit,minmax(10rem,1fr))]",
        // An odd count on phones: the last figure takes the whole row (no empty cell).
        "max-md:[&>*:last-child:nth-child(odd)]:col-span-2",
        className,
      )}
    >
      {figures.map((figure) => (
        <div key={figure.id} data-figure={figure.id} className="relative min-w-0 px-5 py-4">
          <dt className="truncate text-sm">{figure.label}</dt>
          <dd
            className={cn(
              "figure mt-1 truncate text-2xl",
              // The meaning is in `hint`; on the coloured note the accent is a mark, not the text.
              figure.tone === "attention" &&
                "before:me-2 before:inline-block before:size-2.5 before:rounded-full before:bg-[var(--n9-border-danger)] before:align-middle",
            )}
          >
            {figure.value}
          </dd>
          {figure.hint ? <dd className="mt-0.5 truncate text-sm">{figure.hint}</dd> : null}
        </div>
      ))}
    </dl>
  );
}

export interface DescriptionItem {
  id: string;
  label: string;
  value: ReactNode;
  /** Numeric value: tabular figures, aligned to the end in the two-column layout. */
  numeric?: boolean;
}

export interface DescriptionListProps {
  items: DescriptionItem[];
  /** `columns` (default): label beside value from 768 px; `stacked`: label above value. */
  layout?: "columns" | "stacked";
  /** Shown for an empty value (e.g. "Not set") — never a blank. */
  emptyValue?: ReactNode;
  className?: string;
}

/** A record's details as label / value pairs. */
export function DescriptionList({
  items,
  layout = "columns",
  emptyValue = "—",
  className,
}: DescriptionListProps) {
  return (
    <dl
      data-component="description-list"
      className={cn(
        layout === "columns"
          ? "divide-y divide-border-subtle"
          : "grid grid-cols-1 gap-4 sm:grid-cols-2",
        className,
      )}
    >
      {items.map((item) => {
        const empty = item.value === null || item.value === undefined || item.value === "";
        return (
          <div
            key={item.id}
            className={cn(
              layout === "columns" && "grid gap-1 py-2.5 md:grid-cols-[minmax(8rem,14rem)_1fr]",
            )}
          >
            <dt className="text-sm text-fg-muted">{item.label}</dt>
            <dd
              className={cn(
                "min-w-0 text-sm [overflow-wrap:anywhere]",
                empty ? "text-fg-subtle" : "text-fg",
                item.numeric && "tabular-nums",
                layout === "stacked" && "mt-0.5",
              )}
            >
              {empty ? emptyValue : item.value}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

export interface TimelineEvent {
  id: string;
  /** What happened ("Approved by Dana Lee", "Revision 101-1 created"). */
  title: ReactNode;
  /** Machine-readable time for `<time dateTime>`. */
  at: string;
  /** The time as the person reads it ("21 Dec 2026, 10:42"). */
  atLabel: string;
  detail?: ReactNode;
  /** `important` events (posting, reversal, payment) get the strong dot. */
  tone?: "default" | "important" | "attention";
}

export interface ActivityTimelineProps {
  events: TimelineEvent[];
  /** Accessible name of the list, e.g. "Activity". */
  label: string;
  /** Shown when there are no events. */
  empty?: ReactNode;
  className?: string;
}

/** A record's history, newest first: who did what, when (audit-friendly, never colour alone). */
export function ActivityTimeline({ events, label, empty, className }: ActivityTimelineProps) {
  if (!events.length) {
    return empty ? <p className={cn("text-sm text-fg-muted", className)}>{empty}</p> : null;
  }
  return (
    <ol aria-label={label} data-component="activity-timeline" className={cn("relative", className)}>
      {events.map((event, index) => (
        <li key={event.id} className="relative flex gap-3 pb-4 last:pb-0">
          {index < events.length - 1 ? (
            <span
              aria-hidden="true"
              className="absolute start-[0.3125rem] top-5 -bottom-0.5 w-px bg-tone-line"
            />
          ) : null}
          <span
            aria-hidden="true"
            className={cn(
              "relative mt-1.5 size-2.5 shrink-0 rounded-full",
              event.tone === "important"
                ? "bg-fg"
                : event.tone === "attention"
                  ? "bg-[var(--n9-border-danger)]"
                  : "bg-tone-deep",
            )}
          />
          <div className="min-w-0 flex-1">
            <p className="text-sm text-fg">{event.title}</p>
            <time dateTime={event.at} className="text-xs text-fg-subtle tabular-nums">
              {event.atLabel}
            </time>
            {event.detail ? <div className="mt-1 text-sm text-fg-muted">{event.detail}</div> : null}
          </div>
        </li>
      ))}
    </ol>
  );
}
