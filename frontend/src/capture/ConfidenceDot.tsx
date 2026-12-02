"use client";

/**
 * Confidence of a captured field (E-05-T16): a coloured dot **and** the band's word — never colour
 * alone. High ≥ 0.90 green, Medium amber, Low red; a field nothing was read for is "Not found".
 */
import { useFormatMessage } from "@/i18n";

import type { Band } from "./api";
import { cm } from "./messages";

const DOT: Record<Band | "missing", string> = {
  high: "bg-fg-success",
  medium: "bg-fg-warning",
  low: "bg-fg-danger",
  missing: "bg-border-strong",
};
const WORD = { high: cm.bandHigh, medium: cm.bandMedium, low: cm.bandLow, missing: cm.bandMissing };

export function ConfidenceDot({
  band,
  score,
  missing = false,
}: {
  band: Band;
  score?: string | null;
  missing?: boolean;
}) {
  const fm = useFormatMessage();
  const key = missing ? "missing" : band;
  const word = fm(WORD[key]);
  return (
    <span
      data-confidence={key}
      className="inline-flex shrink-0 items-center gap-1.5 text-xs font-semibold text-fg-muted"
      title={score && !missing ? fm(cm.confidenceOf, { band: word, score }) : word}
    >
      <span aria-hidden="true" className={`inline-block h-2.5 w-2.5 rounded-full ${DOT[key]}`} />
      {word}
    </span>
  );
}
