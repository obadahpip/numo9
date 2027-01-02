import { cn } from "../primitives/cn";
import type { Tone } from "./tones";

/**
 * A guilloché rosette (Z-03): the fine engraving of a banknote, in the colour of the tone it sits
 * on. Decoration only — it fills space that would otherwise read as unfinished. The parent needs
 * `relative` and `overflow-hidden`; size and place come from utilities.
 */
export function Rosette({ tone, className }: { tone?: Tone; className?: string }) {
  return (
    <span
      aria-hidden="true"
      data-tone={tone}
      data-rosette=""
      className={cn("n9-rosette", className)}
    />
  );
}
