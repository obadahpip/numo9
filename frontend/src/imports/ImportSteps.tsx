/**
 * The step list of an import wizard (B-03-T12 pattern, shared): the numbered steps with the
 * current one marked (`aria-current="step"`) and the current step's heading. Used by the contacts
 * import wizard and the depreciation template importer (I-04-T09: Upload · Map · Review).
 */
import { useFormatMessage } from "@/i18n";

import { m } from "./messages";

export function ImportSteps({
  names,
  step,
  heading,
}: Readonly<{
  /** The steps' names, in order. */
  names: string[];
  /** The current step, from 1. */
  step: number;
  /** The current step's heading ("Step 1 of 4: Upload"). */
  heading: string;
}>) {
  const fm = useFormatMessage();
  return (
    <>
      <ol aria-label={fm(m.steps)} className="flex flex-wrap gap-4 text-sm">
        {names.map((name, index) => (
          <li
            key={name}
            aria-current={step === index + 1 ? "step" : undefined}
            className={step === index + 1 ? "font-semibold text-fg" : "text-fg-muted"}
          >
            {fm(m.stepItem, { n: index + 1, name })}
          </li>
        ))}
      </ol>
      <h2 className="text-lg font-semibold">{heading}</h2>
    </>
  );
}
