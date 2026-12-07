"use client";

/**
 * Help panel (T-04-T14): search the guides from anywhere in the app. The guides index is loaded
 * on first open (a separate chunk, never in the page bundle) and searched in the browser; each
 * result opens its section of the documentation site in a new tab. Links to every guide, the
 * training library (T-03-T15) and the API documentation sit under the results.
 */
import { Dialog, Input } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { m } from "./messages";
import { docsUrl, searchGuides, type GuideSection } from "./search";

let cached: GuideSection[] | null = null;

export async function loadGuidesIndex(): Promise<GuideSection[]> {
  if (cached === null) {
    const loaded = await import("./guides-index.json");
    cached = (loaded.default ?? loaded) as unknown as GuideSection[];
  }
  return cached;
}

export function HelpPanel({
  open,
  onOpenChange,
  initialQuery = "",
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialQuery?: string;
}) {
  const fm = useFormatMessage();
  const inputId = useId();
  const hintId = useId();
  const [query, setQuery] = useState(initialQuery);
  const [index, setIndex] = useState<GuideSection[] | null>(cached);

  useEffect(() => {
    if (!open || index) return;
    let alive = true;
    void loadGuidesIndex().then((loaded) => {
      if (alive) setIndex(loaded);
    });
    return () => {
      alive = false;
    };
  }, [open, index]);

  const hits = useMemo(() => (index ? searchGuides(index, query) : []), [index, query]);
  const searching = query.trim().length > 0;

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(m.title)}
      closeLabel={fm(m.close)}
      size="lg"
    >
      <div className="flex flex-col gap-3">
        <label htmlFor={inputId} className="text-sm font-semibold text-fg">
          {fm(m.searchLabel)}
        </label>
        <Input
          id={inputId}
          type="search"
          value={query}
          autoFocus
          aria-describedby={hintId}
          onChange={(event) => setQuery(event.target.value)}
        />
        <p id={hintId} className="text-xs text-fg-muted">
          {fm(m.searchHint)}
        </p>
        {index === null ? (
          <p className="text-sm text-fg-muted">{fm(m.loading)}</p>
        ) : (
          <>
            <p className="sr-only" aria-live="polite">
              {searching ? fm(m.results, { count: hits.length }) : ""}
            </p>
            {!searching ? <p className="text-sm text-fg-muted">{fm(m.start)}</p> : null}
            {searching && hits.length === 0 ? (
              <p className="text-sm text-fg">{fm(m.noResults, { query: query.trim() })}</p>
            ) : null}
            {hits.length > 0 ? (
              <ul
                className="flex max-h-96 flex-col gap-1 overflow-y-auto"
                data-testid="help-results"
              >
                {hits.map((hit) => (
                  <li key={hit.url}>
                    <a
                      href={docsUrl(hit.url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="block rounded px-2 py-1.5 hover:bg-surface-sunken focus-visible:outline focus-visible:outline-2"
                    >
                      <span className="block text-sm font-semibold text-fg">
                        {hit.section || hit.page}
                      </span>
                      {hit.section ? (
                        <span className="block text-xs text-fg-muted">{hit.page}</span>
                      ) : null}
                      <span className="block text-xs text-fg-muted">{hit.text}</span>
                      <span className="sr-only"> {fm(m.newTab)}</span>
                    </a>
                  </li>
                ))}
              </ul>
            ) : null}
          </>
        )}
        <nav className="flex flex-wrap gap-4 border-t border-border pt-3 text-sm">
          <a
            href={docsUrl("guides/")}
            target="_blank"
            rel="noopener noreferrer"
            className="underline"
          >
            {fm(m.allGuides)}
            <span className="sr-only"> {fm(m.newTab)}</span>
          </a>
          <Link href="/help/training" className="underline" onClick={() => onOpenChange(false)}>
            {fm(m.training)}
          </Link>
          <Link href="/developers" className="underline" onClick={() => onOpenChange(false)}>
            {fm(m.apiDocs)}
          </Link>
        </nav>
      </div>
    </Dialog>
  );
}

/** The top bar's Help button with its panel. */
export function HelpButton() {
  const fm = useFormatMessage();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="min-h-touch-target rounded px-2 text-sm font-semibold text-fg underline-offset-2 hover:underline"
        aria-haspopup="dialog"
      >
        {fm(m.button)}
      </button>
      <HelpPanel open={open} onOpenChange={setOpen} />
    </>
  );
}
