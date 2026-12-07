"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useFormatMessage } from "@/i18n";
import { errorMessages as m } from "@/web/errors/messages";
import { segmentOfPath, webPath } from "@/web/locale";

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
    <main
      id="main"
      tabIndex={-1}
      className="flex-1 px-5 py-16 outline-none md:px-8"
      data-testid="web-error"
    >
      <div className="mx-auto max-w-web-container">
        <h1 className="text-web-display-sm font-extrabold">{fm(m.serverTitle)}</h1>
        <p className="mt-4 max-w-2xl text-lg text-web-text-muted">{fm(m.serverBody)}</p>
        {error.digest ? (
          <p className="mt-2 text-sm">{fm(m.reference, { id: error.digest })}</p>
        ) : null}
        <div className="mt-8 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={reset}
            className="inline-flex min-h-12 items-center rounded-[10px] bg-web-sun px-6 font-bold text-web-text-on-sun focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
          >
            {fm(m.retry)}
          </button>
          <Link
            href={webPath(segment)}
            className="inline-flex min-h-12 items-center rounded-[10px] border-2 border-web-text px-6 font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
          >
            {fm(m.home)}
          </Link>
        </div>
      </div>
    </main>
  );
}
