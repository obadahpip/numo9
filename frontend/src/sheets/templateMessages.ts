import { defineMessages } from "@/i18n";

/** Sheets templates and versioning (L-03): gallery, versions, sign-off chips, period lock. */
export const tm = defineMessages({
  locked: {
    id: "sheets.lock.title",
    defaultMessage: "Read-only: this sheet's period is locked.",
    description: "Banner title on a sheet of a locked GL period",
  },
  lockedHint: {
    id: "sheets.lock.hint",
    defaultMessage: "To change it, unlock the period in Settings › Lock dates.",
    description: "Banner hint",
  },
  openLockDates: {
    id: "sheets.lock.open",
    defaultMessage: "Open lock dates",
    description: "Link to the lock dates settings",
  },
  galleryTitle: {
    id: "sheets.templates.title",
    defaultMessage: "Templates",
    description: "Page title of the template gallery",
  },
  galleryFailed: {
    id: "sheets.templates.failed",
    defaultMessage: "The templates couldn't be loaded.",
    description: "Error state",
  },
  fromTemplate: {
    id: "sheets.templates.fromTemplate",
    defaultMessage: "New from template",
    description: "Link from the sheets list to the gallery",
  },
  search: {
    id: "sheets.templates.search",
    defaultMessage: "Search templates",
    description: "Search field label",
  },
  scopeGroup: {
    id: "sheets.templates.scopeGroup",
    defaultMessage: "Show templates",
    description: "Accessible name of the scope chips",
  },
  scope: {
    id: "sheets.templates.scope",
    defaultMessage:
      "{scope, select, builtin {Built-in} practice {Practice} organisation {This organisation} other {All}} {count, number}",
    description: "Scope chip with its count",
  },
  scopeOf: {
    id: "sheets.templates.scopeOf",
    defaultMessage:
      "{scope, select, builtin {Built-in} practice {{owner}} other {This organisation}} · v{version, number}",
    description: "Card subtitle: who publishes the template and its version",
  },
  versionOf: {
    id: "sheets.templates.versionOf",
    defaultMessage: "Published version {version, number} — published versions never change",
    description: "Panel subtitle",
  },
  none: {
    id: "sheets.templates.none",
    defaultMessage: "No template matches.",
    description: "Empty state",
  },
  month: { id: "sheets.templates.month", defaultMessage: "Month", description: "Field label" },
  sheetName: {
    id: "sheets.templates.sheetName",
    defaultMessage: "Sheet name",
    description: "Field label",
  },
  badPeriod: {
    id: "sheets.templates.badPeriod",
    defaultMessage: "Choose a first and a last day; the first can't be after the last.",
    description: "Validation message",
  },
  defaultName: {
    id: "sheets.templates.defaultName",
    defaultMessage: "{template} — {end}",
    description: "Placeholder of the sheet name: template name and period end",
  },
  create: { id: "sheets.templates.create", defaultMessage: "Create sheet", description: "Button" },
  createFailed: {
    id: "sheets.templates.createFailed",
    defaultMessage: "The sheet couldn't be created.",
    description: "Error",
  },
  signoffs: {
    id: "sheets.signoff.group",
    defaultMessage: "Sign-off",
    description: "Accessible name of the sign-off chips",
  },
  signed: {
    id: "sheets.signoff.signed",
    defaultMessage: "{role, select, reviewed {Reviewed} other {Prepared}} by {name} · {when}",
    description: "Sign-off chip",
  },
  notSigned: {
    id: "sheets.signoff.notSigned",
    defaultMessage: "{role, select, reviewed {Reviewed} other {Prepared}} — not yet",
    description: "Sign-off chip before signing",
  },
  signAction: {
    id: "sheets.signoff.action",
    defaultMessage: "{role, select, reviewed {Review} other {Prepare}}",
    description: "Sign-off button",
  },
  signFailed: {
    id: "sheets.signoff.failed",
    defaultMessage: "The sign-off couldn't be saved.",
    description: "Error",
  },
  cleared: {
    id: "sheets.signoff.cleared",
    defaultMessage:
      "Sign-offs cleared: the sheet changed after it was signed off. Prepare and review it again.",
    description: "Notice after an edit cleared the sign-offs",
  },
  versions: { id: "sheets.versions.title", defaultMessage: "Versions", description: "Panel title" },
  versionsButton: {
    id: "sheets.versions.button",
    defaultMessage: "Versions",
    description: "Toolbar button opening the version timeline",
  },
  versionsFailed: {
    id: "sheets.versions.failed",
    defaultMessage: "The versions couldn't be loaded.",
    description: "Error",
  },
  noVersions: {
    id: "sheets.versions.none",
    defaultMessage: "No versions yet: a save point or a sign-off stores one.",
    description: "Empty state",
  },
  versionTitle: {
    id: "sheets.versions.item",
    defaultMessage:
      "v{number, number} · {reason, select, prepared {Prepared} reviewed {Reviewed} created {Created from template} other {Save point}}{name, select, none {} other { — {name}}}",
    description: "Timeline item title",
  },
  savePoint: {
    id: "sheets.versions.savePoint",
    defaultMessage: "Save point",
    description: "Button",
  },
  savePointTitle: {
    id: "sheets.versions.savePointTitle",
    defaultMessage: "New save point",
    description: "Dialog title",
  },
  reason: {
    id: "sheets.versions.reason",
    defaultMessage: "Reason (shown in the timeline)",
    description: "Field label",
  },
  cancel: { id: "sheets.versions.cancel", defaultMessage: "Cancel", description: "Button" },
  saveFailed: {
    id: "sheets.versions.saveFailed",
    defaultMessage: "The save point couldn't be stored.",
    description: "Error",
  },
  restore: {
    id: "sheets.versions.restore",
    defaultMessage: "Restore as a copy",
    description: "Button on a version",
  },
  restored: {
    id: "sheets.versions.restored",
    defaultMessage: "Restored as a new sheet: {name}.",
    description: "Status after restoring",
  },
  openCopy: {
    id: "sheets.versions.openCopy",
    defaultMessage: "Open the copy",
    description: "Link to the restored copy",
  },
  restoreFailed: {
    id: "sheets.versions.restoreFailed",
    defaultMessage: "The version couldn't be restored.",
    description: "Error",
  },
});
