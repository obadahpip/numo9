import { defineMessages, type FormatMessage } from "@/i18n";

import type { CatalogueSource, Founding } from "../catalogue/types";
import { Section } from "../ui";

export const foundingMessages = defineMessages({
  eyebrow: {
    id: "web.founding.eyebrow",
    defaultMessage: "Founding offer",
    description: "Founding band eyebrow",
  },
  remaining: {
    id: "web.founding.remaining",
    defaultMessage: "{remaining} of {total} founding places left",
    description: "Founding counter; {remaining} and {total} are formatted numbers",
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
});

/** Home founding band (Q-01-T09; live counter component in Q-01-T12). */
export function FoundingBand({
  founding,
  locale,
  fm,
}: {
  founding: Founding;
  source: CatalogueSource;
  locale: string;
  fm: FormatMessage;
}) {
  const number = (n: number) => new Intl.NumberFormat(locale).format(n);
  const total = number(founding.total);
  return (
    <Section surface="ink" labelledBy="home-founding" testId="home-founding">
      <p className="text-web-eyebrow font-bold tracking-[0.08em] text-web-accent-on-ink uppercase">
        {fm(foundingMessages.eyebrow)}
      </p>
      <h2
        id="home-founding"
        className="mt-3 text-web-display-sm font-extrabold md:text-web-display-md"
      >
        {founding.complete
          ? fm(foundingMessages.complete)
          : fm(foundingMessages.remaining, { remaining: number(founding.remaining), total })}
      </h2>
      <p className="mt-3 text-lg text-web-text-on-ink-muted">
        {founding.complete
          ? fm(foundingMessages.completeBody, { total })
          : fm(foundingMessages.body, { total })}
      </p>
    </Section>
  );
}
