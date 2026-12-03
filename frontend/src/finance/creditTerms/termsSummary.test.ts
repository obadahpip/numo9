import { createTranslator } from "next-intl";
import { describe, expect, it } from "vitest";

import frCA from "../../../messages/fr-CA.json";
import type { FormatMessage } from "@/i18n";
import { testFormatMessage } from "@/test/intl";

import { type TermsForSummary, termsSummary } from "./termsSummary";

/**
 * FN-04-T03 — the payment term's summary sentence: fixture terms produce the expected sentence
 * in English (the plan's example) and French, for every due-date type and interest option.
 */
const en = testFormatMessage();
const frT = createTranslator({ locale: "fr-CA", messages: frCA });
const fr: FormatMessage = (descriptor, values) => frT(descriptor.id as never, values as never);
const frAmount = (value: number) =>
  new Intl.NumberFormat("fr-CA", { minimumFractionDigits: 2 }).format(value);

const net30: TermsForSummary = { terms_type: "days_after_document", days: 30 };
const twoTen: TermsForSummary = {
  ...net30,
  discount_pct: "2.00",
  discount_days: 10,
  late_interest_pct: "1.500",
  late_interest_period: "month",
  late_interest_method: "simple",
  late_interest_grace_days: 15,
  late_interest_minimum: "0.00",
};

describe("termsSummary", () => {
  it("writes the plan's example sentence", () => {
    expect(termsSummary(twoTen, en)).toBe(
      "2 % off if paid within 10 days, otherwise due in 30 days; 1.5 % per month interest after 15 days' grace",
    );
  });

  it("writes it in French with French numbers", () => {
    expect(termsSummary(twoTen, fr, frAmount)).toBe(
      "Escompte de 2 % si payé dans les 10 jours, sinon payable dans les 30 jours; intérêts de 1,5 % par mois après un délai de grâce de 15 jours",
    );
  });

  it.each<[string, TermsForSummary, string]>([
    ["due on receipt", { terms_type: "days_after_document", days: 0 }, "Due on receipt"],
    ["net 30", net30, "Due in 30 days"],
    ["net 1", { terms_type: "days_after_document", days: 1 }, "Due in 1 day"],
    ["EOM", { terms_type: "days_after_month_end", days: 0 }, "Due at the end of the month"],
    [
      "EOM + 10",
      { terms_type: "days_after_month_end", days: 10 },
      "Due 10 days after the end of the month",
    ],
    [
      "15th of next month",
      { terms_type: "day_of_following_month", days: 15 },
      "Due on the 15th of the following month",
    ],
    [
      "1st of next month",
      { terms_type: "day_of_following_month", days: 1 },
      "Due on the 1st of the following month",
    ],
    [
      "22nd of this month",
      { terms_type: "day_of_current_month", days: 22 },
      "Due on the 22nd of the month",
    ],
    [
      "yearly compound with a minimum, no grace",
      {
        ...net30,
        late_interest_pct: "18.000",
        late_interest_period: "year",
        late_interest_method: "compound",
        late_interest_minimum: "10.00",
      },
      "Due in 30 days; 18 % per year interest, compounded, minimum 10.00",
    ],
    [
      "one day's grace",
      {
        ...net30,
        late_interest_pct: "2",
        late_interest_period: "month",
        late_interest_grace_days: 1,
      },
      "Due in 30 days; 2 % per month interest after 1 day's grace",
    ],
    [
      "a discount without a window is not a discount",
      { ...net30, discount_pct: "2.00", discount_days: 0 },
      "Due in 30 days",
    ],
    [
      "zero rate: no interest piece",
      { ...net30, late_interest_pct: "0.000", late_interest_grace_days: 15 },
      "Due in 30 days",
    ],
  ])("%s", (_name, term, expected) => {
    expect(termsSummary(term, en)).toBe(expected);
  });

  it.each<[TermsForSummary, string]>([
    [{ terms_type: "day_of_following_month", days: 1 }, "Payable le 1er du mois suivant"],
    [{ terms_type: "days_after_month_end", days: 0 }, "Payable à la fin du mois"],
    [
      {
        ...net30,
        late_interest_pct: "18",
        late_interest_method: "compound",
        late_interest_minimum: "10",
      },
      "Payable dans les 30 jours; intérêts de 18 % par année, composés, minimum de 10,00",
    ],
  ])("French: %j", (term, expected) => {
    expect(termsSummary(term, fr, frAmount)).toBe(expected);
  });
});
