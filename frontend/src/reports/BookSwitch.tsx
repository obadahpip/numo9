"use client";

/**
 * Book switch (K-07-T15, wireframe K-07 "book switch"; Z-02-T05 segmented control): Accounting
 * book · Tax book · Side by side (when the report offers it). A radio group — one tab stop, arrow
 * keys move and choose. Choosing a book runs the report in it at once and remembers the choice for
 * this person on this report (`PUT reports/<report>/book`; the catalogue returns it and the runner
 * opens on it next time).
 */
import { SegmentedControl } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import { bookLabels, runner } from "./messages";

export interface BookSwitchProps {
  /** The report's book choices, in its order (`accounting`, `tax`, maybe `side_by_side`). */
  choices: readonly string[];
  value: string;
  onChange: (book: string) => void;
  disabled?: boolean;
}

export function BookSwitch({ choices, value, onChange, disabled = false }: BookSwitchProps) {
  const fm = useFormatMessage();
  const books = choices.filter((book) => bookLabels[book]);
  return (
    <div className="flex flex-col gap-1" data-book-switch={value}>
      <span className="text-xs font-medium text-fg-muted" aria-hidden="true">
        {fm(runner.book)}
      </span>
      <SegmentedControl
        label={fm(runner.book)}
        value={value}
        onChange={onChange}
        options={books.map((book) => ({ value: book, label: fm(bookLabels[book]!), disabled }))}
      />
    </div>
  );
}
