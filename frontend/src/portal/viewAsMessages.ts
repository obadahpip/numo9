import { defineMessages } from "@/i18n";

/** "View as client" for practice staff (O-05-T16). */
export const pw = defineMessages({
  offer: {
    id: "portalViewAs.offer",
    defaultMessage:
      "You work on this organisation for your practice: you can view its portal as the client, read-only.",
    description: "Shown to practice staff who open a client's portal",
  },
  start: {
    id: "portalViewAs.start",
    defaultMessage: "View as the client",
    description: "Button: start view as client",
  },
  notice: {
    id: "portalViewAs.notice",
    defaultMessage:
      "Viewing as the client — read-only ({practice}). Changes are blocked and this view is recorded in the audit log.",
    description: "Notice at the top while viewing as the client",
  },
  exit: {
    id: "portalViewAs.exit",
    defaultMessage: "Exit the client view",
    description: "Button: stop viewing as the client",
  },
  failed: {
    id: "portalViewAs.failed",
    defaultMessage: "The client view couldn't be opened.",
    description: "Error",
  },
});
