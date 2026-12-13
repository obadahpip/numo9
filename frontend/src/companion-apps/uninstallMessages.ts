import { defineMessages } from "@/i18n";

/** Uninstall dialog (W-02-T21). */
export const u = defineMessages({
  uninstall: {
    id: "numo9Apps.uninstall.button",
    defaultMessage: "Uninstall",
    description: "Button",
  },
  title: {
    id: "numo9Apps.uninstall.title",
    defaultMessage: "Uninstall {name}?",
    description: "Dialog title",
  },
  stops: { id: "numo9Apps.uninstall.stops", defaultMessage: "What stops", description: "Heading" },
  stays: { id: "numo9Apps.uninstall.stays", defaultMessage: "What stays", description: "Heading" },
  confirm: {
    id: "numo9Apps.uninstall.confirm",
    defaultMessage: "Uninstall now",
    description: "Confirm button",
  },
  working: {
    id: "numo9Apps.uninstall.working",
    defaultMessage: "Uninstalling…",
    description: "Button while saving",
  },
  done: {
    id: "numo9Apps.uninstall.done",
    defaultMessage: "{name} uninstalled",
    description: "Toast",
  },
  failed: {
    id: "numo9Apps.uninstall.failed",
    defaultMessage: "{name} couldn't be uninstalled. Try again in a moment.",
    description: "Generic error",
  },
});
