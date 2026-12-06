import { defineMessages } from "@/i18n";

/** First-login tour (M-06-T11, wireframe m06-502 frame 3). */
export const stm = defineMessages({
  step: {
    id: "selfService.tour.step",
    defaultMessage: "Step {current} of {total}",
    description: "Tour progress, announced politely",
  },
  welcomeTitle: {
    id: "selfService.tour.welcomeTitle",
    defaultMessage: "Welcome to {organisation}",
    description: "Tour step 1 title",
  },
  welcomeBody: {
    id: "selfService.tour.welcomeBody",
    defaultMessage:
      "See your pay, request time off, submit expense claims and keep your details up to date — from your phone or your computer.",
    description: "Tour step 1",
  },
  payTitle: {
    id: "selfService.tour.payTitle",
    defaultMessage: "Your pay",
    description: "Tour step 2 title",
  },
  payBody: {
    id: "selfService.tour.payBody",
    defaultMessage:
      "Latest pay shows your take-home pay — what reaches your bank account after deductions — and the day you were paid. Your tax slips are under Documents.",
    description: "Tour step 2",
  },
  leaveTitle: {
    id: "selfService.tour.leaveTitle",
    defaultMessage: "Time off",
    description: "Tour step 3 title",
  },
  leaveBody: {
    id: "selfService.tour.leaveBody",
    defaultMessage:
      "See how many vacation days you have and ask for time off. Your manager or HR approves it, and you're told either way.",
    description: "Tour step 3",
  },
  claimsTitle: {
    id: "selfService.tour.claimsTitle",
    defaultMessage: "Claims, time and your details",
    description: "Tour step 4 title",
  },
  claimsBody: {
    id: "selfService.tour.claimsBody",
    defaultMessage:
      "Snap a receipt to claim an expense, log your hours, and keep your address and emergency contact up to date in Profile.",
    description: "Tour step 4",
  },
  skip: { id: "selfService.tour.skip", defaultMessage: "Skip tour", description: "Button" },
  back: { id: "selfService.tour.back", defaultMessage: "Back", description: "Button" },
  next: { id: "selfService.tour.next", defaultMessage: "Next", description: "Button" },
  done: { id: "selfService.tour.done", defaultMessage: "Done", description: "Button: last step" },
  close: {
    id: "selfService.tour.close",
    defaultMessage: "Close the tour",
    description: "Accessible name of the × button",
  },
});

/** Self-service access panel on the worker profile, for HR (M-06-T11). */
export const sam = defineMessages({
  title: {
    id: "selfService.access.title",
    defaultMessage: "Self-service",
    description: "Section title on the employee profile (Overview)",
  },
  none: {
    id: "selfService.access.none",
    defaultMessage:
      "{name} doesn't use self-service yet. Invite them to see their pay stubs, vacation, claims and time.",
    description: "State: no link, no invitation",
  },
  invited: {
    id: "selfService.access.invited",
    defaultMessage:
      "Invitation {status, select, pending {sent to {email} — waiting for them to accept} expired {to {email} expired} revoked {to {email} withdrawn} other {to {email}: {status}}}.",
    description: "State: invited",
  },
  linked: {
    id: "selfService.access.linked",
    defaultMessage: "Signs in as {email}.",
    description: "State: linked to a sign-in",
  },
  tourDone: {
    id: "selfService.access.tourDone",
    defaultMessage:
      "{done, select, yes {First-login tour done.} other {Hasn't finished the first-login tour.}}",
    description: "Under the linked state",
  },
  invite: {
    id: "selfService.access.invite",
    defaultMessage: "Invite to self-service",
    description: "Button",
  },
  resend: {
    id: "selfService.access.resend",
    defaultMessage: "Send a new invitation",
    description: "Button when an invitation exists",
  },
  unlink: {
    id: "selfService.access.unlink",
    defaultMessage: "Remove access",
    description: "Button: remove the link between the sign-in and the employee record",
  },
  sent: {
    id: "selfService.access.sent",
    defaultMessage: "Invitation sent to {email}.",
    description: "Announcement",
  },
  removed: {
    id: "selfService.access.removed",
    defaultMessage: "Self-service access removed.",
    description: "Announcement",
  },
});
