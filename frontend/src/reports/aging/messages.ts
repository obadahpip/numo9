import { defineMessages } from "@/i18n";

/** Aged receivables / payables in the runner (K-03-T06, T07) and the control reconciliation
 * card (K-03-T08). */
export const am = defineMessages({
  ageBy: { id: "reports.aging.ageBy", defaultMessage: "Age by", description: "Param label" },
  ageByOption: {
    id: "reports.aging.ageByOption",
    defaultMessage:
      "{basis, select, due_date {Due date} invoice_date {Invoice date} other {Organisation setting}}",
    description: "Aging basis choice",
  },
  buckets: {
    id: "reports.aging.buckets",
    defaultMessage: "Buckets (days)",
    description: "Param label: the last day of each aging bucket, e.g. 30, 60, 90",
  },
  currency: {
    id: "reports.aging.currency",
    defaultMessage: "Currency",
    description:
      "Param label (R-02): show one currency's documents in that currency; empty shows all in the base currency",
  },
  currencyHint: {
    id: "reports.aging.currencyHint",
    defaultMessage: "All, in CAD",
    description:
      "Placeholder of the currency field: empty means every document in the base currency",
  },
  bucketsHint: {
    id: "reports.aging.bucketsHint",
    defaultMessage: "30, 60, 90",
    description: "Placeholder of the buckets field",
  },
  settings: {
    id: "reports.aging.settings",
    defaultMessage: "Aging settings",
    description: "Disclosure title: the organisation's aging buckets and basis",
  },
  settingsBody: {
    id: "reports.aging.settingsBody",
    defaultMessage:
      "The buckets and basis every aged receivables and payables report uses unless a run names its own.",
    description: "Text in the aging settings panel",
  },
  save: { id: "reports.aging.save", defaultMessage: "Save settings", description: "Button" },
  saved: {
    id: "reports.aging.saved",
    defaultMessage: "Aging settings saved.",
    description: "Status after saving the aging settings",
  },
  saveFailed: {
    id: "reports.aging.saveFailed",
    defaultMessage: "The settings weren't saved: {reason}",
    description: "Error after saving the aging settings",
  },
  contacts: {
    id: "reports.aging.contacts",
    defaultMessage: "{side, select, payables {Suppliers} other {Customers}} by age",
    description: "Heading of the per-contact aging bars",
  },
  bar: {
    id: "reports.aging.bar",
    defaultMessage: "{contact}: {total} by age",
    description: "Accessible name of one contact's aging bar",
  },
  select: {
    id: "reports.aging.select",
    defaultMessage: "Select {contact}",
    description: "Checkbox to choose a contact for the bulk action",
  },
  selectAll: {
    id: "reports.aging.selectAll",
    defaultMessage: "Select all",
    description: "Checkbox to choose every contact",
  },
  statement: {
    id: "reports.aging.statement",
    defaultMessage: "Statement",
    description: "Link to the contact's statement",
  },
  statementFor: {
    id: "reports.aging.statementFor",
    defaultMessage: "Statement for {contact}",
    description: "Accessible name of the statement link",
  },
  sendStatements: {
    id: "reports.aging.sendStatements",
    defaultMessage: "Send statements ({count})",
    description: "Bulk action button",
  },
  queued: {
    id: "reports.aging.queued",
    defaultMessage:
      "{count, plural, one {A statement is} other {# statements are}} queued for sending.",
    description: "Status after the bulk send",
  },
  sendFailed: {
    id: "reports.aging.sendFailed",
    defaultMessage: "The statements weren't queued: {reason}",
    description: "Error after the bulk send",
  },
  nothingOwed: {
    id: "reports.aging.nothingOwed",
    defaultMessage: "Nothing open on this date.",
    description: "Empty state of the aging bars",
  },
  reconciled: {
    id: "reports.control.reconciled",
    defaultMessage: "✓ The control account agrees with the open items",
    description: "Green reconciliation card",
  },
  reconciledBody: {
    id: "reports.control.reconciledBody",
    defaultMessage: "Control balance {control} = open items {subledger}. Difference 0.00.",
    description: "Green reconciliation card text",
  },
  difference: {
    id: "reports.control.difference",
    defaultMessage: "Difference {amount}",
    description: "Red reconciliation card title",
  },
  differenceBody: {
    id: "reports.control.differenceBody",
    defaultMessage:
      "Control balance {control}, open items {subledger}. These journals posted to the control account without a contact, so no customer or supplier holds them: add the contact or reverse them.",
    description: "Red reconciliation card text",
  },
  unexplained: {
    id: "reports.control.unexplained",
    defaultMessage: "Not explained by the journals listed: {amount}",
    description: "Part of the difference no journal accounts for",
  },
  journal: {
    id: "reports.control.journal",
    defaultMessage: "{journal} · {amount}",
    description: "One offending journal (link)",
  },
});
