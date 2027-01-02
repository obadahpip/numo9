"use client";

/**
 * A document opened inside its list (Z-03): the row grows into the lines, the totals, what
 * happened to it and the actions used most, without leaving the page. Invoices and bills share it;
 * each passes its own figures, events and buttons.
 */
import {
  ActivityTimeline,
  ErrorState,
  Skeleton,
  formatNumber,
  type AppLocale,
  type TimelineEvent,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import type { ReactNode } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

const m = defineMessages({
  loading: {
    id: "common.document.loading",
    defaultMessage: "Loading the lines…",
    description: "An invoice or a bill opened inside its list, while it loads",
  },
  failed: {
    id: "common.document.failed",
    defaultMessage: "The lines couldn't be loaded",
    description: "An invoice or a bill opened inside its list: error",
  },
  retry: { id: "common.document.retry", defaultMessage: "Try again", description: "Button" },
  lines: {
    id: "common.document.lines",
    defaultMessage: "Lines",
    description: "Accessible name of a document's lines",
  },
  description: {
    id: "common.document.description",
    defaultMessage: "Description",
    description: "Column",
  },
  quantity: { id: "common.document.quantity", defaultMessage: "Quantity", description: "Column" },
  unitPrice: {
    id: "common.document.unitPrice",
    defaultMessage: "Unit price",
    description: "Column",
  },
  amount: { id: "common.document.amount", defaultMessage: "Amount", description: "Column" },
  noLines: {
    id: "common.document.noLines",
    defaultMessage: "No lines yet. Open it to add them.",
    description: "A draft without lines, opened inside its list",
  },
  history: {
    id: "common.document.history",
    defaultMessage: "History",
    description: "Accessible name of a document's timeline",
  },
});

export interface DocumentLine {
  id: string;
  description: string;
  quantity: string;
  unitPrice: string;
  amount: string;
}

export interface DocumentTotal {
  key: string;
  label: string;
  amount: string;
  /** The figure the document comes down to (amount due): larger and bold. */
  strong?: boolean;
}

export interface DocumentDetailsProps {
  /** `null` while the document loads. */
  lines: DocumentLine[] | null;
  totals: DocumentTotal[];
  /** What happened to it, newest first. */
  events: TimelineEvent[];
  failed?: boolean;
  onRetry: () => void;
  /** An amount as shown on this document. */
  money: (value: string) => string;
  /** The buttons. */
  children: ReactNode;
}

const HEAD = "pb-2 text-end font-normal";
const CELL = "py-2.5 text-end tabular-nums";

export function DocumentDetails({
  lines,
  totals,
  events,
  failed = false,
  onRetry,
  money,
  children,
}: Readonly<DocumentDetailsProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;

  if (failed)
    return (
      <ErrorState
        title={fm(m.failed)}
        retryLabel={fm(m.retry)}
        onRetry={onRetry}
        headingLevel={3}
      />
    );

  return (
    <div
      className="grid gap-x-11 gap-y-6 lg:grid-cols-[minmax(0,1fr)_15rem]"
      data-document-details=""
    >
      <div className="min-w-0 overflow-x-auto">
        {lines === null ? (
          <div role="status" aria-busy="true" className="flex flex-col gap-4 py-2">
            <span className="sr-only">{fm(m.loading)}</span>
            <Skeleton className="h-4 w-2/3" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        ) : lines.length === 0 ? (
          <p className="n9-none">{fm(m.noLines)}</p>
        ) : (
          <table className="w-full text-sm" aria-label={fm(m.lines)}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="w-1/2 pb-2 text-start font-normal">
                  {fm(m.description)}
                </th>
                <th scope="col" className={HEAD}>
                  {fm(m.quantity)}
                </th>
                <th scope="col" className={HEAD}>
                  {fm(m.unitPrice)}
                </th>
                <th scope="col" className={HEAD}>
                  {fm(m.amount)}
                </th>
              </tr>
            </thead>
            <tbody>
              {lines.map((line) => (
                <tr key={line.id} className="border-t border-border-subtle">
                  <th scope="row" className="py-2.5 pe-3 text-start font-normal">
                    {line.description}
                  </th>
                  <td className={CELL}>
                    {formatNumber(line.quantity, { locale, maximumFractionDigits: 4 })}
                  </td>
                  <td className={CELL}>{money(line.unitPrice)}</td>
                  <td className={CELL}>{money(line.amount)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t-2 border-fg">
              {totals.map((total, i) => (
                <tr
                  key={total.key}
                  data-total={total.key}
                  className={total.strong ? "text-base font-bold" : undefined}
                >
                  <th
                    scope="row"
                    colSpan={3}
                    className={`pb-1 text-start ${i === 0 ? "pt-3" : "pt-1"} ${total.strong ? "" : "font-normal"}`}
                  >
                    {total.label}
                  </th>
                  <td className={`pb-1 text-end tabular-nums ${i === 0 ? "pt-3" : "pt-1"}`}>
                    {money(total.amount)}
                  </td>
                </tr>
              ))}
            </tfoot>
          </table>
        )}
      </div>

      <div className="min-w-0">
        {lines === null ? (
          <div className="flex flex-col gap-4 py-2" aria-hidden="true">
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        ) : events.length ? (
          <ActivityTimeline label={fm(m.history)} events={events} />
        ) : null}
      </div>

      <div className="flex flex-wrap items-center gap-2 lg:col-span-2">{children}</div>
    </div>
  );
}
