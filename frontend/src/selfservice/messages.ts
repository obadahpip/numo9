import { defineMessages } from "@/i18n";

/** Self-service navigation and shared states (M-06). */
export const snm = defineMessages({
  nav: {
    id: "selfService.nav.label",
    defaultMessage: "Self-service",
    description: "Accessible name of the self-service navigation (bottom tab bar on phones)",
  },
  home: { id: "selfService.nav.home", defaultMessage: "Home", description: "Self-service tab" },
  leave: {
    id: "selfService.nav.leave",
    defaultMessage: "Time off",
    description: "Self-service tab: your leave (vacation, sick days…)",
  },
  claims: {
    id: "selfService.nav.claims",
    defaultMessage: "Claims",
    description: "Self-service tab: your expense claims",
  },
  timesheets: {
    id: "selfService.nav.timesheets",
    defaultMessage: "Time",
    description: "Self-service tab: your timesheet",
  },
  profile: {
    id: "selfService.nav.profile",
    defaultMessage: "Profile",
    description: "Self-service tab: your details",
  },
  loading: {
    id: "selfService.state.loading",
    defaultMessage: "Loading your details…",
    description: "Self-service screens while loading",
  },
  notLinkedTitle: {
    id: "selfService.state.notLinkedTitle",
    defaultMessage: "Self-service isn't set up for you here yet",
    description: "The signed-in person has no employee record linked in this organisation",
  },
  notLinkedBody: {
    id: "selfService.state.notLinkedBody",
    defaultMessage:
      "Your sign-in isn't linked to an employee record in this organisation. Ask HR to invite you to self-service from your employee record.",
    description: "Body of the not-linked state",
  },
  errorTitle: {
    id: "selfService.state.errorTitle",
    defaultMessage: "Your self-service page couldn't be loaded",
    description: "Error state title",
  },
  errorBody: {
    id: "selfService.state.errorBody",
    defaultMessage: "Make sure you’re online, then try again.",
    description: "Error state body",
  },
  retry: { id: "selfService.state.retry", defaultMessage: "Try again", description: "Button" },
  ended: {
    id: "selfService.state.ended",
    defaultMessage:
      "Your employment ended on {lastDay}. Your pay stubs and tax slips stay available until {until}.",
    description: "Banner for a terminated employee within their access period",
  },
});

/** Home screen cards (M-06-T06). */
export const shm = defineMessages({
  title: {
    id: "selfService.home.title",
    defaultMessage: "Hi {name}",
    description: "Self-service home heading with the person's preferred name",
  },
  intro: {
    id: "selfService.home.intro",
    defaultMessage: "Your pay, time off and documents in one place.",
    description: "Self-service home: one-line introduction",
  },
  latestPay: {
    id: "selfService.home.latestPay",
    defaultMessage: "Latest pay · Take-home pay",
    description: "Card title: the latest pay stub's net pay ('take-home' first, plain language)",
  },
  latestPayDetail: {
    id: "selfService.home.latestPayDetail",
    defaultMessage: "Paid {date} · net pay · gross {gross}",
    description: "Under the take-home amount: pay date, the technical term, gross pay",
  },
  noPay: {
    id: "selfService.home.noPay",
    defaultMessage: "Your first pay stub appears here after your first payday.",
    description: "Latest pay card before any posted pay run",
  },
  vacation: {
    id: "selfService.home.vacation",
    defaultMessage: "Vacation balance",
    description: "Card title",
  },
  vacationDays: {
    id: "selfService.home.vacationDays",
    defaultMessage: "{days, plural, one {# day} other {# days}}",
    description: "Available vacation days on the card",
  },
  vacationPending: {
    id: "selfService.home.vacationPending",
    defaultMessage: "{days, plural, one {# day pending approval} other {# days pending approval}}",
    description: "Vacation days requested and waiting for approval",
  },
  noVacation: {
    id: "selfService.home.noVacation",
    defaultMessage: "No vacation policy applies to you yet.",
    description: "Vacation card without a policy",
  },
  documents: {
    id: "selfService.home.documents",
    defaultMessage: "Documents",
    description: "Card title: tax slips and policies to acknowledge",
  },
  slips: {
    id: "selfService.home.slips",
    defaultMessage: "{count, plural, =0 {No tax slips yet} one {# tax slip} other {# tax slips}}",
    description: "Documents card: number of T4 / T4A slips",
  },
  latestSlips: {
    id: "selfService.home.latestSlips",
    defaultMessage: "Latest: {year}",
    description: "Documents card: tax year of the latest slips",
  },
  toAcknowledge: {
    id: "selfService.home.toAcknowledge",
    defaultMessage:
      "{count, plural, one {# policy to read and acknowledge} other {# policies to read and acknowledge}}",
    description: "Documents card: HR policies waiting for the employee's acknowledgement",
  },
  claim: {
    id: "selfService.home.claim",
    defaultMessage: "Submit claim",
    description: "Card title: expense claims",
  },
  snapReceipt: {
    id: "selfService.home.snapReceipt",
    defaultMessage: "Snap a receipt",
    description: "Card action: start an expense claim with the camera",
  },
  claimCounts: {
    id: "selfService.home.claimCounts",
    defaultMessage: "{submitted} submitted · {draft} draft",
    description: "Claims card: counts of the person's claims",
  },
  timesheet: {
    id: "selfService.home.timesheet",
    defaultMessage: "Timesheet",
    description: "Card title",
  },
  weekHours: {
    id: "selfService.home.weekHours",
    defaultMessage: "{hours} this week",
    description: "Timesheet card: hours logged this week, e.g. '31:30 this week'",
  },
  weekDrafts: {
    id: "selfService.home.weekDrafts",
    defaultMessage:
      "{count, plural, =0 {Nothing to submit} one {# entry to submit} other {# entries to submit}}",
    description: "Timesheet card: draft entries of the week",
  },
});
