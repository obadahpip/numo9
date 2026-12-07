import { defineMessages } from "@/i18n";

/** Practice engagements (O-02-T12…T17): board, list, detail, cancel flow. */
export const m = defineMessages({
  title: {
    id: "practiceEngagements.title",
    defaultMessage: "Engagements",
    description: "Heading of the practice's engagements",
  },
  breadcrumb: {
    id: "practiceEngagements.breadcrumb",
    defaultMessage: "Engagements",
    description: "Breadcrumb",
  },
  intro: {
    id: "practiceEngagements.intro",
    defaultMessage:
      "Your work for each client, from proposal to invoice. Only the moves the engagement allows are offered.",
    description: "Explanation under the heading",
  },
  board: { id: "practiceEngagements.view.board", defaultMessage: "Board", description: "View" },
  list: { id: "practiceEngagements.view.list", defaultMessage: "List", description: "View" },
  views: {
    id: "practiceEngagements.view.label",
    defaultMessage: "View",
    description: "Accessible name of the board / list switch",
  },
  status_proposed: {
    id: "practiceEngagements.status.proposed",
    defaultMessage: "Proposed",
    description: "Status",
  },
  status_awaiting_signature: {
    id: "practiceEngagements.status.awaitingSignature",
    defaultMessage: "Awaiting signature",
    description: "Status",
  },
  status_engaged: {
    id: "practiceEngagements.status.engaged",
    defaultMessage: "Engaged",
    description: "Status",
  },
  status_in_progress: {
    id: "practiceEngagements.status.inProgress",
    defaultMessage: "In progress",
    description: "Status",
  },
  status_in_review: {
    id: "practiceEngagements.status.inReview",
    defaultMessage: "In review",
    description: "Status",
  },
  status_completed: {
    id: "practiceEngagements.status.completed",
    defaultMessage: "Completed",
    description: "Status",
  },
  status_billed: {
    id: "practiceEngagements.status.billed",
    defaultMessage: "Billed",
    description: "Status",
  },
  status_cancelled: {
    id: "practiceEngagements.status.cancelled",
    defaultMessage: "Cancelled",
    description: "Status",
  },
  column: {
    id: "practiceEngagements.board.column",
    defaultMessage: "{status}, {count, plural, one {# engagement} other {# engagements}}",
    description: "Accessible name of a board column",
  },
  card: {
    id: "practiceEngagements.board.card",
    defaultMessage: "{number} · {organisation} · {status}",
    description: "Accessible name of a board card",
  },
  due: {
    id: "practiceEngagements.due",
    defaultMessage: "Due {date}",
    description: "Due date on a card",
  },
  notAllowed: {
    id: "practiceEngagements.board.notAllowed",
    defaultMessage: "Not allowed from {status}",
    description: "Shown on a column a dragged card can't go to",
  },
  moved: {
    id: "practiceEngagements.moved",
    defaultMessage: "{number} moved to {status}.",
    description: "Announcement after a move",
  },
  keyboard: {
    id: "practiceEngagements.keyboard",
    defaultMessage:
      "Keyboard: j / k move between cards · → advance to the next allowed status · Enter open · g e engagements",
    description: "Keyboard hint under the board",
  },
  reasonTitle: {
    id: "practiceEngagements.reason.title",
    defaultMessage: "Move {number} to {status}",
    description: "Dialog asking for the reason of a move",
  },
  reasonLabel: {
    id: "practiceEngagements.reason.label",
    defaultMessage: "Reason (kept in the activity)",
    description: "Field",
  },
  reasonConfirm: {
    id: "practiceEngagements.reason.confirm",
    defaultMessage: "Move",
    description: "Button",
  },
  cancel: { id: "practiceEngagements.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "practiceEngagements.close", defaultMessage: "Close", description: "Button" },
  loading: {
    id: "practiceEngagements.loading",
    defaultMessage: "Loading engagements…",
    description: "Loading",
  },
  loadFailed: {
    id: "practiceEngagements.loadFailed",
    defaultMessage: "We couldn't load the engagements.",
    description: "Error",
  },
  retry: { id: "practiceEngagements.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "practiceEngagements.empty",
    defaultMessage: "No engagements yet. Create one from a client and a service.",
    description: "Empty board",
  },
  failed: {
    id: "practiceEngagements.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "A change failed without a reason from the server",
  },
  filters: {
    id: "practiceEngagements.filters",
    defaultMessage: "Filters",
    description: "Accessible name of the filter bar",
  },
  search: {
    id: "practiceEngagements.filter.search",
    defaultMessage: "Search number, title, client",
    description: "Search box",
  },
  filterOrganisation: {
    id: "practiceEngagements.filter.organisation",
    defaultMessage: "Client",
    description: "Filter",
  },
  filterStatus: {
    id: "practiceEngagements.filter.status",
    defaultMessage: "Status",
    description: "Filter (several can be chosen)",
  },
  filterDue: {
    id: "practiceEngagements.filter.due",
    defaultMessage: "Due on or before",
    description: "Filter",
  },
  filterMine: {
    id: "practiceEngagements.filter.mine",
    defaultMessage: "Only mine",
    description: "Filter: engagements I own",
  },
  allClients: {
    id: "practiceEngagements.filter.allClients",
    defaultMessage: "All clients",
    description: "Filter option",
  },
  savedView: {
    id: "practiceEngagements.savedView.label",
    defaultMessage: "Saved view",
    description: "Select of the person's saved views",
  },
  noView: {
    id: "practiceEngagements.savedView.none",
    defaultMessage: "No saved view",
    description: "Option",
  },
  saveView: {
    id: "practiceEngagements.savedView.save",
    defaultMessage: "Save view",
    description: "Button",
  },
  viewName: {
    id: "practiceEngagements.savedView.name",
    defaultMessage: "Name of the view",
    description: "Field",
  },
  viewSaved: {
    id: "practiceEngagements.savedView.saved",
    defaultMessage: "View {name} saved.",
    description: "Announcement",
  },
  colNumber: {
    id: "practiceEngagements.col.number",
    defaultMessage: "Engagement",
    description: "Column",
  },
  colClient: {
    id: "practiceEngagements.col.client",
    defaultMessage: "Client",
    description: "Column",
  },
  colServices: {
    id: "practiceEngagements.col.services",
    defaultMessage: "Services",
    description: "Column",
  },
  colStatus: {
    id: "practiceEngagements.col.status",
    defaultMessage: "Status",
    description: "Column",
  },
  colOwner: { id: "practiceEngagements.col.owner", defaultMessage: "Owner", description: "Column" },
  colDue: { id: "practiceEngagements.col.due", defaultMessage: "Due", description: "Column" },
  colAmount: {
    id: "practiceEngagements.col.amount",
    defaultMessage: "Amount",
    description: "Column",
  },
  colBilled: {
    id: "practiceEngagements.col.billed",
    defaultMessage: "Invoice",
    description: "Column",
  },
  noMatch: {
    id: "practiceEngagements.noMatch",
    defaultMessage: "No engagement matches these filters.",
    description: "Filtered list is empty",
  },
  tabsLabel: {
    id: "practiceEngagements.tabs",
    defaultMessage: "Engagement",
    description: "Accessible name of the tabs",
  },
  tabOverview: {
    id: "practiceEngagements.tab.overview",
    defaultMessage: "Overview",
    description: "Tab",
  },
  tabLetter: {
    id: "practiceEngagements.tab.letter",
    defaultMessage: "Letter & signature",
    description: "Tab",
  },
  tabTasks: { id: "practiceEngagements.tab.tasks", defaultMessage: "Tasks", description: "Tab" },
  tabRequests: {
    id: "practiceEngagements.tab.requests",
    defaultMessage: "Requests",
    description: "Tab",
  },
  tabBilling: {
    id: "practiceEngagements.tab.billing",
    defaultMessage: "Billing",
    description: "Tab",
  },
  tabActivity: {
    id: "practiceEngagements.tab.activity",
    defaultMessage: "Activity",
    description: "Tab",
  },
  client: {
    id: "practiceEngagements.detail.client",
    defaultMessage: "Client",
    description: "Label",
  },
  owner: { id: "practiceEngagements.detail.owner", defaultMessage: "Owner", description: "Label" },
  period: {
    id: "practiceEngagements.detail.period",
    defaultMessage: "Period",
    description: "Label",
  },
  dueLabel: { id: "practiceEngagements.detail.due", defaultMessage: "Due", description: "Label" },
  lineRow: {
    id: "practiceEngagements.detail.line",
    defaultMessage: "{quantity} × {price}",
    description: "An engagement line: quantity × unit price",
  },
  override: {
    id: "practiceEngagements.detail.override",
    defaultMessage: "Catalogue price {price} — {reason}",
    description: "A line billed at another price than the catalogue's, with the reason",
  },
  total: {
    id: "practiceEngagements.detail.total",
    defaultMessage: "Total {amount}",
    description: "Lines total",
  },
  sendForSignature: {
    id: "practiceEngagements.send",
    defaultMessage: "Send for signature",
    description: "Button",
  },
  reissue: {
    id: "practiceEngagements.reissue",
    defaultMessage: "Re-issue a new version",
    description: "Button",
  },
  noLetter: {
    id: "practiceEngagements.letter.none",
    defaultMessage: "No letter sent yet.",
    description: "Letter tab",
  },
  letterVersion: {
    id: "practiceEngagements.letter.version",
    defaultMessage: "Version {version} · {status}",
    description: "A letter version and its status",
  },
  fingerprint: {
    id: "practiceEngagements.letter.fingerprint",
    defaultMessage: "SHA-256 {hash}",
    description: "The letter's fingerprint",
  },
  signedBy: {
    id: "practiceEngagements.letter.signedBy",
    defaultMessage: "Signed by {name} <{email}> on {date} · IP {ip} · {browser}",
    description: "Signature evidence",
  },
  tasksIntro: {
    id: "practiceEngagements.tasks.intro",
    defaultMessage: "Queued for the task board when the engagement is engaged.",
    description: "Tasks tab explanation (the task board arrives later)",
  },
  requestsIntro: {
    id: "practiceEngagements.requests.intro",
    defaultMessage: "Documents the client provides; sent as a document request.",
    description: "Requests tab explanation",
  },
  noItems: {
    id: "practiceEngagements.items.none",
    defaultMessage: "Nothing here.",
    description: "Empty tab",
  },
  dueOn: {
    id: "practiceEngagements.items.due",
    defaultMessage: "due {date}",
    description: "Item due date",
  },
  bill: { id: "practiceEngagements.bill", defaultMessage: "Bill", description: "Button" },
  invoiceLink: {
    id: "practiceEngagements.billing.invoice",
    defaultMessage: "Invoice {number} in the practice's books",
    description: "Billing tab",
  },
  invoiceDraft: {
    id: "practiceEngagements.billing.draft",
    defaultMessage: "draft",
    description: "An invoice without a number yet",
  },
  notBilled: {
    id: "practiceEngagements.billing.notBilled",
    defaultMessage: "Billed once the engagement is completed.",
    description: "Billing tab",
  },
  activityRow: {
    id: "practiceEngagements.activity.row",
    defaultMessage: "{from} → {to}",
    description: "A status change",
  },
  created: {
    id: "practiceEngagements.activity.created",
    defaultMessage: "Created",
    description: "First activity row",
  },
  nextMove: {
    id: "practiceEngagements.next",
    defaultMessage: "Move to {status}",
    description: "Header button with the next allowed status",
  },
  heading: {
    id: "practiceEngagements.detail.heading",
    defaultMessage: "{number} · {title}",
    description: "Engagement page heading",
  },
  periodRange: {
    id: "practiceEngagements.detail.periodRange",
    defaultMessage: "{start} – {end}",
    description: "A period",
  },
  activityMeta: {
    id: "practiceEngagements.activity.meta",
    defaultMessage: "{at} · {by}",
    description: "When and who of an activity row",
  },
  cancelButton: {
    id: "practiceEngagements.cancelFlow.button",
    defaultMessage: "Cancel engagement…",
    description: "Button",
  },
  cancelTitle: {
    id: "practiceEngagements.cancelFlow.title",
    defaultMessage: "Cancel {number}?",
    description: "Dialog title",
  },
  cancelReason: {
    id: "practiceEngagements.cancelFlow.reason",
    defaultMessage: "Why is it cancelled?",
    description: "Field (required)",
  },
  cancelBilled: {
    id: "practiceEngagements.cancelFlow.billed",
    defaultMessage:
      "This engagement was billed on invoice {number}. Decide what happens to that invoice:",
    description: "Credit-note decision in the cancel dialog",
  },
  creditIssue: {
    id: "practiceEngagements.cancelFlow.issue",
    defaultMessage: "I'll issue a credit note for it",
    description: "Option",
  },
  creditKeep: {
    id: "practiceEngagements.cancelFlow.keep",
    defaultMessage: "Keep the invoice (the work done is still owed)",
    description: "Option",
  },
  openInvoice: {
    id: "practiceEngagements.cancelFlow.openInvoice",
    defaultMessage: "Open the invoice to issue the credit note",
    description: "Link to the invoice in the practice's books (D-06 credit note)",
  },
  cancelConfirm: {
    id: "practiceEngagements.cancelFlow.confirm",
    defaultMessage: "Cancel engagement",
    description: "Button",
  },
  keepEngagement: {
    id: "practiceEngagements.cancelFlow.keepEngagement",
    defaultMessage: "Keep it",
    description: "Button",
  },
});
