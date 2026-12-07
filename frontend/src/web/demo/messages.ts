import { defineMessages } from "@/i18n";

/** Demo page copy (Q-01-T18) — original wording, for client review. */
export const demoMessages = defineMessages({
  title: { id: "web.demo.title", defaultMessage: "Demo", description: "Browser tab title" },
  eyebrow: { id: "web.demo.eyebrow", defaultMessage: "Demo", description: "Hero eyebrow" },
  heroTitle: {
    id: "web.demo.heroTitle",
    defaultMessage: "See Numo9 with sample books — no account needed",
    description: "Demo page heading",
  },
  heroLead: {
    id: "web.demo.heroLead",
    defaultMessage:
      "A demo organisation with customers, suppliers, a chart of accounts and bank activity opens in a few seconds. Nothing you do there is sent or charged.",
    description: "Demo page intro",
  },
  open: { id: "web.demo.open", defaultMessage: "Open the demo", description: "Demo button" },
  progressTitle: {
    id: "web.demo.progressTitle",
    defaultMessage: "Setting up your demo…",
    description: "Progress panel heading",
  },
  stepCreate: {
    id: "web.demo.stepCreate",
    defaultMessage: "Creating the sample organisation",
    description: "Progress step 1",
  },
  stepData: {
    id: "web.demo.stepData",
    defaultMessage: "Adding customers, suppliers and bank activity",
    description: "Progress step 2",
  },
  stepOpen: {
    id: "web.demo.stepOpen",
    defaultMessage: "Opening the books",
    description: "Progress step 3",
  },
  stepDone: {
    id: "web.demo.stepDone",
    defaultMessage: "{label} — done",
    description: "Screen-reader text of a finished progress step",
  },
  usually: {
    id: "web.demo.usually",
    defaultMessage: "Usually ready in under 10 seconds.",
    description: "Under the progress panel",
  },
  ready: {
    id: "web.demo.ready",
    defaultMessage: "Your demo is ready. Opening {name}…",
    description: "Announced when the demo organisation is ready",
  },
  tooMany: {
    id: "web.demo.tooMany",
    defaultMessage:
      "Too many demos were opened from your network in the last hour. Try again later, or start a free trial instead.",
    description: "Demo refused by the rate limit (429)",
  },
  failed: {
    id: "web.demo.failed",
    defaultMessage: "We couldn't open a demo just now.",
    description: "Demo failed",
  },
  reference: {
    id: "web.demo.reference",
    defaultMessage: "Reference for support: {id}",
    description: "Support reference of a failed request",
  },
  retry: { id: "web.demo.retry", defaultMessage: "Try again", description: "Retry button" },
  whatTitle: {
    id: "web.demo.whatTitle",
    defaultMessage: "What's in the demo",
    description: "Section heading",
  },
  what1: {
    id: "web.demo.what1",
    defaultMessage:
      "Contacts, a chart of accounts, opening balances and bank activity for a sample Canadian business.",
    description: "Demo contents",
  },
  what2: {
    id: "web.demo.what2",
    defaultMessage:
      "Create invoices and bills, record bank transactions and run reports — nothing is sent or charged.",
    description: "Demo contents",
  },
  what3: {
    id: "web.demo.what3",
    defaultMessage: "Reset it to the sample data at any time; it closes after a working day.",
    description: "Demo contents",
  },
  ctaTitle: {
    id: "web.demo.ctaTitle",
    defaultMessage: "Ready for your own books?",
    description: "Closing band heading",
  },
  ctaBody: {
    id: "web.demo.ctaBody",
    defaultMessage: "Start a 30-day free trial — no card to start.",
    description: "Closing band body",
  },
  startTrial: {
    id: "web.demo.startTrial",
    defaultMessage: "Start free trial",
    description: "Closing band button",
  },
});
