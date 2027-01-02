import Link from "next/link";
import type { ReactNode } from "react";

import type { FormatMessage } from "@/i18n";

import { contentMessages as m } from "./messages";

/**
 * A page that exists in English only, reached at its French address (X-03 edge case): a French
 * notice, then the English content marked `lang="en"` so screen readers and search engines know
 * its language. The French route is `noindex`, has no French hreflang and its canonical is the
 * English page; it is left out of the French sitemap.
 */
export function EnglishOnly({
  fm,
  englishHref,
  children,
}: {
  fm: FormatMessage;
  englishHref: string;
  children: ReactNode;
}) {
  return (
    <>
      <div role="note" data-testid="english-only" className="n9-site-in mt-6">
        <p data-tone="sun" className="flex flex-wrap gap-x-2 rounded-web-card bg-tone-tint p-5">
          <span>{fm(m.englishOnly)}</span>
          <Link href={englishHref} hrefLang="en-CA" className="font-semibold underline">
            {fm(m.englishOnlyLink)}
          </Link>
        </p>
      </div>
      <div lang="en-CA" data-testid="english-only-content">
        {children}
      </div>
    </>
  );
}
