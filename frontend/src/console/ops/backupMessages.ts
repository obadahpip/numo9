import { defineMessages } from "@/i18n";

/** Console → Operations › Backups & restores (S-05-T09). */
export const b = defineMessages({
  title: {
    id: "console.ops.backups.title",
    defaultMessage: "Backups & restores",
    description: "Heading",
  },
  intro: {
    id: "console.ops.backups.intro",
    defaultMessage:
      "Encrypted database and document backups, point-in-time recovery and restore drills. Updated {time}.",
    description: "Under the heading",
  },
  statusGreen: {
    id: "console.ops.backups.status.green",
    defaultMessage: "Backups are healthy",
    description: "Traffic light: green",
  },
  statusAmber: {
    id: "console.ops.backups.status.amber",
    defaultMessage: "Backups need attention",
    description: "Traffic light: amber",
  },
  statusRed: {
    id: "console.ops.backups.status.red",
    defaultMessage: "Backups are failing",
    description: "Traffic light: red",
  },
  reasonFailed: {
    id: "console.ops.backups.reason.failed",
    defaultMessage: "The last {what} failed.",
    description: "Why the status isn't green",
  },
  reasonNever: {
    id: "console.ops.backups.reason.never",
    defaultMessage: "No {what} has been recorded yet.",
    description: "Why the status isn't green",
  },
  reasonLate: {
    id: "console.ops.backups.reason.late",
    defaultMessage: "The last successful {what} is more than 26 hours old.",
    description: "Why the status isn't green",
  },
  reasonStale: {
    id: "console.ops.backups.reason.stale",
    defaultMessage: "No successful {what} for more than 48 hours.",
    description: "Why the status isn't green",
  },
  reasonOld: {
    id: "console.ops.backups.reason.old",
    defaultMessage: "The last {what} is more than 6 months old.",
    description: "Why the status isn't green",
  },
  what_database: {
    id: "console.ops.backups.what.database",
    defaultMessage: "database backup",
    description: "Used in a reason sentence",
  },
  what_documents: {
    id: "console.ops.backups.what.documents",
    defaultMessage: "documents backup",
    description: "Used in a reason sentence",
  },
  what_verify: {
    id: "console.ops.backups.what.verify",
    defaultMessage: "backup verification",
    description: "Used in a reason sentence",
  },
  what_drill: {
    id: "console.ops.backups.what.drill",
    defaultMessage: "restore drill",
    description: "Used in a reason sentence",
  },
  lastBackup: {
    id: "console.ops.backups.lastBackup",
    defaultMessage: "Last backup",
    description: "Tile",
  },
  pitr: {
    id: "console.ops.backups.pitr",
    defaultMessage: "Point-in-time recovery window",
    description: "Tile",
  },
  pitrRange: {
    id: "console.ops.backups.pitrRange",
    defaultMessage: "From {start} to now (continuous)",
    description: "PITR window",
  },
  nextRun: {
    id: "console.ops.backups.nextRun",
    defaultMessage: "Next scheduled",
    description: "Tile",
  },
  lastVerify: {
    id: "console.ops.backups.lastVerify",
    defaultMessage: "Last verification",
    description: "Tile",
  },
  lastDrill: {
    id: "console.ops.backups.lastDrill",
    defaultMessage: "Last restore drill",
    description: "Tile",
  },
  drillDuration: {
    id: "console.ops.backups.drillDuration",
    defaultMessage: "Took {minutes, plural, one {# minute} other {# minutes}}",
    description: "Restore drill duration",
  },
  none: {
    id: "console.ops.backups.none",
    defaultMessage: "None yet",
    description: "No run recorded",
  },
  succeeded: {
    id: "console.ops.backups.succeeded",
    defaultMessage: "Succeeded",
    description: "Run outcome",
  },
  failed: {
    id: "console.ops.backups.failed",
    defaultMessage: "Failed",
    description: "Run outcome",
  },
  kindAt: {
    id: "console.ops.backups.kindAt",
    defaultMessage: "{kind} · {time}",
    description: "Which run and when",
  },
  kind_full: {
    id: "console.ops.backups.kind.full",
    defaultMessage: "Full database backup",
    description: "Backup kind",
  },
  kind_diff: {
    id: "console.ops.backups.kind.diff",
    defaultMessage: "Differential database backup",
    description: "Backup kind",
  },
  kind_documents: {
    id: "console.ops.backups.kind.documents",
    defaultMessage: "Documents backup",
    description: "Backup kind",
  },
  kind_verify: {
    id: "console.ops.backups.kind.verify",
    defaultMessage: "Backup verification",
    description: "Backup kind",
  },
  kind_archive: {
    id: "console.ops.backups.kind.archive",
    defaultMessage: "Archive copy",
    description: "Backup kind",
  },
  kind_drill: {
    id: "console.ops.backups.kind.drill",
    defaultMessage: "Restore drill",
    description: "Backup kind",
  },
  retentionHeading: {
    id: "console.ops.backups.retentionHeading",
    defaultMessage: "Retention",
    description: "Section heading",
  },
  tier_daily: {
    id: "console.ops.backups.tier.daily",
    defaultMessage: "Daily backups and point-in-time recovery: 35 days",
    description: "Retention tier",
  },
  tier_weekly_full: {
    id: "console.ops.backups.tier.weeklyFull",
    defaultMessage: "Weekly full backups: 5 weeks",
    description: "Retention tier",
  },
  tier_monthly: {
    id: "console.ops.backups.tier.monthly",
    defaultMessage: "Monthly copies: 13 months",
    description: "Retention tier",
  },
  tier_yearly: {
    id: "console.ops.backups.tier.yearly",
    defaultMessage: "Yearly copies: 7 years, locked against deletion (CRA requires 6)",
    description: "Retention tier",
  },
  runsHeading: {
    id: "console.ops.backups.runsHeading",
    defaultMessage: "Recent runs",
    description: "Section heading",
  },
  noRuns: {
    id: "console.ops.backups.noRuns",
    defaultMessage: "No backup run has been reported yet.",
    description: "Empty runs table",
  },
  colKind: { id: "console.ops.backups.col.kind", defaultMessage: "Run", description: "Column" },
  colOutcome: {
    id: "console.ops.backups.col.outcome",
    defaultMessage: "Outcome",
    description: "Column",
  },
  colFinished: {
    id: "console.ops.backups.col.finished",
    defaultMessage: "Finished",
    description: "Column",
  },
  colDuration: {
    id: "console.ops.backups.col.duration",
    defaultMessage: "Duration",
    description: "Column",
  },
  colDetail: {
    id: "console.ops.backups.col.detail",
    defaultMessage: "Detail",
    description: "Column",
  },
  minutes: {
    id: "console.ops.backups.minutes",
    defaultMessage: "{minutes, plural, one {# min} other {# min}}",
    description: "A duration in minutes",
  },
  loading: {
    id: "console.ops.backups.loading",
    defaultMessage: "Reading backup status…",
    description: "While loading",
  },
  loadFailed: {
    id: "console.ops.backups.loadFailed",
    defaultMessage: "We couldn't load the backup status",
    description: "Error state",
  },
  retry: { id: "console.ops.backups.retry", defaultMessage: "Try again", description: "Button" },
});
