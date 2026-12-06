import { defineMessages } from "@/i18n";

/** Self-service pay stubs and tax slips (M-06-T07, M-06-T08). */
export const spm = defineMessages({
  switchLabel: {
    id: "selfService.pay.switch",
    defaultMessage: "Pay documents",
    description: "Accessible name of the Pay stubs / Tax slips segmented control",
  },
  stubsTab: {
    id: "selfService.pay.stubsTab",
    defaultMessage: "Pay stubs",
    description: "Segment: your pay stubs",
  },
  slipsTab: {
    id: "selfService.pay.slipsTab",
    defaultMessage: "Tax slips",
    description: "Segment: your T4 / T4A / RL-1 slips",
  },
  stubsTitle: {
    id: "selfService.pay.stubsTitle",
    defaultMessage: "Your pay stubs",
    description: "Heading of the self-service pay stubs list",
  },
  year: { id: "selfService.pay.year", defaultMessage: "Year", description: "Year filter label" },
  rowPeriod: {
    id: "selfService.pay.rowPeriod",
    defaultMessage: "{type} · {start} – {end}",
    description: "Stub row: run type and pay period",
  },
  corrected: {
    id: "selfService.pay.corrected",
    defaultMessage: "Corrected",
    description: "Chip on a re-issued stub (a newer version replaced the first one)",
  },
  noStubsTitle: {
    id: "selfService.pay.noStubsTitle",
    defaultMessage: "No pay stubs yet",
    description: "Empty state title",
  },
  noStubsBody: {
    id: "selfService.pay.noStubsBody",
    defaultMessage:
      "Your first pay stub appears here once your employer has processed your first pay.",
    description: "Empty state: when the first stub appears",
  },
  loadFailed: {
    id: "selfService.pay.loadFailed",
    defaultMessage: "Your pay documents couldn't be loaded. Try again in a moment.",
    description: "Error loading the stubs or slips",
  },
  notFound: {
    id: "selfService.pay.notFound",
    defaultMessage: "This document isn't in your self-service. Choose one from your list.",
    description: "A stub / slip id that isn't the employee's own (404)",
  },
  back: {
    id: "selfService.pay.back",
    defaultMessage: "All pay stubs",
    description: "Back from the stub viewer to the list (phones)",
  },
  takeHome: {
    id: "selfService.pay.takeHome",
    defaultMessage: "Take-home pay",
    description: "Stub viewer: the net pay, in plain words",
  },
  netPay: {
    id: "selfService.pay.netPay",
    defaultMessage: "Net pay",
    description: "Secondary, official term under the take-home amount",
  },
  stubHeading: {
    id: "selfService.pay.stubHeading",
    defaultMessage: "Pay of {date}",
    description: "Stub viewer heading with the pay date",
  },
  period: {
    id: "selfService.pay.period",
    defaultMessage: "Pay period {start} – {end} · {type} · run {number}",
    description: "Stub viewer: period, run type and run number",
  },
  reissued: {
    id: "selfService.pay.reissued",
    defaultMessage: "Corrected stub (version {version}). Reason: {reason}",
    description: "Notice on a re-issued stub",
  },
  depositedTo: {
    id: "selfService.pay.depositedTo",
    defaultMessage: "Deposited to {account}",
    description: "Where the net pay went (masked account)",
  },
  paidByCheque: {
    id: "selfService.pay.paidByCheque",
    defaultMessage: "Paid by cheque",
    description: "Pay method when not direct deposit",
  },
  earnings: { id: "selfService.pay.earnings", defaultMessage: "Earnings", description: "Section" },
  benefits: {
    id: "selfService.pay.benefits",
    defaultMessage: "Taxable benefits",
    description: "Section: non-cash benefits added to taxable income",
  },
  deductions: {
    id: "selfService.pay.deductions",
    defaultMessage: "Deductions",
    description: "Section: CPP / QPP, EI, income tax and other deductions",
  },
  reimbursements: {
    id: "selfService.pay.reimbursements",
    defaultMessage: "Reimbursements",
    description: "Section: expenses paid back with the pay (not taxable)",
  },
  quantity: {
    id: "selfService.pay.quantity",
    defaultMessage: "{quantity} × {rate}",
    description: "Hours (or units) times the rate, under an earning",
  },
  gross: { id: "selfService.pay.gross", defaultMessage: "Gross pay", description: "Total row" },
  totalDeductions: {
    id: "selfService.pay.totalDeductions",
    defaultMessage: "Total deductions",
    description: "Total row",
  },
  yearToDate: {
    id: "selfService.pay.yearToDate",
    defaultMessage: "Year to date ({year})",
    description: "Section: totals of the calendar year up to this pay",
  },
  download: {
    id: "selfService.pay.download",
    defaultMessage: "Download PDF",
    description: "Button: the stub's (or slip's) PDF",
  },
  downloadFailed: {
    id: "selfService.pay.downloadFailed",
    defaultMessage:
      "The PDF isn't available right now. The figures on screen are the official ones.",
    description: "The PDF link could not be made",
  },
  pickStub: {
    id: "selfService.pay.pickStub",
    defaultMessage: "Choose a pay stub to see the details.",
    description: "Viewer placeholder on larger screens",
  },
  cpp: {
    id: "selfService.pay.code.cpp",
    defaultMessage: "CPP",
    description: "Statutory deduction",
  },
  cpp2: {
    id: "selfService.pay.code.cpp2",
    defaultMessage: "CPP2 (second additional CPP)",
    description: "Statutory deduction",
  },
  qpp: {
    id: "selfService.pay.code.qpp",
    defaultMessage: "QPP",
    description: "Statutory deduction",
  },
  qpp2: {
    id: "selfService.pay.code.qpp2",
    defaultMessage: "QPP2 (additional QPP)",
    description: "Statutory deduction",
  },
  ei: { id: "selfService.pay.code.ei", defaultMessage: "EI", description: "Statutory deduction" },
  qpip: {
    id: "selfService.pay.code.qpip",
    defaultMessage: "QPIP",
    description: "Statutory deduction (Québec parental insurance)",
  },
  income_tax: {
    id: "selfService.pay.code.incomeTax",
    defaultMessage: "Income tax",
    description: "Statutory deduction",
  },
  federal_tax: {
    id: "selfService.pay.code.federalTax",
    defaultMessage: "Federal income tax",
    description: "Statutory deduction",
  },
  provincial_tax: {
    id: "selfService.pay.code.provincialTax",
    defaultMessage: "Provincial income tax",
    description: "Statutory deduction",
  },
  quebec_tax: {
    id: "selfService.pay.code.quebecTax",
    defaultMessage: "Québec income tax",
    description: "Statutory deduction",
  },
});
