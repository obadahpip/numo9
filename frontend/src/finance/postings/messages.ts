import { defineMessages } from "@/i18n";

/** The loan's Postings tab (FN-03-T14, wireframe FN-03.1) and the lender statement match
 * (FN-03-T11, wireframe FN-03.4). */
export const pm = defineMessages({
  tab: {
    id: "finance.postings.tab",
    defaultMessage: "Postings",
    description: "Loan detail tab: the loan's automatic postings",
  },
  title: {
    id: "finance.postings.title",
    defaultMessage: "Postings",
    description: "Heading of the Postings tab",
  },
  loading: {
    id: "finance.postings.loading",
    defaultMessage: "Loading the postings…",
    description: "Live region while the postings load",
  },
  loadFailed: {
    id: "finance.postings.loadFailed",
    defaultMessage: "The postings couldn't be loaded",
    description: "Error state title",
  },
  retry: { id: "finance.postings.retry", defaultMessage: "Try again", description: "Retry button" },
  settings: {
    id: "finance.postings.settings",
    defaultMessage: "Posting settings",
    description: "Accessible name of the settings strip",
  },
  mode: {
    id: "finance.postings.mode",
    defaultMessage: "Payments post",
    description: "Label of the posting mode select",
  },
  modeOption: {
    id: "finance.postings.modeOption",
    defaultMessage:
      "{mode, select, auto {Automatically on the payment date} bank_match {When the bank line is matched} manual {Only when someone confirms} other {Other}}",
    description: "Option of the posting mode select",
  },
  grace: {
    id: "finance.postings.grace",
    defaultMessage: "Overdue after (days)",
    description: "Label: days after the payment date before a payment is overdue",
  },
  lateFee: {
    id: "finance.postings.lateFee",
    defaultMessage: "Late fee",
    description: "Label: the lender's late fee added to an overdue payment",
  },
  lateFeeHint: {
    id: "finance.postings.lateFeeHint",
    defaultMessage: "Empty = no late fee",
    description: "Hint under the late fee field",
  },
  save: { id: "finance.postings.save", defaultMessage: "Save settings", description: "Button" },
  saved: {
    id: "finance.postings.saved",
    defaultMessage: "Posting settings saved",
    description: "Live message after saving the settings",
  },
  accrual: {
    id: "finance.postings.accrual",
    defaultMessage:
      "{on, select, true {Month-end interest accrual: on (organisation setting)} other {Month-end interest accrual: off (organisation setting)}}",
    description: "The organisation's accrual setting, read only on the loan",
  },
  tieout: {
    id: "finance.postings.tieout",
    defaultMessage:
      "Ledger {account}: {ledger} · Schedule after payment {last}: {schedule} · Difference {difference}",
    description: "Tie-out strip: the loan account's ledger balance against the schedule",
  },
  tieoutOk: {
    id: "finance.postings.tieoutOk",
    defaultMessage: "Ties out",
    description: "Chip: ledger and schedule agree",
  },
  tieoutOff: {
    id: "finance.postings.tieoutOff",
    defaultMessage: "Doesn't tie out",
    description: "Chip: ledger and schedule differ",
  },
  overdue: {
    id: "finance.postings.overdue",
    defaultMessage: "Overdue ({count})",
    description: "Section heading",
  },
  held: { id: "finance.postings.held", defaultMessage: "Held ({count})", description: "Section" },
  upcoming: {
    id: "finance.postings.upcoming",
    defaultMessage: "Upcoming",
    description: "Section heading: the next scheduled payments",
  },
  posted: {
    id: "finance.postings.posted",
    defaultMessage: "Posted ({count})",
    description: "Section heading",
  },
  none: {
    id: "finance.postings.none",
    defaultMessage: "Nothing here.",
    description: "Empty section",
  },
  colNumber: { id: "finance.postings.colNumber", defaultMessage: "#", description: "Column" },
  colDate: { id: "finance.postings.colDate", defaultMessage: "Date", description: "Column" },
  colPayment: {
    id: "finance.postings.colPayment",
    defaultMessage: "Payment",
    description: "Column",
  },
  colInterest: {
    id: "finance.postings.colInterest",
    defaultMessage: "Interest",
    description: "Column",
  },
  colPrincipal: {
    id: "finance.postings.colPrincipal",
    defaultMessage: "Principal",
    description: "Column",
  },
  colFee: { id: "finance.postings.colFee", defaultMessage: "Fee", description: "Column" },
  colStatus: { id: "finance.postings.colStatus", defaultMessage: "Status", description: "Column" },
  colDetail: {
    id: "finance.postings.colDetail",
    defaultMessage: "Journal or reason",
    description: "Column",
  },
  colActions: {
    id: "finance.postings.colActions",
    defaultMessage: "Actions",
    description: "Column",
  },
  status: {
    id: "finance.postings.status",
    defaultMessage:
      "{status, select, posted {Posted} held {Held} overdue {Overdue} scheduled {Scheduled} other {Other}}",
    description: "Status chip (text, never colour alone)",
  },
  overdueDays: {
    id: "finance.postings.overdueDays",
    defaultMessage: "Overdue {days, plural, one {# day} other {# days}}",
    description: "Chip of an overdue payment",
  },
  kind: {
    id: "finance.postings.kind",
    defaultMessage:
      "{kind, select, payment {Payment} accrual {Accrual} statement_interest {Statement interest} other {Posting}}",
    description: "What a posted row is",
  },
  source: {
    id: "finance.postings.source",
    defaultMessage:
      "{source, select, scheduler {posted by the daily job} manual {posted by a person} bank_match {bank match} statement {from the lender's statement} other {}}",
    description: "How a posting was made, after its journal",
  },
  journal: {
    id: "finance.postings.journal",
    defaultMessage: "Journal {label}",
    description: "Link to the posted journal entry",
  },
  dotted: {
    id: "finance.postings.dotted",
    defaultMessage: "· {text}",
    description: "A detail after a journal link, separated by a middle dot",
  },
  reverses: {
    id: "finance.postings.reverses",
    defaultMessage: "reversed on {date}",
    description: "After an accrual's journal: its automatic reversal date",
  },
  variance: {
    id: "finance.postings.variance",
    defaultMessage: "calculated {calculated}, variance {variance}",
    description: "Statement interest: Numo9's calculation and the difference",
  },
  postNow: {
    id: "finance.postings.postNow",
    defaultMessage: "Post now",
    description: "Button: post this payment now",
  },
  postNowLabel: {
    id: "finance.postings.postNowLabel",
    defaultMessage: "Post now: payment {n}",
    description: "Accessible name of the Post now button (starts with its visible text)",
  },
  postedNow: {
    id: "finance.postings.postedNow",
    defaultMessage: "Payment {n} posted as journal {label}.",
    description: "Live message after posting a payment",
  },
  alreadyPosted: {
    id: "finance.postings.alreadyPosted",
    defaultMessage: "Payment {n} was already posted as journal {label}.",
    description: "Live message when the payment had been posted by someone else",
  },
  postFailed: {
    id: "finance.postings.postFailed",
    defaultMessage: "The payment couldn't be posted.",
    description: "Generic refusal",
  },
  statementTitle: {
    id: "finance.postings.statementTitle",
    defaultMessage: "Lender statement",
    description: "Heading of the lender statement match",
  },
  statementIntro: {
    id: "finance.postings.statementIntro",
    defaultMessage:
      "Compare the lender's figures with the schedule. Upload a CSV or Excel file, or type the rows in from a PDF statement. Nothing posts from here.",
    description: "Intro of the lender statement match",
  },
  statementFile: {
    id: "finance.postings.statementFile",
    defaultMessage: "Statement file (CSV or XLSX)",
    description: "File input label",
  },
  upload: {
    id: "finance.postings.upload",
    defaultMessage: "Upload and match",
    description: "Button",
  },
  typeIn: {
    id: "finance.postings.typeIn",
    defaultMessage: "Type it in",
    description: "Button: enter the statement's rows by hand",
  },
  addRow: { id: "finance.postings.addRow", defaultMessage: "Add a row", description: "Button" },
  match: { id: "finance.postings.match", defaultMessage: "Match", description: "Button" },
  rowLabel: {
    id: "finance.postings.rowLabel",
    defaultMessage: "Row {row}: {field}",
    description: "Accessible name of a typed-in statement cell",
  },
  figure: {
    id: "finance.postings.figure",
    defaultMessage:
      "{figure, select, payment {Payment} interest {Interest} principal {Principal} balance {Balance} other {Figure}}",
    description: "A statement figure",
  },
  lender: {
    id: "finance.postings.lender",
    defaultMessage: "Lender {figure}",
    description: "Column: the lender's figure",
  },
  scheduleFigure: {
    id: "finance.postings.scheduleFigure",
    defaultMessage: "Schedule {figure}",
    description: "Column: the schedule's figure",
  },
  difference: {
    id: "finance.postings.difference",
    defaultMessage: "Difference",
    description: "Column",
  },
  differenceText: {
    id: "finance.postings.differenceText",
    defaultMessage: "{figure} {amount}",
    description: "One difference in the row's difference column, e.g. Balance +2.25",
  },
  differences: {
    id: "finance.postings.differences",
    defaultMessage:
      "{count, plural, =0 {No differences.} one {# difference.} other {# differences.}}",
    description: "Summary count of the lender statement match",
  },
  notInSchedule: {
    id: "finance.postings.notInSchedule",
    defaultMessage: "Not in the schedule",
    description: "A statement row with no schedule payment",
  },
  notOnStatement: {
    id: "finance.postings.notOnStatement",
    defaultMessage:
      "{count, plural, one {Payment {list} isn't on the statement.} other {Payments {list} aren't on the statement.}}",
    description: "Schedule payments inside the statement's period that the statement doesn't show",
  },
  reviewed: {
    id: "finance.postings.reviewed",
    defaultMessage: "Mark reviewed",
    description: "Button",
  },
  reviewedOn: {
    id: "finance.postings.reviewedOn",
    defaultMessage: "Reviewed {date}",
    description: "After marking the statement reviewed",
  },
  statementFrom: {
    id: "finance.postings.statementFrom",
    defaultMessage: "Statement of {date} ({source})",
    description: "Which statement is shown",
  },
  sourceName: {
    id: "finance.postings.sourceName",
    defaultMessage:
      "{source, select, csv {CSV file} xlsx {Excel file} manual {typed in} other {file}}",
    description: "Where the statement came from",
  },
});
