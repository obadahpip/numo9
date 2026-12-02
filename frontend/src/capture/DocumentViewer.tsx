"use client";

/**
 * Document viewer of the capture review (E-05-T15): the page images of the captured file (from
 * the capture API, drawn as the reader saw them) with zoom, rotation and page navigation, and
 * the **region a field was read from** highlighted on the page — the focused field's box, its
 * page shown when it is elsewhere.
 */
import { Button } from "@numo9/ui";
import Image from "next/image";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { pageUrl, type Region } from "./api";
import { cm } from "./messages";

const ZOOMS = [50, 75, 100, 125, 150, 200, 300];
/** Toolbar glyphs (decorative; each button has an accessible name). */
const MINUS = "\u2212";
const PLUS = "+";
const BACK = "\u2039";
const FORWARD = "\u203a";

export interface ViewerProps {
  org: string;
  itemId: string;
  name: string;
  pages: number;
  region: Region | null;
  /** The focused field's label, for the highlight's accessible name. */
  regionLabel: string;
}

export function DocumentViewer({ org, itemId, name, pages, region, regionLabel }: ViewerProps) {
  const fm = useFormatMessage();
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [rotation, setRotation] = useState(0);
  const count = Math.max(1, pages);

  useEffect(() => {
    setPage(1);
    setRotation(0);
  }, [itemId]);
  useEffect(() => {
    if (region && region.page !== page && region.page <= count) setPage(region.page);
  }, [region, page, count]);

  const zoomTo = (step: number) => {
    const at = ZOOMS.indexOf(zoom);
    setZoom(ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, at + step))] ?? 100);
  };
  const shown = region && region.page === page ? region : null;

  return (
    <section
      aria-labelledby="capture-viewer-title"
      className="flex min-h-[28rem] flex-col gap-2 rounded-lg border border-border bg-surface-subtle p-3 lg:sticky lg:top-4 lg:h-[calc(100vh-8rem)]"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="capture-viewer-title" className="me-auto text-sm font-semibold">
          {fm(cm.viewer)}
        </h2>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => zoomTo(-1)}
          aria-label={fm(cm.zoomOut)}
        >
          <span aria-hidden="true">{MINUS}</span>
        </Button>
        <span className="min-w-12 text-center text-xs tabular-nums" data-testid="zoom-level">
          {fm(cm.zoomLevel, { percent: zoom })}
        </span>
        <Button size="sm" variant="secondary" onClick={() => zoomTo(1)} aria-label={fm(cm.zoomIn)}>
          <span aria-hidden="true">{PLUS}</span>
        </Button>
        <Button size="sm" variant="secondary" onClick={() => setRotation((r) => (r + 90) % 360)}>
          {fm(cm.rotate)}
        </Button>
        <Button
          size="sm"
          variant="secondary"
          disabled={page <= 1}
          onClick={() => setPage((p) => Math.max(1, p - 1))}
          aria-label={fm(cm.previousPage)}
        >
          <span aria-hidden="true">{BACK}</span>
        </Button>
        <span className="text-xs" data-testid="page-of">
          {fm(cm.pageOf, { page, pages: count })}
        </span>
        <Button
          size="sm"
          variant="secondary"
          disabled={page >= count}
          onClick={() => setPage((p) => Math.min(count, p + 1))}
          aria-label={fm(cm.nextPage)}
        >
          <span aria-hidden="true">{FORWARD}</span>
        </Button>
      </div>
      {/* Focusable so a zoomed page can be scrolled from the keyboard. */}
      <div
        className="flex-1 overflow-auto rounded-md border border-border bg-surface p-2"
        tabIndex={0}
        role="region"
        aria-label={fm(cm.pageOf, { page, pages: count })}
      >
        <div
          className="relative mx-auto origin-center transition-transform"
          style={{ width: `${zoom}%`, transform: `rotate(${rotation}deg)` }}
          data-rotation={rotation}
        >
          {/* A page drawn by the API (same origin, private short cache): not optimised. */}
          <Image
            src={pageUrl(org, itemId, page)}
            alt={fm(cm.pageImage, { page, name })}
            width={1600}
            height={2070}
            unoptimized
            className="block h-auto w-full select-none"
            draggable={false}
          />
          {shown ? (
            <div
              role="img"
              aria-label={fm(cm.highlight, { field: regionLabel })}
              data-testid="region-highlight"
              data-page={shown.page}
              className="pointer-events-none absolute rounded-sm border-2 border-border-accent bg-surface-accent/25"
              style={{
                left: `${shown.x0 * 100}%`,
                top: `${shown.y0 * 100}%`,
                width: `${Math.max(0.5, (shown.x1 - shown.x0) * 100)}%`,
                height: `${Math.max(0.5, (shown.y1 - shown.y0) * 100)}%`,
              }}
            />
          ) : null}
        </div>
      </div>
    </section>
  );
}
