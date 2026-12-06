import { defineMessages } from "@/i18n";

/** Self-service claims and time (M-06-T10, wireframe m06-501 frames 2–3). */
export const scm = defineMessages({
  title: { id: "selfService.claims.title", defaultMessage: "Claims", description: "Heading" },
  snap: {
    id: "selfService.claims.snap",
    defaultMessage: "Snap a receipt",
    description: "Primary button: new expense claim, the camera opens on phones",
  },
  intro: {
    id: "selfService.claims.intro",
    defaultMessage: "Add receipts or trips; we work out the tax and the CRA mileage rate.",
    description: "Under the primary button",
  },
  empty: {
    id: "selfService.claims.empty",
    defaultMessage: "No expense claims yet. Snap a receipt to start one.",
    description: "Empty list",
  },
  status: {
    id: "selfService.claims.status",
    defaultMessage:
      "{status, select, draft {Draft} submitted {Submitted} approved {Approved} rejected {Rejected} paid {Paid} other {{status}}}",
    description: "Expense claim status chip (with an icon, never colour alone)",
  },
  numbered: {
    id: "selfService.claims.numbered",
    defaultMessage: "{number} · {title}",
    description: "A claim's number and title",
  },
  edit: {
    id: "selfService.claims.edit",
    defaultMessage: "Edit",
    description: "Link on a draft or rejected claim",
  },
  failed: {
    id: "selfService.claims.failed",
    defaultMessage: "Your claims couldn't be loaded.",
    description: "Error state",
  },
  timeIntro: {
    id: "selfService.time.intro",
    defaultMessage: "Type hours as 7.5, 7:30 or 7h30. Approved hours go to your next pay run.",
    description: "Under the heading",
  },
});
