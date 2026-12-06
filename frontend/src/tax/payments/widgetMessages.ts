import { defineMessages } from "@/i18n";

/** "Taxes due" dashboard tile and the portal variant (G-09-T32). */
export const wm = defineMessages({
  total: {
    id: "tax.payments.widget.total",
    defaultMessage:
      "{count, plural, =0 {Nothing owing} one {# amount owing: {amount}} other {# amounts owing: {amount}}}",
    description: "Tile headline: obligations owing and their total (= the Owing tab)",
  },
  overdue: {
    id: "tax.payments.widget.overdue",
    defaultMessage: "{count, plural, one {# overdue} other {# overdue}}: {amount}",
    description: "Tile line: overdue obligations (in words, never colour alone)",
  },
  item: {
    id: "tax.payments.widget.item",
    defaultMessage: "{label} — {amount}, due {date}",
    description: "Tile line: one obligation",
  },
  list: {
    id: "tax.payments.widget.list",
    defaultMessage: "Taxes owing",
    description: "Accessible name of the list",
  },
  refunds: {
    id: "tax.payments.widget.refunds",
    defaultMessage: "{count, plural, one {# refund expected} other {# refunds expected}}: {amount}",
    description: "Tile line: refunds expected (never payable)",
  },
  empty: {
    id: "tax.payments.widget.empty",
    defaultMessage: "No taxes owing right now.",
    description: "Tile 0 state",
  },
  open: {
    id: "tax.payments.widget.open",
    defaultMessage: "Open tax payments",
    description: "Tile link",
  },
  portalTitle: {
    id: "tax.payments.portal.title",
    defaultMessage: "Taxes",
    description: "Portal section heading",
  },
  portalApprovals: {
    id: "tax.payments.portal.approvals",
    defaultMessage: "Waiting for your approval",
    description: "Portal: payments over the preparer's limit",
  },
  portalApprovalItem: {
    id: "tax.payments.portal.approvalItem",
    defaultMessage: "{label}: {amount}, prepared by {person}",
    description: "Portal approval card",
  },
  portalApprove: {
    id: "tax.payments.portal.approve",
    defaultMessage: "Approve & pay",
    description: "Portal button",
  },
  portalViewOnly: {
    id: "tax.payments.portal.viewOnly",
    defaultMessage: "Someone with approval rights approves this payment.",
    description: "Portal: the person may not approve (view only)",
  },
  portalApproved: {
    id: "tax.payments.portal.approved",
    defaultMessage: "Approved and sent.",
    description: "Live status",
  },
});
