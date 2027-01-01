"use client";

import { useEffect, useRef } from "react";

import { Rosette } from "../craft/Rosette";
import type { Tone } from "../craft/tones";

/**
 * The header of the page inside `main`: what the colour band runs behind. Screens that write their
 * own header get `data-band-last` on its last block, which gives it the distance to the content
 * that `PageHeader` has (styles/shell.css).
 */
function bandEnd(main: HTMLElement): number | null {
  const marked = main.querySelector<HTMLElement>("[data-page-band]");
  const box = (element: Element) => element.getBoundingClientRect();
  const last = main.querySelector<HTMLElement>("[data-band-last]");
  if (marked) {
    last?.removeAttribute("data-band-last");
    return box(marked).bottom - Number(marked.dataset.bandOverlap ?? 0);
  }
  const title = main.querySelector<HTMLElement>("h1:not(.sr-only)");
  if (!title) return null;
  let header: HTMLElement = title;
  // Up from the title to the widest block that still reads as a header (title, actions, facts).
  while (
    header.parentElement &&
    header.parentElement !== main &&
    box(header.parentElement).height <= 200
  ) {
    header = header.parentElement;
  }
  const next = header.nextElementSibling;
  const intro = next?.tagName === "P" && next.textContent?.trim() ? next : null;
  const end = intro ?? header;
  if (last !== end) {
    last?.removeAttribute("data-band-last");
    end.setAttribute("data-band-last", "");
  }
  return box(end).bottom;
}

/**
 * Keeps the band's height on the page's header while the page loads, grows or changes. `ready`:
 * whether the two elements are there (a shell that loads something first).
 */
export function usePageBand(ready = true) {
  const workspace = useRef<HTMLDivElement>(null);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    const root = workspace.current;
    const page = main.current;
    if (!root || !page) return;
    let frame = 0;
    const measure = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const end = bandEnd(page);
        const top = root.getBoundingClientRect().top;
        // No title yet: a strip under the breadcrumbs, until there is one.
        const height =
          end === null ? page.getBoundingClientRect().top - top + 24 : Math.max(96, end - top + 20);
        root.style.setProperty("--n9-band", `${Math.round(height)}px`);
      });
    };
    measure();
    const sizes = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    sizes?.observe(page);
    const changes = typeof MutationObserver === "undefined" ? null : new MutationObserver(measure);
    changes?.observe(page, { childList: true, subtree: true });
    return () => {
      cancelAnimationFrame(frame);
      sizes?.disconnect();
      changes?.disconnect();
    };
  }, [ready]);
  return { workspace, main };
}

/**
 * The page's tone on `<html>` as well: dialogs, menus and tooltips are drawn outside the shell's
 * root and take it from there.
 */
export function usePageTone(tone: Tone) {
  useEffect(() => {
    document.documentElement.dataset.tone = tone;
  }, [tone]);
  useEffect(
    () => () => {
      delete document.documentElement.dataset.tone;
    },
    [],
  );
}

/** The colour band behind the page's header and the engraving under its content. */
export function PageBand() {
  return (
    <>
      <div aria-hidden="true" data-shell="band" className="n9-band print:hidden">
        <Rosette />
      </div>
      <div aria-hidden="true" data-shell="watermark" className="n9-watermark print:hidden">
        <Rosette />
      </div>
    </>
  );
}
