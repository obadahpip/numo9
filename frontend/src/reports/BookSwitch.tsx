"use client";

/**
 * Book switch (K-07-T15, wireframe K-07 "book switch"): the report header's segmented control —
 * Accounting book · Tax book · Side by side (when the report offers it). Choosing a book runs the
 * report in it at once and remembers the choice for this person on this report
 * (`PUT reports/<report>/book`; the catalogue returns it and the runner opens on it next time).
 */
import { Button } from "@numo9/ui";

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
    <div
      role="group"
      aria-label={fm(runner.book)}
      className="flex flex-col gap-1"
      data-book-switch={value}
    >
      <span className="text-xs font-semibold text-fg" aria-hidden="true">
        {fm(runner.book)}
      </span>
      <div className="flex">
        {books.map((book, i) => (
          <Button
            key={book}
            type="button"
            size="sm"
            disabled={disabled}
            variant={value === book ? "primary" : "secondary"}
            aria-pressed={value === book}
            className={
              books.length === 1
                ? ""
                : i === 0
                  ? "rounded-e-none"
                  : i === books.length - 1
                    ? "rounded-s-none"
                    : "rounded-none"
            }
            onClick={() => {
              if (book !== value) onChange(book);
            }}
          >
            {fm(bookLabels[book]!)}
          </Button>
        ))}
      </div>
    </div>
  );
}
