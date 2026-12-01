import { defineMessages } from "@/i18n";

/** Principal vs interest chart and its table alternative (FN-02-T16). */
export const cm = defineMessages({
  title: {
    id: "finance.schedule.chart.title",
    defaultMessage: "Principal and interest",
    description: "Heading of the principal vs interest chart",
  },
  view: {
    id: "finance.schedule.chart.view",
    defaultMessage: "Show as",
    description: "Accessible name of the Chart / Table switch",
  },
  chart: { id: "finance.schedule.chart.chart", defaultMessage: "Chart", description: "Switch" },
  table: { id: "finance.schedule.chart.table", defaultMessage: "Table", description: "Switch" },
  legend: { id: "finance.schedule.chart.legend", defaultMessage: "Legend", description: "List" },
  principal: {
    id: "finance.schedule.chart.principal",
    defaultMessage: "Principal",
    description: "Series / column: the part of a payment that repays the loan",
  },
  interest: {
    id: "finance.schedule.chart.interest",
    defaultMessage: "Interest",
    description: "Series / column: the part of a payment that is interest (hatched)",
  },
  chartLabel: {
    id: "finance.schedule.chart.chartLabel",
    defaultMessage:
      "Principal (solid) and interest (hatched) of each of the {count, plural, one {# payment} other {# payments}}",
    description: "Accessible name of the focusable chart",
  },
  readout: {
    id: "finance.schedule.chart.readout",
    defaultMessage:
      "Payment {n} · {date}: interest {interest}, principal {principal}, balance after {balance}",
    description: "The payment the chart's cursor is on",
  },
  keys: {
    id: "finance.schedule.chart.keys",
    defaultMessage: "Use ← and → to move between payments, Home and End for the first and last.",
    description: "Keyboard hint under the chart",
  },
  byYear: {
    id: "finance.schedule.chart.byYear",
    defaultMessage: "Interest and principal by year",
    description: "Accessible name of the yearly table",
  },
  year: { id: "finance.schedule.chart.year", defaultMessage: "Year", description: "Column" },
  payments: {
    id: "finance.schedule.chart.payments",
    defaultMessage: "Payments",
    description: "Column: number of payments in the year",
  },
  byPayment: {
    id: "finance.schedule.chart.byPayment",
    defaultMessage: "Show every payment",
    description: "Disclosure that expands the table to one row per payment",
  },
  byPaymentTable: {
    id: "finance.schedule.chart.byPaymentTable",
    defaultMessage: "Interest and principal by payment",
    description: "Accessible name of the per-payment table",
  },
  number: { id: "finance.schedule.chart.number", defaultMessage: "#", description: "Column" },
  date: { id: "finance.schedule.chart.date", defaultMessage: "Date", description: "Column" },
  balance: {
    id: "finance.schedule.chart.balance",
    defaultMessage: "Balance after",
    description: "Column: closing balance",
  },
});
