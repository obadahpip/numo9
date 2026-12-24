import { defineMessages } from "@/i18n";

/** Document requests (O-03-T09…T14): builder, status view, list, the client's checklist. */
export const m = defineMessages({
  title: {
    id: "practiceRequests.title",
    defaultMessage: "Document requests",
    description: "Heading of the practice's document requests",
  },
  breadcrumb: {
    id: "practiceRequests.breadcrumb",
    defaultMessage: "Document requests",
    description: "Breadcrumb and navigation label",
  },
  loading: { id: "practiceRequests.loading", defaultMessage: "Loading…", description: "Status" },
  loadFailed: {
    id: "practiceRequests.loadFailed",
    defaultMessage: "The request couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "practiceRequests.retry", defaultMessage: "Try again", description: "Button" },
  failed: {
    id: "practiceRequests.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic error after an action",
  },
  // ---- builder (O-03-T09) ----
  newTitle: {
    id: "practiceRequests.builder.title",
    defaultMessage: "New document request",
    description: "Heading of the request builder",
  },
  newIntro: {
    id: "practiceRequests.builder.intro",
    defaultMessage:
      "Ask a client for documents in one checklist. Their files go straight to the organisation's Documents, tagged with the tax year and period.",
    description: "Explanation under the builder heading",
  },
  client: { id: "practiceRequests.builder.client", defaultMessage: "Client", description: "Label" },
  chooseClient: {
    id: "practiceRequests.builder.chooseClient",
    defaultMessage: "Choose a client",
    description: "Empty option of the client picker",
  },
  template: {
    id: "practiceRequests.builder.template",
    defaultMessage: "Template",
    description: "Label of the template picker",
  },
  blankTemplate: {
    id: "practiceRequests.builder.blankTemplate",
    defaultMessage: "Blank checklist",
    description: "Template option: start with no items",
  },
  taxYear: {
    id: "practiceRequests.builder.taxYear",
    defaultMessage: "Tax year",
    description: "Label",
  },
  period: {
    id: "practiceRequests.builder.period",
    defaultMessage: "Period (month)",
    description: "Label of the YYYY-MM period the uploads are tagged with",
  },
  requestTitle: {
    id: "practiceRequests.builder.requestTitle",
    defaultMessage: "Title",
    description: "Label",
  },
  dueDate: {
    id: "practiceRequests.builder.dueDate",
    defaultMessage: "Due date",
    description: "Label",
  },
  message: {
    id: "practiceRequests.builder.message",
    defaultMessage: "Message to the client (optional)",
    description: "Label",
  },
  items: {
    id: "practiceRequests.builder.items",
    defaultMessage: "Items",
    description: "Heading of the item list",
  },
  itemsHint: {
    id: "practiceRequests.builder.itemsHint",
    defaultMessage:
      "Drag a row by its handle or use the arrows to reorder. An item without a due date uses the request's.",
    description: "Hint above the items",
  },
  itemLabel: {
    id: "practiceRequests.builder.itemLabel",
    defaultMessage: "Item {number}",
    description: "Accessible name of an item's label field",
  },
  itemRequired: {
    id: "practiceRequests.builder.itemRequired",
    defaultMessage: "Required",
    description: "Checkbox of an item",
  },
  itemDue: {
    id: "practiceRequests.builder.itemDue",
    defaultMessage: "Due date of item {number}",
    description: "Accessible name of an item's due date",
  },
  moveUp: {
    id: "practiceRequests.builder.moveUp",
    defaultMessage: "Move “{label}” up",
    description: "Button",
  },
  moveDown: {
    id: "practiceRequests.builder.moveDown",
    defaultMessage: "Move “{label}” down",
    description: "Button",
  },
  remove: {
    id: "practiceRequests.builder.remove",
    defaultMessage: "Remove “{label}”",
    description: "Button",
  },
  dragHandle: {
    id: "practiceRequests.builder.dragHandle",
    defaultMessage: "Drag “{label}” to reorder",
    description: "Accessible name of the drag handle",
  },
  untitled: {
    id: "practiceRequests.builder.untitled",
    defaultMessage: "New item",
    description: "Name of an item without a label yet",
  },
  addItem: {
    id: "practiceRequests.builder.addItem",
    defaultMessage: "Add an item",
    description: "Button",
  },
  noItems: {
    id: "practiceRequests.builder.noItems",
    defaultMessage: "No items yet: pick a template or add an item.",
    description: "Empty item list",
  },
  saveDraft: {
    id: "practiceRequests.builder.saveDraft",
    defaultMessage: "Save draft",
    description: "Button",
  },
  sendToClient: {
    id: "practiceRequests.builder.send",
    defaultMessage: "Send to client",
    description: "Button",
  },
  saved: {
    id: "practiceRequests.builder.saved",
    defaultMessage: "Draft saved.",
    description: "Status after saving",
  },
  noOwner: {
    id: "practiceRequests.builder.noOwner",
    defaultMessage:
      "{organisation} has no owner to answer the request yet. Invite the owner first, then send it.",
    description: "Warning when the client has no owner",
  },
  inviteOwner: {
    id: "practiceRequests.builder.inviteOwner",
    defaultMessage: "Invite the owner",
    description: "Link to the organisation's users",
  },
  moved: {
    id: "practiceRequests.builder.moved",
    defaultMessage: "“{label}” moved to position {position}.",
    description: "Screen-reader announcement after a reorder",
  },
  preview: {
    id: "practiceRequests.builder.preview",
    defaultMessage: "Preview as the client",
    description: "Heading of the preview pane",
  },
  previewWidth: {
    id: "practiceRequests.builder.previewWidth",
    defaultMessage: "Preview width",
    description: "Accessible name of the mobile / desktop switch",
  },
  mobile: {
    id: "practiceRequests.builder.mobile",
    defaultMessage: "Mobile",
    description: "Option",
  },
  desktop: {
    id: "practiceRequests.builder.desktop",
    defaultMessage: "Desktop",
    description: "Option",
  },
  // ---- list and status view (O-03-T10) ----
  intro: {
    id: "practiceRequests.intro",
    defaultMessage:
      "Checklists of documents your clients owe you. Uploads land in the client's Documents, tagged with the tax year and period.",
    description: "Explanation under the list heading",
  },
  newRequest: {
    id: "practiceRequests.newRequest",
    defaultMessage: "New request",
    description: "Button opening the builder",
  },
  filterStatus: {
    id: "practiceRequests.filter.status",
    defaultMessage: "Status",
    description: "Label of the status filter",
  },
  filterAll: {
    id: "practiceRequests.filter.all",
    defaultMessage: "Every status",
    description: "Status filter option",
  },
  filterOutstanding: {
    id: "practiceRequests.filter.outstanding",
    defaultMessage: "Outstanding (sent, not complete)",
    description: "Status filter option: the dashboard tile's list",
  },
  filterMine: {
    id: "practiceRequests.filter.mine",
    defaultMessage: "My clients only",
    description: "Checkbox: only the organisations the user is assigned to",
  },
  listCount: {
    id: "practiceRequests.listCount",
    defaultMessage: "{count, plural, =0 {No requests} one {# request} other {# requests}}",
    description: "Number of requests listed",
  },
  empty: {
    id: "practiceRequests.empty",
    defaultMessage: "No document requests here yet.",
    description: "Empty list",
  },
  colNumber: { id: "practiceRequests.col.number", defaultMessage: "Number", description: "Column" },
  colTitle: { id: "practiceRequests.col.title", defaultMessage: "Request", description: "Column" },
  colClient: { id: "practiceRequests.col.client", defaultMessage: "Client", description: "Column" },
  colStatus: { id: "practiceRequests.col.status", defaultMessage: "Status", description: "Column" },
  colProgress: {
    id: "practiceRequests.col.progress",
    defaultMessage: "Completion",
    description: "Column",
  },
  colDue: { id: "practiceRequests.col.due", defaultMessage: "Due", description: "Column" },
  percent: {
    id: "practiceRequests.percent",
    defaultMessage: "{percent} %",
    description: "A completion percentage",
  },
  completion: {
    id: "practiceRequests.completion",
    defaultMessage: "{percent} % · {done} of {total} required items accepted or not applicable",
    description: "Text of the request's completion bar",
  },
  headerMeta: {
    id: "practiceRequests.headerMeta",
    defaultMessage: "{number} · {organisation}",
    description: "Under the request title",
  },
  taxYearValue: {
    id: "practiceRequests.taxYearValue",
    defaultMessage: "Tax year {year}",
    description: "Request detail",
  },
  periodValue: {
    id: "practiceRequests.periodValue",
    defaultMessage: "Period {period}",
    description: "Request detail",
  },
  dueValue: {
    id: "practiceRequests.dueValue",
    defaultMessage: "Due {date}",
    description: "Request detail",
  },
  sentBy: {
    id: "practiceRequests.sentBy",
    defaultMessage: "Sent {date} by {name}",
    description: "Request detail",
  },
  cancelledBecause: {
    id: "practiceRequests.cancelledBecause",
    defaultMessage: "Cancelled: {reason}",
    description: "Request detail",
  },
  send: { id: "practiceRequests.send", defaultMessage: "Send to client", description: "Button" },
  cancel: {
    id: "practiceRequests.cancel",
    defaultMessage: "Cancel request…",
    description: "Button",
  },
  cancelTitle: {
    id: "practiceRequests.cancelTitle",
    defaultMessage: "Cancel {number}",
    description: "Dialog title",
  },
  cancelReason: {
    id: "practiceRequests.cancelReason",
    defaultMessage: "Why is it cancelled? (required)",
    description: "Label",
  },
  cancelConfirm: {
    id: "practiceRequests.cancelConfirm",
    defaultMessage: "Cancel the request",
    description: "Button",
  },
  keep: { id: "practiceRequests.keep", defaultMessage: "Keep it", description: "Button" },
  close: { id: "practiceRequests.close", defaultMessage: "Close", description: "Dialog close" },
  colItem: { id: "practiceRequests.col.item", defaultMessage: "Item", description: "Column" },
  colFile: {
    id: "practiceRequests.col.file",
    defaultMessage: "Latest file or note",
    description: "Column",
  },
  colReview: { id: "practiceRequests.col.review", defaultMessage: "Review", description: "Column" },
  fileLine: {
    id: "practiceRequests.fileLine",
    defaultMessage: "{name} · version {version} · {who}",
    description: "The item's latest file",
  },
  scanning: {
    id: "practiceRequests.scanning",
    defaultMessage: "Checking for viruses…",
    description: "The latest file is still being scanned",
  },
  quarantined: {
    id: "practiceRequests.quarantined",
    defaultMessage: "Quarantined: a virus was found",
    description: "The latest file is infected",
  },
  olderVersions: {
    id: "practiceRequests.olderVersions",
    defaultMessage: "{count, plural, one {# earlier version kept} other {# earlier versions kept}}",
    description: "History of replaced files",
  },
  openDocuments: {
    id: "practiceRequests.openDocuments",
    defaultMessage: "Open in the client's Documents",
    description: "Link to the organisation's documents",
  },
  naNote: {
    id: "practiceRequests.naNote",
    defaultMessage: "Not applicable: {reason}",
    description: "The item's N/A reason",
  },
  rejectNote: {
    id: "practiceRequests.rejectNote",
    defaultMessage: "Asked to fix: {comment}",
    description: "The reviewer's comment on a rejected item",
  },
  nothingYet: {
    id: "practiceRequests.nothingYet",
    defaultMessage: "Nothing uploaded yet",
    description: "Item without a file",
  },
  accept: { id: "practiceRequests.accept", defaultMessage: "Accept", description: "Review button" },
  acceptLabel: {
    id: "practiceRequests.acceptLabel",
    defaultMessage: "Accept “{label}”",
    description: "Accessible name of Accept",
  },
  reject: {
    id: "practiceRequests.reject",
    defaultMessage: "Reject…",
    description: "Review button",
  },
  rejectLabel: {
    id: "practiceRequests.rejectLabel",
    defaultMessage: "Reject “{label}”",
    description: "Accessible name of Reject and the dialog title",
  },
  markNa: { id: "practiceRequests.markNa", defaultMessage: "N/A…", description: "Review button" },
  markNaLabel: {
    id: "practiceRequests.markNaLabel",
    defaultMessage: "Mark “{label}” not applicable",
    description: "Accessible name of N/A and the dialog title",
  },
  reopen: {
    id: "practiceRequests.reopen",
    defaultMessage: "Ask again",
    description: "Review button",
  },
  reopenLabel: {
    id: "practiceRequests.reopenLabel",
    defaultMessage: "Ask for “{label}” again",
    description: "Accessible name of Ask again",
  },
  rejectComment: {
    id: "practiceRequests.rejectComment",
    defaultMessage: "Comment for the client (required)",
    description: "Label in the reject dialog",
  },
  naReason: {
    id: "practiceRequests.naReason",
    defaultMessage: "Why doesn't it apply? (required)",
    description: "Label in the N/A dialog",
  },
  confirmReject: {
    id: "practiceRequests.confirmReject",
    defaultMessage: "Reject",
    description: "Button",
  },
  confirmNa: {
    id: "practiceRequests.confirmNa",
    defaultMessage: "Mark not applicable",
    description: "Button",
  },
  reviewed: {
    id: "practiceRequests.reviewed",
    defaultMessage: "“{label}”: {status}. Completion {percent} %.",
    description: "Screen-reader announcement after a review",
  },
  reviewRule: {
    id: "practiceRequests.reviewRule",
    defaultMessage:
      "Only practice staff accept files, never the person who uploaded them, and only after the virus check. The request closes when every required item is accepted or not applicable.",
    description: "Rule under the items",
  },
  // ---- shared: statuses and the checklist ----
  status_draft: {
    id: "practiceRequests.status.draft",
    defaultMessage: "Draft",
    description: "Status",
  },
  status_sent: {
    id: "practiceRequests.status.sent",
    defaultMessage: "Sent",
    description: "Status",
  },
  status_completed: {
    id: "practiceRequests.status.completed",
    defaultMessage: "Completed",
    description: "Status",
  },
  status_cancelled: {
    id: "practiceRequests.status.cancelled",
    defaultMessage: "Cancelled",
    description: "Status",
  },
  item_pending: {
    id: "practiceRequests.item.pending",
    defaultMessage: "Pending",
    description: "Item status",
  },
  item_uploaded: {
    id: "practiceRequests.item.uploaded",
    defaultMessage: "Uploaded",
    description: "Item status",
  },
  item_accepted: {
    id: "practiceRequests.item.accepted",
    defaultMessage: "Accepted",
    description: "Item status",
  },
  item_rejected: {
    id: "practiceRequests.item.rejected",
    defaultMessage: "Needs a new file",
    description: "Item status: the accountant rejected the file",
  },
  item_na: {
    id: "practiceRequests.item.na",
    defaultMessage: "Not applicable",
    description: "Item status",
  },
  required: {
    id: "practiceRequests.required",
    defaultMessage: "Required",
    description: "Item tag",
  },
  optional: {
    id: "practiceRequests.optional",
    defaultMessage: "Optional",
    description: "Item tag",
  },
  itemMetaDue: {
    id: "practiceRequests.itemMetaDue",
    defaultMessage: "{kind} · due {date}",
    description: "Under an item: Required / Optional and its due date",
  },
  requestDue: {
    id: "practiceRequests.requestDue",
    defaultMessage: "{practice} · due {date}",
    description: "Under the checklist title",
  },
  requestNoDue: {
    id: "practiceRequests.requestNoDue",
    defaultMessage: "{practice}",
    description: "Under the checklist title, no due date",
  },
  progress: {
    id: "practiceRequests.progress",
    defaultMessage: "{done} of {total} done",
    description: "Progress of a checklist",
  },
  progressLabel: {
    id: "practiceRequests.progressLabel",
    defaultMessage: "Completion",
    description: "Accessible name of the progress bar",
  },
  dropZone: {
    id: "practiceRequests.dropZone",
    defaultMessage: "Drop a file here, browse or take a photo",
    description: "Upload area of an item",
  },
});

export type MessageKey = keyof typeof m;
