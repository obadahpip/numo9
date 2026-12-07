import { defineMessages } from "@/i18n";

/** Content frames shared by CMS-driven website pages (X-03). */
export const contentMessages = defineMessages({
  englishOnly: {
    id: "web.content.englishOnly",
    defaultMessage:
      "This page isn't available in French yet. Here is the English version in the meantime.",
    description:
      "Notice above English content shown on a French page whose French version isn't published yet",
  },
  englishOnlyLink: {
    id: "web.content.englishOnlyLink",
    defaultMessage: "Open the English page",
    description: "Link from the English-only notice to the page in English",
  },
});
