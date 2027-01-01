"use client";

/**
 * Help panel (T-04-T14): search the guides from anywhere in the app. The guides index is loaded
 * on first open (a separate chunk, never in the page bundle) and searched in the browser; each
 * result opens its section of the documentation site in a new tab. Links to every guide, the
 * training library (T-03-T15) and the API documentation sit under the results.
 */
import { Dialog, HelpIcon, Input } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { m as supportMessages } from "@/support/messages";
import { flushQueue, ReportProblemDialog } from "@/support/ReportProblemDialog";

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
  onReport,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialQuery?: string;
  /** Opens Report a problem (T-05H-T06); the action is hidden without it. */
  onReport?: () => void;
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
          {onReport ? (
            <button
              type="button"
              className="font-semibold underline"
              aria-keyshortcuts="Control+Shift+H"
              onClick={() => {
                onOpenChange(false);
                onReport();
              }}
            >
              {fm(supportMessages.open)}
            </button>
          ) : null}
          <Link href="/help/requests" className="underline" onClick={() => onOpenChange(false)}>
            {fm(supportMessages.requestsTitle)}
          </Link>
          <Link href="/status" className="underline" onClick={() => onOpenChange(false)}>
            {fm(m.systemStatus)}
          </Link>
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

/**
 * The top bar's Help button with its panel and Report a problem (T-05H-T06): `Ctrl+Shift+H`
 * opens Report a problem from anywhere; requests queued offline are sent when the page loads and
 * whenever the connection returns.
 */
export function HelpButton() {
  const fm = useFormatMessage();
  const [open, setOpen] = useState(false);
  const [reporting, setReporting] = useState(false);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.ctrlKey && event.shiftKey && event.key.toLowerCase() === "h") {
        event.preventDefault();
        setOpen(false);
        setReporting(true);
      }
    };
    const flush = () => void flushQueue();
    window.addEventListener("keydown", onKey);
    window.addEventListener("online", flush);
    flush();
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("online", flush);
    };
  }, []);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex min-h-touch-target items-center justify-center rounded-md px-2 text-sm font-semibold text-fg underline-offset-2 hover:underline max-lg:size-touch-target max-lg:px-0"
        aria-haspopup="dialog"
      >
        <span className="lg:hidden">
          <HelpIcon />
        </span>
        <span className="max-lg:sr-only">{fm(m.button)}</span>
      </button>
      <HelpPanel open={open} onOpenChange={setOpen} onReport={() => setReporting(true)} />
      <ReportProblemDialog open={reporting} onOpenChange={setReporting} />
    </>
  );
}
