import { defineMessages } from "@/i18n";

/** Organisation home (Z-03): the five product notes and the tickets of the next 90 days. */
export const hm = defineMessages({
  notes: {
    id: "orgHome.notes.label",
    defaultMessage: "Your five products",
    description: "Accessible name of the product notes on Home",
  },
  accounting: {
    id: "orgHome.notes.accounting",
    defaultMessage: "Accounting",
    description: "Product",
  },
  tax: { id: "orgHome.notes.tax", defaultMessage: "Tax", description: "Product" },
  payroll: { id: "orgHome.notes.payroll", defaultMessage: "Payroll", description: "Product" },
  inventory: { id: "orgHome.notes.inventory", defaultMessage: "Inventory", description: "Product" },
  finance: { id: "orgHome.notes.finance", defaultMessage: "Finance", description: "Product" },
  loading: {
    id: "orgHome.notes.loading",
    defaultMessage: "Loading…",
    description: "A product note while its figure loads",
  },
  failed: {
    id: "orgHome.notes.failed",
    defaultMessage: "Not loaded",
    description: "A product note whose figure failed to load",
  },
  failedHint: {
    id: "orgHome.notes.failedHint",
    defaultMessage: "Open {product} to see it there.",
    description: "Under a product note's failure",
  },
  notIncluded: {
    id: "orgHome.notes.notIncluded",
    defaultMessage: "Not in your package",
    description: "A product note: the package doesn't include the product",
  },
  notIncludedBody: {
    id: "orgHome.notes.notIncludedBody",
    defaultMessage: "Add {product} to your package when you need it.",
    description: "Paper of a product note outside the package",
  },
  seePackages: {
    id: "orgHome.notes.seePackages",
    defaultMessage: "See packages",
    description: "Link to the subscription page",
  },
  owedLate: {
    id: "orgHome.notes.owedLate",
    defaultMessage:
      "owed to you, {count, plural, one {# invoice is late} other {# invoices are late}}",
    description: "Under the amount customers owe",
  },
  owedOnTime: {
    id: "orgHome.notes.owedOnTime",
    defaultMessage: "owed to you, nothing is late",
    description: "Under the amount customers owe",
  },
  daysLate: {
    id: "orgHome.notes.daysLate",
    defaultMessage: "{count, plural, one {# day late} other {# days late}}",
    description: "An overdue invoice on the accounting note",
  },
  dueOn: {
    id: "orgHome.notes.dueOn",
    defaultMessage: "Due {date}",
    description: "An invoice, a tax payment or a loan payment with its date",
  },
  allInvoices: {
    id: "orgHome.notes.allInvoices",
    defaultMessage: "All invoices",
    description: "Link",
  },
  noInvoices: {
    id: "orgHome.notes.noInvoices",
    defaultMessage: "Every invoice is paid.",
    description: "Accounting note without open invoices",
  },
  taxLate: {
    id: "orgHome.notes.taxLate",
    defaultMessage: "to pay, {count, plural, one {# payment is late} other {# payments are late}}",
    description: "Under the tax amount to pay",
  },
  taxBy: {
    id: "orgHome.notes.taxBy",
    defaultMessage: "to pay by {date}",
    description: "Under the tax amount to pay",
  },
  nextReturn: {
    id: "orgHome.notes.nextReturn",
    defaultMessage:
      "{kind, select, gst_hst {next GST/HST return} qst {next QST return} other {next return}}",
    description: "Under the date of the next tax return",
  },
  nothingDue: {
    id: "orgHome.notes.nothingDue",
    defaultMessage: "Nothing due",
    description: "Tax note: no return and no payment is coming up",
  },
  noReturns: {
    id: "orgHome.notes.noReturns",
    defaultMessage: "no return is coming up",
    description: "Under “Nothing due” on the tax note",
  },
  taxPayments: {
    id: "orgHome.notes.taxPayments",
    defaultMessage: "Tax payments",
    description: "Link",
  },
  taxReturns: {
    id: "orgHome.notes.taxReturns",
    defaultMessage: "Returns",
    description: "Link to the tax returns",
  },
  payDay: {
    id: "orgHome.notes.payDay",
    defaultMessage: "next pay day, {count, plural, one {# person} other {# people}}",
    description: "Under the date of the next pay day",
  },
  noPayDay: {
    id: "orgHome.notes.noPayDay",
    defaultMessage: "No pay day yet",
    description: "Payroll note without a pay schedule",
  },
  noPayDayHint: {
    id: "orgHome.notes.noPayDayHint",
    defaultMessage: "add a pay schedule to start",
    description: "Under “No pay day yet”",
  },
  payRuns: { id: "orgHome.notes.payRuns", defaultMessage: "Pay runs", description: "Link" },
  paySchedules: {
    id: "orgHome.notes.paySchedules",
    defaultMessage: "Payroll settings",
    description: "Link to where pay schedules are added",
  },
  period: {
    id: "orgHome.notes.period",
    defaultMessage: "{start} to {end}",
    description: "A pay period or a tax period",
  },
  toReorder: {
    id: "orgHome.notes.toReorder",
    defaultMessage: "{count, plural, one {# item} other {# items}}",
    description: "Figure: items below their reorder point",
  },
  toReorderHint: {
    id: "orgHome.notes.toReorderHint",
    defaultMessage: "to reorder",
    description: "Under the number of items to reorder",
  },
  reorderAt: {
    id: "orgHome.notes.reorderAt",
    defaultMessage: "Reorder at {quantity}",
    description: "An item's reorder point",
  },
  left: {
    id: "orgHome.notes.left",
    defaultMessage: "{quantity} left",
    description: "How many of an item are left",
  },
  reorder: {
    id: "orgHome.notes.reorder",
    defaultMessage: "Reorder suggestions",
    description: "Link",
  },
  stock: { id: "orgHome.notes.stock", defaultMessage: "Stock on hand", description: "Link" },
  stocked: {
    id: "orgHome.notes.stocked",
    defaultMessage: "No item is below its reorder point.",
    description: "Inventory note: nothing to reorder",
  },
  loansOwed: {
    id: "orgHome.notes.loansOwed",
    defaultMessage: "{count, plural, one {owed on # loan} other {owed on # loans}}",
    description: "Under the balance of the loans",
  },
  loansNext: {
    id: "orgHome.notes.loansNext",
    defaultMessage:
      "{count, plural, one {owed on # loan} other {owed on # loans}}, next payment {date}",
    description: "Under the balance of the loans",
  },
  noLoans: {
    id: "orgHome.notes.noLoans",
    defaultMessage: "No loan is on file.",
    description: "Finance note without a loan",
  },
  loans: { id: "orgHome.notes.loans", defaultMessage: "Loans", description: "Link" },
  next: {
    id: "orgHome.next.title",
    defaultMessage: "Next 90 days",
    description: "Heading of the strip of coming dates",
  },
  earlier: { id: "orgHome.next.earlier", defaultMessage: "Earlier", description: "Button" },
  later: { id: "orgHome.next.later", defaultMessage: "Later", description: "Button" },
  nothingNext: {
    id: "orgHome.next.empty",
    defaultMessage: "Nothing is due in the next 90 days.",
    description: "No coming date",
  },
  ticketReturn: {
    id: "orgHome.next.return",
    defaultMessage: "{kind, select, gst_hst {GST/HST return} qst {QST return} other {Tax return}}",
    description: "Ticket: a tax return",
  },
  ticketReturnBody: {
    id: "orgHome.next.returnBody",
    defaultMessage: "{label}, for {start} to {end}.",
    description: "Ticket: a tax return, opened",
  },
  openReturn: {
    id: "orgHome.next.openReturn",
    defaultMessage: "Open the return",
    description: "Button",
  },
  ticketPay: { id: "orgHome.next.payDay", defaultMessage: "Pay day", description: "Ticket" },
  ticketPayBody: {
    id: "orgHome.next.payDayBody",
    defaultMessage: "For work from {start} to {end}.",
    description: "Ticket: a pay day, opened",
  },
  openPayRuns: {
    id: "orgHome.next.openPayRuns",
    defaultMessage: "Open pay runs",
    description: "Button",
  },
  ticketRemittance: {
    id: "orgHome.next.remittance",
    defaultMessage: "Payroll remittance",
    description: "Ticket: source deductions to send to the CRA",
  },
  ticketRemittanceBody: {
    id: "orgHome.next.remittanceBody",
    defaultMessage: "Deductions withheld from {start} to {end}.",
    description: "Ticket: a payroll remittance, opened",
  },
  openRemittance: {
    id: "orgHome.next.openRemittance",
    defaultMessage: "Open the remittance",
    description: "Button",
  },
  ticketLoan: {
    id: "orgHome.next.loan",
    defaultMessage: "Loan payment",
    description: "Ticket: a loan payment",
  },
  ticketLoanBody: {
    id: "orgHome.next.loanBody",
    defaultMessage: "Balance {balance} at {rate}%.",
    description: "Ticket: a loan payment, opened",
  },
  openLoan: { id: "orgHome.next.openLoan", defaultMessage: "Open the loan", description: "Button" },
  ticketBill: {
    id: "orgHome.next.bill",
    defaultMessage: "Pay {supplier}",
    description: "Ticket: a bill to pay",
  },
  ticketBillBody: {
    id: "orgHome.next.billBody",
    defaultMessage: "Bill {number} is due.",
    description: "Ticket: a bill to pay, opened",
  },
  openBill: { id: "orgHome.next.openBill", defaultMessage: "Open the bill", description: "Button" },
  ticketInvoice: {
    id: "orgHome.next.invoice",
    defaultMessage: "{customer} pays",
    description: "Ticket: an invoice a customer should pay by then",
  },
  ticketInvoiceBody: {
    id: "orgHome.next.invoiceBody",
    defaultMessage: "Invoice {number} is due.",
    description: "Ticket: an invoice a customer should pay, opened",
  },
  openInvoice: {
    id: "orgHome.next.openInvoice",
    defaultMessage: "Open the invoice",
    description: "Button",
  },
});
