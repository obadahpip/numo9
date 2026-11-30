import { defineMessages } from "@/i18n";

/** Item import and export (H-01-T21). */
export const imm = defineMessages({
  title: {
    id: "inventory.item.import.title",
    defaultMessage: "Import or export items",
    description: "Heading",
  },
  exportTitle: {
    id: "inventory.item.import.exportTitle",
    defaultMessage: "Export",
    description: "Heading",
  },
  exportBody: {
    id: "inventory.item.import.exportBody",
    defaultMessage: "Download every active item in the same columns the import reads.",
    description: "Export help",
  },
  exportCsv: {
    id: "inventory.item.import.exportCsv",
    defaultMessage: "Download CSV",
    description: "Link",
  },
  exportXlsx: {
    id: "inventory.item.import.exportXlsx",
    defaultMessage: "Download Excel (.xlsx)",
    description: "Link",
  },
  importTitle: {
    id: "inventory.item.import.importTitle",
    defaultMessage: "Import",
    description: "Heading",
  },
  help: {
    id: "inventory.item.import.help",
    defaultMessage:
      "Rows match items by code, then by SKU — never by name. A blank cell leaves the field as it is; __CLEAR__ empties it. Nothing is saved until you choose Import.",
    description: "Import help",
  },
  file: {
    id: "inventory.item.import.file",
    defaultMessage: "CSV or Excel file",
    description: "Field",
  },
  check: {
    id: "inventory.item.import.check",
    defaultMessage: "Review the file",
    description: "Button: dry run",
  },
  mapping: {
    id: "inventory.item.import.mapping",
    defaultMessage: "Columns",
    description: "Heading of the column mapping",
  },
  columnFor: {
    id: "inventory.item.import.columnFor",
    defaultMessage: "Field for column {header}",
    description: "Accessible name of a mapping select",
  },
  ignore: {
    id: "inventory.item.import.ignore",
    defaultMessage: "Don't import",
    description: "Mapping option",
  },
  totals: {
    id: "inventory.item.import.totals",
    defaultMessage:
      "{create, number} new · {update, number} changed · {unchanged, number} unchanged · {error, number} with problems",
    description: "Totals of the dry run or the import",
  },
  row: { id: "inventory.item.import.row", defaultMessage: "Row", description: "Column" },
  item: { id: "inventory.item.import.item", defaultMessage: "Item", description: "Column" },
  action: {
    id: "inventory.item.import.action",
    defaultMessage: "What happens",
    description: "Column",
  },
  details: {
    id: "inventory.item.import.details",
    defaultMessage: "Details",
    description: "Column",
  },
  actionLabel: {
    id: "inventory.item.import.actionLabel",
    defaultMessage:
      "{action, select, create {New} update {Changed} unchanged {Unchanged} error {Problem} other {Other}}",
    description: "A row's action",
  },
  change: {
    id: "inventory.item.import.change",
    defaultMessage: "{field}: {before} → {after}",
    description: "A field change of a row",
  },
  empty: {
    id: "inventory.item.import.empty",
    defaultMessage: "(empty)",
    description: "An empty value",
  },
  fieldProblem: {
    id: "inventory.item.import.fieldProblem",
    defaultMessage: "{field}: {message}",
    description: "A row's problem on one field",
  },
  recheck: {
    id: "inventory.item.import.recheck",
    defaultMessage: "Review again",
    description: "Button: dry run with the changed mapping",
  },
  apply: {
    id: "inventory.item.import.apply",
    defaultMessage: "Import {count, plural, one {# item} other {# items}}",
    description: "Button: import the rows",
  },
  done: {
    id: "inventory.item.import.done",
    defaultMessage: "Import finished. It's one entry in the audit log.",
    description: "Notice after the import",
  },
  failed: {
    id: "inventory.item.import.failed",
    defaultMessage: "The file couldn't be read: {reason}",
    description: "Upload refused",
  },
  back: { id: "inventory.item.import.back", defaultMessage: "All items", description: "Link" },
});
