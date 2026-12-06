import { defineMessages } from "@/i18n";

/** The T5 worksheet screen (N-08-T11). */
export const t5m = defineMessages({
  title: {
    id: "yearend.t5.title",
    defaultMessage: "T5 worksheet · {year}",
    description: "Page heading with the tax year",
  },
  intro: {
    id: "yearend.t5.intro",
    defaultMessage:
      "Dividends and interest your organisation paid in the year. Payments come from the accounts you flag below, or you enter them here. Each one needs a recipient with a SIN or Business Number before the T5 slips are prepared.",
    description: "Explanation under the heading",
  },
  taxYear: {
    id: "yearend.t5.taxYear",
    defaultMessage: "Tax year",
    description: "Label of the tax-year select",
  },
  refresh: {
    id: "yearend.t5.refresh",
    defaultMessage: "Refresh from the ledger",
    description: "Button: list the year's journal lines on the flagged accounts",
  },
  refreshed: {
    id: "yearend.t5.refreshed",
    defaultMessage:
      "{added, plural, =0 {No new payments} one {# new payment} other {# new payments}} from the ledger; {removed, plural, =0 {none removed} one {# removed (reversed)} other {# removed (reversed)}}.",
    description: "Status after refreshing",
  },
  problems: {
    id: "yearend.t5.problems",
    defaultMessage: "Fix before the T5 slips",
    description: "Heading of the problem list",
  },
  fix: { id: "yearend.t5.fix", defaultMessage: "Fix", description: "Chip of a blocking problem" },
  payments: {
    id: "yearend.t5.payments",
    defaultMessage: "Payments",
    description: "Section heading",
  },
  noPayments: {
    id: "yearend.t5.noPayments",
    defaultMessage:
      "No payments yet. Flag your dividend and interest accounts, then refresh from the ledger — or enter a payment below.",
    description: "Empty state",
  },
  date: { id: "yearend.t5.date", defaultMessage: "Date", description: "Column / field label" },
  recipient: {
    id: "yearend.t5.recipient",
    defaultMessage: "Recipient",
    description: "Column / field label",
  },
  income: {
    id: "yearend.t5.income",
    defaultMessage: "Income",
    description: "Column / field label",
  },
  amount: {
    id: "yearend.t5.amount",
    defaultMessage: "Amount",
    description: "Column / field label",
  },
  source: { id: "yearend.t5.source", defaultMessage: "Source", description: "Column header" },
  ledgerSource: {
    id: "yearend.t5.ledgerSource",
    defaultMessage: "Journal {number}",
    description: "Source of a payment from the ledger",
  },
  manualSource: {
    id: "yearend.t5.manualSource",
    defaultMessage: "Entered here",
    description: "Source of a manual payment",
  },
  chooseRecipient: {
    id: "yearend.t5.chooseRecipient",
    defaultMessage: "Choose a recipient",
    description: "Empty option of the recipient select",
  },
  recipientFor: {
    id: "yearend.t5.recipientFor",
    defaultMessage: "Recipient of the payment of {amount} on {date}",
    description: "Accessible label of a row's recipient select",
  },
  remove: { id: "yearend.t5.remove", defaultMessage: "Remove", description: "Button" },
  removePayment: {
    id: "yearend.t5.removePayment",
    defaultMessage: "Remove the payment of {amount} on {date}",
    description: "Accessible label of a row's remove button",
  },
  totals: { id: "yearend.t5.totals", defaultMessage: "Totals", description: "Section heading" },
  kind_eligible_dividend: {
    id: "yearend.t5.kind.eligibleDividend",
    defaultMessage: "Eligible dividends",
    description: "T5 income kind",
  },
  kind_other_dividend: {
    id: "yearend.t5.kind.otherDividend",
    defaultMessage: "Dividends other than eligible dividends",
    description: "T5 income kind",
  },
  kind_interest: {
    id: "yearend.t5.kind.interest",
    defaultMessage: "Interest from Canadian sources",
    description: "T5 income kind",
  },
  addPayment: {
    id: "yearend.t5.addPayment",
    defaultMessage: "Enter a payment",
    description: "Section heading",
  },
  description: {
    id: "yearend.t5.description",
    defaultMessage: "Description",
    description: "Field label",
  },
  add: { id: "yearend.t5.add", defaultMessage: "Add", description: "Button" },
  recipients: {
    id: "yearend.t5.recipients",
    defaultMessage: "Recipients",
    description: "Section heading",
  },
  noRecipients: {
    id: "yearend.t5.noRecipients",
    defaultMessage: "No recipients yet.",
    description: "Empty state",
  },
  noIdentifier: {
    id: "yearend.t5.noIdentifier",
    defaultMessage: "No SIN or BN",
    description: "Shown instead of a masked identifier",
  },
  addRecipient: {
    id: "yearend.t5.addRecipient",
    defaultMessage: "Add a recipient",
    description: "Section heading",
  },
  recipientType: {
    id: "yearend.t5.recipientType",
    defaultMessage: "Recipient type",
    description: "Field label",
  },
  type_1: {
    id: "yearend.t5.type.k1",
    defaultMessage: "Individual",
    description: "T5 recipient type",
  },
  type_2: {
    id: "yearend.t5.type.k2",
    defaultMessage: "Joint account",
    description: "T5 recipient type",
  },
  type_3: {
    id: "yearend.t5.type.k3",
    defaultMessage: "Corporation",
    description: "T5 recipient type",
  },
  type_4: {
    id: "yearend.t5.type.k4",
    defaultMessage: "Association, trust, club or partnership",
    description: "T5 recipient type",
  },
  type_5: {
    id: "yearend.t5.type.k5",
    defaultMessage: "Government or international organisation",
    description: "T5 recipient type",
  },
  lastName: { id: "yearend.t5.lastName", defaultMessage: "Last name", description: "Field label" },
  firstName: {
    id: "yearend.t5.firstName",
    defaultMessage: "First name",
    description: "Field label",
  },
  secondHolder: {
    id: "yearend.t5.secondHolder",
    defaultMessage: "Second holder (joint account)",
    description: "Field label",
  },
  businessName: {
    id: "yearend.t5.businessName",
    defaultMessage: "Business name",
    description: "Field label",
  },
  sin: { id: "yearend.t5.sin", defaultMessage: "SIN", description: "Field label" },
  bn: { id: "yearend.t5.bn", defaultMessage: "Business Number", description: "Field label" },
  identifierHint: {
    id: "yearend.t5.identifierHint",
    defaultMessage:
      "Stored encrypted and shown masked. You can add it later, but the T5 can't be issued without it.",
    description: "Help text under SIN / BN",
  },
  accounts: {
    id: "yearend.t5.accounts",
    defaultMessage: "Flagged accounts",
    description: "Section heading",
  },
  accountsHint: {
    id: "yearend.t5.accountsHint",
    defaultMessage: "Debits to these accounts are listed as dividends or interest paid.",
    description: "Help text",
  },
  noAccounts: {
    id: "yearend.t5.noAccounts",
    defaultMessage: "No accounts flagged yet.",
    description: "Empty state",
  },
  account: { id: "yearend.t5.account", defaultMessage: "Account", description: "Field label" },
  chooseAccount: {
    id: "yearend.t5.chooseAccount",
    defaultMessage: "Choose an account",
    description: "Empty option of the account select",
  },
  flag: { id: "yearend.t5.flag", defaultMessage: "Flag account", description: "Button" },
  unflag: {
    id: "yearend.t5.unflag",
    defaultMessage: "Unflag {account}",
    description: "Accessible label of the unflag button",
  },
  saved: { id: "yearend.t5.saved", defaultMessage: "Saved.", description: "Status after a change" },
  failed: {
    id: "yearend.t5.failed",
    defaultMessage: "That couldn't be saved. Review the fields marked below.",
    description: "Error after a refused change",
  },
  unavailable: {
    id: "yearend.t5.unavailable",
    defaultMessage: "The T5 worksheet couldn't be loaded. Try again later.",
    description: "Error when loading fails",
  },
});
