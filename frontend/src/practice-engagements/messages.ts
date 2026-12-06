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
});
