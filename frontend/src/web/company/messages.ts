import { defineMessages } from "@/i18n";

/** About and Contact pages (Q-01-T19) — frame and fallback copy; page copy comes from the CMS. */
export const companyMessages = defineMessages({
  aboutTitle: {
    id: "web.company.aboutTitle",
    defaultMessage: "About Numo9",
    description: "Heading of the About page when the CMS copy is unavailable",
  },
  aboutLead: {
    id: "web.company.aboutLead",
    defaultMessage:
      "Numo9 is accounting software for Canadian businesses and the accountants who serve them.",
    description: "About page intro when the CMS copy is unavailable",
  },
  contactTitle: {
    id: "web.company.contactTitle",
    defaultMessage: "Contact us",
    description: "Heading and tab title of the Contact page",
  },
  contactLead: {
    id: "web.company.contactLead",
    defaultMessage: "Questions about packages, moving your books or working with your accountant?",
    description: "Contact page intro when the CMS copy is unavailable",
  },
  waysTitle: {
    id: "web.company.waysTitle",
    defaultMessage: "Find the right door",
    description: "Heading of the contact page's routes section",
  },
  demoTitle: {
    id: "web.company.demoTitle",
    defaultMessage: "See Numo9 now",
    description: "Contact route card heading: the instant demo",
  },
  demoBody: {
    id: "web.company.demoBody",
    defaultMessage: "Open a demo company with sample data in a few seconds.",
    description: "Contact route card text: the instant demo",
  },
  demoLink: {
    id: "web.company.demoLink",
    defaultMessage: "Try the demo",
    description: "Contact route card link: the instant demo",
  },
  accountantsTitle: {
    id: "web.company.accountantsTitle",
    defaultMessage: "Accountants and bookkeepers",
    description: "Contact route card heading: accountants",
  },
  accountantsBody: {
    id: "web.company.accountantsBody",
    defaultMessage: "Your practice account is free. Set it up in a few minutes.",
    description: "Contact route card text: accountants",
  },
  accountantsLink: {
    id: "web.company.accountantsLink",
    defaultMessage: "For accountants",
    description: "Contact route card link: accountants",
  },
  customersTitle: {
    id: "web.company.customersTitle",
    defaultMessage: "Already a customer?",
    description: "Contact route card heading: existing customers",
  },
  customersBody: {
    id: "web.company.customersBody",
    defaultMessage: "Sign in and open Help from any screen to reach support.",
    description: "Contact route card text: existing customers",
  },
  customersLink: {
    id: "web.company.customersLink",
    defaultMessage: "Sign in",
    description: "Contact route card link: sign in",
  },
  formTitle: {
    id: "web.company.formTitle",
    defaultMessage: "Send us a message",
    description: "Heading of the contact form section",
  },
  formPending: {
    id: "web.company.formPending",
    defaultMessage: "Our contact form is coming soon.",
    description: "Notice while the contact form (lead capture) is not available yet",
  },
  formPendingEmail: {
    id: "web.company.formPendingEmail",
    defaultMessage: "Until it arrives, write to us at this address:",
    description:
      "Notice while the contact form is not available, when a contact address is configured",
  },
  formPendingNoEmail: {
    id: "web.company.formPendingNoEmail",
    defaultMessage:
      "Until it arrives, the demo and the free trial are the fastest way to see Numo9.",
    description: "Notice while the contact form is not available, without a contact address",
  },
});
