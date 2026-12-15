import { defineMessages } from "@/i18n";

/** App detail, install consent and upgrade re-consent (W-02-T20). */
export const d = defineMessages({
  back: { id: "numo9Apps.detail.back", defaultMessage: "All Numo9 apps", description: "Link" },
  notFound: {
    id: "numo9Apps.detail.notFound",
    defaultMessage: "This Numo9 app doesn't exist.",
    description: "Error state",
  },
  canDo: {
    id: "numo9Apps.detail.canDo",
    defaultMessage: "What {name} can do",
    description: "Heading of the scope list",
  },
  read: { id: "numo9Apps.detail.read", defaultMessage: "read", description: "Scope access word" },
  write: {
    id: "numo9Apps.detail.write",
    defaultMessage: "write",
    description: "Scope access word",
  },
  billing: { id: "numo9Apps.detail.billing", defaultMessage: "Billing", description: "Heading" },
  install: { id: "numo9Apps.detail.install", defaultMessage: "Install", description: "Button" },
  installShortcut: {
    id: "numo9Apps.detail.installShortcut",
    defaultMessage: "Shortcut: I",
    description: "Hint next to the Install button",
  },
  comingSoon: {
    id: "numo9Apps.detail.comingSoon",
    defaultMessage: "{name} is coming soon: it can't be installed yet.",
    description: "Planned app",
  },
  installedSince: {
    id: "numo9Apps.detail.installedSince",
    defaultMessage: "Installed by {person} on {date} · version {version}",
    description: "Under the heading of an installed app",
  },
  suspendedNote: {
    id: "numo9Apps.detail.suspendedNote",
    defaultMessage:
      "{name} is switched off for this organisation: its calls are refused and its webhooks wait.",
    description: "Banner of a suspended installation",
  },
  sandboxNote: {
    id: "numo9Apps.detail.sandboxNote",
    defaultMessage: "Demo sandbox: this app works only with the demo organisation's data.",
    description: "Banner on a demo organisation",
  },
  consentTitle: {
    id: "numo9Apps.consent.title",
    defaultMessage: "Install {name}?",
    description: "Consent dialog title",
  },
  consentIntro: {
    id: "numo9Apps.consent.intro",
    defaultMessage: "{name} will be able to do exactly this in {organisation}, and nothing else:",
    description: "Consent dialog, above the scope list",
  },
  consentCheck: {
    id: "numo9Apps.consent.check",
    defaultMessage: "I allow {name} to do the things listed above",
    description: "Consent checkbox",
  },
  confirm: {
    id: "numo9Apps.consent.confirm",
    defaultMessage: "Install app",
    description: "Button",
  },
  confirmHint: {
    id: "numo9Apps.consent.confirmHint",
    defaultMessage: "Ctrl+Enter installs once you've ticked the box.",
    description: "Hint in the consent dialog",
  },
  cancel: { id: "numo9Apps.consent.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "numo9Apps.consent.close", defaultMessage: "Close", description: "Dialog × button" },
  installing: {
    id: "numo9Apps.consent.installing",
    defaultMessage: "Installing…",
    description: "Button while saving",
  },
  installed: {
    id: "numo9Apps.consent.installed",
    defaultMessage: "{name} installed",
    description: "Toast",
  },
  failed: {
    id: "numo9Apps.consent.failed",
    defaultMessage: "{name} couldn't be installed. Try again in a moment.",
    description: "Generic error when the server gives no reason",
  },
  upgradeBanner: {
    id: "numo9Apps.upgrade.banner",
    defaultMessage:
      "{name} needs {count, plural, one {one new permission} other {# new permissions}}",
    description: "Banner: a new version asks for new scopes",
  },
  upgradeDeadline: {
    id: "numo9Apps.upgrade.deadline",
    defaultMessage: "The current version keeps working until {date}.",
    description: "Under the upgrade banner",
  },
  review: { id: "numo9Apps.upgrade.review", defaultMessage: "Review", description: "Button" },
  upgradeTitle: {
    id: "numo9Apps.upgrade.title",
    defaultMessage: "New permissions for {name}",
    description: "Re-consent dialog title",
  },
  upgradeIntro: {
    id: "numo9Apps.upgrade.intro",
    defaultMessage: "Version {version} adds:",
    description: "Re-consent dialog, above the added scopes",
  },
  upgradeAll: {
    id: "numo9Apps.upgrade.all",
    defaultMessage: "With them, {name} will be able to:",
    description: "Re-consent dialog, above the full list",
  },
  approve: { id: "numo9Apps.upgrade.approve", defaultMessage: "Approve", description: "Button" },
  approved: {
    id: "numo9Apps.upgrade.approved",
    defaultMessage: "{name} updated to version {version}",
    description: "Toast",
  },
  suspend: { id: "numo9Apps.detail.suspend", defaultMessage: "Switch off", description: "Button" },
  resume: { id: "numo9Apps.detail.resume", defaultMessage: "Turn back on", description: "Button" },
  suspendedToast: {
    id: "numo9Apps.detail.suspendedToast",
    defaultMessage: "{name} switched off",
    description: "Toast",
  },
  resumedToast: {
    id: "numo9Apps.detail.resumedToast",
    defaultMessage: "{name} turned back on",
    description: "Toast",
  },
  toastRegion: {
    id: "numo9Apps.toastRegion",
    defaultMessage: "Notifications ({hotkey})",
    description: "Toast region name",
  },
});
