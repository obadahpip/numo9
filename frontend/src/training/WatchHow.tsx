"use client";

/**
 * "Watch how" (T-03-T15): a contextual link from a screen to the training chapter that shows it,
 * opening the player at the chapter's start. The targets are checked against the catalogue
 * (`WatchHow.test.tsx`) so a renamed chapter can't leave a dead link.
 */
import Link from "next/link";

import { useFormatMessage } from "@/i18n";

import { m } from "./messages";

/** Screen → (session, chapter start in seconds, chapter title). */
export const WATCH_HOW = {
  revision: {
    session: "S04",
    start: 14 * 60,
    chapter: "Sales and the invoice revision 101 → 101-1",
  },
  migration: { session: "S03", start: 0, chapter: "Conversion date and the files you need" },
  cycleSwitch: {
    session: "S05",
    start: 22 * 60,
    chapter: "Changing the filing frequency; an out-of-cycle period",
  },
  payRun: { session: "S08", start: 18 * 60, chapter: "A pay run from draft to approved" },
} as const;

export type WatchHowTopic = keyof typeof WATCH_HOW;

export function watchHowHref(topic: WatchHowTopic): string {
  const target = WATCH_HOW[topic];
  return `/help/training/${target.session}${target.start ? `?t=${target.start}` : ""}`;
}

export function WatchHow({ topic }: { topic: WatchHowTopic }) {
  const fm = useFormatMessage();
  return (
    <Link
      href={watchHowHref(topic)}
      className="inline-flex items-center gap-1 text-sm underline underline-offset-2"
      aria-label={fm(m.watchHowLabel, { chapter: WATCH_HOW[topic].chapter })}
    >
      {fm(m.watchHow)}
    </Link>
  );
}
