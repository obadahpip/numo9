"use client";

import Link from "next/link";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { webPath, type WebSegment } from "../locale";
import { errorMessages as m } from "./messages";
import { searchPages } from "./pages";

/** 404 search over the website's pages (Q-01-T20): filters as you type, results announced. */
export function SiteSearch({ segment }: { segment: WebSegment }) {
  const fm = useFormatMessage();
  const id = useId();
  const [query, setQuery] = useState("");
  const results = searchPages(query, (page) => fm(page.label));
  return (
    <div role="search">
      <label htmlFor={id} className="block font-semibold">
        {fm(m.search)}
      </label>
      <input
        id={id}
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        aria-describedby={`${id}-hint ${id}-count`}
        className="mt-1.5 block min-h-12 w-full max-w-lg rounded-lg border border-border-strong px-3 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-web-focus"
      />
      <p id={`${id}-hint`} className="mt-1 text-sm text-web-text-muted">
        {fm(m.searchHint)}
      </p>
      <p id={`${id}-count`} aria-live="polite" className="mt-2 text-sm">
        {query.trim() ? fm(m.results, { count: results.length }) : null}
      </p>
      {results.length ? (
        <ul className="mt-2 grid gap-1" data-testid="search-results">
          {results.map((page) => (
            <li key={page.path}>
              <Link
                href={webPath(segment, page.path)}
                className="inline-flex min-h-11 items-center font-semibold text-web-link underline"
              >
                {fm(page.label)}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
