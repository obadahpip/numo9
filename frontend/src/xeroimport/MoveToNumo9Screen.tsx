"use client";

/** The Move to Numo9 screen (T-01-T25 …): the wizard with the later steps plugged in. */
import { MoveToNumo9 } from "./MoveToNumo9";
import { ReviewStep } from "./ReviewStep";

export function MoveToNumo9Screen({ org }: { org: string }) {
  return (
    <MoveToNumo9
      org={org}
      renderStep={(step, slot) =>
        step === "review" ? <ReviewStep org={org} batch={slot.batch} reload={slot.reload} /> : null
      }
    />
  );
}
