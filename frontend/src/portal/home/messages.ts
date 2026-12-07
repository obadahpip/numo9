import { defineMessages } from "@/i18n";

/** The client portal's home: what needs you, KPI tiles, mini-calendar (O-05-T05). */
export const ph = defineMessages({
  title: {
    id: "portalHome.title",
    defaultMessage: "Hello, {name}",
    description: "Heading of the portal home; the person's first name or name",
  },
  needs: {
    id: "portalHome.needs",
    defaultMessage:
      "{count, plural, =0 {Nothing needs you right now} one {# thing needs you} other {# things need you}}",
    description: "Under the heading: how many feed items wait for the person",
  },
  feedTitle: {
    id: "portalHome.feedTitle",
    defaultMessage: "What needs you",
    description: "Heading of the action cards",
  },
  kpiTitle: {
    id: "portalHome.kpiTitle",
    defaultMessage: "Your business at a glance",
    description: "Heading of the KPI tiles (visually hidden)",
  },
  kpiCash: {
    id: "portalHome.kpiCash",
    defaultMessage: "Cash",
    description: "KPI tile: cash in the bank and cash accounts",
  },
  kpiOwed: {
    id: "portalHome.kpiOwed",
    defaultMessage: "Owed to you",
    description: "KPI tile: what customers owe (aged receivables)",
  },
  kpiToPay: {
    id: "portalHome.kpiToPay",
    defaultMessage: "To pay",
    description: "KPI tile: what the organisation owes suppliers (aged payables)",
  },
  kpiNext: {
    id: "portalHome.kpiNext",
    defaultMessage: "Next deadline",
    description: "KPI tile: the next tax or filing deadline",
  },
  kpiOverdue: {
    id: "portalHome.kpiOverdue",
    defaultMessage: "{amount} overdue",
    description: "Under an amount tile: the overdue part",
  },
  kpiNoDeadline: {
    id: "portalHome.kpiNoDeadline",
    defaultMessage: "No deadlines coming up",
    description: "Next deadline tile when there is none",
  },
  kpiDeadline: {
    id: "portalHome.kpiDeadline",
    defaultMessage: "{label} · {date}",
    description: "Next deadline tile: the deadline and its due date",
  },
  kpiGated: {
    id: "portalHome.kpiGated",
    defaultMessage: "Part of {product}",
    description: "A tile whose product is not in the package",
  },
  kpiForbidden: {
    id: "portalHome.kpiForbidden",
    defaultMessage: "Not shown for your role",
    description: "A tile the person's role doesn't open",
  },
  kpiOpen: {
    id: "portalHome.kpiOpen",
    defaultMessage: "Open the report",
    description: "Link under an amount tile (visually hidden suffix)",
  },
  caughtUpTitle: {
    id: "portalHome.caughtUpTitle",
    defaultMessage: "You're all caught up",
    description: "Empty state of the feed: nothing waits for the person",
  },
  caughtUpBody: {
    id: "portalHome.caughtUpBody",
    defaultMessage: "Nothing needs you right now. We'll show it here as soon as something does.",
    description: "Empty state body",
  },
  calendarTitle: {
    id: "portalHome.calendarTitle",
    defaultMessage: "Deadlines",
    description: "Heading of the mini-calendar on the portal home",
  },
  kindSignature: {
    id: "portalHome.kindSignature",
    defaultMessage: "Sign",
    description: "Chip of a signature card",
  },
  kindApproval: {
    id: "portalHome.kindApproval",
    defaultMessage: "Approve",
    description: "Chip of an approval card",
  },
  kindDocuments: {
    id: "portalHome.kindDocuments",
    defaultMessage: "Documents",
    description: "Chip of a document request card",
  },
  kindInvoices: {
    id: "portalHome.kindInvoices",
    defaultMessage: "Bills",
    description: "Chip of the bills-to-pay card",
  },
  kindSubscription: {
    id: "portalHome.kindSubscription",
    defaultMessage: "Your Numo9 account",
    description: "Chip of a subscription card",
  },
  kindOther: {
    id: "portalHome.kindOther",
    defaultMessage: "To do",
    description: "Chip of a card from another source (e.g. a service purchase)",
  },
  actionSign: {
    id: "portalHome.actionSign",
    defaultMessage: "Sign now",
    description: "Primary button: open the signature page",
  },
  actionApprove: {
    id: "portalHome.actionApprove",
    defaultMessage: "Review and approve",
    description: "Primary button: open the approvals inbox",
  },
  actionUpload: {
    id: "portalHome.actionUpload",
    defaultMessage: "Send documents",
    description: "Primary button: open the document request",
  },
  actionPay: {
    id: "portalHome.actionPay",
    defaultMessage: "See bills to pay",
    description: "Primary button: open the bills to pay",
  },
  actionFix: {
    id: "portalHome.actionFix",
    defaultMessage: "Update payment",
    description: "Primary button: fix the Numo9 payment",
  },
  actionChoose: {
    id: "portalHome.actionChoose",
    defaultMessage: "Choose a package",
    description: "Primary button: choose a package before the trial ends",
  },
  actionOpen: {
    id: "portalHome.actionOpen",
    defaultMessage: "Open",
    description: "Primary button of a card from another source",
  },
  amountDue: {
    id: "portalHome.amountDue",
    defaultMessage: "{amount} · due {date}",
    description: "Card meta: amount and due date",
  },
  amountOnly: {
    id: "portalHome.amountOnly",
    defaultMessage: "{amount}",
    description: "Card meta: amount only",
  },
  dueOnly: {
    id: "portalHome.dueOnly",
    defaultMessage: "Due {date}",
    description: "Card meta: due date only",
  },
  overdue: {
    id: "portalHome.overdue",
    defaultMessage: "Overdue",
    description: "Badge on an overdue card",
  },
  blockedOwner: {
    id: "portalHome.blockedOwner",
    defaultMessage: "Only an owner can sign. Ask the owner to sign it.",
    description: "Card note when the person isn't an owner",
  },
  blockedLimit: {
    id: "portalHome.blockedLimit",
    defaultMessage: "Above your approval limit. Someone with a higher limit approves it.",
    description: "Card note when the amount is above the person's limit",
  },
  blockedNoLimit: {
    id: "portalHome.blockedNoLimit",
    defaultMessage: "You have no approval limit for this. Ask an owner or admin.",
    description: "Card note when the person has no limit",
  },
  blockedOther: {
    id: "portalHome.blockedOther",
    defaultMessage: "View only: your role can't act on this.",
    description: "Card note when the person may only follow the item",
  },
  loadFailed: {
    id: "portalHome.loadFailed",
    defaultMessage: "What needs you couldn't be loaded.",
    description: "Error state of the home",
  },
  retry: {
    id: "portalHome.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  loading: {
    id: "portalHome.loading",
    defaultMessage: "Loading what needs you…",
    description: "Loading status",
  },
});
