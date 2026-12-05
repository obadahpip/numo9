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
});
