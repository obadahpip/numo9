import { defineMessages } from "@/i18n";

/** Console › Companion apps (W-02-T23): the registry of Numo9-owned apps. */
export const c = defineMessages({
  title: {
    id: "console.companionApps.title",
    defaultMessage: "Companion apps",
    description: "Heading",
  },
  crumb: {
    id: "console.companionApps.crumb",
    defaultMessage: "Platform console · Companion apps",
    description: "Breadcrumb",
  },
  intro: {
    id: "console.companionApps.intro",
    defaultMessage:
      "Numo9's own apps only: register a manifest, approve its version, link it to its product, and switch an app off at once if needed. Third-party publishers can't be registered.",
    description: "Under the heading",
  },
  loadFailed: {
    id: "console.companionApps.loadFailed",
    defaultMessage: "The registry couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "console.companionApps.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "console.companionApps.empty",
    defaultMessage: "No apps registered yet. Register Numo9 Bank's manifest below.",
    description: "Empty registry",
  },
  app: { id: "console.companionApps.col.app", defaultMessage: "App", description: "Column" },
  status: {
    id: "console.companionApps.col.status",
    defaultMessage: "Status",
    description: "Column",
  },
  version: {
    id: "console.companionApps.col.version",
    defaultMessage: "Version",
    description: "Column",
  },
  installs: {
    id: "console.companionApps.col.installs",
    defaultMessage: "Installations",
    description: "Column (demo sandboxes not counted)",
  },
  switchedOff: {
    id: "console.companionApps.switchedOff",
    defaultMessage: "Switched off",
    description: "Kill-switch state chip",
  },
  draft: {
    id: "console.companionApps.status.draft",
    defaultMessage: "Draft",
    description: "Status",
  },
  available: {
    id: "console.companionApps.status.available",
    defaultMessage: "Available",
    description: "Status",
  },
  planned: {
    id: "console.companionApps.status.planned",
    defaultMessage: "Planned",
    description: "Status",
  },
  retired: {
    id: "console.companionApps.status.retired",
    defaultMessage: "Retired",
    description: "Status",
  },
  approved: {
    id: "console.companionApps.status.approved",
    defaultMessage: "Approved",
    description: "Version status",
  },
  register: {
    id: "console.companionApps.register",
    defaultMessage: "Register manifest",
    description: "Heading and button",
  },
  manifest: {
    id: "console.companionApps.manifest",
    defaultMessage: "Manifest (JSON)",
    description: "Field label",
  },
  manifestHint: {
    id: "console.companionApps.manifestHint",
    defaultMessage:
      "Checked as you type: scopes, feature keys, French texts, publisher. Ctrl+S registers it.",
    description: "Field hint",
  },
  lintOk: {
    id: "console.companionApps.lintOk",
    defaultMessage: "The manifest passes every check.",
    description: "Lint result",
  },
  lintProblems: {
    id: "console.companionApps.lintProblems",
    defaultMessage: "{count, plural, one {# problem} other {# problems}} to fix",
    description: "Lint result heading",
  },
  badJson: {
    id: "console.companionApps.badJson",
    defaultMessage: "This isn't valid JSON yet.",
    description: "Lint result",
  },
  registered: {
    id: "console.companionApps.registered",
    defaultMessage: "{name} {version} registered as a draft. Approve it to make it live.",
    description: "Status message",
  },
  open: { id: "console.companionApps.open", defaultMessage: "Open {name}", description: "Link" },
  back: {
    id: "console.companionApps.back",
    defaultMessage: "All companion apps",
    description: "Link",
  },
  product: {
    id: "console.companionApps.product",
    defaultMessage: "Product {code} · founding offer: {founding} · add-on: {price}",
    description: "App summary line",
  },
  yes: {
    id: "console.companionApps.yes",
    defaultMessage: "included",
    description: "Founding flag value",
  },
  no: {
    id: "console.companionApps.no",
    defaultMessage: "not included",
    description: "Founding flag value",
  },
  notSold: {
    id: "console.companionApps.notSold",
    defaultMessage: "not sold",
    description: "Price value",
  },
  price: {
    id: "console.companionApps.price",
    defaultMessage: "CAD {price}/month",
    description: "Price value",
  },
  changeStatus: {
    id: "console.companionApps.changeStatus",
    defaultMessage: "App status",
    description: "Select label",
  },
  killSwitch: {
    id: "console.companionApps.killSwitch",
    defaultMessage: "Kill switch: refuse every installation's calls now",
    description: "Switch label",
  },
  killReason: {
    id: "console.companionApps.killReason",
    defaultMessage: "Reason (shown in the audit log)",
    description: "Field label",
  },
  versions: {
    id: "console.companionApps.versions",
    defaultMessage: "Versions",
    description: "Heading",
  },
  approve: {
    id: "console.companionApps.approve",
    defaultMessage: "Approve version",
    description: "Button",
  },
  approvedBy: {
    id: "console.companionApps.approvedBy",
    defaultMessage: "Approved by {name} on {date}",
    description: "Version line",
  },
  versionOff: {
    id: "console.companionApps.versionOff",
    defaultMessage: "Switch this version off",
    description: "Switch label",
  },
  newVersion: {
    id: "console.companionApps.newVersion",
    defaultMessage: "New version",
    description: "Heading",
  },
  installations: {
    id: "console.companionApps.installations",
    defaultMessage: "Installations",
    description: "Heading",
  },
  organisation: {
    id: "console.companionApps.col.organisation",
    defaultMessage: "Organisation",
    description: "Column",
  },
  sandbox: {
    id: "console.companionApps.sandbox",
    defaultMessage: "demo sandbox",
    description: "Chip",
  },
  noInstallations: {
    id: "console.companionApps.noInstallations",
    defaultMessage: "No organisation has installed this app.",
    description: "Empty table",
  },
  saved: { id: "console.companionApps.saved", defaultMessage: "Saved.", description: "Status" },
});
