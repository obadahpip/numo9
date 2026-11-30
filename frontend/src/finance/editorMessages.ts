import { defineMessages } from "@/i18n";

/** The loan editor (FN-01-T14): type cards, quick form, More terms, existing loan, accounts. */
export const lem = defineMessages({
  newTitle: {
    id: "finance.loan.form.newTitle",
    defaultMessage: "Add a loan",
    description: "Heading of a new loan",
  },
  newExistingTitle: {
    id: "finance.loan.form.newExistingTitle",
    defaultMessage: "Add an existing loan",
    description: "Heading of a new loan in existing-loan mode",
  },
  backToList: {
    id: "finance.loan.form.backToList",
    defaultMessage: "Back to loans",
    description: "Link to the loans list",
  },
  kind: {
    id: "finance.loan.form.kind",
    defaultMessage: "What kind of financing?",
    description: "Legend of the loan type cards",
  },
  typeHelp: {
    id: "finance.loan.form.typeHelp",
    defaultMessage:
      "{type, select, vehicle {A car, van or truck} equipment {Machines, tools, computers} term {A fixed amount repaid over time} line_of_credit {Draw and repay as you need} shareholder {Money to or from an owner} lease_financing {Payments that finance an asset} mortgage {Property, longer amortization} other {Financing}}",
    description: "Plain description under a loan type card",
  },
  direction: {
    id: "finance.loan.form.direction",
    defaultMessage: "Direction",
    description: "Legend: borrowed or lent",
  },
  borrowed: {
    id: "finance.loan.form.borrowed",
    defaultMessage: "We borrowed",
    description: "Direction option: the organisation owes the money",
  },
  lent: {
    id: "finance.loan.form.lent",
    defaultMessage: "We lent",
    description: "Direction option: the organisation is owed the money",
  },
  lender: {
    id: "finance.loan.form.lender",
    defaultMessage: "{direction, select, lent {Borrower} other {Lender}}",
    description: "Label of the contact picker",
  },
  contactSearch: {
    id: "finance.loan.form.contactSearch",
    defaultMessage: "Search contacts",
    description: "Placeholder of the lender/borrower picker",
  },
  noContacts: {
    id: "finance.loan.form.noContacts",
    defaultMessage: "No contact matches. Add the lender under Contacts first.",
    description: "Empty contact picker",
  },
  reference: {
    id: "finance.loan.form.reference",
    defaultMessage: "Contract or reference",
    description: "Label",
  },
  paper: {
    id: "finance.loan.form.paper",
    defaultMessage: "From the lender's paper",
    description: "Heading of the five-field quick form",
  },
  amount: {
    id: "finance.loan.form.amount",
    defaultMessage: "Amount",
    description: "Label: the principal (a revolving line: its limit)",
  },
  limit: {
    id: "finance.loan.form.limit",
    defaultMessage: "Credit limit",
    description: "Label of the amount for a revolving line of credit",
  },
  rate: {
    id: "finance.loan.form.rate",
    defaultMessage: "Annual rate",
    description: "Label",
  },
  rateHint: {
    id: "finance.loan.form.rateHint",
    defaultMessage: "6.99, 6.99% or 0.0699",
    description: "Hint: accepted rate formats",
  },
  term: {
    id: "finance.loan.form.term",
    defaultMessage: "Term (months)",
    description: "Label",
  },
  frequency: {
    id: "finance.loan.form.frequency",
    defaultMessage: "Payments",
    description: "Label of the payment frequency",
  },
  firstPayment: {
    id: "finance.loan.form.firstPayment",
    defaultMessage: "First payment",
    description: "Label of the first payment date",
  },
  summaryTitle: {
    id: "finance.loan.form.summaryTitle",
    defaultMessage: "Schedule",
    description: "Heading of the schedule summary card",
  },
  summaryCount: {
    id: "finance.loan.form.summaryCount",
    defaultMessage: "{count, plural, one {# payment} other {# payments}} · {frequency}",
    description: "Number of payments and frequency",
  },
  summaryFirst: {
    id: "finance.loan.form.summaryFirst",
    defaultMessage: "First payment {date}",
    description: "First payment date in the summary card",
  },
  summaryPending: {
    id: "finance.loan.form.summaryPending",
    defaultMessage: "Enter the amount, rate, term and first payment to see the schedule.",
    description: "Summary card before the five numbers are in",
  },
  summaryRevolving: {
    id: "finance.loan.form.summaryRevolving",
    defaultMessage: "Revolving: interest on the daily balance, no fixed payments.",
    description: "Summary card of a line of credit",
  },
  moreTerms: {
    id: "finance.loan.form.moreTerms",
    defaultMessage: "More terms",
    description: "Collapsible section: disbursement, compounding, payment type, balloon…",
  },
  disbursementDate: {
    id: "finance.loan.form.disbursementDate",
    defaultMessage: "Disbursement date",
    description: "Label",
  },
  disbursementHint: {
    id: "finance.loan.form.disbursementHint",
    defaultMessage: "The day the money was paid out",
    description: "Hint",
  },
  compounding: {
    id: "finance.loan.form.compounding",
    defaultMessage: "Compounding",
    description: "Label",
  },
  compoundingHint: {
    id: "finance.loan.form.compoundingHint",
    defaultMessage: "Mortgages usually compound semi-annually",
    description: "Hint",
  },
  paymentType: {
    id: "finance.loan.form.paymentType",
    defaultMessage: "Payment type",
    description: "Label",
  },
  paymentAmount: {
    id: "finance.loan.form.paymentAmount",
    defaultMessage: "Payment from the contract",
    description: "Label of the custom payment amount",
  },
  rateType: {
    id: "finance.loan.form.rateType",
    defaultMessage: "Rate type",
    description: "Label",
  },
  rateTypeOption: {
    id: "finance.loan.form.rateTypeOption",
    defaultMessage: "{type, select, fixed {Fixed} variable {Variable} other {Other}}",
    description: "Rate type option",
  },
  amortisation: {
    id: "finance.loan.form.amortisation",
    defaultMessage: "Amortization (months)",
    description: "Label",
  },
  amortisationHint: {
    id: "finance.loan.form.amortisationHint",
    defaultMessage: "Longer than the term: the balance left is renewed",
    description: "Hint",
  },
  balloon: {
    id: "finance.loan.form.balloon",
    defaultMessage: "Balloon or residual",
    description: "Label",
  },
  currency: {
    id: "finance.loan.form.currency",
    defaultMessage: "Currency",
    description: "Label",
  },
  rateChange: {
    id: "finance.loan.form.rateChange",
    defaultMessage: "Rate change applies",
    description: "Label",
  },
  rateChangeOption: {
    id: "finance.loan.form.rateChangeOption",
    defaultMessage:
      "{basis, select, next_period {From the next period} split_by_days {Split the period by days} other {Other}}",
    description: "Rate change basis option",
  },
  rollBusinessDay: {
    id: "finance.loan.form.rollBusinessDay",
    defaultMessage: "Move payments on weekends and holidays to the next business day",
    description: "Checkbox",
  },
  revolving: {
    id: "finance.loan.form.revolving",
    defaultMessage: "Revolving line of credit (draw and repay)",
    description: "Checkbox",
  },
  dailyBasis: {
    id: "finance.loan.form.dailyBasis",
    defaultMessage: "Interest on the daily balance",
    description: "Checkbox",
  },
  security: {
    id: "finance.loan.form.security",
    defaultMessage: "Security or collateral",
    description: "Label",
  },
  asset: {
    id: "finance.loan.form.asset",
    defaultMessage: "Financed asset",
    description: "Label of the asset picker",
  },
  assetUnavailable: {
    id: "finance.loan.form.assetUnavailable",
    defaultMessage: "Available once Fixed assets is set up. Note the asset under security for now.",
    description: "Hint of the disabled asset picker",
  },
  fees: {
    id: "finance.loan.form.fees",
    defaultMessage: "Fees",
    description: "Heading of the fees table",
  },
  feesAfterSave: {
    id: "finance.loan.form.feesAfterSave",
    defaultMessage: "Save the loan first, then add its fees.",
    description: "Fees section of an unsaved loan",
  },
  feeDescription: {
    id: "finance.loan.form.feeDescription",
    defaultMessage: "Fee",
    description: "Column / label",
  },
  feeAmount: {
    id: "finance.loan.form.feeAmount",
    defaultMessage: "Fee amount",
    description: "Column / label",
  },
  feeDate: {
    id: "finance.loan.form.feeDate",
    defaultMessage: "Fee date",
    description: "Column / label",
  },
  feeTreatment: {
    id: "finance.loan.form.feeTreatment",
    defaultMessage: "Fee treatment",
    description: "Column / label",
  },
  feeTreatmentOption: {
    id: "finance.loan.form.feeTreatmentOption",
    defaultMessage:
      "{treatment, select, capitalise {Add to the loan} expense {Expense it} other {Other}}",
    description: "Fee treatment option",
  },
  feeRow: {
    id: "finance.loan.form.feeRow",
    defaultMessage: "{description} · {amount} · {date} · {treatment}",
    description: "A fee of the loan: name, amount, date, treatment",
  },
  assetNone: {
    id: "finance.loan.form.assetNone",
    defaultMessage: "No asset",
    description: "Empty option of the financed asset picker",
  },
  addFee: {
    id: "finance.loan.form.addFee",
    defaultMessage: "Add fee",
    description: "Button",
  },
  existingToggle: {
    id: "finance.loan.form.existingToggle",
    defaultMessage: "This loan already exists — it started before today",
    description: "Toggle: existing-loan mode",
  },
  whereItStands: {
    id: "finance.loan.form.whereItStands",
    defaultMessage: "Where it stands",
    description: "Heading of the existing-loan fields",
  },
  balanceOwed: {
    id: "finance.loan.form.balanceOwed",
    defaultMessage: "Balance owed",
    description: "Label",
  },
  asOf: {
    id: "finance.loan.form.asOf",
    defaultMessage: "Balance as at",
    description: "Label",
  },
  nextPayment: {
    id: "finance.loan.form.nextPayment",
    defaultMessage: "Next payment",
    description: "Label",
  },
  paymentsLeft: {
    id: "finance.loan.form.paymentsLeft",
    defaultMessage: "Payments left",
    description: "Label",
  },
  offsetAccount: {
    id: "finance.loan.form.offsetAccount",
    defaultMessage: "Account that holds the balance today",
    description: "Label: where the old books carry the loan",
  },
  offsetHint: {
    id: "finance.loan.form.offsetHint",
    defaultMessage:
      "Used when the balance date is on or after your conversion date (or there is none); before it, the balance joins the conversion balances.",
    description: "Hint of the offset account",
  },
  noOffset: {
    id: "finance.loan.form.noOffset",
    defaultMessage: "Choose an account",
    description: "Empty option",
  },
  accountsTitle: {
    id: "finance.loan.form.accountsTitle",
    defaultMessage: "Accounts this loan uses",
    description: "Heading of the account preview card",
  },
  accountsCreate: {
    id: "finance.loan.form.accountsCreate",
    defaultMessage: "Nothing is created until you save.",
    description: "Account preview: some accounts will be created",
  },
  accountsExisting: {
    id: "finance.loan.form.accountsExisting",
    defaultMessage: "The loan uses these accounts.",
    description: "Account preview: every account exists",
  },
  accountRole: {
    id: "finance.loan.form.accountRole",
    defaultMessage:
      "{role, select, parent {Parent} loan {Loan account} interest {Interest} accrued_interest {Accrued interest} other {Account}}",
    description: "Role of an account in the preview",
  },
  accountRow: {
    id: "finance.loan.form.accountRow",
    defaultMessage: "{code} {name}",
    description: "An account in the preview",
  },
  accountNew: {
    id: "finance.loan.form.accountNew",
    defaultMessage: "New · GIFI {gifi}",
    description: "Badge of an account that saving creates",
  },
  accountUnder: {
    id: "finance.loan.form.accountUnder",
    defaultMessage: "under {code}",
    description: "Parent of a new sub-account",
  },
  bankAccount: {
    id: "finance.loan.form.bankAccount",
    defaultMessage: "Paid from",
    description: "Label of the bank account payments come from",
  },
  noBank: {
    id: "finance.loan.form.noBank",
    defaultMessage: "Choose a bank account",
    description: "Empty option of the bank account select",
  },
  save: {
    id: "finance.loan.form.save",
    defaultMessage: "Save loan",
    description: "Button (Ctrl+Enter)",
  },
  saving: {
    id: "finance.loan.form.saving",
    defaultMessage: "Saving…",
    description: "Button while saving",
  },
  cancel: {
    id: "finance.loan.form.cancel",
    defaultMessage: "Cancel",
    description: "Button (Esc)",
  },
  saved: {
    id: "finance.loan.form.saved",
    defaultMessage: "Saved.",
    description: "Status after saving",
  },
  failed: {
    id: "finance.loan.form.failed",
    defaultMessage: "The loan wasn't saved. Fix the fields marked below.",
    description: "Form error summary",
  },
  openingFailed: {
    id: "finance.loan.form.openingFailed",
    defaultMessage: "The loan is saved, but its opening balance wasn't: {detail}",
    description: "The existing-loan opening balance was refused after saving",
  },
  loadFailed: {
    id: "finance.loan.form.loadFailed",
    defaultMessage: "The loan couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "finance.loan.form.retry",
    defaultMessage: "Try again",
    description: "Button",
  },
  termsLocked: {
    id: "finance.loan.form.termsLocked",
    defaultMessage:
      "This loan is {status}: its terms are fixed. Record a rate change or a restructure instead.",
    description: "Notice on an active or closed loan",
  },
  keyboardHint: {
    id: "finance.loan.form.keyboardHint",
    defaultMessage: "Ctrl+Enter saves · Esc cancels",
    description: "Keyboard hint",
  },
  amountRequired: {
    id: "finance.loan.form.amountRequired",
    defaultMessage: "Enter the amount of the loan, above zero (for example 35,000.00).",
    description: "Inline check",
  },
  firstBeforeDisbursement: {
    id: "finance.loan.form.firstBeforeDisbursement",
    defaultMessage:
      "The first payment is before the money was paid out. Move the first payment to the disbursement date or later.",
    description: "Inline check: first payment before disbursement",
  },
  balloonTooHigh: {
    id: "finance.loan.form.balloonTooHigh",
    defaultMessage:
      "The balloon must be less than the amount. Lower the balloon or verify the amount.",
    description: "Inline check",
  },
});
