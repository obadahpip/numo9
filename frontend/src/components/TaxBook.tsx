"use client";

/**
 * Tax-book visual treatment (K-07-T17, ADR-0008 §6): whatever shows the **tax book** — a report run
 * in the tax book, a tax-book column, a journal or a line in the tax book only — carries the
 * accent border at its start and a "Tax book" label, so it is never mistaken for the accounting
 * book. Colour is never the only signal: the label always goes with the border.
 */
import { Badge } from "@numo9/ui";
import type { ReactNode } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

/** The frame of a tax-book area: the accent border at its start, a little inset. */
export const TAX_BOOK_FRAME = "border-s-4 border-s-border-accent ps-3";
/** The marker of one tax-book row (a table cell's start border). */
export const TAX_BOOK_ROW = "border-s-4 border-s-border-accent";

const messages = defineMessages({
  label: {
    id: "books.taxBook.label",
    defaultMessage: "Tax book",
    description: "Label on anything that shows the tax book (reports, journals, lines)",
  },
});

export function TaxBookLabel() {
  const fm = useFormatMessage();
  return (
    <Badge tone="accent" data-tax-book-label="">
      {fm(messages.label)}
    </Badge>
  );
}

/** A tax-book area: the frame and, above its content, the label (when `labelled`). */
export function TaxBookFrame({
  active,
  labelled = true,
  children,
}: {
  active: boolean;
  labelled?: boolean;
  children: ReactNode;
}) {
  if (!active) return <>{children}</>;
  return (
    <div className={`${TAX_BOOK_FRAME} flex flex-col gap-2`} data-tax-book="">
      {labelled ? (
        <div>
          <TaxBookLabel />
        </div>
      ) : null}
      {children}
    </div>
  );
}
