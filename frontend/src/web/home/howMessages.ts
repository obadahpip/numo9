import { defineMessages } from "@/i18n";

/** "Built around how Canadian books really work": the four answers (Q-01-T09) and their sheets (Z-03). */
export const howMessages = defineMessages({
  revisionTitle: {
    id: "web.home.revisionTitle",
    defaultMessage: "Fix an invoice without starting over",
    description: "Differentiator: invoice revisions",
  },
  revisionBody: {
    id: "web.home.revisionBody",
    defaultMessage:
      "Edit a posted invoice and both versions stay on file: 101 becomes 101-1, with the history attached.",
    description: "Differentiator body: invoice revisions (101 → 101-1)",
  },
  taxTitle: {
    id: "web.home.taxTitle",
    defaultMessage: "GST/HST, QST and payroll the Canadian way",
    description: "Differentiator: Canadian tax",
  },
  taxBody: {
    id: "web.home.taxBody",
    defaultMessage:
      "Filing cycles you can switch, returns you can check line by line, CRA and Revenu Québec terms throughout.",
    description: "Differentiator body: Canadian tax",
  },
  bankTitle: {
    id: "web.home.bankTitle",
    defaultMessage: "Your bank account works from day one",
    description: "Differentiator: never-locked bank accounts",
  },
  bankBody: {
    id: "web.home.bankBody",
    defaultMessage:
      "Spend, receive and transfer before any reconciliation. Reconcile when it suits you. Nothing waits for it.",
    description: "Differentiator body: bank accounts",
  },
  booksTitle: {
    id: "web.home.booksTitle",
    defaultMessage: "Accounting and tax, one set of entries",
    description: "Differentiator: two books",
  },
  booksBody: {
    id: "web.home.booksBody",
    defaultMessage:
      "Statements for your lender and for CRA from the same records, with every difference explained.",
    description: "Differentiator body: accounting book and tax book",
  },
  stage: {
    id: "web.how.stage",
    defaultMessage: "Example",
    description: "Accessible name of the stage that shows the chosen answer on paper",
  },
  invoice: {
    id: "web.how.invoice",
    defaultMessage: "Invoice {number}",
    description: "Title of the sample invoice",
  },
  item: {
    id: "web.how.item",
    defaultMessage: "Deck boards, cedar",
    description: "The one line of the sample invoice",
  },
  each: {
    id: "web.how.each",
    defaultMessage: "{price} each",
    description: "Unit price under the line of the sample invoice",
  },
  quantity: {
    id: "web.how.quantity",
    defaultMessage: "Quantity",
    description: "Accessible name of the quantity buttons",
  },
  less: {
    id: "web.how.less",
    defaultMessage: "One less",
    description: "Button: quantity minus one",
  },
  more: {
    id: "web.how.more",
    defaultMessage: "One more",
    description: "Button: quantity plus one",
  },
  subtotal: {
    id: "web.how.subtotal",
    defaultMessage: "Subtotal",
    description: "Sample invoice",
  },
  hst: {
    id: "web.how.hst",
    defaultMessage: "HST {rate}",
    description: "Sample invoice tax line; {rate} is 13%",
  },
  total: { id: "web.how.total", defaultMessage: "Total", description: "Sample invoice" },
  change: {
    id: "web.how.change",
    defaultMessage: "Change the quantity",
    description: "The save button before anything was changed (disabled)",
  },
  save: {
    id: "web.how.save",
    defaultMessage: "Save as {number}",
    description: "Saves the changed invoice as a revision; {number} is 101-1",
  },
  saved: {
    id: "web.how.saved",
    defaultMessage: "Saved. Both versions are on file",
    description: "The save button after saving",
  },
  period: {
    id: "web.how.period",
    defaultMessage: "{period}, due {due}",
    description: "Under the title of the sample return: its period and due date",
  },
  sales: {
    id: "web.how.sales",
    defaultMessage: "Line {line}, sales",
    description: "GST/HST return line 101",
  },
  collected: {
    id: "web.how.collected",
    defaultMessage: "Line {line}, GST/HST collected",
    description: "GST/HST return line 105",
  },
  credits: {
    id: "web.how.credits",
    defaultMessage: "Line {line}, input tax credits",
    description: "GST/HST return line 108",
  },
  bank: {
    id: "web.how.bank",
    defaultMessage: "Business chequing",
    description: "Title of the sample bank account",
  },
  bankNote: {
    id: "web.how.bankNote",
    defaultMessage: "Not reconciled yet, and nothing is blocked",
    description: "Under the title of the sample bank account",
  },
  spent: {
    id: "web.how.spent",
    defaultMessage: "Spent, warehouse rent",
    description: "Sample bank line: money out",
  },
  received: {
    id: "web.how.received",
    defaultMessage: "Received, {customer}",
    description: "Sample bank line: money in from a customer",
  },
  moved: {
    id: "web.how.moved",
    defaultMessage: "Moved to petty cash",
    description: "Sample bank line: a transfer",
  },
  asset: {
    id: "web.how.asset",
    defaultMessage: "Shelving",
    description: "Title of the sample fixed asset",
  },
  assetNote: {
    id: "web.how.assetNote",
    defaultMessage: "One asset, two books",
    description: "Under the title of the sample fixed asset",
  },
  accountingBook: {
    id: "web.how.accountingBook",
    defaultMessage: "Accounting book",
    description: "First of the two books of the sample asset",
  },
  taxBook: {
    id: "web.how.taxBook",
    defaultMessage: "Tax book",
    description: "Second of the two books of the sample asset",
  },
  depreciation: {
    id: "web.how.depreciation",
    defaultMessage: "Depreciation",
    description: "What the amount of the accounting book is",
  },
  cca: {
    id: "web.how.cca",
    defaultMessage: "CCA, class {number}",
    description: "What the amount of the tax book is: capital cost allowance and its class",
  },
  difference: {
    id: "web.how.difference",
    defaultMessage: "Difference, explained",
    description: "Sample asset: the difference between the two books",
  },
  timing: {
    id: "web.how.timing",
    defaultMessage: "Timing only. It reverses as the asset ages.",
    description: "Why the two books differ",
  },
});
