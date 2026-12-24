import { defineMessages } from "@/i18n";

/** Organisation home (K-05-T07, T09, T11): the dashboard grid, edit mode and the widgets. */
export const dm = defineMessages({
  title: { id: "orgHome.title", defaultMessage: "Home", description: "Organisation home heading" },
  asOf: {
    id: "orgHome.asOf",
    defaultMessage: "Data as of {time}",
    description: "When the figures were computed",
  },
  customise: {
    id: "orgHome.customise",
    defaultMessage: "Customise dashboard",
    description: "Button: enter edit mode",
  },
  customising: {
    id: "orgHome.customising",
    defaultMessage: "Customising your dashboard",
    description: "Edit mode heading",
  },
  addWidget: { id: "orgHome.addWidget", defaultMessage: "Add widget", description: "Button" },
  reset: {
    id: "orgHome.reset",
    defaultMessage: "Reset to my role's default",
    description: "Button: back to the role default",
  },
  done: { id: "orgHome.done", defaultMessage: "Done", description: "Button: save the layout" },
  saveFailed: {
    id: "orgHome.saveFailed",
    defaultMessage: "Your dashboard wasn't saved: {reason}",
    description: "Error saving the layout",
  },
  library: {
    id: "orgHome.library",
    defaultMessage: "Widget library",
    description: "Add-widget drawer title",
  },
  libraryBody: {
    id: "orgHome.libraryBody",
    defaultMessage: "Choose what your home shows. Nothing here is advertising.",
    description: "Add-widget drawer description",
  },
  add: { id: "orgHome.add", defaultMessage: "Add", description: "Add one widget" },
  addNamed: {
    id: "orgHome.addNamed",
    defaultMessage: "Add {name}",
    description: "Accessible name of the add button",
  },
  already: {
    id: "orgHome.already",
    defaultMessage: "On your dashboard",
    description: "The widget is already shown",
  },
  close: { id: "orgHome.close", defaultMessage: "Close", description: "Close the drawer" },
  remove: {
    id: "orgHome.remove",
    defaultMessage: "Remove {name}",
    description: "Remove a widget (icon button)",
  },
  drag: {
    id: "orgHome.drag",
    defaultMessage: "Move {name}",
    description: "Drag handle of a widget",
  },
  dragInstructions: {
    id: "orgHome.dragInstructions",
    defaultMessage:
      "To move a widget, press Space, use the arrow keys, then press Space again to drop it or Escape to cancel.",
    description: "Screen reader instructions for reordering",
  },
  moved: {
    id: "orgHome.moved",
    defaultMessage: "{name} moved to position {position} of {count}.",
    description: "Live announcement after a move",
  },
  removed: {
    id: "orgHome.removed",
    defaultMessage: "{name} removed from your dashboard.",
    description: "Live announcement after a removal",
  },
  added: {
    id: "orgHome.added",
    defaultMessage: "{name} added to your dashboard.",
    description: "Live announcement after adding",
  },
  failed: {
    id: "orgHome.failed",
    defaultMessage: "{name} couldn't be loaded",
    description: "Widget error title",
  },
  failedBody: {
    id: "orgHome.failedBody",
    defaultMessage: "Something went wrong on our side and nothing was changed.",
    description: "Widget error text",
  },
  retry: { id: "orgHome.retry", defaultMessage: "Try again", description: "Reload one widget" },
  reference: {
    id: "orgHome.reference",
    defaultMessage: "Reference: {reference}",
    description: "Support reference of a failed request",
  },
  loading: {
    id: "orgHome.loading",
    defaultMessage: "Loading {name}",
    description: "Screen reader text of a widget skeleton",
  },
  gated: {
    id: "orgHome.gated",
    defaultMessage: "{name} needs the {product} product",
    description: "Gated widget title",
  },
  gatedBody: {
    id: "orgHome.gatedBody",
    defaultMessage: "It comes with {product}. Your data is safe and the rest of your home works.",
    description: "Gated widget text",
  },
  seePackages: {
    id: "orgHome.seePackages",
    defaultMessage: "See packages",
    description: "Link to the subscription page",
  },
  forbidden: {
    id: "orgHome.forbidden",
    defaultMessage: "Your role doesn't include {name}",
    description: "Widget the person may not see",
  },
  forbiddenBody: {
    id: "orgHome.forbiddenBody",
    defaultMessage: "Ask an owner or admin of the organisation if you need it.",
    description: "Text under the permission explanation",
  },
  layoutFailed: {
    id: "orgHome.layoutFailed",
    defaultMessage: "Your dashboard couldn't be loaded",
    description: "Page error",
  },
  open: { id: "orgHome.open", defaultMessage: "Open the report", description: "Widget link" },
  // ---- widgets ----
  totalCash: {
    id: "orgHome.bank.totalCash",
    defaultMessage: "Total cash",
    description: "Bank widget total (the cash definition)",
  },
  cashDefinition: {
    id: "orgHome.bank.cashDefinition",
    defaultMessage: "Cash counts: {types}",
    description: "Which bank account types are cash (K-02-T09 setting)",
  },
  bankType: {
    id: "orgHome.bank.type",
    defaultMessage:
      "{type, select, chequing {Chequing} savings {Savings} cash {Cash} credit_card {Credit card} line_of_credit {Line of credit} loan {Loan} clearing {Clearing} other {{type}}}",
    description: "Bank account type",
  },
  pettyCash: {
    id: "orgHome.bank.pettyCash",
    defaultMessage: "Petty cash",
    description: "Badge on a cash (petty cash) account",
  },
  notInCash: {
    id: "orgHome.bank.notInCash",
    defaultMessage: "Not in cash",
    description: "Badge: the account isn't part of the cash definition",
  },
  statement: {
    id: "orgHome.bank.statement",
    defaultMessage: "Statement {amount}",
    description: "Statement balance beside the ledger balance",
  },
  negative: {
    id: "orgHome.bank.negative",
    defaultMessage: "Negative balance — see the exception",
    description: "Link from a negative balance to the exceptions",
  },
  noBank: {
    id: "orgHome.bank.none",
    defaultMessage: "No bank account yet. Add your bank account to see your balances here.",
    description: "Empty bank widget",
  },
  addBank: {
    id: "orgHome.bank.add",
    defaultMessage: "Add bank account",
    description: "Empty bank widget action",
  },
  bankAccounts: {
    id: "orgHome.bank.accounts",
    defaultMessage: "Bank accounts",
    description: "Link to banking",
  },
  cashChart: {
    id: "orgHome.cash.chart",
    defaultMessage: "Cash in and out, last {months} months",
    description: "Chart name",
  },
  moneyIn: { id: "orgHome.cash.in", defaultMessage: "Money in", description: "Series" },
  moneyOut: { id: "orgHome.cash.out", defaultMessage: "Money out", description: "Series" },
  month: { id: "orgHome.cash.month", defaultMessage: "Month", description: "Table column" },
  showTable: {
    id: "orgHome.cash.showTable",
    defaultMessage: "Show as table",
    description: "Chart toggle",
  },
  showChart: {
    id: "orgHome.cash.showChart",
    defaultMessage: "Show as chart",
    description: "Chart toggle",
  },
  noCashMoves: {
    id: "orgHome.cash.none",
    defaultMessage: "No money in or out in {months} months.",
    description: "Empty chart caption",
  },
  owedTotal: {
    id: "orgHome.aged.total",
    defaultMessage: "{side, select, payables {To pay} other {Owed to you}} ({count})",
    description: "Invoices owed / bills to pay total",
  },
  overdue: {
    id: "orgHome.aged.overdue",
    defaultMessage: "Overdue ({count})",
    description: "Overdue line",
  },
  agingBar: {
    id: "orgHome.aged.bar",
    defaultMessage: "By age: {total}",
    description: "Accessible name of the aging bar",
  },
  nothingOwed: {
    id: "orgHome.aged.none",
    defaultMessage:
      "{side, select, payables {No bills to pay.} other {Nothing owed — every invoice is paid.}}",
    description: "Empty aging",
  },
  income: { id: "orgHome.pnl.income", defaultMessage: "Income", description: "P&L widget" },
  expenses: { id: "orgHome.pnl.expenses", defaultMessage: "Expenses", description: "P&L widget" },
  netProfit: { id: "orgHome.pnl.net", defaultMessage: "Net profit", description: "P&L widget" },
  pnlPeriod: {
    id: "orgHome.pnl.period",
    defaultMessage: "{period, select, ytd {Year to date} other {Month to date}}",
    description: "P&L period",
  },
  watchAccount: {
    id: "orgHome.watchlist.account",
    defaultMessage: "{code} · {name}",
    description: "A watched account: code and name",
  },
  noAccounts: {
    id: "orgHome.watchlist.none",
    defaultMessage: "Choose up to 10 accounts to watch in the dashboard settings.",
    description: "Empty watchlist",
  },
  severity: {
    id: "orgHome.exceptions.severity",
    defaultMessage:
      "{severity, select, critical {Critical} warning {Warning} other {Info}}: {count}",
    description: "Exceptions count by severity",
  },
  approvalsWaiting: {
    id: "orgHome.approvals.waiting",
    defaultMessage:
      "{count, plural, =0 {Nothing waits for your approval.} one {# item waits for your approval.} other {# items wait for your approval.}}",
    description: "Approvals widget",
  },
  approvalKind: {
    id: "orgHome.approvals.kind",
    defaultMessage: "{label}: {count}",
    description: "Approvals by document kind",
  },
  deadlineStatus: {
    id: "orgHome.deadlines.status",
    defaultMessage: "{status, select, overdue {Overdue} due_soon {Due soon} other {Upcoming}}",
    description: "Deadline status badge",
  },
  deadlineLine: {
    id: "orgHome.deadlines.line",
    defaultMessage: "{label} · due {date}",
    description: "One deadline",
  },
  creditAmount: {
    id: "orgHome.pnl.creditAmount",
    defaultMessage: "{amount} credit",
    description:
      "Profit and loss widget: expenses that net to a credit in the period, e.g. '$188.77 credit'",
  },
  openApprovals: {
    id: "orgHome.approvals.open",
    defaultMessage: "Open approvals",
    description: "Link of the 'Awaiting my approval' widget to the approvals inbox",
  },
  setUpGst: {
    id: "orgHome.deadlines.setUp",
    defaultMessage: "Set up GST/HST",
    description: "Link of the empty deadlines widget to Settings › Tax registrations",
  },
  noDeadlines: {
    id: "orgHome.deadlines.none",
    defaultMessage: "No filing due. Set up GST/HST to see your deadlines here.",
    description: "Empty deadlines",
  },
});
