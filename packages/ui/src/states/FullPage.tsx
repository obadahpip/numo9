import type { ComponentPropsWithoutRef, ReactNode } from "react";

import { Rosette } from "../craft/Rosette";
import type { Tone } from "../craft/tones";
import { cn } from "../primitives/cn";

/**
 * A page that stands alone, before or outside the application shell (404, no access, a choice to
 * make first): the light band of the brand over the whole window, its engraving in two corners and
 * the content in the middle. The content brings its own `h1`.
 */
export function FullPage({
  tone = "sun",
  children,
  className,
  width = "max-w-2xl",
  ...rest
}: Omit<ComponentPropsWithoutRef<"main">, "children"> & {
  tone?: Tone;
  children: ReactNode;
  /** Widest the content gets. */
  width?: string;
}) {
  return (
    <main
      {...rest}
      data-tone={tone}
      className={cn(
        "relative flex min-h-screen flex-col items-center justify-center overflow-clip bg-tone-wash px-4 py-12 text-fg",
        className,
      )}
    >
      <Rosette className="-end-88 -top-72 size-[60rem]" />
      <Rosette className="-start-80 -bottom-96 size-[52rem] opacity-70" />
      <div className={cn("relative w-full", width)}>{children}</div>
    </main>
  );
}
