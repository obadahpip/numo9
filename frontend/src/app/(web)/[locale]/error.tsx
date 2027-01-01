"use client";

import { usePathname } from "next/navigation";

import { useFormatMessage } from "@/i18n";
import { ButtonLink, siteButton } from "@/web/button";
import { errorMessages as m } from "@/web/errors/messages";
import { segmentOfPath, webPath } from "@/web/locale";
import { PageHero } from "@/web/ui";

/**
 * Website 500 (Q-01-T20): what happened in plain words, the support reference (the error digest
 * Next.js logs on the server), Try again and Home. Never a dead end.
 */
export default function WebError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const fm = useFormatMessage();
  const segment = segmentOfPath(usePathname() ?? "") ?? "en";
  return (
    <main id="main" tabIndex={-1} className="flex-1 outline-none" data-testid="web-error">
      <PageHero id="web-error-title" tone="sun" title={fm(m.serverTitle)} lead={fm(m.serverBody)}>
        {error.digest ? <p className="mb-6">{fm(m.reference, { id: error.digest })}</p> : null}
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={reset} className={siteButton()}>
            {fm(m.retry)}
          </button>
          <ButtonLink href={webPath(segment)} kind="secondary">
            {fm(m.home)}
          </ButtonLink>
        </div>
      </PageHero>
    </main>
  );
}
