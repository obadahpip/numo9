import { defineMessages } from "@/i18n";

/** The employee's Benefits & pay items tab and the automobile calculator (N-03-T14). */
export const pm = defineMessages({
  title: {
    id: "payroll.payItems.title",
    defaultMessage: "Benefits & pay items",
    description: "Heading of the employee's pay items tab",
  },
  intro: {
    id: "payroll.payItems.intro",
    defaultMessage:
      "Recurring earnings, deductions and benefits paid on every run while they're in force. A change is a new row: end the current one and add the new one.",
    description: "Intro",
  },
  loading: {
    id: "payroll.payItems.loading",
    defaultMessage: "Loading pay items…",
    description: "Loading state",
  },
  unavailable: {
    id: "payroll.payItems.unavailable",
    defaultMessage: "The pay items can't be shown right now. Try again in a moment.",
    description: "Load error",
  },
  empty: {
    id: "payroll.payItems.empty",
    defaultMessage: "No pay items yet. Add a benefit, deduction or recurring earning.",
    description: "Empty state",
  },
  add: {
    id: "payroll.payItems.add",
    defaultMessage: "Add pay item",
    description: "Opens the add dialog",
  },
  colItem: {
    id: "payroll.payItems.colItem",
    defaultMessage: "Item",
    description: "Column",
  },
  colCategory: {
    id: "payroll.payItems.colCategory",
    defaultMessage: "Category",
    description: "Column",
  },
  colAmount: {
    id: "payroll.payItems.colAmount",
    defaultMessage: "Amount / rate",
    description: "Column",
  },
  colFrequency: {
    id: "payroll.payItems.colFrequency",
    defaultMessage: "Frequency",
    description: "Column",
  },
  colFrom: {
    id: "payroll.payItems.colFrom",
    defaultMessage: "From",
    description: "Column",
  },
  colTo: {
    id: "payroll.payItems.colTo",
    defaultMessage: "To",
    description: "Column",
  },
  colTreatment: {
    id: "payroll.payItems.colTreatment",
    defaultMessage: "Treatment",
    description: "Column",
  },
  colStatus: {
    id: "payroll.payItems.colStatus",
    defaultMessage: "Status",
    description: "Column",
  },
  frequency: {
    id: "payroll.payItems.frequency",
    defaultMessage: "{frequency, select, monthly {Monthly} once {Once} other {Every pay}}",
    description: "Frequency",
  },
  status: {
    id: "payroll.payItems.status",
    defaultMessage: "{status, select, scheduled {Scheduled} ended {Ended} other {Current}}",
    description: "Status chip",
  },
  perPay: {
    id: "payroll.payItems.perPay",
    defaultMessage: "{amount} / pay",
    description: "Fixed amount per pay",
  },
  hoursRate: {
    id: "payroll.payItems.hoursRate",
    defaultMessage: "{hours} h × {rate}",
    description: "Hours \u00d7 rate",
  },
  hoursOnly: {
    id: "payroll.payItems.hoursOnly",
    defaultMessage: "{hours} h × the hourly rate",
    description: "Hours without a rate",
  },
  percentOf: {
    id: "payroll.payItems.percentOf",
    defaultMessage: "{rate} % of {base}",
    description: "Percentage",
  },
  formulaInputs: {
    id: "payroll.payItems.formulaInputs",
    defaultMessage: "Worked out from the calculator",
    description: "Formula item without a stored amount",
  },
  noEnd: {
    id: "payroll.payItems.noEnd",
    defaultMessage: "—",
    description: "No end date",
  },
  addTitle: {
    id: "payroll.payItems.addTitle",
    defaultMessage: "Add pay item",
    description: "Dialog title",
  },
  itemType: {
    id: "payroll.payItems.itemType",
    defaultMessage: "Item type",
    description: "Field",
  },
  chooseType: {
    id: "payroll.payItems.chooseType",
    defaultMessage: "Choose a type…",
    description: "Empty option",
  },
  calculation: {
    id: "payroll.payItems.calculation",
    defaultMessage:
      "Calculation: {method, select, fixed {fixed amount} hours {hours × rate × {multiplier}} percent {percentage of {base}} other {formula}}",
    description: "What the chosen type does",
  },
  amount: {
    id: "payroll.payItems.amount",
    defaultMessage: "Amount per pay",
    description: "Field",
  },
  hours: {
    id: "payroll.payItems.hours",
    defaultMessage: "Hours",
    description: "Field",
  },
  rate: {
    id: "payroll.payItems.rate",
    defaultMessage: "Hourly rate (empty: the employee's)",
    description: "Field",
  },
  percent: {
    id: "payroll.payItems.percent",
    defaultMessage: "Rate (%)",
    description: "Field",
  },
  frequencyField: {
    id: "payroll.payItems.frequencyField",
    defaultMessage: "Frequency",
    description: "Field",
  },
  from: {
    id: "payroll.payItems.from",
    defaultMessage: "From",
    description: "Field",
  },
  to: {
    id: "payroll.payItems.to",
    defaultMessage: "To (optional)",
    description: "Field",
  },
  openCalculator: {
    id: "payroll.payItems.openCalculator",
    defaultMessage: "Open the automobile calculator",
    description: "Button",
  },
  save: {
    id: "payroll.payItems.save",
    defaultMessage: "Save",
    description: "Save button",
  },
  saving: {
    id: "payroll.payItems.saving",
    defaultMessage: "Saving…",
    description: "Saving",
  },
  cancel: {
    id: "payroll.payItems.cancel",
    defaultMessage: "Cancel",
    description: "Cancel",
  },
  close: {
    id: "payroll.payItems.close",
    defaultMessage: "Close",
    description: "Close",
  },
  saved: {
    id: "payroll.payItems.saved",
    defaultMessage: "{name} added.",
    description: "Status after adding",
  },
  fixFirst: {
    id: "payroll.payItems.fixFirst",
    defaultMessage: "Fix before saving",
    description: "Error list heading",
  },
  calcTitle: {
    id: "payroll.payItems.calcTitle",
    defaultMessage: "Automobile benefit calculator",
    description: "Calculator dialog title",
  },
  calcIntro: {
    id: "payroll.payItems.calcIntro",
    defaultMessage:
      "Standby charge + operating expense benefit − the employee's reimbursements, per the CRA method. The rates come from the payroll edition in force on the pay date.",
    description: "Calculator intro",
  },
  ownership: {
    id: "payroll.payItems.ownership",
    defaultMessage: "The car is",
    description: "Radio group label",
  },
  owned: {
    id: "payroll.payItems.owned",
    defaultMessage: "Owned",
    description: "Radio",
  },
  leased: {
    id: "payroll.payItems.leased",
    defaultMessage: "Leased",
    description: "Radio",
  },
  cost: {
    id: "payroll.payItems.cost",
    defaultMessage: "Cost including GST/HST and PST",
    description: "Field",
  },
  leaseCost: {
    id: "payroll.payItems.leaseCost",
    defaultMessage: "Lease cost for the days available (no insurance)",
    description: "Field",
  },
  days: {
    id: "payroll.payItems.days",
    defaultMessage: "Days available to the employee",
    description: "Field",
  },
  personalKm: {
    id: "payroll.payItems.personalKm",
    defaultMessage: "Personal kilometres",
    description: "Field",
  },
  totalKm: {
    id: "payroll.payItems.totalKm",
    defaultMessage: "Total kilometres",
    description: "Field",
  },
  salesperson: {
    id: "payroll.payItems.salesperson",
    defaultMessage: "Principally employed selling or leasing automobiles",
    description: "Checkbox",
  },
  electHalf: {
    id: "payroll.payItems.electHalf",
    defaultMessage: "The employee chose the 50 % operating method in writing",
    description: "Checkbox",
  },
  reimbursedStandby: {
    id: "payroll.payItems.reimbursedStandby",
    defaultMessage: "Reimbursed for the use (standby)",
    description: "Field",
  },
  reimbursedOperating: {
    id: "payroll.payItems.reimbursedOperating",
    defaultMessage: "Reimbursed operating costs",
    description: "Field",
  },
  periods: {
    id: "payroll.payItems.periods",
    defaultMessage: "Pay periods to spread over",
    description: "Field",
  },
  payDate: {
    id: "payroll.payItems.payDate",
    defaultMessage: "Pay date (chooses the edition)",
    description: "Field",
  },
  calculate: {
    id: "payroll.payItems.calculate",
    defaultMessage: "Calculate",
    description: "Button",
  },
  calculating: {
    id: "payroll.payItems.calculating",
    defaultMessage: "Calculating…",
    description: "Busy",
  },
  result: {
    id: "payroll.payItems.result",
    defaultMessage: "Result — every step",
    description: "Result heading",
  },
  total: {
    id: "payroll.payItems.total",
    defaultMessage: "Automobile benefit: {amount}",
    description: "Total row",
  },
  perPayRow: {
    id: "payroll.payItems.perPayRow",
    defaultMessage: "Per pay: {amount}",
    description: "Per pay row",
  },
  reporting: {
    id: "payroll.payItems.reporting",
    defaultMessage:
      "T4 box 14 + code 34 · RL-1 W · taxable and pensionable, not EI-insurable (non-cash)",
    description: "Reporting note",
  },
  edition: {
    id: "payroll.payItems.edition",
    defaultMessage: "Rates from the edition {edition}.",
    description: "Which edition",
  },
  use: {
    id: "payroll.payItems.use",
    defaultMessage: "Use {amount}",
    description: "Fills the amount",
  },
});
