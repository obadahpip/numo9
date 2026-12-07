import { defineMessages } from "@/i18n";

/** Staff task board (O-06-T08 … T12): board, list, quick-add, panel, bulk reassign. */
export const m = defineMessages({
  title: { id: "practiceTasks.title", defaultMessage: "Tasks", description: "Page heading" },
  breadcrumb: {
    id: "practiceTasks.breadcrumb",
    defaultMessage: "Tasks",
    description: "Breadcrumb and navigation label",
  },
  intro: {
    id: "practiceTasks.intro",
    defaultMessage:
      "Your work and your team's: tasks you add and those made from engagements, deadlines and documents to review.",
    description: "Explanation under the heading",
  },
  views: { id: "practiceTasks.views", defaultMessage: "View", description: "View switch name" },
  board: { id: "practiceTasks.view.board", defaultMessage: "Board", description: "View" },
  list: { id: "practiceTasks.view.list", defaultMessage: "List", description: "View" },
  status_todo: { id: "practiceTasks.status.todo", defaultMessage: "To do", description: "Column" },
  status_doing: {
    id: "practiceTasks.status.doing",
    defaultMessage: "Doing",
    description: "Column",
  },
  status_waiting: {
    id: "practiceTasks.status.waiting",
    defaultMessage: "Waiting on client",
    description: "Column",
  },
  status_done: { id: "practiceTasks.status.done", defaultMessage: "Done", description: "Column" },
  priority_low: {
    id: "practiceTasks.priority.low",
    defaultMessage: "Low",
    description: "Priority",
  },
  priority_normal: {
    id: "practiceTasks.priority.normal",
    defaultMessage: "Normal",
    description: "Priority",
  },
  priority_high: {
    id: "practiceTasks.priority.high",
    defaultMessage: "High",
    description: "Priority",
  },
  priority_urgent: {
    id: "practiceTasks.priority.urgent",
    defaultMessage: "Urgent",
    description: "Priority",
  },
  source_manual: {
    id: "practiceTasks.source.manual",
    defaultMessage: "Manual",
    description: "Where a task comes from: added by hand",
  },
  source_engagement: {
    id: "practiceTasks.source.engagement",
    defaultMessage: "Engagement",
    description: "Where a task comes from: an engagement deliverable",
  },
  source_deadline: {
    id: "practiceTasks.source.deadline",
    defaultMessage: "Deadline",
    description: "Where a task comes from: a filing or payment deadline",
  },
  source_document_request: {
    id: "practiceTasks.source.documentRequest",
    defaultMessage: "Document request",
    description: "Where a task comes from: documents to review",
  },
  column: {
    id: "practiceTasks.column",
    defaultMessage: "{status}, {count, plural, one {# task} other {# tasks}}",
    description: "Accessible name of a board column",
  },
  wip: {
    id: "practiceTasks.wip",
    defaultMessage: "{count} / WIP {limit}",
    description: "Column count with its work-in-progress limit",
  },
  progress: {
    id: "practiceTasks.progress",
    defaultMessage: "{done} / {total}",
    description: "Checklist progress on a card, e.g. 2 / 4",
  },
  overLimit: {
    id: "practiceTasks.overLimit",
    defaultMessage: "Over the WIP limit",
    description: "Under a column with more tasks than its limit",
  },
  card: {
    id: "practiceTasks.card",
    defaultMessage: "{title}, {organisation}, {status}",
    description: "Accessible name of a task card",
  },
  practiceTask: {
    id: "practiceTasks.practiceTask",
    defaultMessage: "Practice",
    description: "Organisation column of a task that belongs to the practice itself",
  },
  due: { id: "practiceTasks.dueOn", defaultMessage: "Due {date}", description: "Card due date" },
  noDue: { id: "practiceTasks.noDue", defaultMessage: "No due date", description: "Card" },
  overdue: { id: "practiceTasks.overdue", defaultMessage: "Overdue", description: "Badge" },
  needsReassignment: {
    id: "practiceTasks.needsReassignment",
    defaultMessage: "Needs reassignment",
    description: "Badge: the assignee lost access to the organisation",
  },
  unassigned: {
    id: "practiceTasks.unassigned",
    defaultMessage: "Unassigned",
    description: "No assignee",
  },
  keyboard: {
    id: "practiceTasks.keyboard",
    defaultMessage:
      "Keyboard: n new task · j / k next / previous task · ← / → move the task to the previous / next column · x done · Enter open · b / l board / list.",
    description: "Keyboard help under the board",
  },
  moved: {
    id: "practiceTasks.moved",
    defaultMessage: "“{title}” moved to {status}.",
    description: "Screen-reader announcement after a move",
  },
  failed: {
    id: "practiceTasks.failed",
    defaultMessage: "The task couldn't be changed. Try again.",
    description: "Error",
  },
  loading: { id: "practiceTasks.loading", defaultMessage: "Loading tasks…", description: "State" },
  loadFailed: {
    id: "practiceTasks.loadFailed",
    defaultMessage: "The tasks couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "practiceTasks.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "practiceTasks.empty",
    defaultMessage: "No tasks match these filters.",
    description: "Empty state",
  },
  filters: { id: "practiceTasks.filters", defaultMessage: "Filters", description: "Fieldset" },
  filterStaff: { id: "practiceTasks.filter.staff", defaultMessage: "Staff", description: "Filter" },
  staffMe: {
    id: "practiceTasks.filter.staffMe",
    defaultMessage: "My tasks",
    description: "Option",
  },
  staffAll: {
    id: "practiceTasks.filter.staffAll",
    defaultMessage: "Everyone",
    description: "Option",
  },
  filterOrganisation: {
    id: "practiceTasks.filter.organisation",
    defaultMessage: "Client",
    description: "Filter",
  },
  allClients: {
    id: "practiceTasks.filter.allClients",
    defaultMessage: "All clients",
    description: "Option",
  },
  filterGroup: { id: "practiceTasks.filter.group", defaultMessage: "Group", description: "Filter" },
  allGroups: {
    id: "practiceTasks.filter.allGroups",
    defaultMessage: "All groups",
    description: "Option",
  },
  filterDue: { id: "practiceTasks.filter.due", defaultMessage: "Due", description: "Filter" },
  anyDue: { id: "practiceTasks.filter.anyDue", defaultMessage: "Any time", description: "Option" },
  due_overdue: {
    id: "practiceTasks.dueFilter.overdue",
    defaultMessage: "Overdue",
    description: "Option",
  },
  due_today: {
    id: "practiceTasks.dueFilter.today",
    defaultMessage: "Today",
    description: "Option",
  },
  due_week: {
    id: "practiceTasks.dueFilter.week",
    defaultMessage: "Next 7 days",
    description: "Option",
  },
  due_none: {
    id: "practiceTasks.dueFilter.none",
    defaultMessage: "No due date",
    description: "Option",
  },
  filterReassign: {
    id: "practiceTasks.filter.reassign",
    defaultMessage: "Only tasks needing reassignment",
    description: "Checkbox filter",
  },
  // ---- panel ----
  panelStatus: { id: "practiceTasks.panel.status", defaultMessage: "Status", description: "Field" },
  panelPriority: {
    id: "practiceTasks.panel.priority",
    defaultMessage: "Priority",
    description: "Field",
  },
  panelAssignee: {
    id: "practiceTasks.panel.assignee",
    defaultMessage: "Assignee",
    description: "Field",
  },
  panelAssigneeHint: {
    id: "practiceTasks.panel.assigneeHint",
    defaultMessage: "Only people who can access this client are listed.",
    description: "Help under the assignee picker",
  },
  panelDue: { id: "practiceTasks.panel.due", defaultMessage: "Due date", description: "Field" },
  panelTimeZone: {
    id: "practiceTasks.panel.timeZone",
    defaultMessage: "Time zone: {zone}",
    description: "Under the due date",
  },
  panelSource: { id: "practiceTasks.panel.source", defaultMessage: "Source", description: "Field" },
  panelSourceGone: {
    id: "practiceTasks.panel.sourceGone",
    defaultMessage: "{label} (deleted)",
    description: "A source that no longer exists: its label at the time",
  },
  panelChecklist: {
    id: "practiceTasks.panel.checklist",
    defaultMessage: "Checklist ({done} / {total})",
    description: "Checklist heading with progress",
  },
  panelAddItem: {
    id: "practiceTasks.panel.addItem",
    defaultMessage: "Add an item",
    description: "Checklist input label",
  },
  panelAdd: { id: "practiceTasks.panel.add", defaultMessage: "Add", description: "Button" },
  panelDescription: {
    id: "practiceTasks.panel.description",
    defaultMessage: "Description",
    description: "Field",
  },
  panelSave: { id: "practiceTasks.panel.save", defaultMessage: "Save", description: "Button" },
  markDone: { id: "practiceTasks.markDone", defaultMessage: "Mark done", description: "Button" },
  reopen: { id: "practiceTasks.reopen", defaultMessage: "Reopen", description: "Button" },
  close: { id: "practiceTasks.close", defaultMessage: "Close", description: "Button" },
  // ---- quick-add (T09) ----
  quickAdd: {
    id: "practiceTasks.quickAdd.label",
    defaultMessage: "Add a task",
    description: "Quick-add input label",
  },
  quickAddHint: {
    id: "practiceTasks.quickAdd.hint",
    defaultMessage:
      "Type the task and, if you like, when it's due: “fri”, “tomorrow”, “next monday”, “in 3 days”, “2026-11-14”, “14 nov”. Press n to come here.",
    description: "Help under the quick-add input",
  },
  quickAddClient: {
    id: "practiceTasks.quickAdd.client",
    defaultMessage: "For",
    description: "Quick-add: which client the task is for",
  },
  quickAddDue: {
    id: "practiceTasks.quickAdd.due",
    defaultMessage: "Due {date} ({zone})",
    description: "Quick-add preview of the due date read from the text",
  },
  quickAddNoDue: {
    id: "practiceTasks.quickAdd.noDue",
    defaultMessage: "No due date",
    description: "Quick-add preview when the text names no date",
  },
  quickAddSubmit: {
    id: "practiceTasks.quickAdd.submit",
    defaultMessage: "Add",
    description: "Quick-add button (Enter does the same)",
  },
  added: {
    id: "practiceTasks.added",
    defaultMessage: "“{title}” added.",
    description: "Announcement after quick-add",
  },
  // ---- list (T09) ----
  listCaption: {
    id: "practiceTasks.list.caption",
    defaultMessage: "Tasks",
    description: "Table caption (screen readers)",
  },
  colTask: { id: "practiceTasks.list.task", defaultMessage: "Task", description: "Column" },
  colClient: { id: "practiceTasks.list.client", defaultMessage: "Client", description: "Column" },
  colAssignee: {
    id: "practiceTasks.list.assignee",
    defaultMessage: "Assignee",
    description: "Column",
  },
  colDue: { id: "practiceTasks.list.due", defaultMessage: "Due", description: "Column" },
  colStatus: { id: "practiceTasks.list.status", defaultMessage: "Status", description: "Column" },
  colSource: { id: "practiceTasks.list.source", defaultMessage: "Source", description: "Column" },
  listKeyboard: {
    id: "practiceTasks.list.keyboard",
    defaultMessage: "Keyboard: j / k next / previous row · x done · Enter open · n new task.",
    description: "Keyboard help under the list",
  },
});
