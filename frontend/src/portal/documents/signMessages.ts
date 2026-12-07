import { defineMessages } from "@/i18n";

/** Signing an engagement letter in the client portal (O-05-T12). */
export const pg = defineMessages({
  title: {
    id: "portalSign.title",
    defaultMessage: "Sign the engagement letter",
    description: "Heading of the signature page",
  },
  signedTitle: {
    id: "portalSign.signedTitle",
    defaultMessage: "Engagement letter signed",
    description: "Heading once signed",
  },
  facts: {
    id: "portalSign.facts",
    defaultMessage: "{practice} · {number} · version {version}",
    description: "Letter facts under the heading",
  },
  fingerprint: {
    id: "portalSign.fingerprint",
    defaultMessage: "Fingerprint (SHA-256): {sha}",
    description: "The letter PDF's fingerprint",
  },
  openPdf: {
    id: "portalSign.openPdf",
    defaultMessage: "Open the letter (PDF)",
    description: "Button: download the letter PDF",
  },
  showText: {
    id: "portalSign.showText",
    defaultMessage: "Read the letter here",
    description: "Expandable letter text",
  },
  consent: {
    id: "portalSign.consent",
    defaultMessage: "Consent",
    description: "Legend of the consent checkbox",
  },
  typedName: {
    id: "portalSign.typedName",
    defaultMessage: "Type your full name",
    description: "Typed-name field label",
  },
  typedNameHelp: {
    id: "portalSign.typedNameHelp",
    defaultMessage: "As on your account: {name}",
    description: "Help under the typed-name field",
  },
  sign: {
    id: "portalSign.sign",
    defaultMessage: "Sign",
    description: "Sign button",
  },
  signing: {
    id: "portalSign.signing",
    defaultMessage: "Signing…",
    description: "While signing",
  },
  evidence: {
    id: "portalSign.evidence",
    defaultMessage: "Signature evidence",
    description: "Heading of the evidence summary",
  },
  evSigner: {
    id: "portalSign.evSigner",
    defaultMessage: "Signed by",
    description: "Evidence: signer",
  },
  evWhen: {
    id: "portalSign.evWhen",
    defaultMessage: "Signed on",
    description: "Evidence: time",
  },
  evIp: {
    id: "portalSign.evIp",
    defaultMessage: "IP address",
    description: "Evidence: IP",
  },
  evBrowser: {
    id: "portalSign.evBrowser",
    defaultMessage: "Browser",
    description: "Evidence: user agent",
  },
  evFingerprint: {
    id: "portalSign.evFingerprint",
    defaultMessage: "Letter fingerprint",
    description: "Evidence: letter SHA-256",
  },
  evConsent: {
    id: "portalSign.evConsent",
    defaultMessage: "Consent given",
    description: "Evidence: consent text",
  },
  certificate: {
    id: "portalSign.certificate",
    defaultMessage: "Download the signature certificate",
    description: "Button: certificate PDF",
  },
  engaged: {
    id: "portalSign.engaged",
    defaultMessage: "Your accountant can start: the engagement is now in place.",
    description: "After signing",
  },
  ownerOnly: {
    id: "portalSign.ownerOnly",
    defaultMessage: "Only an owner of the organisation signs engagement letters.",
    description: "View-only note for non-owners",
  },
  notPending: {
    id: "portalSign.notPending",
    defaultMessage: "This letter isn't waiting for a signature.",
    description: "A withdrawn or replaced letter",
  },
  back: {
    id: "portalSign.back",
    defaultMessage: "Back to documents",
    description: "Link back",
  },
  loadFailed: {
    id: "portalSign.loadFailed",
    defaultMessage: "The letter couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "portalSign.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  loading: {
    id: "portalSign.loading",
    defaultMessage: "Loading…",
    description: "Loading status",
  },
});
