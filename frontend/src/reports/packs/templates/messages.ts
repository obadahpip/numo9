import { defineMessages } from "@/i18n";

/** Engagement template editor (K-06-T10, wireframe K-06.2). */
export const tm = defineMessages({
  title: {
    id: "reports.engagementTemplates.title",
    defaultMessage: "Engagement templates",
    description: "Title of the engagement templates screen",
  },
  intro: {
    id: "reports.engagementTemplates.intro",
    defaultMessage:
      "Numo9's own wording for Notice to reader (legacy), Compilation (CSRS 4200) and Review engagement reports. Copy one into your practice to edit it; published versions never change.",
    description: "Sentence under the title",
  },
  back: {
    id: "reports.engagementTemplates.back",
    defaultMessage: "Management packs",
    description: "Link back to the packs",
  },
  versions: {
    id: "reports.engagementTemplates.versions",
    defaultMessage: "Versions",
    description: "Heading of the versions list",
  },
  version: {
    id: "reports.engagementTemplates.version",
    defaultMessage: "{owner} v{version} · {status}",
    description: "A version in the list",
  },
  statusDraft: {
    id: "reports.engagementTemplates.statusDraft",
    defaultMessage: "Draft",
    description: "Template status",
  },
  statusPublished: {
    id: "reports.engagementTemplates.statusPublished",
    defaultMessage: "Published",
    description: "Template status",
  },
  statusSuperseded: {
    id: "reports.engagementTemplates.statusSuperseded",
    defaultMessage: "Superseded",
    description: "Template status",
  },
  inUse: {
    id: "reports.engagementTemplates.inUse",
    defaultMessage: "Used in this organisation's packs",
    description: "Badge on the version packs print",
  },
  pending: {
    id: "reports.engagementTemplates.pending",
    defaultMessage: "Numo9 wording · pending client review",
    description: "Badge on Numo9's wording awaiting the client's review",
  },
  approved: {
    id: "reports.engagementTemplates.approved",
    defaultMessage: "Numo9 wording · approved",
    description: "Badge on Numo9's wording the client approved",
  },
  placeholders: {
    id: "reports.engagementTemplates.placeholders",
    defaultMessage: "Placeholders",
    description: "Heading of the placeholder chips",
  },
  insert: {
    id: "reports.engagementTemplates.insert",
    defaultMessage: "Insert {label}",
    description: "Inserts a placeholder chip",
  },
  noValue: {
    id: "reports.engagementTemplates.noValue",
    defaultMessage: "No value yet",
    description: "A placeholder without a value for this organisation",
  },
  text: {
    id: "reports.engagementTemplates.text",
    defaultMessage: "Text",
    description: "Label of the template text editor",
  },
  name: {
    id: "reports.engagementTemplates.name",
    defaultMessage: "Name",
    description: "Template name",
  },
  unknownChip: {
    id: "reports.engagementTemplates.unknownChip",
    defaultMessage: "Unknown: {name}",
    description: "Chip of an unknown placeholder",
  },
  unknownBanner: {
    id: "reports.engagementTemplates.unknownBanner",
    defaultMessage:
      "Unknown placeholder “{name}” on line {line}: remove it or choose a placeholder. Publishing is blocked until it's fixed.",
    description: "Error for an unknown placeholder",
  },
  readOnly: {
    id: "reports.engagementTemplates.readOnly",
    defaultMessage: "This version can't be changed. Copy it into your practice to edit it.",
    description: "Note on a published or Numo9 version",
  },
  copy: {
    id: "reports.engagementTemplates.copy",
    defaultMessage: "Edit as a practice version",
    description: "Creates the practice's draft from this version",
  },
  save: {
    id: "reports.engagementTemplates.save",
    defaultMessage: "Save draft",
    description: "Saves the draft",
  },
  saved: {
    id: "reports.engagementTemplates.saved",
    defaultMessage: "Draft saved.",
    description: "Status after saving",
  },
  preview: {
    id: "reports.engagementTemplates.preview",
    defaultMessage: "Preview",
    description: "Renders the text for this organisation",
  },
  previewTitle: {
    id: "reports.engagementTemplates.previewTitle",
    defaultMessage: "Preview for this organisation",
    description: "Heading of the preview",
  },
  missing: {
    id: "reports.engagementTemplates.missing",
    defaultMessage: "No value for: {names}",
    description: "Placeholders without a value in the preview",
  },
  publish: {
    id: "reports.engagementTemplates.publish",
    defaultMessage: "Publish",
    description: "Publishes the draft",
  },
  published: {
    id: "reports.engagementTemplates.published",
    defaultMessage: "Published: packs now use this version.",
    description: "Status after publishing",
  },
  failed: {
    id: "reports.engagementTemplates.failed",
    defaultMessage: "The engagement templates couldn't be loaded.",
    description: "Error loading templates",
  },
  retry: {
    id: "reports.engagementTemplates.retry",
    defaultMessage: "Try again",
    description: "Retry",
  },
  actionFailed: {
    id: "reports.engagementTemplates.actionFailed",
    defaultMessage: "That didn't work: {reason}",
    description: "A request failed with the server's reason",
  },
  unknownError: {
    id: "reports.engagementTemplates.unknownError",
    defaultMessage: "Please try again.",
    description: "Fallback reason",
  },
  frenchLater: {
    id: "reports.engagementTemplates.frenchLater",
    defaultMessage: "French wording comes in Phase 6.",
    description: "Note on languages",
  },
});
