import { defineMessages } from "@/i18n";

/** Console → UAT sheet → sign-off block and exports (T-02-T05). */
export const s = defineMessages({
  title: {
    id: "console.uat.signoff.title",
    defaultMessage: "Sign-off",
    description: "Section heading",
  },
  exportXlsx: {
    id: "console.uat.signoff.exportXlsx",
    defaultMessage: "Export XLSX",
    description: "Download link",
  },
  exportPdf: {
    id: "console.uat.signoff.exportPdf",
    defaultMessage: "Export PDF",
    description: "Download link",
  },
  exportHint: {
    id: "console.uat.signoff.exportHint",
    defaultMessage:
      "The rows shown above, with the evidence index and this sign-off block, for the acceptance package.",
    description: "Next to the export links",
  },
  delivered: {
    id: "console.uat.signoff.delivered",
    defaultMessage: "Delivered to the client on",
    description: "Field / term",
  },
  deemed: {
    id: "console.uat.signoff.deemed",
    defaultMessage: "Deemed accepted on, without a response (10 business days)",
    description: "Term (Agreement 7.4)",
  },
  notRecorded: {
    id: "console.uat.signoff.notRecorded",
    defaultMessage: "Not recorded",
    description: "Empty date",
  },
  saveDelivered: {
    id: "console.uat.signoff.saveDelivered",
    defaultMessage: "Save delivery date",
    description: "Button",
  },
  decision: {
    id: "console.uat.signoff.decision",
    defaultMessage: "Decision",
    description: "Radio group",
  },
  accept: {
    id: "console.uat.signoff.accept",
    defaultMessage: "Accepted: every row passed (or waits for client input)",
    description: "Decision",
  },
  acceptMinor: {
    id: "console.uat.signoff.acceptMinor",
    defaultMessage: "Accepted with minor defects (list them below)",
    description: "Decision",
  },
  minor: {
    id: "console.uat.signoff.minor",
    defaultMessage: "Minor defects the client accepts",
    description: "Field",
  },
  name: {
    id: "console.uat.signoff.name",
    defaultMessage: "Your full name (typed signature)",
    description: "Field",
  },
  dateLine: {
    id: "console.uat.signoff.dateLine",
    defaultMessage: "Signed on {date}",
    description: "Hint under the name",
  },
  sign: { id: "console.uat.signoff.sign", defaultMessage: "Sign off", description: "Button" },
  signedLine: {
    id: "console.uat.signoff.signedLine",
    defaultMessage: "Accepted and signed by {name} on {date}.",
    description: "Signature line",
  },
  signedMinorLine: {
    id: "console.uat.signoff.signedMinorLine",
    defaultMessage: "Accepted with minor defects and signed by {name} on {date}:",
    description: "Signature line, followed by the list",
  },
  waiting: {
    id: "console.uat.signoff.waiting",
    defaultMessage: "Waiting for the client's decision-maker to sign.",
    description: "For testers",
  },
  failed: {
    id: "console.uat.signoff.failed",
    defaultMessage: "That didn't save. Try again.",
    description: "Generic error",
  },
});
