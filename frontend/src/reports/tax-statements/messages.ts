/** Messages of the tax-purpose statements (K-08-T12; French in K-08-T16). */
import { defineMessages } from "@/i18n";

export const taxStatementMessages = defineMessages({
  incomeTitle: {
    id: "taxStatements.incomeTitle",
    defaultMessage: "Income statement for tax purposes",
    description: "Heading of the tax income statement (K-08)",
  },
  balanceTitle: {
    id: "taxStatements.balanceTitle",
    defaultMessage: "Balance sheet for tax purposes",
    description: "Heading of the tax balance sheet (K-08)",
  },
  sideTitle: {
    id: "taxStatements.sideTitle",
    defaultMessage: "{title} — side by side",
    description: "Heading in the side-by-side view; title = the statement's name",
  },
  year: {
    id: "taxStatements.year",
    defaultMessage: "Tax year {year}: {start} – {end} ({days, plural, one {# day} other {# days}})",
    description: "The tax year's name, dates and length",
  },
  shortYear: {
    id: "taxStatements.shortYear",
    defaultMessage:
      "Short tax year ({days, plural, one {# day} other {# days}}): CCA and the business limit are pro-rated in the corporate tax computation.",
    description: "Note on a short tax year",
  },
  previousYear: {
    id: "taxStatements.previousYear",
    defaultMessage: "Previous year",
    description: "Link to the previous tax year",
  },
  nextYear: {
    id: "taxStatements.nextYear",
    defaultMessage: "Next year",
    description: "Link to the next tax year",
  },
  view: {
    id: "taxStatements.view",
    defaultMessage: "View",
    description: "Label of the view switch (tax / side by side)",
  },
  viewTax: {
    id: "taxStatements.viewTax",
    defaultMessage: "Tax",
    description: "View switch: the tax book alone",
  },
  viewSide: {
    id: "taxStatements.viewSide",
    defaultMessage: "Side by side",
    description: "View switch: accounting, adjustments and tax columns",
  },
  otherIncome: {
    id: "taxStatements.otherIncome",
    defaultMessage: "Income statement",
    description: "Link from the balance sheet to the income statement",
  },
  otherBalance: {
    id: "taxStatements.otherBalance",
    defaultMessage: "Balance sheet",
    description: "Link from the income statement to the balance sheet",
  },
  account: {
    id: "taxStatements.account",
    defaultMessage: "Line",
    description: "Column heading of the statement's labels",
  },
  expand: {
    id: "taxStatements.expand",
    defaultMessage: "Why {line} differs",
    description: "Accessible name of the button opening a line's explanation rows",
  },
  line: {
    id: "taxStatements.line",
    defaultMessage: "· line {number}",
    description: "Schedule 1 line number after a reason's label in an explanation row",
  },
  sentence: {
    id: "taxStatements.sentence",
    defaultMessage: "— {text}",
    description: "The plain-language sentence after a reason's label in an explanation row",
  },
  infoMark: {
    id: "taxStatements.infoMark",
    defaultMessage: "ⓘ",
    description:
      "Visible mark of the info button on the income-tax line (hidden from screen readers)",
  },
  journal: {
    id: "taxStatements.journal",
    defaultMessage: "Journal {number}",
    description: "Link to a journal behind an adjustment",
  },
  taxInfo: {
    id: "taxStatements.taxInfo",
    defaultMessage: "How the income tax was computed",
    description: "Accessible name of the info button on the income-tax line",
  },
  popoverTitle: {
    id: "taxStatements.popoverTitle",
    defaultMessage: "Income tax — {year} computation",
    description: "Heading of the income-tax popover",
  },
  statusConfirmed: {
    id: "taxStatements.statusConfirmed",
    defaultMessage: "Confirmed · version {version}",
    description: "Status chip of a confirmed computation",
  },
  statusDraft: {
    id: "taxStatements.statusDraft",
    defaultMessage: "Draft estimate · version {version}",
    description: "Status chip of a draft computation",
  },
  statusNone: {
    id: "taxStatements.statusNone",
    defaultMessage: "Not computed yet",
    description: "Status chip when there is no computation",
  },
  netIncomeForTax: {
    id: "taxStatements.netIncomeForTax",
    defaultMessage: "Net income for tax",
    description: "Popover line",
  },
  lossApplied: {
    id: "taxStatements.lossApplied",
    defaultMessage: "Non-capital losses applied",
    description: "Popover line",
  },
  taxableIncome: {
    id: "taxStatements.taxableIncome",
    defaultMessage: "Taxable income",
    description: "Popover line",
  },
  federalSmall: {
    id: "taxStatements.federalSmall",
    defaultMessage: "Federal — small business {rate} %",
    description: "Popover line; rate like 9",
  },
  federalGeneral: {
    id: "taxStatements.federalGeneral",
    defaultMessage: "Federal — general {rate} %",
    description: "Popover line; rate like 15",
  },
  province: {
    id: "taxStatements.province",
    defaultMessage: "{province} ({percent} % of income)",
    description: "Popover line of one province's tax",
  },
  totalTax: {
    id: "taxStatements.totalTax",
    defaultMessage: "Total income tax",
    description: "Popover line",
  },
  paid: {
    id: "taxStatements.paid",
    defaultMessage: "Instalments paid",
    description: "Popover line",
  },
  owing: {
    id: "taxStatements.owing",
    defaultMessage: "Balance owing · due {date}",
    description: "Popover line with the balance-due date",
  },
  refund: {
    id: "taxStatements.refund",
    defaultMessage: "Refund expected",
    description: "Popover line when instalments exceed the tax",
  },
  openComputation: {
    id: "taxStatements.openComputation",
    defaultMessage: "Open the corporate tax computation",
    description: "Link to the G-08 computation",
  },
  close: {
    id: "taxStatements.close",
    defaultMessage: "Close",
    description: "Close the popover",
  },
  recompute: {
    id: "taxStatements.recompute",
    defaultMessage: "Recompute in Corporate tax",
    description: "Link in the out-of-date banner",
  },
  compute: {
    id: "taxStatements.compute",
    defaultMessage: "Compute the corporate tax",
    description: "Link in the no-computation banner",
  },
  openCca: {
    id: "taxStatements.openCca",
    defaultMessage: "Open the CCA schedule",
    description: "Link to the I-03 CCA schedule",
  },
  confirmedBy: {
    id: "taxStatements.confirmedBy",
    defaultMessage: "Income tax confirmed by {name} on {date} (version {version}).",
    description: "Footer line of a confirmed computation",
  },
  disclaimer: {
    id: "taxStatements.disclaimer",
    defaultMessage:
      "Numo9 provides software, not tax advice: the income tax comes from the corporate tax computation your accountant confirms.",
    description: "Footer disclaimer",
  },
  reconciled: {
    id: "taxStatements.reconciled",
    defaultMessage: "Every line reconciles: accounting + adjustments = tax.",
    description: "Message under the side-by-side statement",
  },
  uccTitle: {
    id: "taxStatements.uccTitle",
    defaultMessage: "Capital assets — book value to UCC",
    description: "Heading of the UCC reconciliation block",
  },
  uccNbv: {
    id: "taxStatements.uccNbv",
    defaultMessage: "Accounting net book value",
    description: "UCC reconciliation line",
  },
  uccAmortization: {
    id: "taxStatements.uccAmortization",
    defaultMessage: "+ Book amortization removed",
    description: "UCC reconciliation line",
  },
  uccCca: {
    id: "taxStatements.uccCca",
    defaultMessage: "+ Capital cost allowance claimed",
    description: "UCC reconciliation line (a negative amount)",
  },
  uccCarrying: {
    id: "taxStatements.uccCarrying",
    defaultMessage: "= Tax-book carrying amount",
    description: "UCC reconciliation line",
  },
  uccTotal: {
    id: "taxStatements.uccTotal",
    defaultMessage: "UCC at year end (Schedule 8)",
    description: "UCC reconciliation line",
  },
  uccDifference: {
    id: "taxStatements.uccDifference",
    defaultMessage: "Difference (not in a CCA pool)",
    description: "UCC reconciliation line",
  },
  lossTitle: {
    id: "taxStatements.lossTitle",
    defaultMessage: "Non-capital losses carried forward",
    description: "Heading of the loss carry-forward disclosure",
  },
  lossYear: {
    id: "taxStatements.lossYear",
    defaultMessage: "Loss year",
    description: "Loss table column",
  },
  lossCreated: {
    id: "taxStatements.lossCreated",
    defaultMessage: "Created",
    description: "Loss table column",
  },
  lossApplied2: {
    id: "taxStatements.lossAppliedColumn",
    defaultMessage: "Applied",
    description: "Loss table column",
  },
  lossRemaining: {
    id: "taxStatements.lossRemaining",
    defaultMessage: "Remaining",
    description: "Loss table column",
  },
  lossExpires: {
    id: "taxStatements.lossExpires",
    defaultMessage: "Expires",
    description: "Loss table column (the last year it can be used)",
  },
  lossPending: {
    id: "taxStatements.lossPending",
    defaultMessage: "{year} (pending)",
    description: "A loss of the year not on the carry-forward table yet",
  },
  lossAvailable: {
    id: "taxStatements.lossAvailable",
    defaultMessage: "Available at {date}",
    description: "Total line of the loss table",
  },
  lossNone: {
    id: "taxStatements.lossNone",
    defaultMessage: "No non-capital losses carried forward.",
    description: "Empty loss table",
  },
  loading: {
    id: "taxStatements.loading",
    defaultMessage: "Loading the statement…",
    description: "Loading state",
  },
  failed: {
    id: "taxStatements.failed",
    defaultMessage: "The statement couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "taxStatements.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  export: {
    id: "taxStatements.export",
    defaultMessage: "Export {file}",
    description: "Export link of the statement; file = PDF or XLSX",
  },
});
