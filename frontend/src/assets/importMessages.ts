import { defineMessages } from "@/i18n";

/** The fixed-asset import (I-01-T20). */
export const aim = defineMessages({
  title: {
    id: "assets.import.title",
    defaultMessage: "Import the asset register",
    description: "Heading",
  },
  back: { id: "assets.import.back", defaultMessage: "Fixed assets", description: "Back link" },
  help: {
    id: "assets.import.help",
    defaultMessage:
      "A CSV or Excel file with one asset per row. Rows match your assets by asset number, so importing the same file again changes nothing. For assets bought before the register's start date, put what was already amortized in Opening accumulated amortization. Nothing is saved until you import.",
    description: "Plain-language help of the import",
  },
  template: {
    id: "assets.import.template",
    defaultMessage: "Download a template (CSV)",
    description: "Link to a CSV with the import's columns",
  },
  file: { id: "assets.import.file", defaultMessage: "File", description: "File input label" },
  check: {
    id: "assets.import.check",
    defaultMessage: "Review the file",
    description: "Button: dry run",
  },
  mapping: {
    id: "assets.import.mapping",
    defaultMessage: "Columns",
    description: "Heading of the column mapping",
  },
  columnFor: {
    id: "assets.import.columnFor",
    defaultMessage: "Field for the column {header}",
    description: "Accessible name of a mapping select",
  },
  ignore: {
    id: "assets.import.ignore",
    defaultMessage: "Don't import",
    description: "Mapping option: skip the column",
  },
  totals: {
    id: "assets.import.totals",
    defaultMessage:
      "{create, number} to add · {update, number} to update · {unchanged, number} unchanged · {error, number} with problems",
    description: "Dry-run totals",
  },
  rows: {
    id: "assets.import.rows",
    defaultMessage: "Rows of the file",
    description: "Caption of the review table",
  },
  row: { id: "assets.import.row", defaultMessage: "Row", description: "Column" },
  asset: { id: "assets.import.asset", defaultMessage: "Asset", description: "Column" },
  action: { id: "assets.import.action", defaultMessage: "Result", description: "Column" },
  details: { id: "assets.import.details", defaultMessage: "Details", description: "Column" },
  actionLabel: {
    id: "assets.import.actionLabel",
    defaultMessage:
      "{action, select, create {Add} update {Update} unchanged {Unchanged} error {Problem} other {Other}}",
    description: "What the import does with a row",
  },
  fieldProblem: {
    id: "assets.import.fieldProblem",
    defaultMessage: "{field}: {message}",
    description: "A row's problem in a column",
  },
  change: {
    id: "assets.import.change",
    defaultMessage: "{field}: {before} → {after}",
    description: "A change a row makes",
  },
  empty: { id: "assets.import.empty", defaultMessage: "empty", description: "No value" },
  recheck: {
    id: "assets.import.recheck",
    defaultMessage: "Review again",
    description: "Button: dry run with the changed mapping",
  },
  apply: {
    id: "assets.import.apply",
    defaultMessage: "Import {count, plural, one {# asset} other {# assets}}",
    description: "Button: apply the import",
  },
  done: {
    id: "assets.import.done",
    defaultMessage: "Imported. The register and its reconciliation are up to date.",
    description: "Status after the import",
  },
  failed: {
    id: "assets.import.failed",
    defaultMessage: "The file couldn't be read: {reason}",
    description: "Upload refused",
  },
});
