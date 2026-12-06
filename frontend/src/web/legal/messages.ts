import { defineMessages } from "@/i18n";

/** Legal page template (Q-01-T19) — frame copy; the legal text itself comes from the CMS. */
export const legalMessages = defineMessages({
  eyebrow: {
    id: "web.legal.eyebrow",
    defaultMessage: "Legal",
    description: "Eyebrow above a legal page heading",
  },
  updated: {
    id: "web.legal.updated",
    defaultMessage: "Last updated {date}",
    description: "Date line of a legal page; {date} is a long date",
  },
  otherPages: {
    id: "web.legal.otherPages",
    defaultMessage: "Legal pages",
    description: "Accessible name and heading of the legal pages navigation",
  },
  pendingTitle: {
    id: "web.legal.pendingTitle",
    defaultMessage: "This page is being finalised",
    description: "Heading shown while a legal page's final text is not published yet",
  },
  pendingBody: {
    id: "web.legal.pendingBody",
    defaultMessage:
      "The final text of this page will be published here before Numo9 opens to customers. Questions in the meantime? Contact us.",
    description: "Text shown while a legal page's final text is not published yet",
  },
  contact: {
    id: "web.legal.contact",
    defaultMessage: "Contact us",
    description: "Link from a pending legal page to the contact page",
  },
});
