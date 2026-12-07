import { defineMessages } from "@/i18n";

/** Pre-flight checklist and review (G-09-T29, wireframe G-09.2). */
export const pm = defineMessages({
  reviewTitle: {
    id: "tax.payments.review.title",
    defaultMessage: "Pay {label}",
    description: "Heading of the payment review panel",
  },
  close: { id: "tax.payments.review.close", defaultMessage: "Close", description: "Close button" },
  loading: {
    id: "tax.payments.review.loading",
    defaultMessage: "Checking this payment…",
    description: "Live status while the review loads",
  },
  loadFailed: {
    id: "tax.payments.review.loadFailed",
    defaultMessage: "This payment couldn't be reviewed. Try again.",
    description: "Error when the review can't load",
  },
  preflightTitle: {
    id: "tax.payments.review.preflightTitle",
    defaultMessage: "Before you pay",
    description: "Heading of the pre-flight checklist",
  },
  severityOk: {
    id: "tax.payments.review.severityOk",
    defaultMessage: "Passed:",
    description: "Screen-reader prefix of a passed check",
  },
  severityInfo: {
    id: "tax.payments.review.severityInfo",
    defaultMessage: "Note:",
    description: "Screen-reader prefix of an information check",
  },
  severityWarning: {
    id: "tax.payments.review.severityWarning",
    defaultMessage: "Warning:",
    description: "Screen-reader prefix of a warning check",
  },
  severityError: {
    id: "tax.payments.review.severityError",
    defaultMessage: "Must be fixed:",
    description: "Screen-reader prefix of a blocking check",
  },
  reviewHeading: {
    id: "tax.payments.review.heading",
    defaultMessage: "Review",
    description: "Heading of the review section",
  },
  payee: { id: "tax.payments.review.payee", defaultMessage: "Paid to", description: "Review row" },
  programAccount: {
    id: "tax.payments.review.programAccount",
    defaultMessage: "Program account",
    description: "Review row",
  },
  period: { id: "tax.payments.review.period", defaultMessage: "Period", description: "Review row" },
  dueDate: {
    id: "tax.payments.review.dueDate",
    defaultMessage: "Due date",
    description: "Review row",
  },
  amount: {
    id: "tax.payments.review.amount",
    defaultMessage: "Amount",
    description: "Label of the amount field",
  },
  amountHelp: {
    id: "tax.payments.review.amountHelp",
    defaultMessage: "Up to the balance of {balance}. A part payment leaves the rest owing.",
    description: "Help under the amount field",
  },
  amountInvalid: {
    id: "tax.payments.review.amountInvalid",
    defaultMessage: "Enter an amount like 1,234.56, up to {balance}.",
    description: "Error of the amount field",
  },
  sourceAccount: {
    id: "tax.payments.review.sourceAccount",
    defaultMessage: "Pay from",
    description: "Label of the bank account select",
  },
  chooseAccount: {
    id: "tax.payments.review.chooseAccount",
    defaultMessage: "Choose a bank account",
    description: "Placeholder of the bank account select",
  },
  when: {
    id: "tax.payments.review.when",
    defaultMessage: "When",
    description: "Legend: pay now or on the due date",
  },
  payNow: {
    id: "tax.payments.review.payNow",
    defaultMessage: "Pay today",
    description: "Radio option",
  },
  payOnDue: {
    id: "tax.payments.review.payOnDue",
    defaultMessage: "Schedule for the due date ({date})",
    description: "Radio option: schedule the payment for the due date",
  },
  howSent: {
    id: "tax.payments.review.howSent",
    defaultMessage: "How this payment is sent",
    description: "Disclosure: route and fees",
  },
  howProvider: {
    id: "tax.payments.review.howProvider",
    defaultMessage:
      "{provider} sends the money to the {agency} and confirms it; Numo9 records the confirmation number. No fee is charged by Numo9.",
    description: "Route explanation: provider",
  },
  howBankFile: {
    id: "tax.payments.review.howBankFile",
    defaultMessage:
      "Numo9 prepares a bill-payment file with the {agency} as payee. Upload it to your online banking, then confirm here once the bank has processed it.",
    description: "Route explanation: bank file",
  },
  postingTitle: {
    id: "tax.payments.review.postingTitle",
    defaultMessage: "What will be posted when it's confirmed",
    description: "Heading of the posting preview",
  },
  postingDebit: {
    id: "tax.payments.review.postingDebit",
    defaultMessage: "Debit {account} {amount}",
    description: "Posting preview: the liability debited",
  },
  postingCredit: {
    id: "tax.payments.review.postingCredit",
    defaultMessage: "Credit {account} {amount}",
    description: "Posting preview: the bank credited",
  },
  liabilityGst: {
    id: "tax.payments.review.liabilityGst",
    defaultMessage: "GST/HST payable",
    description: "Liability account name",
  },
  liabilityQst: {
    id: "tax.payments.review.liabilityQst",
    defaultMessage: "QST payable",
    description: "Liability account name",
  },
  liabilityPayroll: {
    id: "tax.payments.review.liabilityPayroll",
    defaultMessage: "CPP, EI and income tax payable",
    description: "Liability accounts of a payroll remittance",
  },
  liabilityCorp: {
    id: "tax.payments.review.liabilityCorp",
    defaultMessage: "Income tax payable",
    description: "Liability account name",
  },
  liabilityEht: {
    id: "tax.payments.review.liabilityEht",
    defaultMessage: "EHT payable",
    description: "Liability account name",
  },
  payButton: {
    id: "tax.payments.review.payButton",
    defaultMessage: "Pay {amount} to {agency}",
    description: "The single confirm button: names the amount and the agency",
  },
  scheduleButton: {
    id: "tax.payments.review.scheduleButton",
    defaultMessage: "Schedule {amount} for {date}",
    description: "Confirm button when scheduling for the due date",
  },
  sending: {
    id: "tax.payments.review.sending",
    defaultMessage: "Sending…",
    description: "Button label while the payment is being sent",
  },
  totpLabel: {
    id: "tax.payments.review.totpLabel",
    defaultMessage: "6-digit code from your authenticator app",
    description: "Step-up code field for large payments",
  },
  statusNow: {
    id: "tax.payments.review.statusNow",
    defaultMessage: "Payment {status}.",
    description: "Live region: the payment's current status",
  },
  statusConfirmed: {
    id: "tax.payments.review.statusConfirmed",
    defaultMessage: "Payment confirmed. Confirmation number {number}.",
    description: "Live region: confirmed with the agency's number",
  },
  statusAwaiting: {
    id: "tax.payments.review.statusAwaiting",
    defaultMessage:
      "This payment is over your approval limit: it waits for an approver before anything is sent.",
    description: "Live region: the payment waits for approval",
  },
  statusScheduled: {
    id: "tax.payments.review.statusScheduled",
    defaultMessage: "Payment scheduled for {date}. We'll remind you before it goes.",
    description: "Live region: the payment is scheduled",
  },
  statusFailed: {
    id: "tax.payments.review.statusFailed",
    defaultMessage: "The payment didn't go through: {reason}",
    description: "Live region: the payment failed",
  },
  openPayment: {
    id: "tax.payments.review.openPayment",
    defaultMessage: "See the payment",
    description: "Link to the payment detail after paying",
  },
});
