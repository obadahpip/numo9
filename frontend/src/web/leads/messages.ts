import { defineMessages } from "@/i18n";

/** Lead forms (Q-02-T07) — original wording, for client review. */
export const leadMessages = defineMessages({
  name: { id: "web.leads.name", defaultMessage: "Your name", description: "Field label" },
  email: { id: "web.leads.email", defaultMessage: "Email", description: "Field label" },
  workEmail: {
    id: "web.leads.workEmail",
    defaultMessage: "Work email",
    description: "Field label (demo form)",
  },
  phone: { id: "web.leads.phone", defaultMessage: "Phone", description: "Field label" },
  company: {
    id: "web.leads.company",
    defaultMessage: "Company",
    description: "Field label (contact form)",
  },
  business: {
    id: "web.leads.business",
    defaultMessage: "Business name",
    description: "Field label (demo form)",
  },
  firm: {
    id: "web.leads.firm",
    defaultMessage: "Firm name",
    description: "Field label (accountant partnership form)",
  },
  province: {
    id: "web.leads.province",
    defaultMessage: "Province or territory",
    description: "Field label",
  },
  provincePlaceholder: {
    id: "web.leads.provincePlaceholder",
    defaultMessage: "Choose…",
    description: "Empty option of the province list",
  },
  message: {
    id: "web.leads.message",
    defaultMessage: "How can we help?",
    description: "Field label (contact form message)",
  },
  messageOptional: {
    id: "web.leads.messageOptional",
    defaultMessage: "Anything we should know?",
    description: "Field label (optional message on the demo and partner forms)",
  },
  clients: {
    id: "web.leads.clients",
    defaultMessage: "Number of clients",
    description: "Field label (partner form)",
  },
  clientsSmall: {
    id: "web.leads.clientsSmall",
    defaultMessage: "Fewer than 25",
    description: "Client count option",
  },
  clientsMedium: {
    id: "web.leads.clientsMedium",
    defaultMessage: "25 to 100",
    description: "Client count option",
  },
  clientsLarge: {
    id: "web.leads.clientsLarge",
    defaultMessage: "More than 100",
    description: "Client count option",
  },
  preferredTime: {
    id: "web.leads.preferredTime",
    defaultMessage: "Preferred time (Eastern)",
    description: "Legend of the demo time choice",
  },
  morning: { id: "web.leads.morning", defaultMessage: "Morning", description: "Demo time option" },
  afternoon: {
    id: "web.leads.afternoon",
    defaultMessage: "Afternoon",
    description: "Demo time option",
  },
  anyTime: { id: "web.leads.anyTime", defaultMessage: "Any time", description: "Demo time option" },
  preferredDate: {
    id: "web.leads.preferredDate",
    defaultMessage: "Preferred date",
    description: "Field label (demo form)",
  },
  optional: { id: "web.leads.optional", defaultMessage: "(optional)", description: "Field tag" },
  consentMarketing: {
    id: "web.leads.consentMarketing",
    defaultMessage:
      "Send me Numo9 product news and offers by email. I can unsubscribe at any time.",
    description:
      "Optional consent box (CASL). Must match the backend wording version 2026-12-v1 (numo9/leads/consent.py)",
  },
  consentNewsletter: {
    id: "web.leads.consentNewsletter",
    defaultMessage:
      "Yes, send me the Numo9 newsletter (about one email a month). I can unsubscribe at any time.",
    description:
      "Required consent box of the newsletter (CASL). Must match the backend wording version 2026-12-v1",
  },
  consentNote: {
    id: "web.leads.consentNote",
    defaultMessage: "We record when you agreed and the wording you agreed to.",
    description: "Note under the newsletter consent box",
  },
  honeypot: {
    id: "web.leads.honeypot",
    defaultMessage: "Leave this field empty",
    description: "Label of the hidden anti-spam field (people never see it)",
  },
  // ---- form headings and buttons ----
  contactTitle: {
    id: "web.leads.contactTitle",
    defaultMessage: "Send us a message",
    description: "Contact form heading",
  },
  contactIntro: {
    id: "web.leads.contactIntro",
    defaultMessage: "We reply within one business day.",
    description: "Contact form intro",
  },
  contactSubmit: {
    id: "web.leads.contactSubmit",
    defaultMessage: "Send message",
    description: "Button",
  },
  demoTitle: {
    id: "web.leads.demoTitle",
    defaultMessage: "Book a guided demo",
    description: "Demo form heading",
  },
  demoIntro: {
    id: "web.leads.demoIntro",
    defaultMessage: "30 minutes on a video call with a Numo9 specialist, at a time that suits you.",
    description: "Demo form intro",
  },
  demoSubmit: {
    id: "web.leads.demoSubmit",
    defaultMessage: "Request my demo",
    description: "Button",
  },
  partnerTitle: {
    id: "web.leads.partnerTitle",
    defaultMessage: "Talk to our partnerships team",
    description: "Partner form heading",
  },
  partnerIntro: {
    id: "web.leads.partnerIntro",
    defaultMessage: "For firms that want to serve many clients on Numo9.",
    description: "Partner form intro",
  },
  partnerSubmit: {
    id: "web.leads.partnerSubmit",
    defaultMessage: "Send enquiry",
    description: "Button",
  },
  newsletterTitle: {
    id: "web.leads.newsletterTitle",
    defaultMessage: "Get the Numo9 newsletter",
    description: "Newsletter form heading",
  },
  newsletterIntro: {
    id: "web.leads.newsletterIntro",
    defaultMessage: "Product updates and Canadian bookkeeping tips, about once a month.",
    description: "Newsletter form intro",
  },
  newsletterSubmit: {
    id: "web.leads.newsletterSubmit",
    defaultMessage: "Subscribe",
    description: "Button",
  },
  sending: {
    id: "web.leads.sending",
    defaultMessage: "Sending…",
    description: "Button while sending",
  },
  // ---- validation ----
  nameRequired: {
    id: "web.leads.nameRequired",
    defaultMessage: "Enter your name.",
    description: "Inline error",
  },
  businessRequired: {
    id: "web.leads.businessRequired",
    defaultMessage: "Enter your business name.",
    description: "Inline error (demo form)",
  },
  firmRequired: {
    id: "web.leads.firmRequired",
    defaultMessage: "Enter your firm's name.",
    description: "Inline error (partner form)",
  },
  chooseProvince: {
    id: "web.leads.chooseProvince",
    defaultMessage: "Choose your province or territory.",
    description: "Inline error",
  },
  emailInvalid: {
    id: "web.leads.emailInvalid",
    defaultMessage: "Enter an email address like name@example.ca.",
    description: "Inline error",
  },
  phoneInvalid: {
    id: "web.leads.phoneInvalid",
    defaultMessage: "Enter a phone number with digits only, e.g. 416 555 0123.",
    description: "Inline error",
  },
  messageRequired: {
    id: "web.leads.messageRequired",
    defaultMessage: "Tell us how we can help.",
    description: "Inline error",
  },
  newsletterConsentRequired: {
    id: "web.leads.newsletterConsentRequired",
    defaultMessage: "Tick the box to confirm you want the newsletter.",
    description: "Inline error",
  },
  dateInPast: {
    id: "web.leads.dateInPast",
    defaultMessage: "Choose today or a later date.",
    description: "Inline error",
  },
  // ---- results ----
  sentTitle: {
    id: "web.leads.sentTitle",
    defaultMessage: "Thanks — we received it",
    description: "Success heading",
  },
  sentBody: {
    id: "web.leads.sentBody",
    defaultMessage: "We sent a confirmation to {email}.",
    description: "Success text",
  },
  sentNewsletterTitle: {
    id: "web.leads.sentNewsletterTitle",
    defaultMessage: "You're subscribed",
    description: "Newsletter success heading",
  },
  sendAnother: {
    id: "web.leads.sendAnother",
    defaultMessage: "Send another message",
    description: "Link after success",
  },
  tooMany: {
    id: "web.leads.tooMany",
    defaultMessage:
      "Too many messages from this connection. Wait a minute and send it again — what you typed is kept.",
    description: "429 message",
  },
  captchaFailed: {
    id: "web.leads.captchaFailed",
    defaultMessage: "We couldn't confirm you're not a robot. Complete the check and send it again.",
    description: "CAPTCHA refused",
  },
  failed: {
    id: "web.leads.failed",
    defaultMessage:
      "We couldn't send it. Make sure you're online and try again — what you typed is kept.",
    description: "Network or server failure",
  },
});
