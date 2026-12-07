import { defineMessages } from "@/i18n";

/** Contact form › Language (X-02-T23): document and email language, Quebec suggestion. */
export const lmsg = defineMessages({
  section: {
    id: "contacts.form.language.section",
    defaultMessage: "Language",
    description: "Section",
  },
  documents: {
    id: "contacts.form.language.documents",
    defaultMessage: "Language of documents",
    description: "Radio group: language of invoices, quotes, statements… sent to this contact",
  },
  notChosen: {
    id: "contacts.form.language.notChosen",
    defaultMessage: "Automatic ({language, select, fr {French} other {English}})",
    description:
      "Radio: no choice — Quebec rule, then the organisation's document language; language = what applies today (fr / en)",
  },
  english: {
    id: "contacts.form.language.english",
    defaultMessage: "English",
    description: "Radio",
  },
  french: { id: "contacts.form.language.french", defaultMessage: "French", description: "Radio" },
  bilingual: {
    id: "contacts.form.language.bilingual",
    defaultMessage: "Bilingual (English and French)",
    description: "Radio",
  },
  emails: {
    id: "contacts.form.language.emails",
    defaultMessage: "Language of emails",
    description: "Radio group",
  },
  sameAsDocuments: {
    id: "contacts.form.language.sameAsDocuments",
    defaultMessage: "Same as documents",
    description: "Radio",
  },
  quebecHint: {
    id: "contacts.form.language.quebecHint",
    defaultMessage:
      "This contact is in Quebec: French documents are suggested (Charter of the French language).",
    description: "Hint under the language choice when the billing address is in Quebec",
  },
  useFrench: {
    id: "contacts.form.language.useFrench",
    defaultMessage: "Use French",
    description: "Button applying the Quebec suggestion",
  },
});
