import type { ReactNode } from "react";

import type { Founding } from "../catalogue/types";
import { Section, SectionTitle } from "../ui";
import { FoundingCounter } from "./FoundingCounter";

/**
 * The end of the home page (Q-01-T09, Z-03): start the trial on one side, the thousand founding
 * places with the live count (Q-01-T12) on the other.
 */
export function FoundingBand({
  founding,
  locale,
  pricingHref,
  id,
  title,
  body,
  action,
}: {
  founding: Founding;
  locale: string;
  pricingHref: string;
  id: string;
  title: string;
  body: string;
  action: ReactNode;
}) {
  return (
    <Section labelledBy={id} testId="home-founding">
      <div className="grid items-center gap-x-20 gap-y-14 lg:grid-cols-[1fr_1.15fr]">
        <div>
          <SectionTitle id={id} className="xl:text-web-display-lg">
            {title}
          </SectionTitle>
          <p className="mt-4 mb-8 max-w-[34ch] text-web-lead text-web-text-muted">{body}</p>
          {action}
        </div>
        <FoundingCounter initial={founding} locale={locale} pricingHref={pricingHref} />
      </div>
    </Section>
  );
}
