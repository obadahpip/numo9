import { defineMessages } from "@/i18n";

/** Pay-run wizard step 3, review (N-04-T26 breakdown + maxima badges, N-02-T17 review step). */
export const vm = defineMessages({
  loading: {
    id: "payroll.review.loading",
    defaultMessage: "Loading the calculation…",
    description: "While the review loads",
  },
  unavailable: {
    id: "payroll.review.unavailable",
    defaultMessage: "The calculation can't be shown right now. Try again in a moment.",
    description: "Error loading the review",
  },
  breakdownTitle: {
    id: "payroll.review.breakdownTitle",
    defaultMessage: "Per-employee breakdown",
    description: "Heading of the breakdown table",
  },
  breakdownLabel: {
    id: "payroll.review.breakdownLabel",
    defaultMessage:
      "Breakdown of {count, plural, one {# employee} other {# employees}}: gross, source deductions, net pay and employer cost",
    description: "Accessible name of the breakdown table",
  },
  colEmployee: {
    id: "payroll.review.colEmployee",
    defaultMessage: "Employee",
    description: "Column",
  },
  colProvince: {
    id: "payroll.review.colProvince",
    defaultMessage: "Prov.",
    description: "Column: province of employment",
  },
  colGross: { id: "payroll.review.colGross", defaultMessage: "Gross", description: "Column" },
  colPension: { id: "payroll.review.colPension", defaultMessage: "CPP/QPP", description: "Column" },
  colPremiums: {
    id: "payroll.review.colPremiums",
    defaultMessage: "EI/QPIP",
    description: "Column",
  },
  colTax: { id: "payroll.review.colTax", defaultMessage: "Income tax", description: "Column" },
  colOther: {
    id: "payroll.review.colOther",
    defaultMessage: "Other ded.",
    description: "Column: other deductions",
  },
  colNet: { id: "payroll.review.colNet", defaultMessage: "Net pay", description: "Column" },
  colEmployer: {
    id: "payroll.review.colEmployer",
    defaultMessage: "Employer cost",
    description: "Column",
  },
  totals: { id: "payroll.review.totals", defaultMessage: "Totals", description: "Totals row" },
  qppSuffix: {
    id: "payroll.review.qppSuffix",
    defaultMessage: "{amount} QPP",
    description: "A Quebec employee's pension amount, marked QPP",
  },
  includesSecond: {
    id: "payroll.review.includesSecond",
    defaultMessage: "incl. {plan} {amount}",
    description: "The second additional contribution included in the pension amount",
  },
  includesQpip: {
    id: "payroll.review.includesQpip",
    defaultMessage: "incl. QPIP {amount}",
    description: "QPIP included in the premiums amount",
  },
  notCalculated: {
    id: "payroll.review.notCalculated",
    defaultMessage: "Not calculated",
    description: "Badge: the line has no statutory calculation",
  },
  maximaTitle: {
    id: "payroll.review.maximaTitle",
    defaultMessage: "Maximums reached on this run",
    description: "Heading of the maxima sentences",
  },
  back: {
    id: "payroll.review.back",
    defaultMessage: "‹ Hours & earnings",
    description: "Back to step 2",
  },
});
