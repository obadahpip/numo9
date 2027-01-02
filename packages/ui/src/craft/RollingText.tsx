import type { HTMLAttributes } from "react";

import { cn } from "../primitives/cn";

const DIGITS = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"] as const;

/**
 * A figure whose digits roll to their new value. Screen readers get the plain text; the columns
 * are placed by `data-digit` (styles/craft.css), so server-rendered pages need no inline style.
 */
export function RollingText({
  value,
  className,
  textProps,
}: {
  value: string;
  className?: string;
  /** Attributes of the plain text (an id, a test id). */
  textProps?: HTMLAttributes<HTMLSpanElement> & { "data-testid"?: string };
}) {
  const characters = Array.from(value);
  return (
    <span className={cn("inline-flex", className)}>
      <span {...textProps} className="sr-only">
        {value}
      </span>
      <span aria-hidden="true" className="n9-roll">
        {characters.map((character, index) => {
          // Counted from the end: the cents stay the cents when a digit joins in front.
          const key = characters.length - index;
          return /^\d$/.test(character) ? (
            <span key={key}>
              <span className="n9-roll-column" data-digit={character}>
                {DIGITS.map((digit) => (
                  <span key={digit}>{digit}</span>
                ))}
              </span>
            </span>
          ) : (
            <span key={key} className="whitespace-pre">
              {character}
            </span>
          );
        })}
      </span>
    </span>
  );
}
