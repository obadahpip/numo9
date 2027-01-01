"use client";

/**
 * The purple "Revised" badge (D-03b-T20): on an invoice whose current revision is 1 or later
 * (101-1…), in the editor heading and on list rows. The text names the state; the colour (the
 * violet note of the design system) is only a cue. The shape is the design system's `Badge`.
 */
import { useFormatMessage } from "@/i18n";

import { rm } from "./messages";

export function RevisedBadge({ revision }: Readonly<{ revision: number | null | undefined }>) {
  const fm = useFormatMessage();
  if (!revision) return null;
  return (
    <span
      data-tone="violet"
      className="inline-flex max-w-full items-center rounded-full bg-tone-note px-2.5 text-xs leading-5 font-semibold whitespace-nowrap text-tone-ink"
      title={fm(rm.revisedTitle, { revision })}
      data-revised={revision}
    >
      {fm(rm.revised)}
    </span>
  );
}
