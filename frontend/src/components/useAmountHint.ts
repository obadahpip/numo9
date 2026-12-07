"use client";

import { useCallback } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

const messages = defineMessages({
  ambiguous: {
    id: "form.amountAmbiguous",
    defaultMessage:
      "This amount can be read two ways. For {thousands}, type it with a space (1 234) or without a separator; for decimals, use the decimal mark of your language.",
    description:
      "Amount field hint (X-01-T08) when '1,234' could mean one thousand two hundred thirty-four or 1.234; {thousands} is the amount formatted, e.g. 1 234,00",
  },
});

/**
 * Hint for the design system's AmountInput (`ambiguousMessage`, X-01-T08): an amount like
 * `1,234` in French is never read as 1234 silently — the field explains how to type it.
 */
export function useAmountHint(): (readings: { thousands: string }) => string {
  const fm = useFormatMessage();
  return useCallback(
    ({ thousands }: { thousands: string }) => fm(messages.ambiguous, { thousands }),
    [fm],
  );
}
