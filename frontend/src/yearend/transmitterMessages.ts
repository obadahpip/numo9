import { defineMessages } from "@/i18n";

/** Transmitter settings panel of the Payroll settings (N-08-T04, wireframe N-08.1 marker 6). */
export const tm = defineMessages({
  title: {
    id: "yearend.transmitter.title",
    defaultMessage: "Year-end transmitter",
    description: "Heading of the panel with the T619 transmitter settings",
  },
  intro: {
    id: "yearend.transmitter.intro",
    defaultMessage:
      "Printed on the T619 transmittal of your T4, T4A and T5 returns. The CRA contacts this person about the file. Numo9 prepares the files; you upload them yourself.",
    description: "Explanation under the panel heading",
  },
  number: {
    id: "yearend.transmitter.number",
    defaultMessage: "Transmitter number",
    description: "Field label",
  },
  numberHint: {
    id: "yearend.transmitter.numberHint",
    defaultMessage:
      "MM followed by 6 digits, or the account number you file under (for example 123456789RP0001).",
    description: "Help text under the transmitter number field",
  },
  numberKind: {
    id: "yearend.transmitter.numberKind",
    defaultMessage:
      "Recognised as: {kind, select, mm {CRA transmitter number} bn15 {program account (BN15)} bn9 {business number (BN9)} trust {trust account} nr4 {NR4 account} other {—}}",
    description: "Which kind of number was recognised",
  },
  type: {
    id: "yearend.transmitter.type",
    defaultMessage: "Whose returns you transmit",
    description: "Field label (transmitter type)",
  },
  name: {
    id: "yearend.transmitter.name",
    defaultMessage: "Transmitter name",
    description: "Field label",
  },
  language: {
    id: "yearend.transmitter.language",
    defaultMessage: "Filing language",
    description: "Field label",
  },
  contact: {
    id: "yearend.transmitter.contact",
    defaultMessage: "Technical contact",
    description: "Group heading of the contact fields",
  },
  contactName: {
    id: "yearend.transmitter.contactName",
    defaultMessage: "Contact name",
    description: "Field label",
  },
  contactPhone: {
    id: "yearend.transmitter.contactPhone",
    defaultMessage: "Telephone",
    description: "Field label",
  },
  contactExtension: {
    id: "yearend.transmitter.contactExtension",
    defaultMessage: "Extension",
    description: "Field label",
  },
  contactEmail: {
    id: "yearend.transmitter.contactEmail",
    defaultMessage: "Email",
    description: "Field label",
  },
  contactEmail2: {
    id: "yearend.transmitter.contactEmail2",
    defaultMessage: "Second email (optional)",
    description: "Field label",
  },
  maxLength: {
    id: "yearend.transmitter.maxLength",
    defaultMessage: "Up to {max} characters (CRA limit).",
    description: "Help text under a limited-length field",
  },
  complete: {
    id: "yearend.transmitter.complete",
    defaultMessage: "Ready for the T619",
    description: "Status chip: every required field is filled in",
  },
  incomplete: {
    id: "yearend.transmitter.incomplete",
    defaultMessage: "To review: {count, plural, one {# field is} other {# fields are}} still empty",
    description: "Status chip: required fields missing",
  },
  notSaved: {
    id: "yearend.transmitter.notSaved",
    defaultMessage: "Not saved yet — prefilled from your organisation settings.",
    description: "Note shown before the first save",
  },
  save: { id: "yearend.transmitter.save", defaultMessage: "Save", description: "Button" },
  saved: {
    id: "yearend.transmitter.saved",
    defaultMessage: "Transmitter settings saved.",
    description: "Status after saving",
  },
  failed: {
    id: "yearend.transmitter.failed",
    defaultMessage: "The transmitter settings couldn't be saved. Fix the fields marked below.",
    description: "Error after a refused save",
  },
  unavailable: {
    id: "yearend.transmitter.unavailable",
    defaultMessage: "The transmitter settings couldn't be loaded. Try again later.",
    description: "Error when loading fails",
  },
});
