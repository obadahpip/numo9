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
 * reset, invitation. One centred card on the page background, the Numo9 wordmark above it — no
 * app shell (the visitor has no organisation yet) and no promotional content (UX principle 15).
 * The card holds the screen's `h1`.
 */
export function AuthLayout({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  const fm = useFormatMessage();
  return (
    <div className="flex min-h-screen flex-col items-center bg-surface-canvas px-4 py-10 md:py-20">
      <header className="mb-8 flex flex-col items-center gap-3 text-center">
        <p className="inline-flex items-center gap-2.5 text-xl font-semibold tracking-tight text-fg">
          {/* The same N9 mark as the app's sidebar; the visible name beside it is the text. */}
          <span
            aria-hidden="true"
            data-mark="N9"
            className="inline-flex size-9 items-center justify-center rounded-md bg-surface-inverse text-sm font-extrabold text-fg-inverse-accent before:content-[attr(data-mark)]"
          />
          {fm(messages.brand)}
        </p>
        <p className="text-sm text-fg-muted">{fm(messages.tagline)}</p>
      </header>
      <main
        id="main"
        className={`w-full ${wide ? "max-w-xl" : "max-w-md"} rounded-xl border border-border bg-surface p-6 shadow-elevation-1 md:p-8`}
      >
        {children}
      </main>
    </div>
  );
}
