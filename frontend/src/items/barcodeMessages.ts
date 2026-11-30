import { defineMessages } from "@/i18n";

/** The barcode field (H-01-T18): scan button, camera dialog, duplicate warning. */
export const bcm = defineMessages({
  scan: {
    id: "inventory.item.barcode.scan",
    defaultMessage: "Scan",
    description: "Button: open the camera",
  },
  title: {
    id: "inventory.item.barcode.title",
    defaultMessage: "Scan a barcode",
    description: "Camera dialog title",
  },
  body: {
    id: "inventory.item.barcode.body",
    defaultMessage: "Hold the barcode inside the frame. Numo9 fills the field when it reads it.",
    description: "Camera dialog description",
  },
  camera: {
    id: "inventory.item.barcode.camera",
    defaultMessage: "Camera view",
    description: "Accessible name of the camera picture",
  },
  close: {
    id: "inventory.item.barcode.close",
    defaultMessage: "Close",
    description: "Dialog close",
  },
  typeInstead: {
    id: "inventory.item.barcode.typeInstead",
    defaultMessage: "Type it instead",
    description: "Closes the camera dialog",
  },
  noCamera: {
    id: "inventory.item.barcode.noCamera",
    defaultMessage:
      "Numo9 can't use the camera here. Allow camera access in the browser, or type the barcode.",
    description: "The camera couldn't start",
  },
  duplicate: {
    id: "inventory.item.barcode.duplicate",
    defaultMessage: "{code} {name} already has this barcode. Each barcode belongs to one item.",
    description: "Warning while typing a barcode another item has",
  },
  open: {
    id: "inventory.item.barcode.open",
    defaultMessage: "Open it",
    description: "Link to the item that has the barcode",
  },
});
