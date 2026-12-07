import { defineMessages } from "@/i18n";

/** Move to Numo9 — the import audit report (T-01-T50, gap #37). */
export const am = defineMessages({
  title: {
    id: "xeroImport.audit.title",
    defaultMessage: "What the import wrote",
    description: "Section heading",
  },
  show: {
    id: "xeroImport.audit.show",
    defaultMessage: "Show the import audit report",
    description: "Button",
  },
  filter: {
    id: "xeroImport.audit.filter",
    defaultMessage: "Show",
    description: "Filter label",
  },
  all: { id: "xeroImport.audit.all", defaultMessage: "Everything", description: "Filter option" },
  created: {
    id: "xeroImport.audit.created",
    defaultMessage: "Created",
    description: "Filter option",
  },
  updated: {
    id: "xeroImport.audit.updated",
    defaultMessage: "Updated",
    description: "Filter option",
  },
  other: {
    id: "xeroImport.audit.other",
    defaultMessage: "Posted and other",
    description: "Filter option",
  },
  count: {
    id: "xeroImport.audit.count",
    defaultMessage: "{count, plural, one {# change} other {# changes}}",
    description: "Row count",
  },
  colWhen: { id: "xeroImport.audit.colWhen", defaultMessage: "When", description: "Column" },
  colAction: { id: "xeroImport.audit.colAction", defaultMessage: "Action", description: "Column" },
  colRecord: { id: "xeroImport.audit.colRecord", defaultMessage: "Record", description: "Column" },
  colSource: { id: "xeroImport.audit.colSource", defaultMessage: "Source", description: "Column" },
  colChanges: {
    id: "xeroImport.audit.colChanges",
    defaultMessage: "Before → after",
    description: "Column",
  },
  source: {
    id: "xeroImport.audit.source",
    defaultMessage: "{file}, row {row}",
    description: "Source cell",
  },
  exportAs: {
    id: "xeroImport.audit.exportAs",
    defaultMessage: "Export {format}",
    description: "Export link",
  },
});
