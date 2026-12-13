import { defineMessages } from "@/i18n";

/** Report a problem dialog and My requests (T-05H-T06). */
export const m = defineMessages({
  open: {
    id: "support.report.open",
    defaultMessage: "Report a problem",
    description: "Help panel action and dialog title: report a problem to Numo9 support",
  },
  close: {
    id: "support.report.close",
    defaultMessage: "Close",
    description: "Close the Report a problem dialog",
  },
  intro: {
    id: "support.report.intro",
    defaultMessage:
      "Tell us what happened. We add the page, your organisation and the technical details for you. Your work on this page stays as it is.",
    description: "Under the Report a problem title",
  },
  impactLegend: {
    id: "support.report.impactLegend",
    defaultMessage: "How much does it affect you?",
    description: "Legend of the impact choice",
  },
  cant_work: {
    id: "support.report.impact.cantWork",
    defaultMessage: "I can't work",
    description: "Impact choice: blocked",
  },
  cant_workHint: {
    id: "support.report.impact.cantWorkHint",
    defaultMessage: "Something stops me from finishing my work, and there is no other way.",
    description: "Hint of the impact choice “I can't work”",
  },
  wrong: {
    id: "support.report.impact.wrong",
    defaultMessage: "Something is wrong",
    description: "Impact choice: defect with a workaround",
  },
  wrongHint: {
    id: "support.report.impact.wrongHint",
    defaultMessage: "A figure, a screen or an email isn't right, but I can keep working.",
    description: "Hint of the impact choice “Something is wrong”",
  },
  question: {
    id: "support.report.impact.question",
    defaultMessage: "Question or suggestion",
    description: "Impact choice: question",
  },
  questionHint: {
    id: "support.report.impact.questionHint",
    defaultMessage: "I need help with something, or I have an idea.",
    description: "Hint of the impact choice “Question or suggestion”",
  },
  titleLabel: {
    id: "support.report.titleLabel",
    defaultMessage: "Summary",
    description: "Label of the one-line summary field",
  },
  titleHint: {
    id: "support.report.titleHint",
    defaultMessage: "For example: The invoice total doesn't match the lines",
    description: "Hint under the summary field",
  },
  descriptionLabel: {
    id: "support.report.descriptionLabel",
    defaultMessage: "What happened? (optional)",
    description: "Label of the description field",
  },
  descriptionHint: {
    id: "support.report.descriptionHint",
    defaultMessage:
      "What you did, what you expected and what you saw. Don't include SINs, bank or card numbers — we remove them anyway.",
    description: "Hint under the description field",
  },
  screenshotLabel: {
    id: "support.report.screenshotLabel",
    defaultMessage: "Attach a screenshot (optional, PNG or JPEG, up to 5 MB)",
    description: "Label of the screenshot file input",
  },
  contextSummary: {
    id: "support.report.contextSummary",
    defaultMessage: "Details we add for you",
    description: "Disclosure that shows the automatic context sent with the request",
  },
  contextPage: {
    id: "support.report.context.page",
    defaultMessage: "Page",
    description: "Automatic context row: the current page address",
  },
  contextOrg: {
    id: "support.report.context.org",
    defaultMessage: "Organisation",
    description: "Automatic context row: the current organisation",
  },
  contextVersion: {
    id: "support.report.context.version",
    defaultMessage: "App version",
    description: "Automatic context row",
  },
  contextError: {
    id: "support.report.context.error",
    defaultMessage: "Last error reference",
    description: "Automatic context row: support reference of the last failed request",
  },
  none: {
    id: "support.report.context.none",
    defaultMessage: "None",
    description: "Automatic context value when there is nothing to send",
  },
  send: {
    id: "support.report.send",
    defaultMessage: "Send",
    description: "Submit the problem report",
  },
  cancel: {
    id: "support.report.cancel",
    defaultMessage: "Cancel",
    description: "Close the dialog without sending (the draft is kept)",
  },
  titleRequired: {
    id: "support.report.titleRequired",
    defaultMessage: "Write a short summary of the problem.",
    description: "Validation: summary is empty",
  },
  impactRequired: {
    id: "support.report.impactRequired",
    defaultMessage: "Choose how much it affects you.",
    description: "Validation: no impact chosen",
  },
  sent: {
    id: "support.report.sent",
    defaultMessage: "We've received your request #{number}.",
    description: "Confirmation after sending; number = the request number",
  },
  respondBy: {
    id: "support.report.respondBy",
    defaultMessage: "A member of our team will respond by {deadline} ET.",
    description: "Confirmation: acknowledgement deadline from the SLA clock, Eastern Time",
  },
  respondWithin: {
    id: "support.report.respondWithin",
    defaultMessage: "A member of our team will respond within one business day.",
    description: "Confirmation when no deadline is known",
  },
  trackIt: {
    id: "support.report.trackIt",
    defaultMessage: "Follow it in My requests",
    description: "Link from the confirmation to My requests",
  },
  done: {
    id: "support.report.done",
    defaultMessage: "Done",
    description: "Close the dialog after sending",
  },
  offline: {
    id: "support.report.offline",
    defaultMessage:
      "You seem to be offline. Your request is saved on this device and will be sent as soon as you're back online.",
    description: "The request couldn't be sent (no connection); it is queued",
  },
  failed: {
    id: "support.report.failed",
    defaultMessage:
      "We couldn't send your request. Your text is kept — try again in a moment. Reference: {reference}",
    description: "Sending failed with a server error",
  },
  queuedSent: {
    id: "support.report.queuedSent",
    defaultMessage: "Your saved request was sent: #{number}.",
    description: "Announcement when a request queued offline has been sent",
  },
  // My requests
  requestsTitle: {
    id: "support.requests.title",
    defaultMessage: "My requests",
    description: "Heading of the My requests page and Help panel link",
  },
  requestsIntro: {
    id: "support.requests.intro",
    defaultMessage:
      "Problems and questions you sent to Numo9 support, newest first, with where each one stands.",
    description: "Under the My requests heading",
  },
  requestsCrumb: {
    id: "support.requests.crumb",
    defaultMessage: "Help · My requests",
    description: "Breadcrumb of the My requests page",
  },
  requestsEmpty: {
    id: "support.requests.empty",
    defaultMessage: "You haven't sent any request yet.",
    description: "My requests is empty",
  },
  requestsLoading: {
    id: "support.requests.loading",
    defaultMessage: "Loading your requests…",
    description: "While My requests loads",
  },
  requestsFailed: {
    id: "support.requests.failed",
    defaultMessage: "Your requests couldn't be loaded. Try again.",
    description: "My requests failed to load",
  },
  retry: {
    id: "support.requests.retry",
    defaultMessage: "Try again",
    description: "Reload My requests",
  },
  refresh: {
    id: "support.requests.refresh",
    defaultMessage: "Refresh",
    description: "Reload My requests to see status changes",
  },
  meta: {
    id: "support.requests.meta",
    defaultMessage: "Request #{number} · Sent {date}",
    description: "Under a request's title in My requests: its number and when it was sent",
  },
  timeline: {
    id: "support.requests.timeline",
    defaultMessage: "Progress of request #{number}",
    description: "Accessible name of a request's status timeline",
  },
  received: {
    id: "support.status.received",
    defaultMessage: "Received",
    description: "Request status",
  },
  acknowledged: {
    id: "support.status.acknowledged",
    defaultMessage: "Acknowledged",
    description: "Request status: the team has seen it",
  },
  in_progress: {
    id: "support.status.inProgress",
    defaultMessage: "In progress",
    description: "Request status",
  },
  fix_released: {
    id: "support.status.fixReleased",
    defaultMessage: "Fix released",
    description: "Request status: a fix is live, waiting for the reporter's confirmation",
  },
  closed: {
    id: "support.status.closed",
    defaultMessage: "Closed",
    description: "Request status",
  },
  stepDone: {
    id: "support.status.stepDone",
    defaultMessage: "{step} (done)",
    description: "Screen-reader text of a completed timeline step",
  },
  stepCurrent: {
    id: "support.status.stepCurrent",
    defaultMessage: "{step} (current)",
    description: "Screen-reader text of the current timeline step",
  },
});
