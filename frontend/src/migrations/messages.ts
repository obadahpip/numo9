import { defineMessages } from "@/i18n";

/** Practice migrations board (T-01-T52). */
export const mm = defineMessages({
  title: {
    id: "migrations.title",
    defaultMessage: "Migrations from Xero",
    description: "Page heading",
  },
  crumb: { id: "migrations.crumb", defaultMessage: "Migrations", description: "Breadcrumb" },
  intro: {
    id: "migrations.intro",
    defaultMessage:
      "Client organisations moving their books from Xero: where each one is, its difference with Xero and how ready it is to finalise.",
    description: "Text under the heading",
  },
  stages: { id: "migrations.stages", defaultMessage: "Stages", description: "Chips group name" },
  all: { id: "migrations.all", defaultMessage: "All ({count, number})", description: "Chip" },
  stageChip: {
    id: "migrations.stageChip",
    defaultMessage: "{stage} ({count, number})",
    description: "Chip",
  },
  empty: {
    id: "migrations.empty",
    defaultMessage: "No client organisation is moving from Xero.",
    description: "Empty state",
  },
  colOrganisation: {
    id: "migrations.colOrganisation",
    defaultMessage: "Organisation",
    description: "Column",
  },
  colStage: { id: "migrations.colStage", defaultMessage: "Stage", description: "Column" },
  colConversion: {
    id: "migrations.colConversion",
    defaultMessage: "Conversion date",
    description: "Column",
  },
  colDifference: {
    id: "migrations.colDifference",
    defaultMessage: "Difference with Xero",
    description: "Column",
  },
  noDifference: {
    id: "migrations.noDifference",
    defaultMessage: "Not compared yet",
    description: "Difference cell before any tie-out",
  },
  colReadiness: { id: "migrations.colReadiness", defaultMessage: "Ready", description: "Column" },
  readiness: {
    id: "migrations.readiness",
    defaultMessage: "{percent, number}%",
    description: "Readiness cell",
  },
  open: {
    id: "migrations.open",
    defaultMessage: "Open {name}'s import",
    description: "Link to the wizard",
  },
  draft: { id: "migrations.stage.draft", defaultMessage: "Files", description: "Stage" },
  checked: {
    id: "migrations.stage.checked",
    defaultMessage: "Files checked",
    description: "Stage",
  },
  mapped: { id: "migrations.stage.mapped", defaultMessage: "Reviewed", description: "Stage" },
  dry_run: { id: "migrations.stage.dryRun", defaultMessage: "Dry run", description: "Stage" },
  importing: {
    id: "migrations.stage.importing",
    defaultMessage: "Importing",
    description: "Stage",
  },
  imported: { id: "migrations.stage.imported", defaultMessage: "Imported", description: "Stage" },
  finalised: {
    id: "migrations.stage.finalised",
    defaultMessage: "Finalised",
    description: "Stage",
  },
  undone: { id: "migrations.stage.undone", defaultMessage: "Undone", description: "Stage" },
});
