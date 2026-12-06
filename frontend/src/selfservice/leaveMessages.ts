import { defineMessages } from "@/i18n";

/** Self-service leave (M-06-T09, wireframe m06-501 frame 1). */
export const slm = defineMessages({
  title: { id: "selfService.leave.title", defaultMessage: "Time off", description: "Heading" },
  balances: {
    id: "selfService.leave.balances",
    defaultMessage: "Your balances",
    description: "Accessible name of the balance cards",
  },
  available: {
    id: "selfService.leave.available",
    defaultMessage: "{days, plural, one {# day available} other {# days available}}",
    description: "Big number on a balance card",
  },
  balanceLine: {
    id: "selfService.leave.balanceLine",
    defaultMessage: "{balance} balance · {pending} pending approval",
    description: "Under the available days: the ledger balance and days waiting for approval",
  },
  noPolicy: {
    id: "selfService.leave.noPolicy",
    defaultMessage: "No leave policy applies to you yet. Ask HR if that seems wrong.",
    description: "Empty state of the balances",
  },
  request: {
    id: "selfService.leave.request",
    defaultMessage: "Request time off",
    description: "Primary button: opens the leave request modal for yourself",
  },
  requests: {
    id: "selfService.leave.requests",
    defaultMessage: "Your requests",
    description: "Heading of the list of the person's leave requests",
  },
  noRequests: {
    id: "selfService.leave.noRequests",
    defaultMessage: "You haven't asked for time off yet.",
    description: "Empty list of requests",
  },
  dates: {
    id: "selfService.leave.dates",
    defaultMessage: "{start} – {end}",
    description: "Date range of a request",
  },
  kind: {
    id: "selfService.leave.kind",
    defaultMessage: "{policy} · {days}",
    description: "Under a request's dates: the leave type and the number of days",
  },
  cancel: {
    id: "selfService.leave.cancel",
    defaultMessage: "Cancel request",
    description: "Button on a submitted or approved request",
  },
  cancelled: {
    id: "selfService.leave.cancelled",
    defaultMessage: "Your request for {dates} was cancelled.",
    description: "Announcement after cancelling",
  },
  filed: {
    id: "selfService.leave.filed",
    defaultMessage: "Your request was sent for approval.",
    description: "Announcement after filing a request",
  },
  reason: {
    id: "selfService.leave.reason",
    defaultMessage: "Reason: {reason}",
    description: "The approver's reason under a rejected request",
  },
  failed: {
    id: "selfService.leave.failed",
    defaultMessage: "Your time off couldn't be loaded.",
    description: "Error state",
  },
});
