"use client";

/**
 * The five-step stepper of the pay-run wizard (N-02 wireframes n02-440…444): number and name of
 * each step, done steps ticked with the word "done" for screen readers (never colour alone), the
 * current step marked `aria-current="step"` and announced politely.
 */
import { cn } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import { rm } from "./messages";

/** Decorative tick of a done step (its label says "done" in words). */
const ICON_DONE = "\u2713";

const NAMES = [rm.stepPeriod, rm.stepHours, rm.stepReview, rm.stepApprove, rm.stepPost];

export function RunStepper({ current }: Readonly<{ current: number }>) {
  const fm = useFormatMessage();
  return (
    <nav aria-label={fm(rm.stepsLabel)} className="rounded-lg border border-border bg-surface p-3">
      <ol className="flex flex-wrap gap-x-6 gap-y-2">
        {NAMES.map((name, index) => {
          const step = index + 1;
          const done = step < current;
          const here = step === current;
          const label = fm(name);
          return (
            <li
              key={name.id}
              aria-current={here ? "step" : undefined}
              className="flex items-center gap-2 text-sm"
            >
              <span
                aria-hidden="true"
                className={cn(
                  "flex size-6 items-center justify-center rounded-full border text-xs font-bold",
                  here
                    ? "border-tone-line bg-tone-note text-tone-ink"
                    : "border-tone-line bg-surface text-tone-ink",
                )}
              >
                {done ? ICON_DONE : step}
              </span>
              <span className={cn("text-fg", here && "font-semibold")}>
                {done ? fm(rm.stepDone, { name: label }) : label}
              </span>
            </li>
          );
        })}
      </ol>
      <p role="status" aria-live="polite" className="sr-only">
        {fm(rm.stepStatus, { step: current, name: fm(NAMES[current - 1] ?? rm.stepPeriod) })}
      </p>
    </nav>
  );
}
