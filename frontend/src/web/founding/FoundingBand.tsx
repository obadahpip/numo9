import type { Founding } from "../catalogue/types";
import { Section } from "../ui";
import { FoundingCounter } from "./FoundingCounter";

/** Home founding band (Q-01-T09): the live counter (Q-01-T12) on the ink surface. */
export function FoundingBand({
  founding,
  locale,
  pricingHref,
}: {
  founding: Founding;
  locale: string;
  pricingHref: string;
}) {
  return (
    <Section surface="ink" labelledBy="founding-title" testId="home-founding">
      <FoundingCounter initial={founding} locale={locale} pricingHref={pricingHref} />
    </Section>
  );
}
