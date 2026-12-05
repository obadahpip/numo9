import { defineMessages } from "@/i18n";

/** Excel import / export of sheets (L-04). */
export const xm = defineMessages({
  dropZone: {
    id: "sheets.xlsx.dropZone",
    defaultMessage: "Import an Excel file",
    description: "Accessible name of the drop zone on the sheets list",
  },
  dropHint: {
    id: "sheets.xlsx.dropHint",
    defaultMessage: "Drop an Excel workbook (.xlsx, up to 25 MB) here to make a sheet of it, or",
    description: "Drop zone text before the Choose button",
  },
  choose: { id: "sheets.xlsx.choose", defaultMessage: "Choose a file", description: "Button" },
  fileLabel: {
    id: "sheets.xlsx.fileLabel",
    defaultMessage: "Excel file to import",
    description: "Accessible name of the hidden file input",
  },
  importing: { id: "sheets.xlsx.importing", defaultMessage: "Importing…", description: "Button" },
  notXlsx: {
    id: "sheets.xlsx.notXlsx",
    defaultMessage: "{name} isn't an Excel workbook (.xlsx).",
    description: "Refusal before upload",
  },
  tooLarge: {
    id: "sheets.xlsx.tooLarge",
    defaultMessage: "{name} is larger than 25 MB.",
    description: "Refusal before upload",
  },
  failed: {
    id: "sheets.xlsx.failed",
    defaultMessage: "The file couldn't be imported.",
    description: "Error",
  },
  reportTitle: {
    id: "sheets.xlsx.reportTitle",
    defaultMessage: "Imported: {name}",
    description: "Import report dialog title",
  },
  allKept: {
    id: "sheets.xlsx.allKept",
    defaultMessage: "Every value and formula was imported.",
    description: "Report when nothing was left out",
  },
  unsupportedIntro: {
    id: "sheets.xlsx.unsupportedIntro",
    defaultMessage:
      "{count, plural, one {# formula} other {# formulas}} can't be calculated in Numo9: the values Excel showed were kept, and each cell has a note with the formula.",
    description: "Report intro",
  },
  where: {
    id: "sheets.xlsx.where",
    defaultMessage: "{tab}!{cell}",
    description: "A cell of the import report: tab name and address",
  },
  cell: { id: "sheets.xlsx.cell", defaultMessage: "Cell", description: "Report column" },
  formula: { id: "sheets.xlsx.formula", defaultMessage: "Formula", description: "Report column" },
  why: { id: "sheets.xlsx.why", defaultMessage: "Why", description: "Report column" },
  reason: {
    id: "sheets.xlsx.reason",
    defaultMessage:
      "{reason, select, functions {Functions Numo9 doesn't have: {functions}} array {Array formula} too_long {Formula too long} other {Formula Numo9 can't read (e.g. whole columns, other workbooks, names)}}",
    description: "Why a formula wasn't kept",
  },
  open: { id: "sheets.xlsx.open", defaultMessage: "Open the sheet", description: "Link" },
  export: {
    id: "sheets.xlsx.export",
    defaultMessage: "Export to Excel",
    description: "Toolbar link downloading the sheet as .xlsx",
  },
});
