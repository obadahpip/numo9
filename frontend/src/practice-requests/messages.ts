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
    defaultMessage: "Requests",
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
  dueOn: {
    id: "practiceRequests.dueOn",
    defaultMessage: "due {date}",
    description: "Item due date",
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
