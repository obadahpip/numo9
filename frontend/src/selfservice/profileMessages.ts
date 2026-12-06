import { defineMessages } from "@/i18n";

/** Self-service profile and change requests (M-06-T05, wireframe m06-502 frames 1–2). */
export const spm = defineMessages({
  title: { id: "selfService.profile.title", defaultMessage: "My profile", description: "Heading" },
  failed: {
    id: "selfService.profile.failed",
    defaultMessage: "Your details couldn't be loaded.",
    description: "Error state",
  },
  legal: {
    id: "selfService.profile.legal",
    defaultMessage: "Legal name, SIN and pay: ask HR to change them.",
    description: "Read-only note",
  },
  legalName: {
    id: "selfService.profile.legalName",
    defaultMessage: "Legal name",
    description: "Label",
  },
  sin: {
    id: "selfService.profile.sin",
    defaultMessage: "SIN {sin}",
    description: "The masked SIN, e.g. SIN *** *** 286",
  },
  address: {
    id: "selfService.profile.address",
    defaultMessage: "Home address",
    description: "Section",
  },
  line1: {
    id: "selfService.profile.line1",
    defaultMessage: "Street address",
    description: "Field",
  },
  line2: {
    id: "selfService.profile.line2",
    defaultMessage: "Apartment, suite (optional)",
    description: "Field",
  },
  city: { id: "selfService.profile.city", defaultMessage: "City", description: "Field" },
  province: {
    id: "selfService.profile.province",
    defaultMessage: "Province or territory",
    description: "Field",
  },
  postalCode: {
    id: "selfService.profile.postalCode",
    defaultMessage: "Postal code",
    description: "Field",
  },
  phone: { id: "selfService.profile.phone", defaultMessage: "Telephone", description: "Field" },
  emergency: {
    id: "selfService.profile.emergency",
    defaultMessage: "Emergency contact",
    description: "Section",
  },
  emergencyName: {
    id: "selfService.profile.emergencyName",
    defaultMessage: "Name",
    description: "Field",
  },
  relationship: {
    id: "selfService.profile.relationship",
    defaultMessage: "Relationship",
    description: "Field (spouse, parent…)",
  },
  emergencyPhone: {
    id: "selfService.profile.emergencyPhone",
    defaultMessage: "Telephone",
    description: "Field",
  },
  save: { id: "selfService.profile.save", defaultMessage: "Save", description: "Button" },
  saved: {
    id: "selfService.profile.saved",
    defaultMessage: "Saved. The change is recorded in your employer's history.",
    description: "Announcement after an immediate change",
  },
  deposit: {
    id: "selfService.profile.deposit",
    defaultMessage: "Direct deposit",
    description: "Section",
  },
  depositNone: {
    id: "selfService.profile.depositNone",
    defaultMessage: "No bank account on file: you're paid by cheque.",
    description: "No direct deposit",
  },
  depositLine: {
    id: "selfService.profile.depositLine",
    defaultMessage: "{account} · {status}",
    description: "Masked account and its status",
  },
  depositStatus: {
    id: "selfService.profile.depositStatus",
    defaultMessage:
      "{status, select, verified {verified} unverified {not verified yet} pending {change waiting for HR} other {}}",
    description: "After the masked account",
  },
  institution: {
    id: "selfService.profile.institution",
    defaultMessage: "Institution (3 digits)",
    description: "Field",
  },
  transit: {
    id: "selfService.profile.transit",
    defaultMessage: "Transit (5 digits)",
    description: "Field",
  },
  account: {
    id: "selfService.profile.account",
    defaultMessage: "Account (7–12 digits)",
    description: "Field",
  },
  cheque: {
    id: "selfService.profile.cheque",
    defaultMessage: "Void cheque or bank letter (photo or PDF)",
    description: "File field",
  },
  uploaded: {
    id: "selfService.profile.uploaded",
    defaultMessage: "{name} uploaded and checked for viruses.",
    description: "After the upload",
  },
  uploadFailed: {
    id: "selfService.profile.uploadFailed",
    defaultMessage: "The file couldn't be uploaded. Try a JPG, PNG or PDF under 25 MB.",
    description: "Upload error",
  },
  when: {
    id: "selfService.profile.when",
    defaultMessage:
      "{approval, select, yes {HR checks the change first. Once approved it applies from your next pay run ({date}); a pay already processed doesn't change.} other {The change applies from your next pay run ({date}); a pay already processed doesn't change.}}",
    description: "When a bank or TD1 change applies",
  },
  sendBank: {
    id: "selfService.profile.sendBank",
    defaultMessage: "{approval, select, yes {Send to HR for approval} other {Save}}",
    description: "Button of the bank change",
  },
  td1: {
    id: "selfService.profile.td1",
    defaultMessage: "Tax credits (TD1)",
    description: "Section",
  },
  td1Form: {
    id: "selfService.profile.td1Form",
    defaultMessage:
      "{jurisdiction, select, FED {Federal} other {{jurisdiction}}} {year}: {amount} (claim code {code})",
    description: "A TD1 form on file",
  },
  td1None: {
    id: "selfService.profile.td1None",
    defaultMessage: "No TD1 on file for {year}: the basic personal amount is used.",
    description: "No form this year",
  },
  jurisdiction: {
    id: "selfService.profile.jurisdiction",
    defaultMessage: "Form",
    description: "Select: federal TD1 or the province's",
  },
  federal: {
    id: "selfService.profile.federal",
    defaultMessage: "Federal TD1",
    description: "Option",
  },
  provincial: {
    id: "selfService.profile.provincial",
    defaultMessage: "Provincial TD1 ({province})",
    description: "Option",
  },
  total: {
    id: "selfService.profile.total",
    defaultMessage: "Total claim amount (line 13)",
    description: "Field",
  },
  additionalTax: {
    id: "selfService.profile.additionalTax",
    defaultMessage: "Additional tax per pay (optional)",
    description: "Field",
  },
  sendTd1: {
    id: "selfService.profile.sendTd1",
    defaultMessage: "{approval, select, yes {Send to HR for approval} other {Save}}",
    description: "Button of the TD1 change",
  },
  sent: {
    id: "selfService.profile.sent",
    defaultMessage:
      "{status, select, pending {Sent to HR. You'll be told when it's decided.} other {Saved: it applies from {date}.}}",
    description: "Announcement after a bank or TD1 change",
  },
  changes: {
    id: "selfService.profile.changes",
    defaultMessage: "Your changes",
    description: "Heading of the change requests",
  },
  change: {
    id: "selfService.profile.change",
    defaultMessage:
      "{kind, select, bank {Direct deposit} other {TD1}} · {status, select, pending {◷ Waiting for HR} applied {✓ Applied} rejected {✕ Rejected} other {{status}}} · from {date}",
    description: "A change request line (icon + word)",
  },
  reason: {
    id: "selfService.profile.reason",
    defaultMessage: "Reason: {reason}",
    description: "Rejected",
  },
});
