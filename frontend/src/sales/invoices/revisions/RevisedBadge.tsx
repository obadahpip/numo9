"use client";

/**
 * The purple "Revised" badge (D-03b-T20): on an invoice whose current revision is 1 or later
 * (101-1…), in the editor heading and on list rows. The text names the state; the colour (violet
 * 800 on violet 50, contrast 7.6:1) is only a cue. The shape is the design system's `Badge`; the
 * tokens have no violet, so the pair is set here.
 */
import { useFormatMessage } from "@/i18n";

import { rm } from "./messages";

export function RevisedBadge({ revision }: Readonly<{ revision: number | null | undefined }>) {
  const fm = useFormatMessage();
  if (!revision) return null;
  return (
    <span
      className="inline-flex max-w-full items-center rounded-full bg-[#f3e8ff] px-2.5 text-xs leading-5 font-semibold whitespace-nowrap text-[#5b21b6]"
      title={fm(rm.revisedTitle, { revision })}
      data-revised={revision}
    >
      {fm(rm.revised)}
    </span>
  );
}
