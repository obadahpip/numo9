import { defineMessages } from "@/i18n";

/** The Credit terms & interest screen and the interest run preview (FN-04-T15, FN-04.3/.4). */
export const sc = defineMessages({
  pageTitle: {
    id: "finance.creditTerms.screen.pageTitle",
    defaultMessage: "Credit terms & interest",
    description: "Heading of the Credit terms & interest screen",
  },
  runInterest: {
    id: "finance.creditTerms.screen.runInterest",
    defaultMessage: "Run interest…",
    description: "Link: open the interest run preview",
  },
  accountsLink: {
    id: "finance.creditTerms.screen.accountsLink",
    defaultMessage: "Credit terms accounts",
    description: "Link: the account mapping in Finance settings",
  },
  exportCsv: {
    id: "finance.creditTerms.screen.exportCsv",
    defaultMessage: "Export CSV",
    description: "Link: download the tab as CSV",
  },
  exportXlsx: {
    id: "finance.creditTerms.screen.exportXlsx",
    defaultMessage: "Export XLSX",
    description: "Link: download the tab as a spreadsheet",
  },
  tabs: {
    id: "finance.creditTerms.screen.tabs",
    defaultMessage: "Credit terms views",
    description: "Accessible name of the tab list",
  },
  tabCaptured: {
    id: "finance.creditTerms.screen.tabCaptured",
    defaultMessage: "Discounts captured",
    description: "Tab: early-payment discounts taken",
  },
  tabMissed: {
    id: "finance.creditTerms.screen.tabMissed",
    defaultMessage: "Discounts missed",
    description: "Tab: early-payment discounts not taken",
  },
  tabCharged: {
    id: "finance.creditTerms.screen.tabCharged",
    defaultMessage: "Interest charged",
    description: "Tab: late interest charged to customers",
  },
  tabReceived: {
    id: "finance.creditTerms.screen.tabReceived",
    defaultMessage: "Interest received",
    description: "Tab: late interest suppliers charged us",
  },
  from: {
    id: "finance.creditTerms.screen.from",
    defaultMessage: "From",
    description: "Period start date field",
  },
  to: {
    id: "finance.creditTerms.screen.to",
    defaultMessage: "To",
    description: "Period end date field",
  },
  by: {
    id: "finance.creditTerms.screen.by",
    defaultMessage: "By",
    description: "Group label: group the discounts by supplier, customer or month",
  },
  bySupplier: {
    id: "finance.creditTerms.screen.bySupplier",
    defaultMessage: "Supplier",
    description: "Grouping option: suppliers (bills)",
  },
  byCustomer: {
    id: "finance.creditTerms.screen.byCustomer",
    defaultMessage: "Customer",
    description: "Grouping option: customers (invoices)",
  },
  byMonth: {
    id: "finance.creditTerms.screen.byMonth",
    defaultMessage: "Month",
    description: "Grouping option: months",
  },
  tileCaptured: {
    id: "finance.creditTerms.screen.tileCaptured",
    defaultMessage: "Captured",
    description: "Tile heading: discounts captured",
  },
  tileMissed: {
    id: "finance.creditTerms.screen.tileMissed",
    defaultMessage: "Missed",
    description: "Tile heading: discounts missed",
  },
  tileShare: {
    id: "finance.creditTerms.screen.tileShare",
    defaultMessage: "Captured share",
    description: "Tile heading: captured ÷ (captured + missed)",
  },
  tileShareNote: {
    id: "finance.creditTerms.screen.tileShareNote",
    defaultMessage: "of discounts available, by amount",
    description: "Note under the captured share",
  },
  documents: {
    id: "finance.creditTerms.screen.documents",
    defaultMessage: "{count, plural, one {# document} other {# documents}}",
    description: "Count of bills or invoices",
  },
  colContact: {
    id: "finance.creditTerms.screen.colContact",
    defaultMessage: "Contact",
    description: "Column: supplier or customer",
  },
  colMonth: {
    id: "finance.creditTerms.screen.colMonth",
    defaultMessage: "Month",
    description: "Column: month",
  },
  colCapturedCount: {
    id: "finance.creditTerms.screen.colCapturedCount",
    defaultMessage: "Captured",
    description: "Column: number of documents with a captured discount",
  },
  colCaptured: {
    id: "finance.creditTerms.screen.colCaptured",
    defaultMessage: "Amount captured",
    description: "Column: amount captured",
  },
  colMissedCount: {
    id: "finance.creditTerms.screen.colMissedCount",
    defaultMessage: "Missed",
    description: "Column: number of documents with a missed discount",
  },
  colMissed: {
    id: "finance.creditTerms.screen.colMissed",
    defaultMessage: "Amount missed",
    description: "Column: amount missed",
  },
  colShare: {
    id: "finance.creditTerms.screen.colShare",
    defaultMessage: "Share",
    description: "Column: captured share",
  },
  total: {
    id: "finance.creditTerms.screen.total",
    defaultMessage: "Total",
    description: "Total row label",
  },
  tieoutDiscount: {
    id: "finance.creditTerms.screen.tieoutDiscount",
    defaultMessage:
      "Captured {captured} · discount account(s) in the GL {gl} · tax share {tax} · difference {difference}",
    description: "GL tie-out strip for discounts",
  },
  tieoutInterest: {
    id: "finance.creditTerms.screen.tieoutInterest",
    defaultMessage: "Total {total} · {accounts} in the GL {gl} · difference {difference}",
    description: "GL tie-out strip for interest",
  },
  tieoutOk: {
    id: "finance.creditTerms.screen.tieoutOk",
    defaultMessage: "Ties out",
    description: "Tie-out status: difference is zero",
  },
  tieoutOff: {
    id: "finance.creditTerms.screen.tieoutOff",
    defaultMessage: "Doesn't tie out",
    description: "Tie-out status: difference is not zero",
  },
  emptyDiscounts: {
    id: "finance.creditTerms.screen.emptyDiscounts",
    defaultMessage: "No discounts from {from, date, medium} to {to, date, medium}.",
    description: "Empty state of the discount tabs",
  },
  emptyInterest: {
    id: "finance.creditTerms.screen.emptyInterest",
    defaultMessage: "No interest from {from, date, medium} to {to, date, medium}.",
    description: "Empty state of the interest tabs",
  },
  colCustomer: {
    id: "finance.creditTerms.screen.colCustomer",
    defaultMessage: "Customer",
    description: "Column: customer",
  },
  colSupplier: {
    id: "finance.creditTerms.screen.colSupplier",
    defaultMessage: "Supplier",
    description: "Column: supplier",
  },
  colInvoices: {
    id: "finance.creditTerms.screen.colInvoices",
    defaultMessage: "Interest invoices",
    description: "Column: interest invoices",
  },
  colCharged: {
    id: "finance.creditTerms.screen.colCharged",
    defaultMessage: "Invoices charged",
    description: "Column: overdue invoices charged",
  },
  colBills: {
    id: "finance.creditTerms.screen.colBills",
    defaultMessage: "Interest bills",
    description: "Column: supplier interest bills",
  },
  colRecords: {
    id: "finance.creditTerms.screen.colRecords",
    defaultMessage: "Records",
    description: "Column: supplier interest records",
  },
  colAmount: {
    id: "finance.creditTerms.screen.colAmount",
    defaultMessage: "Amount",
    description: "Column: amount",
  },
  colNonDeductible: {
    id: "finance.creditTerms.screen.colNonDeductible",
    defaultMessage: "Not deductible",
    description: "Column: penalties flagged not deductible",
  },
  note: {
    id: "finance.creditTerms.screen.note",
    defaultMessage:
      "Captured = discounts taken by posted payments (E-07 posts them; this screen only reports). Missed = the discount a document was offered and didn't get.",
    description: "Explanation under the table",
  },
  unavailable: {
    id: "finance.creditTerms.screen.unavailable",
    defaultMessage: "These figures couldn't be loaded.",
    description: "Alert when a tab fails to load",
  },
  runTitle: {
    id: "finance.creditTerms.screen.runTitle",
    defaultMessage: "Interest run",
    description: "Heading of the interest run preview page",
  },
  runIntro: {
    id: "finance.creditTerms.screen.runIntro",
    defaultMessage:
      "Preview the late interest on overdue invoices, then create one interest invoice per customer and currency.",
    description: "Intro of the interest run page",
  },
  asAt: {
    id: "finance.creditTerms.screen.asAt",
    defaultMessage: "Charge interest up to",
    description: "Field: the run's as-at date",
  },
  taxCode: {
    id: "finance.creditTerms.screen.taxCode",
    defaultMessage: "Tax code: Exempt — financial service (sales.exempt)",
    description: "The tax code interest invoices carry by default",
  },
  account: {
    id: "finance.creditTerms.screen.account",
    defaultMessage: "Interest income account: {account}",
    description: "The account interest posts to",
  },
  noAccount: {
    id: "finance.creditTerms.screen.noAccount",
    defaultMessage: "No interest income account: map one in Finance settings.",
    description: "No interest income account available",
  },
  drafts: {
    id: "finance.creditTerms.screen.drafts",
    defaultMessage: "Create the invoices as drafts to review",
    description: "Checkbox: drafts instead of posted invoices",
  },
  preview: {
    id: "finance.creditTerms.screen.preview",
    defaultMessage: "Preview",
    description: "Button: preview the run",
  },
  colInvoice: {
    id: "finance.creditTerms.screen.colInvoice",
    defaultMessage: "Invoice",
    description: "Column: overdue invoice",
  },
  colDays: {
    id: "finance.creditTerms.screen.colDays",
    defaultMessage: "Days",
    description: "Column: days charged",
  },
  colBalance: {
    id: "finance.creditTerms.screen.colBalance",
    defaultMessage: "Overdue balance",
    description: "Column: overdue balance",
  },
  colRate: {
    id: "finance.creditTerms.screen.colRate",
    defaultMessage: "Rate",
    description: "Column: interest rate",
  },
  colPeriod: {
    id: "finance.creditTerms.screen.colPeriod",
    defaultMessage: "Period charged",
    description: "Column: from – to",
  },
  colInterest: {
    id: "finance.creditTerms.screen.colInterest",
    defaultMessage: "Interest",
    description: "Column: interest amount",
  },
  rate: {
    id: "finance.creditTerms.screen.rate",
    defaultMessage: "{rate} % per {period, select, month {month} other {year}}",
    description: "Rate cell",
  },
  periodRange: {
    id: "finance.creditTerms.screen.periodRange",
    defaultMessage: "{start, date, medium} – {end, date, medium}",
    description: "Period charged cell",
  },
  minimumApplied: {
    id: "finance.creditTerms.screen.minimumApplied",
    defaultMessage: "minimum charge",
    description: "Note: the interest was raised to the minimum",
  },
  customerTotal: {
    id: "finance.creditTerms.screen.customerTotal",
    defaultMessage: "{name} ({currency}) — {total}",
    description: "Customer row: name, currency and total",
  },
  skippedTitle: {
    id: "finance.creditTerms.screen.skippedTitle",
    defaultMessage: "Not charged",
    description: "Heading of the skipped invoices",
  },
  reason_disputed: {
    id: "finance.creditTerms.screen.reasonDisputed",
    defaultMessage: "Disputed",
    description: "Skip reason",
  },
  reason_opted_out: {
    id: "finance.creditTerms.screen.reasonOptedOut",
    defaultMessage: "Customer opted out of reminders",
    description: "Skip reason",
  },
  reason_within_grace: {
    id: "finance.creditTerms.screen.reasonWithinGrace",
    defaultMessage: "Within the grace period",
    description: "Skip reason",
  },
  reason_no_rate: {
    id: "finance.creditTerms.screen.reasonNoRate",
    defaultMessage: "No late-interest rate",
    description: "Skip reason",
  },
  reason_interest_invoice: {
    id: "finance.creditTerms.screen.reasonInterestInvoice",
    defaultMessage: "Interest invoice (no interest on interest)",
    description: "Skip reason",
  },
  reason_no_due_date: {
    id: "finance.creditTerms.screen.reasonNoDueDate",
    defaultMessage: "No due date",
    description: "Skip reason",
  },
  reason_charged: {
    id: "finance.creditTerms.screen.reasonCharged",
    defaultMessage: "Already charged to this date",
    description: "Skip reason",
  },
  whatHappens: {
    id: "finance.creditTerms.screen.whatHappens",
    defaultMessage:
      "What happens: one ordinary invoice per customer and currency, dated {date, date, medium} and due the same day, a line per overdue invoice; the days charged are recorded, so the next run starts where this one ends. The monthly job does the same when it is turned on.",
    description: "Plain-language consequences of the run",
  },
  posting: {
    id: "finance.creditTerms.screen.posting",
    defaultMessage:
      "Posting: Dr Accounts receivable {total} / Cr {account} {total} — no tax line (exempt).",
    description: "Journal preview",
  },
  create: {
    id: "finance.creditTerms.screen.create",
    defaultMessage: "Create {count, plural, one {# interest invoice} other {# interest invoices}}",
    description: "Button: create the interest invoices",
  },
  nothing: {
    id: "finance.creditTerms.screen.nothing",
    defaultMessage: "Nothing to charge up to {date, date, medium}.",
    description: "Preview with no charges",
  },
  created: {
    id: "finance.creditTerms.screen.created",
    defaultMessage:
      "{count, plural, one {# interest invoice} other {# interest invoices}} created, {total} in all.",
    description: "Status after the run",
  },
  stale: {
    id: "finance.creditTerms.screen.stale",
    defaultMessage: "The interest changed since the preview: preview again.",
    description: "Alert: stale preview total",
  },
  runFailed: {
    id: "finance.creditTerms.screen.runFailed",
    defaultMessage: "The run couldn't be completed.",
    description: "Alert: the run failed",
  },
  sharePct: {
    id: "finance.creditTerms.screen.sharePct",
    defaultMessage: "{value} %",
    description: "A captured share in percent",
  },
  noShare: {
    id: "finance.creditTerms.screen.noShare",
    defaultMessage: "—",
    description: "No captured share (nothing offered)",
  },
  tieoutLine: {
    id: "finance.creditTerms.screen.tieoutLine",
    defaultMessage: "{status} · {text}",
    description: "Tie-out strip: status then the figures",
  },
  createdLine: {
    id: "finance.creditTerms.screen.createdLine",
    defaultMessage: "— {contact} · {total}",
    description: "After an interest invoice link: customer and total",
  },
  skippedLine: {
    id: "finance.creditTerms.screen.skippedLine",
    defaultMessage: "{number} · {contact} — {reason}",
    description: "An invoice not charged: number, customer, reason",
  },
});
