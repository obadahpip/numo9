import { Rosette } from "@numo9/ui/server-safe";
import type { ReactNode } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

const messages = defineMessages({
  brand: { id: "common.brand", defaultMessage: "Numo9", description: "Product name" },
  tagline: {
    id: "common.tagline",
    defaultMessage: "Numbers build a brighter tomorrow",
    description: "Product tagline (page meta description)",
  },
});

/**
 * Frame of the public authentication screens (A-02-T10…T12): sign-up, verify, login, 2FA,
 * reset, invitation. One sheet of paper on the brand's light band and its engraving (Z-03), the
 * Numo9 wordmark above it — no app shell (the visitor has no organisation yet) and no promotional
 * content (UX principle 15). The sheet holds the screen's `h1`.
 */
export function AuthLayout({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  const fm = useFormatMessage();
  return (
    <div
      data-tone="sun"
      className="relative flex min-h-screen flex-col overflow-clip bg-tone-wash px-4 text-fg sm:px-10"
    >
      <Rosette className="-end-88 -top-72 size-[60rem]" />
      <Rosette className="-start-80 -bottom-96 size-[52rem] opacity-70" />
      <header className="relative flex min-h-19 flex-wrap items-center justify-between gap-x-6 py-3">
        <p className="figure inline-flex items-center gap-2.5 text-[1.4375rem]">
          {/* The same N9 mark as the app's sidebar; the visible name beside it is the text. */}
          <span
            aria-hidden="true"
            data-mark="N9"
            className="inline-flex size-9.5 items-center justify-center rounded-[9px] bg-surface-accent text-base text-fg-on-accent before:content-[attr(data-mark)]"
          />
          {fm(messages.brand)}
        </p>
        <p className="text-base text-tone-ink max-sm:sr-only">{fm(messages.tagline)}</p>
      </header>
      <div className="relative flex flex-1 items-start justify-center pt-4 pb-14 md:items-center md:pt-0 md:pb-24">
        <main
          id="main"
          className={`w-full ${wide ? "max-w-xl" : "max-w-[29rem]"} rounded-[1.75rem] bg-surface p-6 shadow-[0_26px_50px_-28px_rgb(17_17_17/34%)] md:p-10`}
        >
          {children}
        </main>
      </div>
    </div>
  );
}
