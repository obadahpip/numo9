import { defineMessages } from "@/i18n";

/** Shared loan labels (FN-01): types, statuses, frequencies… used by the list and the editor. */
export const loanLabels = defineMessages({
  type: {
    id: "finance.loan.type",
    defaultMessage:
      "{type, select, vehicle {Vehicle loan} equipment {Equipment loan} term {Term loan} line_of_credit {Line of credit} shareholder {Shareholder loan} lease_financing {Lease-type financing} mortgage {Mortgage} other {Loan}}",
    description: "The loan type",
  },
  status: {
    id: "finance.loan.status",
    defaultMessage:
      "{status, select, draft {Draft} active {Active} paid_off {Paid off} refinanced {Refinanced} written_off {Written off} other {Other}}",
    description: "The loan status (chip text: never colour alone)",
  },
  direction: {
    id: "finance.loan.direction",
    defaultMessage: "{direction, select, borrowed {Borrowed} lent {Lent} other {Other}}",
    description: "Whether the organisation borrowed or lent the money",
  },
  frequency: {
    id: "finance.loan.frequency",
    defaultMessage:
      "{frequency, select, weekly {Weekly} bi_weekly {Every two weeks} semi_monthly {Twice a month} monthly {Monthly} quarterly {Quarterly} annual {Yearly} other {Other}}",
    description: "The payment frequency",
  },
  compounding: {
    id: "finance.loan.compounding",
    defaultMessage:
      "{compounding, select, monthly {Monthly} semi_annual {Semi-annual} annual {Annual} daily {Daily} simple {Simple (no compounding)} other {Other}}",
    description: "How interest compounds",
  },
  paymentType: {
    id: "finance.loan.paymentType",
    defaultMessage:
      "{type, select, blended {Blended (principal and interest)} fixed_principal {Fixed principal plus interest} interest_only {Interest only} custom {Custom payment} other {Other}}",
    description: "How the loan is repaid",
  },
  rate: {
    id: "finance.loan.rate",
    defaultMessage: "{rate} %",
    description: "An annual rate in the list, e.g. 6.99 %",
  },
});
