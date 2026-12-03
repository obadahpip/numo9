import type { CreditTermsAccounts } from "./accountsApi";

/** A Finance settings payload of the credit terms accounts (FN-04-T11), nothing mapped. */
export function creditTermsAccounts(over: Partial<CreditTermsAccounts> = {}): CreditTermsAccounts {
  const ref = (code: string, name: string) => ({ id: `a-${code}`, code, name });
  return {
    accounts: [
      {
        role: "discount_received",
        label: "discount received",
        account: null,
        default: ref("5050", "Purchase discounts received"),
        choices: [
          ref("5050", "Purchase discounts received"),
          ref("5055", "Early-payment discounts"),
        ],
      },
      {
        role: "discount_allowed",
        label: "discount allowed",
        account: null,
        default: ref("4050", "Sales discounts given"),
        choices: [ref("4050", "Sales discounts given")],
      },
      {
        role: "interest_income",
        label: "interest income",
        account: null,
        default: ref("4500", "Interest income"),
        choices: [ref("4500", "Interest income"), ref("4590", "Late payment charges")],
      },
      {
        role: "interest_expense",
        label: "interest expense",
        account: null,
        default: ref("6050", "Interest expense"),
        choices: [ref("6050", "Interest expense"), ref("6055", "Interest and penalties")],
      },
      {
        role: "penalty",
        label: "penalties (not deductible)",
        account: null,
        default: ref("6050", "Interest expense"),
        choices: [ref("6050", "Interest expense"), ref("6055", "Interest and penalties")],
      },
    ],
    last_change: null,
    ...over,
  };
}
