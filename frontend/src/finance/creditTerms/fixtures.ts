import type { CreditTermsAccounts } from "./accountsApi";
import type { PaymentTerm } from "./termsApi";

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

/** A payment term of the terms master API (FN-04-T13): 2/10 net 30 without late interest. */
export function paymentTerm(over: Partial<PaymentTerm> = {}): PaymentTerm {
  return {
    id: "t-2-10",
    code: "2_10_net_30",
    name: "2/10 net 30",
    name_i18n: { "en-ca": "2/10 net 30", "fr-ca": "2/10 net 30" },
    terms_type: "days_after_document",
    days: 30,
    discount_pct: "2.00",
    discount_days: 10,
    discount_base: "total",
    discount_tax_adjust: false,
    late_interest_pct: "0.000",
    late_interest_period: "year",
    late_interest_method: "simple",
    late_interest_grace_days: 0,
    late_interest_minimum: "0.00",
    late_interest_annual_pct: "0",
    status: "active",
    summary: {
      "en-ca": "2 % off if paid within 10 days, otherwise due in 30 days",
      "fr-ca": "Escompte de 2 % si payé dans les 10 jours, sinon payable dans les 30 jours",
    },
    ...over,
  };
}
