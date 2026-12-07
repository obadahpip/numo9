import { defineMessages } from "@/i18n";

/** The client portal's Documents section: signatures and requests (O-05-T13). */
export const pd = defineMessages({
  title: {
    id: "portalDocs.title",
    defaultMessage: "Documents",
    description: "Heading of the Documents section",
  },
  signatures: {
    id: "portalDocs.signatures",
    defaultMessage: "Engagement letters",
    description: "Heading of the signatures list",
  },
  toSign: {
    id: "portalDocs.toSign",
    defaultMessage: "To sign: {title}",
    description: "A letter waiting for the signature",
  },
  signedLetter: {
    id: "portalDocs.signedLetter",
    defaultMessage: "Signed: {title}",
    description: "A signed letter",
  },
  letterMeta: {
    id: "portalDocs.letterMeta",
    defaultMessage: "{practice} · version {version}",
    description: "Under a letter",
  },
  openSign: {
    id: "portalDocs.openSign",
    defaultMessage: "Read and sign",
    description: "Link to sign a letter",
  },
  openSigned: {
    id: "portalDocs.openSigned",
    defaultMessage: "See the signature evidence",
    description: "Link to a signed letter",
  },
  noLetters: {
    id: "portalDocs.noLetters",
    defaultMessage: "No engagement letters yet.",
    description: "Empty letters",
  },
  allDocuments: {
    id: "portalDocs.allDocuments",
    defaultMessage: "All your documents",
    description: "Link to the organisation's documents in the app",
  },
  lettersFailed: {
    id: "portalDocs.lettersFailed",
    defaultMessage: "Engagement letters couldn't be loaded.",
    description: "Error",
  },
  retry: {
    id: "portalDocs.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
});
