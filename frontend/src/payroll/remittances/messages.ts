import { defineMessages } from "@/i18n";

/** Remittances (N-07-T13): calendar, list, PD7A-style summary card, record payment. */
export const rmm = defineMessages({
  title: {
    id: "payroll.remittances.title",
    defaultMessage: "Remittances",
    description: "Heading of the remittances screen (source deductions owed to the CRA)",
  },
  loading: {
    id: "payroll.remittances.loading",
    defaultMessage: "Loading remittances…",
    description: "Shown while the remittances load",
  },
  unavailable: {
    id: "payroll.remittances.unavailable",
    defaultMessage: "Remittances can't be shown right now. Try again in a moment.",
    description: "Error when the remittances can't be loaded",
  },
  rpAccount: {
    id: "payroll.remittances.rpAccount",
    defaultMessage: "RP {number}",
    description: "Chip with the payroll program account (RP) number",
  },
  since: {
    id: "payroll.remittances.since",
    defaultMessage: "since {date}",
    description: "When the remitter type started",
  },
  changeType: {
    id: "payroll.remittances.changeType",
    defaultMessage: "Change remitter type…",
    description: "Opens the remitter type form",
  },
  setType: {
    id: "payroll.remittances.setType",
    defaultMessage: "Set remitter type",
    description: "Empty-state action: set the remitter type",
  },
  emptyHelp: {
    id: "payroll.remittances.emptyHelp",
    defaultMessage:
      "The CRA tells you your type (regular, quarterly or accelerated) — it's on your PD7A remittance voucher.",
    description: "Empty-state help under the message",
  },
  payButton: {
    id: "payroll.remittances.payButton",
    defaultMessage: "Pay from Numo9",
    description: "Disabled button: paying the CRA from Numo9 comes with tax payments",
  },
  recordButton: {
    id: "payroll.remittances.recordButton",
    defaultMessage: "Record payment…",
    description: "Opens the record-payment dialog",
  },
  noPayPermission: {
    id: "payroll.remittances.noPayPermission",
    defaultMessage: "You can't record remittance payments. Ask an owner or admin.",
    description: "Why Record payment is off",
  },
  tabCalendar: {
    id: "payroll.remittances.tabCalendar",
    defaultMessage: "Calendar",
    description: "Tab: calendar view",
  },
  tabList: { id: "payroll.remittances.tabList", defaultMessage: "List", description: "Tab: list" },
  viewsLabel: {
    id: "payroll.remittances.viewsLabel",
    defaultMessage: "Remittance views",
    description: "Accessible name of the calendar / list tabs",
  },
  previousMonth: {
    id: "payroll.remittances.previousMonth",
    defaultMessage: "Previous month",
    description: "Calendar navigation",
  },
  nextMonth: {
    id: "payroll.remittances.nextMonth",
    defaultMessage: "Next month",
    description: "Calendar navigation",
  },
  today: {
    id: "payroll.remittances.today",
    defaultMessage: "Today",
    description: "Marks today in the calendar",
  },
  dueMarker: {
    id: "payroll.remittances.dueMarker",
    defaultMessage: "Due: {period} remittance",
    description: "A due date in the calendar: the period it is for",
  },
  noAmountYet: {
    id: "payroll.remittances.noAmountYet",
    defaultMessage: "No pay runs posted yet",
    description: "A period without a remittance (no posted run yet)",
  },
  legend: {
    id: "payroll.remittances.legend",
    defaultMessage: "Legend:",
    description: "Label before the status legend",
  },
  colPeriod: {
    id: "payroll.remittances.colPeriod",
    defaultMessage: "Period",
    description: "Column",
  },
  colDue: { id: "payroll.remittances.colDue", defaultMessage: "Due", description: "Column" },
  colAmount: {
    id: "payroll.remittances.colAmount",
    defaultMessage: "Amount",
    description: "Column",
  },
  colBalance: {
    id: "payroll.remittances.colBalance",
    defaultMessage: "Still to remit",
    description: "Column: balance",
  },
  colStatus: {
    id: "payroll.remittances.colStatus",
    defaultMessage: "Status",
    description: "Column",
  },
  emptyList: {
    id: "payroll.remittances.emptyList",
    defaultMessage:
      "No remittances yet. They appear when a pay run is posted — the amount is what its source deductions add up to.",
    description: "Empty list",
  },
  rolledFrom: {
    id: "payroll.remittances.rolledFrom",
    defaultMessage: "moved from {date} (weekend or holiday)",
    description: "A due date moved to the next business day",
  },
  holidaysNotChecked: {
    id: "payroll.remittances.holidaysNotChecked",
    defaultMessage: "holidays not checked for this year",
    description: "No federal holiday calendar for the due date's year",
  },
  recalculated: {
    id: "payroll.remittances.recalculated",
    defaultMessage: "Recalculated after payment",
    description: "A run posted after payment changed the amount",
  },
  statusOpen: {
    id: "payroll.remittances.statusOpen",
    defaultMessage: "Open",
    description: "Status",
  },
  statusDue: { id: "payroll.remittances.statusDue", defaultMessage: "Due", description: "Status" },
  statusOverdue: {
    id: "payroll.remittances.statusOverdue",
    defaultMessage: "Overdue",
    description: "Status",
  },
  statusPaid: {
    id: "payroll.remittances.statusPaid",
    defaultMessage: "Paid",
    description: "Status",
  },
  // Remitter type form
  typeLabel: {
    id: "payroll.remittances.typeLabel",
    defaultMessage: "Remitter type",
    description: "Field label",
  },
  startsLabel: {
    id: "payroll.remittances.startsLabel",
    defaultMessage: "Starts on",
    description: "Field label: the first day of the new remitter type",
  },
  startsHint: {
    id: "payroll.remittances.startsHint",
    defaultMessage:
      "Usually January 1. The current type ends the day before. Quarterly starts on the first day of a quarter.",
    description: "Hint under Starts on",
  },
  accountLabel: {
    id: "payroll.remittances.accountLabel",
    defaultMessage: "RP account",
    description: "Field label: payroll program account",
  },
  noRpAccount: {
    id: "payroll.remittances.noRpAccount",
    defaultMessage: "Add your RP payroll program account in Settings › Tax registrations first.",
    description: "No RP account registered",
  },
  save: { id: "payroll.remittances.save", defaultMessage: "Save", description: "Button" },
  cancel: { id: "payroll.remittances.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "payroll.remittances.close", defaultMessage: "Close", description: "Dialog close" },
  // Detail / PD7A card
  detailTitle: {
    id: "payroll.remittances.detailTitle",
    defaultMessage: "Remittance {period}",
    description: "Heading of one remittance",
  },
  dueLine: {
    id: "payroll.remittances.dueLine",
    defaultMessage: "Due {date} · RP {account} · {type}",
    description: "Under the heading",
  },
  back: {
    id: "payroll.remittances.back",
    defaultMessage: "All remittances",
    description: "Link back to the list",
  },
  cardTitle: {
    id: "payroll.remittances.cardTitle",
    defaultMessage: "Remittance summary (PD7A-style)",
    description: "Heading of the PD7A-style summary card",
  },
  grossPayroll: {
    id: "payroll.remittances.grossPayroll",
    defaultMessage: "Gross payroll in the period",
    description: "PD7A figure",
  },
  employees: {
    id: "payroll.remittances.employees",
    defaultMessage: "Employees in the last pay period",
    description: "PD7A figure",
  },
  colComponent: {
    id: "payroll.remittances.colComponent",
    defaultMessage: "Component",
    description: "Column",
  },
  colEmployee: {
    id: "payroll.remittances.colEmployee",
    defaultMessage: "Employee",
    description: "Column: employee share",
  },
  colEmployer: {
    id: "payroll.remittances.colEmployer",
    defaultMessage: "Employer",
    description: "Column: employer share",
  },
  colTotal: { id: "payroll.remittances.colTotal", defaultMessage: "Total", description: "Column" },
  amount: {
    id: "payroll.remittances.amount",
    defaultMessage: "Remittance amount",
    description: "Total owed to the CRA for the period",
  },
  amountHelp: {
    id: "payroll.remittances.amountHelp",
    defaultMessage:
      "The liability postings (CPP, CPP2, EI, income tax) of the pay runs paid in the period.",
    description: "How the amount is made",
  },
  paidSoFar: {
    id: "payroll.remittances.paidSoFar",
    defaultMessage: "Paid so far",
    description: "Amount paid",
  },
  balance: {
    id: "payroll.remittances.balance",
    defaultMessage: "Balance to remit",
    description: "Amount still owed",
  },
  recalculatedHelp: {
    id: "payroll.remittances.recalculatedHelp",
    defaultMessage:
      "Review: a pay run was posted into this period after it was paid. {balance} is still to remit.",
    description: "Banner when the amount changed after a payment",
  },
  runsTitle: {
    id: "payroll.remittances.runsTitle",
    defaultMessage: "Pay runs in this period",
    description: "Heading",
  },
  runLine: {
    id: "payroll.remittances.runLine",
    defaultMessage: "Run {number} · paid {date} · {amount}",
    description: "A run of the period and its share of the remittance",
  },
  offCycle: {
    id: "payroll.remittances.offCycle",
    defaultMessage: "off-cycle",
    description: "Tag of an off-cycle run",
  },
  reversal: {
    id: "payroll.remittances.reversal",
    defaultMessage: "reversal",
    description: "Tag of a reversal run",
  },
  payTitle: {
    id: "payroll.remittances.payTitle",
    defaultMessage: "Pay this remittance",
    description: "Heading of the pay panel",
  },
  nothingToPay: {
    id: "payroll.remittances.nothingToPay",
    defaultMessage: "Nothing left to remit for this period.",
    description: "No balance",
  },
  paymentsTitle: {
    id: "payroll.remittances.paymentsTitle",
    defaultMessage: "Payments",
    description: "Heading",
  },
  paymentLine: {
    id: "payroll.remittances.paymentLine",
    defaultMessage: "{amount} on {date} from {bank} · {method} · reference {reference}",
    description: "One payment",
  },
  journalLink: {
    id: "payroll.remittances.journalLink",
    defaultMessage: "Journal {number}",
    description: "Link to the payment journal",
  },
  // Record payment dialog
  dialogTitle: {
    id: "payroll.remittances.dialogTitle",
    defaultMessage: "Record payment — {period}",
    description: "Title of the record-payment dialog",
  },
  dialogIntro: {
    id: "payroll.remittances.dialogIntro",
    defaultMessage:
      "For a payment made in your bank or CRA My Business Account. It posts a payment journal on the payment date: debit CPP payable, EI payable and income tax withheld, credit the bank account.",
    description: "What recording does",
  },
  referenceLabel: {
    id: "payroll.remittances.referenceLabel",
    defaultMessage: "Confirmation or reference number",
    description: "Field label",
  },
  dateLabel: {
    id: "payroll.remittances.dateLabel",
    defaultMessage: "Payment date",
    description: "Field label",
  },
  amountLabel: {
    id: "payroll.remittances.amountLabel",
    defaultMessage: "Amount",
    description: "Field label (defaults to the balance)",
  },
  bankLabel: {
    id: "payroll.remittances.bankLabel",
    defaultMessage: "Paid from (bank account)",
    description: "Field label",
  },
  reasonLabel: {
    id: "payroll.remittances.reasonLabel",
    defaultMessage: "Reason (the bank account goes below zero)",
    description: "Field label shown when the ledger asks for a reason",
  },
  onceHint: {
    id: "payroll.remittances.onceHint",
    defaultMessage:
      "Recorded once: the same reference again changes nothing. Audited with your name.",
    description: "Under the form",
  },
  record: {
    id: "payroll.remittances.record",
    defaultMessage: "Record payment",
    description: "Dialog's submit button",
  },
  recording: {
    id: "payroll.remittances.recording",
    defaultMessage: "Recording…",
    description: "While recording",
  },
  recorded: {
    id: "payroll.remittances.recorded",
    defaultMessage: "Payment recorded and journal {number} posted.",
    description: "After recording",
  },
  alreadyRecorded: {
    id: "payroll.remittances.alreadyRecorded",
    defaultMessage: "This reference was already recorded: nothing changed.",
    description: "Same reference recorded again",
  },
  required: {
    id: "payroll.remittances.required",
    defaultMessage: "Enter the reference, the date and the bank account.",
    description: "Missing fields",
  },
});
