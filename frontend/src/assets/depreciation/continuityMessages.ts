/** Messages of the fixed-asset continuity report (I-02-T13; French in I-02-T15). */
import { defineMessages } from "@/i18n";

export const continuityMessages = defineMessages({
  title: {
    id: "depreciation.continuity.title",
    defaultMessage: "Fixed asset continuity",
    description: "Heading of the continuity report",
  },
  from: {
    id: "depreciation.continuity.from",
    defaultMessage: "From",
    description: "Label of the report's first date",
  },
  to: {
    id: "depreciation.continuity.to",
    defaultMessage: "To",
    description: "Label of the report's last date",
  },
  run: {
    id: "depreciation.continuity.run",
    defaultMessage: "Update",
    description: "Button: run the report for the dates",
  },
  pdf: {
    id: "depreciation.continuity.pdf",
    defaultMessage: "PDF",
    description: "Export button",
  },
  xlsx: {
    id: "depreciation.continuity.xlsx",
    defaultMessage: "XLSX",
    description: "Export button",
  },
  cost: {
    id: "depreciation.continuity.cost",
    defaultMessage: "Cost",
    description: "Column group heading",
  },
  accumulated: {
    id: "depreciation.continuity.accumulated",
    defaultMessage: "Accumulated amortization",
    description: "Column group heading",
  },
  colType: {
    id: "depreciation.continuity.colType",
    defaultMessage: "Asset type",
    description: "Column heading",
  },
  openingCost: {
    id: "depreciation.continuity.openingCost",
    defaultMessage: "Opening cost",
    description: "Column heading",
  },
  additions: {
    id: "depreciation.continuity.additions",
    defaultMessage: "Additions",
    description: "Column heading",
  },
  disposals: {
    id: "depreciation.continuity.disposals",
    defaultMessage: "Disposals",
    description: "Column heading (cost or accumulated)",
  },
  closingCost: {
    id: "depreciation.continuity.closingCost",
    defaultMessage: "Closing cost",
    description: "Column heading",
  },
  openingAccum: {
    id: "depreciation.continuity.openingAccum",
    defaultMessage: "Opening accum.",
    description: "Column heading",
  },
  charge: {
    id: "depreciation.continuity.charge",
    defaultMessage: "Charge",
    description: "Column heading: amortization of the period",
  },
  closingAccum: {
    id: "depreciation.continuity.closingAccum",
    defaultMessage: "Closing accum.",
    description: "Column heading",
  },
  nbv: {
    id: "depreciation.continuity.nbv",
    defaultMessage: "NBV",
    description: "Column heading: net book value",
  },
  total: {
    id: "depreciation.continuity.total",
    defaultMessage: "Total",
    description: "Totals row",
  },
  expand: {
    id: "depreciation.continuity.expand",
    defaultMessage: "Show the assets of {type}",
    description: "Accessible name of the expand button of an asset type",
  },
  collapse: {
    id: "depreciation.continuity.collapse",
    defaultMessage: "Hide the assets of {type}",
    description: "Accessible name of the collapse button of an asset type",
  },
  assetLabel: {
    id: "depreciation.continuity.assetLabel",
    defaultMessage: "{number} {name}",
    description: "An asset's row: its number and name",
  },
  ties: {
    id: "depreciation.continuity.ties",
    defaultMessage:
      "GL at {date}: cost {cost} ✓ · accumulated {accum} ✓ — the closing balances tie to the accounts",
    description: "Strip when the closing columns equal the GL",
  },
  differs: {
    id: "depreciation.continuity.differs",
    defaultMessage:
      "✕ GL at {date}: cost {cost}, accumulated {accum} — the register differs from the accounts",
    description: "Strip when the closing columns differ from the GL",
  },
  reconcile: {
    id: "depreciation.continuity.reconcile",
    defaultMessage: "Show what differs",
    description: "Link to the register reconciliation",
  },
  empty: {
    id: "depreciation.continuity.empty",
    defaultMessage: "No registered asset by {date}.",
    description: "Report with no rows",
  },
  loading: {
    id: "depreciation.continuity.loading",
    defaultMessage: "Loading the continuity report",
    description: "Live text while the report loads",
  },
  failed: {
    id: "depreciation.continuity.failed",
    defaultMessage: "The continuity report couldn't be loaded.",
    description: "Error state",
  },
  runs: {
    id: "depreciation.continuity.runs",
    defaultMessage: "Depreciation runs",
    description: "Link back to the depreciation runs",
  },
  exporting: {
    id: "depreciation.continuity.exporting",
    defaultMessage: "Preparing the {format} file…",
    description: "Live text while an export is prepared",
  },
  exportFailed: {
    id: "depreciation.continuity.exportFailed",
    defaultMessage: "The {format} file couldn't be prepared. Try again.",
    description: "Export error",
  },
});
