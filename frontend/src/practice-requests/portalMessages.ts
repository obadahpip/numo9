import { defineMessages } from "@/i18n";

/** The client's checklist in the portal (O-03-T11). */
export const p = defineMessages({
  title: {
    id: "portalRequests.title",
    defaultMessage: "Requests from your accountant",
    description: "Heading of the organisation's document requests",
  },
  intro: {
    id: "portalRequests.intro",
    defaultMessage:
      "Your accountant asks for these documents. Each file you send goes to your Documents, tagged with the tax year.",
    description: "Explanation under the heading",
  },
  empty: {
    id: "portalRequests.empty",
    defaultMessage: "You're all caught up: no documents requested.",
    description: "Empty list",
  },
  open: {
    id: "portalRequests.open",
    defaultMessage: "{done} of {total} done",
    description: "A request's progress in the list",
  },
  listMeta: {
    id: "portalRequests.listMeta",
    defaultMessage: "{practice} · {progress}",
    description: "Under a request in the list",
  },
  loading: { id: "portalRequests.loading", defaultMessage: "Loading…", description: "Status" },
  loadFailed: {
    id: "portalRequests.loadFailed",
    defaultMessage: "Your requests couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "portalRequests.retry", defaultMessage: "Try again", description: "Button" },
  dropHere: {
    id: "portalRequests.dropHere",
    defaultMessage: "Drag a file here",
    description: "Upload area (desktop)",
  },
  browse: {
    id: "portalRequests.browse",
    defaultMessage: "Choose a file",
    description: "Button opening the file picker",
  },
  browseLabel: {
    id: "portalRequests.browseLabel",
    defaultMessage: "Choose a file for “{label}”",
    description: "Accessible name of the file picker",
  },
  photo: { id: "portalRequests.photo", defaultMessage: "Take a photo", description: "Button" },
  photoLabel: {
    id: "portalRequests.photoLabel",
    defaultMessage: "Take a photo for “{label}”",
    description: "Accessible name of the camera input",
  },
  replace: {
    id: "portalRequests.replace",
    defaultMessage: "Replace the file",
    description: "Button: send a new file for an item",
  },
  replaceLabel: {
    id: "portalRequests.replaceLabel",
    defaultMessage: "Replace the file for “{label}”",
    description: "Accessible name of the replace picker",
  },
  historyKept: {
    id: "portalRequests.historyKept",
    defaultMessage: "Your earlier file is kept in the history.",
    description: "Under Replace",
  },
  notApplicable: {
    id: "portalRequests.notApplicable",
    defaultMessage: "Not applicable…",
    description: "Button",
  },
  notApplicableLabel: {
    id: "portalRequests.notApplicableLabel",
    defaultMessage: "“{label}” doesn't apply",
    description: "Accessible name of the button and dialog title",
  },
  reasonLabel: {
    id: "portalRequests.reasonLabel",
    defaultMessage: "Tell your accountant why (required)",
    description: "Label in the N/A dialog",
  },
  send: { id: "portalRequests.send", defaultMessage: "Send", description: "Button" },
  uploading: {
    id: "portalRequests.uploading",
    defaultMessage: "Uploading {name}… {percent} %",
    description: "Upload progress",
  },
  uploadProgress: {
    id: "portalRequests.uploadProgress",
    defaultMessage: "Upload of {name}",
    description: "Accessible name of the upload progress bar",
  },
  sent: {
    id: "portalRequests.sent",
    defaultMessage: "{name} sent. Your accountant will check it.",
    description: "After an upload",
  },
  current: {
    id: "portalRequests.current",
    defaultMessage: "Sent: {name}",
    description: "The item's current file",
  },
  checking: {
    id: "portalRequests.checking",
    defaultMessage: "Checking for viruses…",
    description: "The file is being scanned",
  },
  acceptedFile: {
    id: "portalRequests.acceptedFile",
    defaultMessage: "{name} · accepted by your accountant",
    description: "Accepted item",
  },
  accountantSays: {
    id: "portalRequests.accountantSays",
    defaultMessage: "Your accountant: “{comment}”",
    description: "The reviewer's comment on a rejected item",
  },
  youSaid: {
    id: "portalRequests.youSaid",
    defaultMessage: "Not applicable: “{reason}”",
    description: "The client's N/A reason",
  },
  tooLarge: {
    id: "portalRequests.tooLarge",
    defaultMessage: "{name} is larger than 25 MB. Split or compress it and try again.",
    description: "Refused before upload",
  },
  wrongType: {
    id: "portalRequests.wrongType",
    defaultMessage:
      "{name} can't be sent: use PDF, JPG, PNG, HEIC, TIFF, XLSX, DOCX, CSV or a bank file.",
    description: "Refused before upload",
  },
  uploadFailed: {
    id: "portalRequests.uploadFailed",
    defaultMessage: "{name} wasn't sent. Verify your connection and try again.",
    description: "Network failure",
  },
  limits: {
    id: "portalRequests.limits",
    defaultMessage: "PDF, JPG, PNG, HEIC, TIFF, XLSX, DOCX, CSV or bank files · up to 25 MB.",
    description: "Accepted types and size",
  },
  closed: {
    id: "portalRequests.closed",
    defaultMessage: "This request is complete. Thank you!",
    description: "A completed request",
  },
  backToList: {
    id: "portalRequests.backToList",
    defaultMessage: "All requests",
    description: "Link back to the list",
  },
});
