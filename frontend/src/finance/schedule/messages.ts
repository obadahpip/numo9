import { defineMessages } from "@/i18n";

/** The loan's Schedule tab (FN-02-T15): summary tiles, version, table, chips, export. */
export const sm = defineMessages({
  tabTerms: {
    id: "finance.schedule.tabTerms",
    defaultMessage: "Terms",
    description: "Loan detail tab: the loan's terms (the editor)",
  },
  tabSchedule: {
    id: "finance.schedule.tabSchedule",
    defaultMessage: "Schedule",
    description: "Loan detail tab: the amortisation schedule",
  },
  tabs: {
    id: "finance.schedule.tabs",
    defaultMessage: "Loan views",
    description: "Accessible name of the loan detail's tab list",
  },
  title: {
    id: "finance.schedule.title",
    defaultMessage: "Amortization schedule",
    description: "Heading of the Schedule tab",
  },
  loading: {
    id: "finance.schedule.loading",
    defaultMessage: "Loading the schedule…",
    description: "Live region while the schedule loads",
  },
  loadFailed: {
    id: "finance.schedule.loadFailed",
    defaultMessage: "The schedule couldn't be loaded",
    description: "Error state title",
  },
  retry: { id: "finance.schedule.retry", defaultMessage: "Try again", description: "Retry button" },
  tiles: {
    id: "finance.schedule.tiles",
    defaultMessage: "Schedule summary",
    description: "Accessible name of the summary tiles",
  },
  tilePayment: {
    id: "finance.schedule.tilePayment",
    defaultMessage: "Payment",
    description: "Tile",
  },
  tilePaymentDetail: {
    id: "finance.schedule.tilePaymentDetail",
    defaultMessage: "{count, plural, one {# payment} other {# payments}} · last {last}",
    description: "Under the payment tile: number of payments and the final (adjusted) payment",
  },
  tileInterest: {
    id: "finance.schedule.tileInterest",
    defaultMessage: "Total interest",
    description: "Tile",
  },
  tileInterestDetail: {
    id: "finance.schedule.tileInterestDetail",
    defaultMessage: "Total cost {cost}",
    description: "Under the total interest tile: all payments plus expensed fees",
  },
  tileYtd: {
    id: "finance.schedule.tileYtd",
    defaultMessage: "Interest this year",
    description: "Tile: interest of the payments made this calendar year",
  },
  tileYtdDetail: {
    id: "finance.schedule.tileYtdDetail",
    defaultMessage: "Calendar {year} · fiscal year to date {fiscal}",
    description: "Under the interest this year tile",
  },
  tilePayoff: {
    id: "finance.schedule.tilePayoff",
    defaultMessage: "Payoff date",
    description: "Tile",
  },
  tilePayoffDetail: {
    id: "finance.schedule.tilePayoffDetail",
    defaultMessage: "Interest remaining {remaining}",
    description: "Under the payoff date tile",
  },
  tileBalance: {
    id: "finance.schedule.tileBalance",
    defaultMessage: "Balance owed",
    description: "Tile of a line of credit: the balance after the last statement",
  },
  notPaidOff: {
    id: "finance.schedule.notPaidOff",
    defaultMessage: "Revolving — no payoff date",
    description: "Payoff tile of a line of credit",
  },
  explain: {
    id: "finance.schedule.explain",
    defaultMessage: "Explain",
    description: "Disclosure under a tile that shows how the number is worked out",
  },
  explainPayment: {
    id: "finance.schedule.explainPayment",
    defaultMessage:
      "The level payment that repays the loan at its periodic rate, rounded to the cent. Each line's interest is the opening balance × the periodic rate, rounded to the cent; the last payment absorbs the rounding so the balance ends at exactly 0.00.",
    description: "Explanation of the payment tile",
  },
  explainInterest: {
    id: "finance.schedule.explainInterest",
    defaultMessage:
      "The interest of every line of this schedule added up. Total cost is every payment plus the fees that were expensed (capitalised fees are already in the principal).",
    description: "Explanation of the total interest tile",
  },
  explainYtd: {
    id: "finance.schedule.explainYtd",
    defaultMessage:
      "Interest of the payments dated from 1 January (calendar) or from the first day of the fiscal year (fiscal) up to today.",
    description: "Explanation of the interest this year tile",
  },
  explainPayoff: {
    id: "finance.schedule.explainPayoff",
    defaultMessage:
      "The date of the last payment, when the balance reaches 0.00. Interest remaining is the interest of the payments after today.",
    description: "Explanation of the payoff tile",
  },
  version: {
    id: "finance.schedule.version",
    defaultMessage:
      "Version {version} · {reason} · {date} · {count, plural, one {# version} other {# versions}}",
    description: "The active schedule version, its reason, when it was made and how many there are",
  },
  preview: {
    id: "finance.schedule.preview",
    defaultMessage: "Preview — the schedule is saved when the loan is activated.",
    description: "A draft loan's schedule is a live preview",
  },
  revolving: {
    id: "finance.schedule.revolving",
    defaultMessage:
      "Interest on the daily balance (actual/365), one line per statement from the draws and repayments.",
    description: "Header note of a line of credit's statement lines",
  },
  negativeAmortisation: {
    id: "finance.schedule.negativeAmortisation",
    defaultMessage:
      "Some payments don't cover the interest due: the balance grows on the flagged lines.",
    description: "Warning shown when a custom payment is below the interest",
  },
  exportPdf: {
    id: "finance.schedule.exportPdf",
    defaultMessage: "Export PDF",
    description: "Link",
  },
  exportXlsx: {
    id: "finance.schedule.exportXlsx",
    defaultMessage: "Export XLSX",
    description: "Link",
  },
  grid: {
    id: "finance.schedule.grid",
    defaultMessage: "Payments of the schedule",
    description: "Accessible name of the schedule table",
  },
  gridSearch: {
    id: "finance.schedule.gridSearch",
    defaultMessage: "Search payments",
    description: "Search box of the schedule table",
  },
  gridColumns: {
    id: "finance.schedule.gridColumns",
    defaultMessage: "Columns",
    description: "Grid",
  },
  gridDensity: {
    id: "finance.schedule.gridDensity",
    defaultMessage: "Density",
    description: "Grid",
  },
  gridComfortable: {
    id: "finance.schedule.gridComfortable",
    defaultMessage: "Comfortable",
    description: "Grid density",
  },
  gridCompact: {
    id: "finance.schedule.gridCompact",
    defaultMessage: "Compact",
    description: "Grid density",
  },
  gridAll: { id: "finance.schedule.gridAll", defaultMessage: "All", description: "Filter: any" },
  gridChip: {
    id: "finance.schedule.gridChip",
    defaultMessage: "{column}: {value}",
    description: "Filter chip",
  },
  gridClear: {
    id: "finance.schedule.gridClear",
    defaultMessage: "Clear filters",
    description: "Grid",
  },
  gridSelectAll: {
    id: "finance.schedule.gridSelectAll",
    defaultMessage: "Select all",
    description: "Grid",
  },
  gridSelectRow: {
    id: "finance.schedule.gridSelectRow",
    defaultMessage: "Select {row}",
    description: "Grid",
  },
  gridSelected: {
    id: "finance.schedule.gridSelected",
    defaultMessage: "{count, number} selected",
    description: "Grid",
  },
  gridClearSelection: {
    id: "finance.schedule.gridClearSelection",
    defaultMessage: "Clear selection",
    description: "Grid",
  },
  gridResults: {
    id: "finance.schedule.gridResults",
    defaultMessage: "{shown, number} of {total, number} payments",
    description: "Live region: rows shown",
  },
  rowLabel: {
    id: "finance.schedule.rowLabel",
    defaultMessage: "Payment {n} on {date}",
    description: "Name of a schedule row",
  },
  colNumber: { id: "finance.schedule.colNumber", defaultMessage: "#", description: "Column" },
  colDate: { id: "finance.schedule.colDate", defaultMessage: "Date", description: "Column" },
  colOpening: {
    id: "finance.schedule.colOpening",
    defaultMessage: "Opening",
    description: "Column",
  },
  colPayment: {
    id: "finance.schedule.colPayment",
    defaultMessage: "Payment",
    description: "Column",
  },
  colInterest: {
    id: "finance.schedule.colInterest",
    defaultMessage: "Interest",
    description: "Column",
  },
  colPrincipal: {
    id: "finance.schedule.colPrincipal",
    defaultMessage: "Principal",
    description: "Column",
  },
  colClosing: {
    id: "finance.schedule.colClosing",
    defaultMessage: "Closing",
    description: "Column",
  },
  colCumulative: {
    id: "finance.schedule.colCumulative",
    defaultMessage: "Cumulative interest",
    description: "Column",
  },
  colStatus: { id: "finance.schedule.colStatus", defaultMessage: "Status", description: "Column" },
  lineStatus: {
    id: "finance.schedule.lineStatus",
    defaultMessage:
      "{status, select, scheduled {Scheduled} posted {Posted} skipped {Skipped} other {Other}}",
    description: "Status chip of a schedule line (text, never colour alone)",
  },
  extraChip: {
    id: "finance.schedule.extraChip",
    defaultMessage: "+{amount} extra",
    description: "Chip on a payment that includes an extra payment",
  },
  finalChip: {
    id: "finance.schedule.finalChip",
    defaultMessage: "Last payment adjusted {difference} for rounding",
    description: "Chip on the final payment: the rounding residual against the regular payment",
  },
  negativeChip: {
    id: "finance.schedule.negativeChip",
    defaultMessage: "Balance grows",
    description: "Chip on a line whose payment doesn't cover its interest",
  },
  journalLink: {
    id: "finance.schedule.journalLink",
    defaultMessage: "Journal {number}",
    description: "Link from a posted line to its journal entry",
  },
});
