import { defineMessages } from "@/i18n";

/** The credit-terms accounts card of the Finance settings (FN-04-T11, wireframe FN-04.4). */
export const am = defineMessages({
  pageTitle: {
    id: "finance.creditTerms.accounts.pageTitle",
    defaultMessage: "Finance settings",
    description: "Heading of the Finance settings page",
  },
  title: {
    id: "finance.creditTerms.accounts.title",
    defaultMessage: "Credit terms accounts",
    description: "Heading of the card mapping the credit-terms accounts",
  },
  intro: {
    id: "finance.creditTerms.accounts.intro",
    defaultMessage:
      "Where early-payment discounts and late interest post. Leave an account empty to use the chart's default.",
    description: "Explanation under the card heading",
  },
  useDefault: {
    id: "finance.creditTerms.accounts.useDefault",
    defaultMessage: "Default: {account}",
    description: "Select option: no mapping, the chart's default account posts",
  },
  noDefault: {
    id: "finance.creditTerms.accounts.noDefault",
    defaultMessage: "No default — choose an account",
    description: "Select option when the chart has no default account for the role",
  },
  discount_received: {
    id: "finance.creditTerms.accounts.discountReceived",
    defaultMessage: "Discount received (bills)",
    description: "Account role: early-payment discounts suppliers give",
  },
  discount_allowed: {
    id: "finance.creditTerms.accounts.discountAllowed",
    defaultMessage: "Discount allowed (invoices)",
    description: "Account role: early-payment discounts given to customers",
  },
  interest_income: {
    id: "finance.creditTerms.accounts.interestIncome",
    defaultMessage: "Interest income",
    description: "Account role: late interest charged to customers",
  },
  interest_expense: {
    id: "finance.creditTerms.accounts.interestExpense",
    defaultMessage: "Interest expense",
    description: "Account role: late interest suppliers charge",
  },
  penalty: {
    id: "finance.creditTerms.accounts.penalty",
    defaultMessage: "Penalties (not deductible)",
    description: "Account role: supplier penalties flagged as not deductible",
  },
  types: {
    id: "finance.creditTerms.accounts.types",
    defaultMessage:
      "Income and discounts: revenue or cost-of-sales contra accounts; interest and penalties: expense accounts.",
    description: "Which account types the roles accept",
  },
  lastChange: {
    id: "finance.creditTerms.accounts.lastChange",
    defaultMessage: "Last changed {date, date, medium} by {who}",
    description: "Who changed the mapping last (audit log)",
  },
  history: {
    id: "finance.creditTerms.accounts.history",
    defaultMessage: "History",
    description: "Link to the audit log of the Finance settings",
  },
  save: {
    id: "finance.creditTerms.accounts.save",
    defaultMessage: "Save",
    description: "Save the account mapping",
  },
  saved: {
    id: "finance.creditTerms.accounts.saved",
    defaultMessage: "Credit terms accounts saved.",
    description: "Status after saving",
  },
  failed: {
    id: "finance.creditTerms.accounts.failed",
    defaultMessage: "The accounts couldn't be saved. Review the fields marked.",
    description: "Error after a refused save",
  },
  unavailable: {
    id: "finance.creditTerms.accounts.unavailable",
    defaultMessage: "The credit terms accounts aren't available.",
    description: "Shown when the settings can't be read",
  },
});
