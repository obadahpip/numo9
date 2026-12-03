import { defineMessages } from "@/i18n";

/** Analytics card of the inventory settings (H-10-T09, wireframe H-10.3 markers 6–10). */
export const asm = defineMessages({
  title: {
    id: "inventory.analyticsSettings.title",
    defaultMessage: "Analytics",
    description: "Heading of the analytics card in the inventory settings",
  },
  lead: {
    id: "inventory.analyticsSettings.lead",
    defaultMessage:
      "Thresholds of the ABC classes (Best sellers) and of the movement classes (Movement & cover).",
    description: "Lead of the card",
  },
  abcHeading: {
    id: "inventory.analyticsSettings.abcHeading",
    defaultMessage: "ABC classes (share of revenue)",
    description: "Group heading",
  },
  abcA: {
    id: "inventory.analyticsSettings.abcA",
    defaultMessage: "Class A %",
    description: "Field label",
  },
  abcB: {
    id: "inventory.analyticsSettings.abcB",
    defaultMessage: "Class B %",
    description: "Field label",
  },
  abcC: {
    id: "inventory.analyticsSettings.abcC",
    defaultMessage: "Class C %: {value} (the rest)",
    description: "The computed class C share",
  },
  movementHeading: {
    id: "inventory.analyticsSettings.movementHeading",
    defaultMessage: "Movement classes",
    description: "Group heading",
  },
  dead: {
    id: "inventory.analyticsSettings.dead",
    defaultMessage: "Dead: no sale for (days, while stock is on hand)",
    description: "Field label",
  },
  slow: {
    id: "inventory.analyticsSettings.slow",
    defaultMessage: "Slow: cover above (days)",
    description: "Field label",
  },
  fast: {
    id: "inventory.analyticsSettings.fast",
    defaultMessage: "Fast: cover at most (days, while selling)",
    description: "Field label",
  },
  normalHelp: {
    id: "inventory.analyticsSettings.normalHelp",
    defaultMessage: "Normal: everything else. Fast must be below Slow.",
    description: "Help under the thresholds",
  },
  windowHeading: {
    id: "inventory.analyticsSettings.windowHeading",
    defaultMessage: "Default window",
    description: "Group heading",
  },
  windowOption: {
    id: "inventory.analyticsSettings.windowOption",
    defaultMessage: "{days} days",
    description: "A window choice",
  },
  excludeStockouts: {
    id: "inventory.analyticsSettings.excludeStockouts",
    defaultMessage: "Exclude stock-out days by default",
    description: "Checkbox",
  },
  auditNote: {
    id: "inventory.analyticsSettings.auditNote",
    defaultMessage:
      "Changes are recorded in the audit log (who, when, before → after) and need the permission to manage inventory analytics.",
    description: "Note above the save button",
  },
  save: {
    id: "inventory.analyticsSettings.save",
    defaultMessage: "Save",
    description: "Button",
  },
  saved: {
    id: "inventory.analyticsSettings.saved",
    defaultMessage: "Saved. The change is in the audit log.",
    description: "Status after saving",
  },
  failed: {
    id: "inventory.analyticsSettings.failed",
    defaultMessage: "The settings weren't saved. Try again.",
    description: "Generic failure",
  },
  loading: {
    id: "inventory.analyticsSettings.loading",
    defaultMessage: "Loading the analytics settings…",
    description: "Loading status",
  },
});
