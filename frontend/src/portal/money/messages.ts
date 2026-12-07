import { defineMessages } from "@/i18n";

/** The client portal's Money section: invoices with revisions, tax payments, loans (O-05-T06 … T08). */
export const pm = defineMessages({
  title: {
    id: "portalMoney.title",
    defaultMessage: "Money",
    description: "Heading of the Money section",
  },
  tabs: {
    id: "portalMoney.tabs",
    defaultMessage: "Money sections",
    description: "Accessible name of the Money tabs",
  },
  tabInvoices: {
    id: "portalMoney.tabInvoices",
    defaultMessage: "Invoices",
    description: "Tab: the organisation's sales invoices",
  },
  tabTaxes: {
    id: "portalMoney.tabTaxes",
    defaultMessage: "Tax payments",
    description: "Tab: tax payments",
  },
  tabLoans: {
    id: "portalMoney.tabLoans",
    defaultMessage: "Loans",
    description: "Tab: loans",
  },
  invoicesIntro: {
    id: "portalMoney.invoicesIntro",
    defaultMessage:
      "Your invoices as your customers see them now. A revised invoice shows its current version; earlier versions stay readable.",
    description: "Under the invoices heading",
  },
  colNumber: {
    id: "portalMoney.colNumber",
    defaultMessage: "Number",
    description: "Invoices column",
  },
  colCustomer: {
    id: "portalMoney.colCustomer",
    defaultMessage: "Customer",
    description: "Invoices column",
  },
  colDue: {
    id: "portalMoney.colDue",
    defaultMessage: "Due",
    description: "Invoices column",
  },
  colTotal: {
    id: "portalMoney.colTotal",
    defaultMessage: "Total",
    description: "Invoices column",
  },
  colOwing: {
    id: "portalMoney.colOwing",
    defaultMessage: "Still owed",
    description: "Invoices column: amount still owed",
  },
  colStatus: {
    id: "portalMoney.colStatus",
    defaultMessage: "Status",
    description: "Invoices column",
  },
  revisedTo: {
    id: "portalMoney.revisedTo",
    defaultMessage: "Revised → {number}",
    description: "Under a revised invoice: the number it is known by now",
  },
  earlier: {
    id: "portalMoney.earlier",
    defaultMessage: "Earlier version {number}",
    description: "Link to a superseded version of an invoice",
  },
  open: {
    id: "portalMoney.open",
    defaultMessage: "View {number}",
    description: "Link to an invoice's current version",
  },
  copyLink: {
    id: "portalMoney.copyLink",
    defaultMessage: "Copy pay link",
    description: "Button: create a pay link for the invoice and copy it",
  },
  copied: {
    id: "portalMoney.copied",
    defaultMessage:
      "Pay link for {number} copied. Anyone with the link can pay the current balance.",
    description: "Status after copying a pay link",
  },
  copyShown: {
    id: "portalMoney.copyShown",
    defaultMessage: "Pay link for {number}: {url}",
    description: "Status when the browser can't copy: the link is shown to copy by hand",
  },
  copyFailed: {
    id: "portalMoney.copyFailed",
    defaultMessage: "The pay link couldn't be created.",
    description: "Error when creating the pay link failed",
  },
  noInvoices: {
    id: "portalMoney.noInvoices",
    defaultMessage: "No invoices yet",
    description: "Empty state title",
  },
  noInvoicesBody: {
    id: "portalMoney.noInvoicesBody",
    defaultMessage: "Approved invoices appear here with their current version.",
    description: "Empty state body",
  },
  loadFailed: {
    id: "portalMoney.loadFailed",
    defaultMessage: "Your invoices couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "portalMoney.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  loading: {
    id: "portalMoney.loading",
    defaultMessage: "Loading…",
    description: "Loading status",
  },
  back: {
    id: "portalMoney.back",
    defaultMessage: "Back to invoices",
    description: "Link from an invoice version back to the list",
  },
  watermark: {
    id: "portalMoney.watermark",
    defaultMessage: "Superseded",
    description: "Watermark across a superseded invoice version",
  },
  supersededNotice: {
    id: "portalMoney.supersededNotice",
    defaultMessage: "This version was replaced by {number}. It is read-only.",
    description: "Banner on a superseded invoice version",
  },
  openCurrent: {
    id: "portalMoney.openCurrent",
    defaultMessage: "Open the current version ({number})",
    description: "Link from a superseded version to the current one",
  },
  versions: {
    id: "portalMoney.versions",
    defaultMessage: "Versions",
    description: "Heading of the version list of an invoice",
  },
  versionCurrent: {
    id: "portalMoney.versionCurrent",
    defaultMessage: "{number} (current)",
    description: "The current version in the version list",
  },
  issued: {
    id: "portalMoney.issued",
    defaultMessage: "Issued {date} · to {customer}",
    description: "Under the invoice version heading",
  },
  issuedNoDate: {
    id: "portalMoney.issuedNoDate",
    defaultMessage: "To {customer}",
    description: "Under the heading when the issue date isn't known",
  },
  reason: {
    id: "portalMoney.reason",
    defaultMessage: "Why it was revised: {reason}",
    description: "The revision's reason",
  },
  lineDescription: {
    id: "portalMoney.lineDescription",
    defaultMessage: "Description",
    description: "Line column",
  },
  lineQuantity: {
    id: "portalMoney.lineQuantity",
    defaultMessage: "Quantity",
    description: "Line column",
  },
  lineAmount: {
    id: "portalMoney.lineAmount",
    defaultMessage: "Amount",
    description: "Line column",
  },
  subtotal: {
    id: "portalMoney.subtotal",
    defaultMessage: "Subtotal",
    description: "Totals row",
  },
  total: {
    id: "portalMoney.total",
    defaultMessage: "Total",
    description: "Totals row",
  },
  notFound: {
    id: "portalMoney.notFound",
    defaultMessage: "That invoice version doesn't exist.",
    description: "Error when the version isn't found",
  },
  taxesForbiddenTitle: {
    id: "portalMoney.taxesForbiddenTitle",
    defaultMessage: "Tax payments aren't part of your role",
    description: "Panel when the person's role doesn't include tax payments",
  },
  taxesForbiddenBody: {
    id: "portalMoney.taxesForbiddenBody",
    defaultMessage: "Ask an owner or admin if you need to see or approve tax payments.",
    description: "Panel body",
  },
  taxesViewOnly: {
    id: "portalMoney.taxesViewOnly",
    defaultMessage:
      "You can follow these payments. Approving them needs the tax payment approval permission.",
    description: "Note for people who may see but not approve tax payments",
  },
  taxesLoadFailed: {
    id: "portalMoney.taxesLoadFailed",
    defaultMessage: "Your tax payments couldn't be loaded.",
    description: "Error state",
  },
  loansIntro: {
    id: "portalMoney.loansIntro",
    defaultMessage:
      "Balances and payments from your loan schedules; interest since {date}, the start of your financial year.",
    description: "Under the loans heading",
  },
  loanBorrowed: {
    id: "portalMoney.loanBorrowed",
    defaultMessage: "Borrowed",
    description: "Loan direction: money the organisation owes",
  },
  loanLent: {
    id: "portalMoney.loanLent",
    defaultMessage: "Lent",
    description: "Loan direction: money owed to the organisation",
  },
  loanBalance: {
    id: "portalMoney.loanBalance",
    defaultMessage: "Balance",
    description: "Loan figure",
  },
  loanNext: {
    id: "portalMoney.loanNext",
    defaultMessage: "Next payment",
    description: "Loan figure",
  },
  loanNextValue: {
    id: "portalMoney.loanNextValue",
    defaultMessage: "{amount} on {date}",
    description: "Next payment amount and date",
  },
  loanNoNext: {
    id: "portalMoney.loanNoNext",
    defaultMessage: "None scheduled",
    description: "No next payment",
  },
  loanInterest: {
    id: "portalMoney.loanInterest",
    defaultMessage: "Interest this year",
    description: "Loan figure: interest accrued since the start of the financial year",
  },
  loanRate: {
    id: "portalMoney.loanRate",
    defaultMessage: "{rate} % a year",
    description: "Loan rate",
  },
  loanOpen: {
    id: "portalMoney.loanOpen",
    defaultMessage: "Open {label}",
    description: "Link to the loan in the full app",
  },
  noLoans: {
    id: "portalMoney.noLoans",
    defaultMessage: "No loans",
    description: "Empty state title",
  },
  noLoansBody: {
    id: "portalMoney.noLoansBody",
    defaultMessage: "Loans you record in Finance appear here with their balance and next payment.",
    description: "Empty state body",
  },
  loansForbiddenTitle: {
    id: "portalMoney.loansForbiddenTitle",
    defaultMessage: "Loans aren't part of your role",
    description: "Panel when the person's role doesn't include loans",
  },
  loansForbiddenBody: {
    id: "portalMoney.loansForbiddenBody",
    defaultMessage: "Ask an owner or admin if you need to see the loans.",
    description: "Panel body",
  },
  loansLoadFailed: {
    id: "portalMoney.loansLoadFailed",
    defaultMessage: "Your loans couldn't be loaded.",
    description: "Error state",
  },
});
