/** Messages of the GIFI mapper and the T2 export dialog (G-07-T09, T10; French in G-07-T12). */
import { defineMessages } from "@/i18n";

export const gifiMessages = defineMessages({
  title: {
    id: "gifi.mapper.title",
    defaultMessage: "GIFI mapping",
    description: "Heading of the GIFI mapper (G-07): accounts mapped to CRA GIFI codes",
  },
  intro: {
    id: "gifi.mapper.intro",
    defaultMessage:
      "Map every account to a GIFI code for the T2 return. Select accounts on the left, then choose a code on the right or drag an account onto it.",
    description: "One sentence under the heading of the GIFI mapper",
  },
  unmappedBadge: {
    id: "gifi.mapper.unmappedBadge",
    defaultMessage: "Unmapped: {count, number}",
    description: "Badge with the number of active accounts without a GIFI code (gap-30)",
  },
  blockersNote: {
    id: "gifi.mapper.blockersNote",
    defaultMessage:
      "{count, plural, one {# account with a tax-book balance blocks the export} other {# accounts with a tax-book balance block the export}}",
    description: "Warning: unmapped accounts with a balance stop the T2 export",
  },
  date: {
    id: "gifi.mapper.date",
    defaultMessage: "Mappings in force on",
    description: "Label of the date whose mappings the screen shows (default: the last year end)",
  },
  effectiveFrom: {
    id: "gifi.mapper.effectiveFrom",
    defaultMessage: "New mappings apply from (optional)",
    description:
      "Label: date from which a new mapping applies; empty = the account's own code for all dates",
  },
  effectiveHint: {
    id: "gifi.mapper.effectiveHint",
    defaultMessage:
      "Leave empty to change the account's GIFI code for every year. Give a date only for a change during a year.",
    description: "Hint under the effective-from date",
  },
  unmappedOnly: {
    id: "gifi.mapper.unmappedOnly",
    defaultMessage: "Unmapped only",
    description: "Filter switch: show only accounts without a GIFI code",
  },
  accountsCaption: {
    id: "gifi.mapper.accountsCaption",
    defaultMessage: "Accounts",
    description: "Caption of the accounts table (left pane)",
  },
  colAccount: {
    id: "gifi.mapper.colAccount",
    defaultMessage: "Account",
    description: "Column: account code and name",
  },
  colGifi: { id: "gifi.mapper.colGifi", defaultMessage: "GIFI", description: "Column: GIFI code" },
  colBalance: {
    id: "gifi.mapper.colBalance",
    defaultMessage: "Tax-book balance",
    description: "Column: the account's tax-book figure for the year",
  },
  selectAccount: {
    id: "gifi.mapper.selectAccount",
    defaultMessage: "Select {code} {name}",
    description: "Accessible name of an account row's checkbox",
  },
  selectAll: {
    id: "gifi.mapper.selectAll",
    defaultMessage: "Select all shown accounts",
    description: "Accessible name of the select-all checkbox",
  },
  sectionCount: {
    id: "gifi.mapper.sectionCount",
    defaultMessage: "{label} ({count, number})",
    description: "A GIFI section in the tree with the number of codes in it",
  },
  unmapped: {
    id: "gifi.mapper.unmapped",
    defaultMessage: "Unmapped",
    description: "Chip on an account without a GIFI code",
  },
  blocks: {
    id: "gifi.mapper.blocks",
    defaultMessage: "Blocks export",
    description: "Chip on an unmapped account with a tax-book balance",
  },
  source: {
    id: "gifi.mapper.source",
    defaultMessage:
      "{source, select, mapping {From {date}} inherited {Inherited from {parent}} account {Account code} other {}}",
    description: "Where the account's GIFI code comes from",
  },
  suggested: {
    id: "gifi.mapper.suggested",
    defaultMessage: "Suggested: {code} {description}",
    description: "The auto-suggested GIFI code of an unmapped account",
  },
  acceptSuggestions: {
    id: "gifi.mapper.acceptSuggestions",
    defaultMessage: "Accept {count, plural, one {# suggestion} other {# suggestions}}",
    description: "Button: map the selected unmapped accounts to their suggested codes",
  },
  selected: {
    id: "gifi.mapper.selected",
    defaultMessage:
      "{count, plural, =0 {No account selected} one {# account selected} other {# accounts selected}}",
    description: "Selection count above the GIFI tree",
  },
  codesHeading: {
    id: "gifi.mapper.codesHeading",
    defaultMessage: "GIFI codes",
    description: "Heading of the GIFI tree (right pane)",
  },
  search: {
    id: "gifi.mapper.search",
    defaultMessage: "Search by number or description",
    description: "Label of the GIFI code search box",
  },
  mapTo: {
    id: "gifi.mapper.mapTo",
    defaultMessage: "Map to {code} {description}",
    description: "Accessible name of a GIFI code button in the tree",
  },
  noCodes: {
    id: "gifi.mapper.noCodes",
    defaultMessage: "No GIFI code matches your search.",
    description: "Empty state of the GIFI tree",
  },
  noAccounts: {
    id: "gifi.mapper.noAccounts",
    defaultMessage: "Every account is mapped.",
    description: "Empty state of the accounts table with the unmapped filter on",
  },
  mappedDone: {
    id: "gifi.mapper.mappedDone",
    defaultMessage:
      "{done, plural, one {# account mapped} other {# accounts mapped}}{failed, plural, =0 {.} one {, # refused.} other {, # refused.}}",
    description: "Result of a bulk map",
  },
  refusedLine: {
    id: "gifi.mapper.refusedLine",
    defaultMessage: "{code}: {reason}",
    description: "One refused account of a bulk map with the reason",
  },
  loadFailed: {
    id: "gifi.mapper.loadFailed",
    defaultMessage: "The GIFI mappings couldn't be loaded",
    description: "Error state title",
  },
  retry: { id: "gifi.mapper.retry", defaultMessage: "Try again", description: "Retry button" },
  schedule: {
    id: "gifi.mapper.schedule",
    defaultMessage:
      "{schedule, select, 100 {Schedule 100 — Balance sheet} 125 {Schedule 125 — Income statement} other {Schedule {schedule}}}",
    description: "Group heading in the GIFI tree",
  },
  openExport: {
    id: "gifi.mapper.openExport",
    defaultMessage: "Export for T2…",
    description: "Button: open the T2 GIFI export dialog",
  },
  // ---- export dialog (G-07-T10) ----
  exportTitle: {
    id: "gifi.export.title",
    defaultMessage: "Export GIFI for the T2",
    description: "Title of the export dialog",
  },
  exportDescription: {
    id: "gifi.export.description",
    defaultMessage:
      "Schedules 100, 125 and 141 from the tax book. Check the tie-out before you download.",
    description: "Description of the export dialog",
  },
  yearEnd: {
    id: "gifi.export.yearEnd",
    defaultMessage: "Tax year end",
    description: "Label: the year end the export is for",
  },
  tieOutHeading: {
    id: "gifi.export.tieOutHeading",
    defaultMessage: "Tie-out to the tax-book trial balance",
    description: "Heading of the tie-out summary",
  },
  colLine: { id: "gifi.export.colLine", defaultMessage: "Line", description: "Tie-out column" },
  colTaxBook: {
    id: "gifi.export.colTaxBook",
    defaultMessage: "Tax-book TB",
    description: "Tie-out column: the tax-book trial balance figure",
  },
  colExport: {
    id: "gifi.export.colExport",
    defaultMessage: "Export",
    description: "Tie-out column: the exported GIFI figure",
  },
  colDifference: {
    id: "gifi.export.colDifference",
    defaultMessage: "Difference",
    description: "Tie-out column: tax book minus export",
  },
  ties: {
    id: "gifi.export.ties",
    defaultMessage: "Tax-book TB = export",
    description: "Status when every tie-out difference is zero",
  },
  doesNotTie: {
    id: "gifi.export.doesNotTie",
    defaultMessage: "The export doesn't match the tax book",
    description: "Status when a tie-out difference isn't zero",
  },
  balanceCheck: {
    id: "gifi.export.balanceCheck",
    defaultMessage: "Total assets (2599) {amount} = total liabilities and equity (3640) {total}",
    description: "Balance-sheet check line",
  },
  balanceFails: {
    id: "gifi.export.balanceFails",
    defaultMessage: "Total assets (2599) {amount} ≠ total liabilities and equity (3640) {total}",
    description: "Balance-sheet check line when it fails",
  },
  netIncome: {
    id: "gifi.export.netIncome",
    defaultMessage: "Net income after taxes (9999): {amount}",
    description: "Net income line of the summary",
  },
  tbTotals: {
    id: "gifi.export.tbTotals",
    defaultMessage: "Tax-book trial balance on {date}: debits {debit} · credits {credit}",
    description: "The tax-book TB totals",
  },
  blockersHeading: {
    id: "gifi.export.blockersHeading",
    defaultMessage: "Map these accounts before you export",
    description: "Heading of the blocker list in the export dialog",
  },
  blockerLine: {
    id: "gifi.export.blockerLine",
    defaultMessage: "{code} {name} — {amount}",
    description: "One blocking account with its tax-book balance",
  },
  schedule141Heading: {
    id: "gifi.export.schedule141Heading",
    defaultMessage: "Schedule 141 — notes checklist",
    description: "Heading of the Schedule 141 answers",
  },
  schedule141Defaults: {
    id: "gifi.export.schedule141Defaults",
    defaultMessage: "Defaults from {practice}: not saved yet.",
    description: "Note when the Schedule 141 answers are the defaults",
  },
  downloadCsv: {
    id: "gifi.export.downloadCsv",
    defaultMessage: "Download CSV",
    description: "Link: the CSV export",
  },
  downloadGfi: {
    id: "gifi.export.downloadGfi",
    defaultMessage: "Download GIFI file (.gfi)",
    description: "Link: the GIFI flat file for T2 software",
  },
  close: { id: "gifi.export.close", defaultMessage: "Close", description: "Close the dialog" },
  loading: {
    id: "gifi.export.loading",
    defaultMessage: "Preparing the export…",
    description: "Loading text of the export dialog",
  },
  previewFailed: {
    id: "gifi.export.previewFailed",
    defaultMessage: "The export couldn't be prepared",
    description: "Error in the export dialog",
  },
});
