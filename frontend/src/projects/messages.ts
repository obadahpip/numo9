import { defineMessages } from "@/i18n";

/** Projects list and project page (J-01-T09). */
export const pm = defineMessages({
  title: { id: "projects.list.title", defaultMessage: "Projects", description: "Page title" },
  search: {
    id: "projects.list.search",
    defaultMessage: "Search code, name or customer",
    description: "Search box of the projects list",
  },
  statuses: {
    id: "projects.list.statuses",
    defaultMessage: "Status",
    description: "Accessible name of the status chips",
  },
  statusChip: {
    id: "projects.list.statusChip",
    defaultMessage: "{status} {count}",
    description: "A status chip with its count, e.g. Active 6",
  },
  view: {
    id: "projects.list.view",
    defaultMessage: "View",
    description: "Accessible name of the cards / table toggle",
  },
  cards: { id: "projects.list.cards", defaultMessage: "Cards", description: "View toggle" },
  table: { id: "projects.list.table", defaultMessage: "Table", description: "View toggle" },
  timesheet: {
    id: "projects.list.timesheet",
    defaultMessage: "Timesheet",
    description: "Link from the projects list to the weekly timesheet (J-02)",
  },
  newProject: {
    id: "projects.list.new",
    defaultMessage: "New project",
    description: "Button: create a project",
  },
  code: { id: "projects.field.code", defaultMessage: "Code", description: "Field / column" },
  name: { id: "projects.field.name", defaultMessage: "Name", description: "Field / column" },
  customer: {
    id: "projects.field.customer",
    defaultMessage: "Customer",
    description: "Field / column: the project's customer",
  },
  internal: {
    id: "projects.field.internal",
    defaultMessage: "Internal project",
    description: "A project without a customer",
  },
  status: { id: "projects.field.status", defaultMessage: "Status", description: "Field / column" },
  startDate: {
    id: "projects.field.startDate",
    defaultMessage: "Start date",
    description: "Field",
  },
  endDate: { id: "projects.field.endDate", defaultMessage: "End date", description: "Field" },
  budgetRevenue: {
    id: "projects.field.budgetRevenue",
    defaultMessage: "Budgeted revenue",
    description: "Field",
  },
  budgetCost: {
    id: "projects.field.budgetCost",
    defaultMessage: "Budgeted costs",
    description: "Field",
  },
  targetMargin: {
    id: "projects.field.targetMargin",
    defaultMessage: "Target margin %",
    description: "Field",
  },
  revenue: { id: "projects.figure.revenue", defaultMessage: "Revenue", description: "Figure" },
  costs: { id: "projects.figure.costs", defaultMessage: "Costs", description: "Figure" },
  directCosts: {
    id: "projects.figure.directCosts",
    defaultMessage: "Direct costs",
    description: "Figure: bills, expense claims and journals on expense accounts",
  },
  timeCost: {
    id: "projects.figure.timeCost",
    defaultMessage: "Time at cost",
    description: "Figure: approved time at its cost rate",
  },
  timeCostLater: {
    id: "projects.figure.timeCostLater",
    defaultMessage: "Time at cost arrives with timesheets; until then it is 0.00.",
    description: "Note under the budget vs actual table (J-02 adds timesheets)",
  },
  margin: { id: "projects.figure.margin", defaultMessage: "Margin", description: "Figure" },
  marginPct: {
    id: "projects.figure.marginPct",
    defaultMessage: "{pct} %",
    description: "A margin percentage",
  },
  marginTitle: {
    id: "projects.figure.marginTitle",
    defaultMessage: "Margin %",
    description: "Header card of the project page",
  },
  noMargin: {
    id: "projects.figure.noMargin",
    defaultMessage: "No revenue yet",
    description: "Margin chip of a project without revenue",
  },
  target: {
    id: "projects.figure.target",
    defaultMessage: "Target {pct} %",
    description: "The project's target margin",
  },
  noTarget: {
    id: "projects.figure.noTarget",
    defaultMessage: "No target",
    description: "A project without a target margin",
  },
  healthGood: {
    id: "projects.health.good",
    defaultMessage: "On target",
    description: "Margin health (never conveyed by colour alone): at or above the target",
  },
  healthWarning: {
    id: "projects.health.warning",
    defaultMessage: "Below target",
    description: "Margin health: below the target margin",
  },
  healthDanger: {
    id: "projects.health.danger",
    defaultMessage: "Losing money",
    description: "Margin health: the margin is below zero",
  },
  healthNone: {
    id: "projects.health.none",
    defaultMessage: "No revenue yet",
    description: "Margin health without revenue",
  },
  emptyTitle: {
    id: "projects.list.emptyTitle",
    defaultMessage: "No projects yet",
    description: "Empty state title",
  },
  emptyBody: {
    id: "projects.list.emptyBody",
    defaultMessage:
      "Track what each job earns and costs. Create a project and choose it on invoice, bill and journal lines.",
    description: "Empty state body",
  },
  noResults: {
    id: "projects.list.noResults",
    defaultMessage: "No projects match {search}. Clear the search.",
    description: "No search result",
  },
  failed: {
    id: "projects.list.failed",
    defaultMessage: "The projects couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "projects.list.retry", defaultMessage: "Try again", description: "Button" },
  create: { id: "projects.dialog.create", defaultMessage: "Create project", description: "Button" },
  cancel: { id: "projects.dialog.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "projects.dialog.close", defaultMessage: "Close", description: "Close button" },
  saveFailed: {
    id: "projects.dialog.saveFailed",
    defaultMessage: "The project couldn't be saved.",
    description: "Generic refusal",
  },
  // ---- project page ----
  budget: { id: "projects.page.budget", defaultMessage: "Budget", description: "Header card" },
  budgetSub: {
    id: "projects.page.budgetSub",
    defaultMessage: "revenue · costs {cost}",
    description: "Under the budgeted revenue: the budgeted costs",
  },
  actual: { id: "projects.page.actual", defaultMessage: "Actual", description: "Header card" },
  actualSub: {
    id: "projects.page.actualSub",
    defaultMessage: "costs to date",
    description: "Under the actual costs",
  },
  remaining: {
    id: "projects.page.remaining",
    defaultMessage: "Remaining",
    description: "Header card",
  },
  remainingSub: {
    id: "projects.page.remainingSub",
    defaultMessage: "cost budget left",
    description: "Under the remaining cost budget",
  },
  budgetVsActual: {
    id: "projects.page.budgetVsActual",
    defaultMessage: "Budget vs actual",
    description: "Section title",
  },
  from: { id: "projects.page.from", defaultMessage: "From", description: "Range start" },
  to: { id: "projects.page.to", defaultMessage: "To", description: "Range end" },
  figure: { id: "projects.page.figure", defaultMessage: "Figure", description: "Column" },
  remainingColumn: {
    id: "projects.page.remainingColumn",
    defaultMessage: "Remaining",
    description: "Column",
  },
  showLines: {
    id: "projects.page.showLines",
    defaultMessage: "Show the lines behind {figure}: {amount}",
    description: "Accessible name of a drillable figure",
  },
  linesTitle: {
    id: "projects.page.linesTitle",
    defaultMessage: "{figure} · {amount} · {count, plural, one {# line} other {# lines}}",
    description: "Drill-down panel title",
  },
  noLines: {
    id: "projects.page.noLines",
    defaultMessage: "No lines in this range.",
    description: "Drill-down panel without lines",
  },
  date: { id: "projects.page.date", defaultMessage: "Date", description: "Column" },
  source: { id: "projects.page.source", defaultMessage: "Transaction", description: "Column" },
  amount: { id: "projects.page.amount", defaultMessage: "Amount", description: "Column" },
  tasks: { id: "projects.page.tasks", defaultMessage: "Tasks", description: "Section title" },
  task: { id: "projects.page.task", defaultMessage: "Task", description: "Column / field" },
  estimate: {
    id: "projects.page.estimate",
    defaultMessage: "Estimate (h)",
    description: "Column / field: estimated hours",
  },
  rate: { id: "projects.page.rate", defaultMessage: "Rate", description: "Column / field" },
  estimateValue: {
    id: "projects.page.estimateValue",
    defaultMessage: "Estimate value",
    description: "Column: hours × rate",
  },
  actions: {
    id: "projects.page.actions",
    defaultMessage: "Actions",
    description: "Header of the tasks table's action column (screen readers)",
  },
  addTask: { id: "projects.page.addTask", defaultMessage: "Add task", description: "Button" },
  removeTask: {
    id: "projects.page.removeTask",
    defaultMessage: "Remove {task}",
    description: "Button",
  },
  noTasks: {
    id: "projects.page.noTasks",
    defaultMessage: "No tasks yet. Add one with its estimate and rate.",
    description: "Empty tasks",
  },
  statusChanged: {
    id: "projects.page.statusChanged",
    defaultMessage: "Status changed to {status}.",
    description: "Announcement after a status change",
  },
  completedNote: {
    id: "projects.page.completedNote",
    defaultMessage:
      "This project is completed: it doesn't take new costs or time. Set it back to Active to record more.",
    description: "Banner on a completed project",
  },
  notFound: {
    id: "projects.page.notFound",
    defaultMessage: "There's no such project.",
    description: "Project page: unknown id",
  },
  statusActive: { id: "projects.status.active", defaultMessage: "Active", description: "Status" },
  statusOnHold: { id: "projects.status.onHold", defaultMessage: "On hold", description: "Status" },
  statusCompleted: {
    id: "projects.status.completed",
    defaultMessage: "Completed",
    description: "Status",
  },
  statusArchived: {
    id: "projects.status.archived",
    defaultMessage: "Archived",
    description: "Status",
  },
  none: { id: "projects.none", defaultMessage: "—", description: "Empty cell" },
  heading: {
    id: "projects.page.heading",
    defaultMessage: "{code} · {name}",
    description: "Project page title",
  },
  drillFigure: {
    id: "projects.page.drillFigure",
    defaultMessage: "{amount} ›",
    description: "A figure that opens its lines",
  },
  marginHealth: {
    id: "projects.figure.marginHealth",
    defaultMessage: "{pct} % · {health}",
    description: "Margin chip: the percentage and the health in words",
  },
  removeGlyph: {
    id: "projects.page.removeGlyph",
    defaultMessage: "×",
    description: "Visible text of the remove-task button (its accessible name says what)",
  },
  back: { id: "projects.page.back", defaultMessage: "Projects", description: "Breadcrumb" },
});
