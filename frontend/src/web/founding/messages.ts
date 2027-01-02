import { defineMessages } from "@/i18n";

/** Founding offer copy (Q-01-T09 band, Q-01-T12 counter). Numbers always come from U-08. */
export const foundingMessages = defineMessages({
  eyebrow: {
    id: "web.founding.eyebrow",
    defaultMessage: "Founding offer",
    description: "Founding band eyebrow",
  },
  remaining: {
    id: "web.founding.remaining",
    defaultMessage:
      "{remaining, plural, one {# of {total} founding places left} other {# of {total} founding places left}}",
    description:
      "Founding counter; {remaining} is the number of places left (plural), {total} the formatted cap",
  },
  body: {
    id: "web.founding.body",
    defaultMessage: "Every product for the first {total} paying organisations.",
    description: "What the founding offer gives; {total} is the cap (1,000)",
  },
  complete: {
    id: "web.founding.complete",
    defaultMessage: "Founding offer complete",
    description: "Founding counter when no place is left",
  },
  completeBody: {
    id: "web.founding.completeBody",
    defaultMessage: "All {total} founding places are taken. Thank you to our first organisations.",
    description: "Founding band body when the offer is complete",
  },
  pillBody: {
    id: "web.founding.pillBody",
    defaultMessage: "— every product for the first {total}",
    description: "Second half of the founding pill on the pricing page",
  },
  place: {
    id: "web.founding.place",
    defaultMessage: "Place {number}",
    description: "The founding place under the pointer; {number} is 1 to 1,000",
  },
  closedHook: {
    id: "web.founding.closedHook",
    defaultMessage: "See today's packages",
    description: "Link shown once the founding offer is complete (marketing hook slot)",
  },
  meterLabel: {
    id: "web.founding.meterLabel",
    defaultMessage: "Founding places taken",
    description: "Accessible name of the founding progress bar",
  },
  meterText: {
    id: "web.founding.meterText",
    defaultMessage:
      "{taken, plural, one {# of {total} taken} other {# of {total} taken}} · updated every minute",
    description:
      "Under the founding bar; {taken} is the number of places taken (plural), {total} the formatted cap",
  },
});
