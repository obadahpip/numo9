import { defineMessages } from "@/i18n";

/** "Create asset" on the bill's fixed-asset lines (I-01-T19). */
export const abm = defineMessages({
  title: {
    id: "assets.bill.title",
    defaultMessage: "Fixed assets on this bill",
    description: "Panel heading on a bill with lines coded to fixed-asset accounts",
  },
  line: {
    id: "assets.bill.line",
    defaultMessage: "Line {position}: {description} · {amount} · {type}",
    description: "A bill line coded to a fixed-asset account, with its asset type",
  },
  noDescription: {
    id: "assets.bill.noDescription",
    defaultMessage: "no description",
    description: "A line without a description",
  },
  create: {
    id: "assets.bill.create",
    defaultMessage: "Create asset",
    description: "Button: create the line's asset (or split it)",
  },
  createFor: {
    id: "assets.bill.createFor",
    defaultMessage: "Create asset from line {position}",
    description: "Accessible name of the line's Create asset button",
  },
  count: {
    id: "assets.bill.count",
    defaultMessage: "Assets",
    description: "How many assets the line is split into",
  },
  countFor: {
    id: "assets.bill.countFor",
    defaultMessage: "Number of assets from line {position}",
    description: "Accessible name of the split count",
  },
  remaining: {
    id: "assets.bill.remaining",
    defaultMessage: "{amount} left to put in the register (net of tax claimed back)",
    description: "What the line still has to allocate to assets",
  },
  allocated: {
    id: "assets.bill.allocated",
    defaultMessage: "The line's cost is in the register.",
    description: "Nothing left to allocate",
  },
  approveFirst: {
    id: "assets.bill.approveFirst",
    defaultMessage: "Approve the bill to create its assets.",
    description: "Hint on a draft bill",
  },
  asset: {
    id: "assets.bill.asset",
    defaultMessage: "{number} · {name} · {status}",
    description: "An asset created from the line (link)",
  },
  created: {
    id: "assets.bill.created",
    defaultMessage: "{count, plural, one {# asset created} other {# assets created}} as drafts.",
    description: "Status after Create asset",
  },
  failed: {
    id: "assets.bill.failed",
    defaultMessage: "No asset was created: {reason}",
    description: "Create asset refused",
  },
});
