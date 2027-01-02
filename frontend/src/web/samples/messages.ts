import { defineMessages } from "@/i18n";

/** The sample papers of the website (Z-03): what each product puts on paper, with demo figures. */
export const sampleMessages = defineMessages({
  owedTitle: {
    id: "web.sample.owedTitle",
    defaultMessage: "Owed to you",
    description: "Title of the sample receivables list (Accounting)",
  },
  invoiceLate: {
    id: "web.sample.invoiceLate",
    defaultMessage: "Invoice {number}, {days, plural, one {# day} other {# days}} late",
    description: "Sample list: an overdue invoice; {number} is its number",
  },
  invoiceDue: {
    id: "web.sample.invoiceDue",
    defaultMessage: "Invoice {number}, due {date}",
    description: "Sample list: an invoice not due yet; {date} is a short date",
  },
  line: {
    id: "web.sample.line",
    defaultMessage: "Line {line}",
    description: "A line of the GST/HST return, e.g. Line 101",
  },
  lineSales: {
    id: "web.sample.lineSales",
    defaultMessage: "Sales and other revenue",
    description: "GST/HST return line 101",
  },
  lineCollected: {
    id: "web.sample.lineCollected",
    defaultMessage: "GST/HST collected",
    description: "GST/HST return line 105",
  },
  lineCredits: {
    id: "web.sample.lineCredits",
    defaultMessage: "Input tax credits",
    description: "GST/HST return line 108",
  },
  stubTitle: {
    id: "web.sample.stubTitle",
    defaultMessage: "Pay stub",
    description: "Title of the sample pay stub (Payroll)",
  },
  stubWho: {
    id: "web.sample.stubWho",
    defaultMessage: "{name}, every two weeks",
    description: "Sample pay stub: the employee and the pay frequency",
  },
  gross: {
    id: "web.sample.gross",
    defaultMessage: "Gross pay",
    description: "Sample pay stub line",
  },
  cpp: { id: "web.sample.cpp", defaultMessage: "CPP", description: "Sample pay stub line" },
  ei: { id: "web.sample.ei", defaultMessage: "EI", description: "Sample pay stub line" },
  incomeTax: {
    id: "web.sample.incomeTax",
    defaultMessage: "Income tax",
    description: "Sample pay stub line",
  },
  net: { id: "web.sample.net", defaultMessage: "Net pay", description: "Sample pay stub total" },
  stockTitle: {
    id: "web.sample.stockTitle",
    defaultMessage: "Stock on hand",
    description: "Title of the sample stock list (Inventory)",
  },
  warehouse: {
    id: "web.sample.warehouse",
    defaultMessage: "Toronto warehouse",
    description: "Sample stock list: the location",
  },
  decking: {
    id: "web.sample.decking",
    defaultMessage: "Cedar decking, 5/4 x 6",
    description: "Sample stock item",
  },
  posts: {
    id: "web.sample.posts",
    defaultMessage: "Posts, 4 x 4 x 8",
    description: "Sample stock item",
  },
  stone: {
    id: "web.sample.stone",
    defaultMessage: "Patio stone, pallet",
    description: "Sample stock item",
  },
  screws: {
    id: "web.sample.screws",
    defaultMessage: "Deck screws, box",
    description: "Sample stock item",
  },
  reorder: {
    id: "web.sample.reorder",
    defaultMessage: "Reorder now",
    description: "Sample stock item below its reorder point",
  },
  loanTitle: {
    id: "web.sample.loanTitle",
    defaultMessage: "Vehicle loan",
    description: "Title of the sample loan (Finance)",
  },
  loanTerms: {
    id: "web.sample.loanTerms",
    defaultMessage: "{amount} at {rate}, {months} months",
    description: "Sample loan: amount, interest rate and term in months",
  },
  payment: {
    id: "web.sample.payment",
    defaultMessage: "Payment",
    description: "Sample loan: the monthly payment",
  },
  interest: {
    id: "web.sample.interest",
    defaultMessage: "Interest, month 1",
    description: "Sample loan: interest part of the first payment",
  },
  principal: {
    id: "web.sample.principal",
    defaultMessage: "Principal, month 1",
    description: "Sample loan: principal part of the first payment",
  },
  balance: {
    id: "web.sample.balance",
    defaultMessage: "Balance after",
    description: "Sample loan: what is left after the first payment",
  },
  clientsTitle: {
    id: "web.sample.clientsTitle",
    defaultMessage: "Your clients",
    description: "Title of the sample client list (accountants)",
  },
  clientReturn: {
    id: "web.sample.clientReturn",
    defaultMessage: "GST/HST {date}",
    description: "Sample client list: a return due on a short date",
  },
  clientPayroll: {
    id: "web.sample.clientPayroll",
    defaultMessage: "Payroll {date}",
    description: "Sample client list: a pay run due on a short date",
  },
  clientCount: {
    id: "web.sample.clientCount",
    defaultMessage: "Stock take",
    description: "Sample client list: a stock take is open",
  },
  clientDone: {
    id: "web.sample.clientDone",
    defaultMessage: "Up to date",
    description: "Sample client list: nothing is due",
  },
});
