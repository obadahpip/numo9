import { defineMessages } from "@/i18n";

/** Move to Numo9 — import and reconciliation (T-01-T44 / T46), wireframe 706. */
export const tm = defineMessages({
  startImport: {
    id: "xeroImport.tieout.startImport",
    defaultMessage: "Import now",
    description: "Button: start the import job",
  },
  importing: {
    id: "xeroImport.tieout.importing",
    defaultMessage: "Importing… you can leave this page: we'll tell you when it's done.",
    description: "Import in progress",
  },
  imported: {
    id: "xeroImport.tieout.imported",
    defaultMessage:
      "Imported: {created, number} records created, {updated, number} updated, {rejected, number} rejected.",
    description: "Import finished",
  },
  importRefused: {
    id: "xeroImport.tieout.importRefused",
    defaultMessage: "The import can't start: {reason}",
    description: "Import refused",
  },
  compare: {
    id: "xeroImport.tieout.compare",
    defaultMessage: "Compare with Xero",
    description: "Button: run the tie-out",
  },
  compareAgain: {
    id: "xeroImport.tieout.compareAgain",
    defaultMessage: "Compare again",
    description: "Button: run the tie-out again",
  },
  hero: {
    id: "xeroImport.tieout.hero",
    defaultMessage: "Difference with Xero",
    description: "Label of the hero figure",
  },
  tiesOut: {
    id: "xeroImport.tieout.tiesOut",
    defaultMessage: "Every account ties out to Xero.",
    description: "Hero caption when the difference is 0.00",
  },
  notYet: {
    id: "xeroImport.tieout.notYet",
    defaultMessage:
      "{count, plural, one {# difference to explain} other {# differences to explain}} before you can finalise.",
    description: "Hero caption when there are differences",
  },
  months: {
    id: "xeroImport.tieout.months",
    defaultMessage: "Dates compared",
    description: "Accessible name of the month strip",
  },
  conversionDate: {
    id: "xeroImport.tieout.conversionDate",
    defaultMessage: "Opening ({date})",
    description: "Month strip: the conversion date",
  },
  monthEnd: {
    id: "xeroImport.tieout.monthEnd",
    defaultMessage: "{date}",
    description: "Month strip: a month-end",
  },
  conversionDifference: {
    id: "xeroImport.tieout.conversionDifference",
    defaultMessage: "Opening ({date}) · {difference}",
    description: "Month strip: the conversion date with its difference",
  },
  monthDifference: {
    id: "xeroImport.tieout.monthDifference",
    defaultMessage: "{date} · {difference}",
    description: "Month strip: a month-end with its difference",
  },
  colCode: {
    id: "xeroImport.tieout.colCode",
    defaultMessage: "Code",
    description: "Column",
  },
  colAccount: {
    id: "xeroImport.tieout.colAccount",
    defaultMessage: "Account",
    description: "Column",
  },
  colOpening: {
    id: "xeroImport.tieout.colOpening",
    defaultMessage: "Xero opening",
    description: "Column: Xero balance at the previous date",
  },
  colMovement: {
    id: "xeroImport.tieout.colMovement",
    defaultMessage: "Xero movement",
    description: "Column",
  },
  colClosing: {
    id: "xeroImport.tieout.colClosing",
    defaultMessage: "Xero closing",
    description: "Column",
  },
  colNumo9: {
    id: "xeroImport.tieout.colNumo9",
    defaultMessage: "Numo9",
    description: "Column: Numo9 balance",
  },
  colDifference: {
    id: "xeroImport.tieout.colDifference",
    defaultMessage: "Difference",
    description: "Column",
  },
  numo9Only: {
    id: "xeroImport.tieout.numo9Only",
    defaultMessage: "Numo9 only",
    description: "Code cell of an account no Xero code became",
  },
  details: {
    id: "xeroImport.tieout.details",
    defaultMessage: "Details of {account}",
    description: "Button: open the drill-down drawer",
  },
  drawerTitle: {
    id: "xeroImport.tieout.drawerTitle",
    defaultMessage: "{account} at {date}",
    description: "Drill-down drawer title",
  },
  close: {
    id: "xeroImport.tieout.close",
    defaultMessage: "Close",
    description: "Close the drawer",
  },
  xeroRows: {
    id: "xeroImport.tieout.xeroRows",
    defaultMessage: "In Xero's trial balance",
    description: "Drawer section",
  },
  numo9Lines: {
    id: "xeroImport.tieout.numo9Lines",
    defaultMessage: "In Numo9 this period",
    description: "Drawer section",
  },
  noLines: {
    id: "xeroImport.tieout.noLines",
    defaultMessage: "Nothing in this period.",
    description: "Empty drawer section",
  },
  sourceRow: {
    id: "xeroImport.tieout.sourceRow",
    defaultMessage: "{file}, row {row}: Dr {debit} · Cr {credit}",
    description: "A Xero trial balance row",
  },
  numo9Line: {
    id: "xeroImport.tieout.numo9Line",
    defaultMessage: "{date} · journal {journal} · {narration}: Dr {debit} · Cr {credit}",
    description: "A Numo9 journal line",
  },
  explain: {
    id: "xeroImport.tieout.explain",
    defaultMessage: "Explain this difference",
    description: "Button",
  },
  ranking: {
    id: "xeroImport.tieout.ranking",
    defaultMessage: "Largest differences first",
    description: "Ranking heading",
  },
  rankedItem: {
    id: "xeroImport.tieout.rankedItem",
    defaultMessage: "{name}: {difference}, first at {date}",
    description: "A ranked difference",
  },
  contacts: {
    id: "xeroImport.tieout.contacts",
    defaultMessage: "Receivables and payables by contact",
    description: "Subledger heading",
  },
  contactRow: {
    id: "xeroImport.tieout.contactRow",
    defaultMessage:
      "{contact} ({date}): aging {aging} · control {control} · difference {difference}",
    description: "A subledger comparison row",
  },
  exportCsv: {
    id: "xeroImport.tieout.exportCsv",
    defaultMessage: "Export the comparison (CSV)",
    description: "Link: download the table on screen",
  },
});
