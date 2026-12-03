import type { FormatMessage } from "@/i18n";

import { sm } from "./summaryMessages";

/** The fields of a payment term the summary reads (B-01 term + FN-04-T02 late interest). */
export interface TermsForSummary {
  terms_type:
    | "days_after_document"
    | "days_after_month_end"
    | "day_of_following_month"
    | "day_of_current_month";
  days: number;
  /** Decimal strings as the API sends them ("2.00", "1.500"). */
  discount_pct?: string;
  discount_days?: number;
  late_interest_pct?: string;
  late_interest_period?: "month" | "year";
  late_interest_method?: "simple" | "compound";
  late_interest_grace_days?: number;
  late_interest_minimum?: string;
}

function capitalise(text: string): string {
  return text.charAt(0).toLocaleUpperCase() + text.slice(1);
}

function due(term: TermsForSummary, fm: FormatMessage): string {
  const days = term.days;
  switch (term.terms_type) {
    case "days_after_month_end":
      return days === 0 ? fm(sm.dueEndOfMonth) : fm(sm.dueAfterMonthEnd, { days });
    case "day_of_following_month":
      return fm(sm.dueFollowingMonth, { day: days });
    case "day_of_current_month":
      return fm(sm.dueCurrentMonth, { day: days });
    default:
      return days === 0 ? fm(sm.dueOnReceipt) : fm(sm.dueInDays, { days });
  }
}

function interest(
  term: TermsForSummary,
  fm: FormatMessage,
  formatAmount: (value: number) => string,
): string | null {
  const rate = Number(term.late_interest_pct ?? 0);
  if (!(rate > 0)) return null;
  let text = fm(sm.interest, { rate, period: term.late_interest_period ?? "year" });
  if (term.late_interest_method === "compound") text = fm(sm.compounded, { interest: text });
  const grace = term.late_interest_grace_days ?? 0;
  if (grace > 0) text = fm(sm.grace, { interest: text, days: grace });
  const minimum = Number(term.late_interest_minimum ?? 0);
  if (minimum > 0) text = fm(sm.minimum, { interest: text, amount: formatAmount(minimum) });
  return text;
}

/**
 * The term in one plain-language sentence (FN-04-T03): "2 % off if paid within 10 days,
 * otherwise due in 30 days; 1.5 % per month interest after 15 days' grace". The discount piece
 * only with a discount, the interest piece only with a rate. `formatAmount` formats the minimum
 * charge in the reader's locale (two decimals by default).
 */
export function termsSummary(
  term: TermsForSummary,
  fm: FormatMessage,
  formatAmount: (value: number) => string = (value) => value.toFixed(2),
): string {
  const pct = Number(term.discount_pct ?? 0);
  let first = due(term, fm);
  if (pct > 0 && (term.discount_days ?? 0) > 0) {
    const discount = fm(sm.discount, { pct, days: term.discount_days ?? 0 });
    first = fm(sm.otherwise, { discount, due: first });
  }
  const second = interest(term, fm, formatAmount);
  return capitalise(second ? fm(sm.join, { first, second }) : first);
}
