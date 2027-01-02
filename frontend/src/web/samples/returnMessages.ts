import { defineMessages } from "@/i18n";

/** The sample GST/HST return (Z-03), on the product papers and on the stage of the home page. */
export const returnMessages = defineMessages({
  returnTitle: {
    id: "web.sample.returnTitle",
    defaultMessage: "GST/HST return",
    description: "Title of the sample tax return",
  },
  lineNet: {
    id: "web.sample.lineNet",
    defaultMessage: "Line {line}, net tax",
    description: "GST/HST return line 109 with its name",
  },
});
