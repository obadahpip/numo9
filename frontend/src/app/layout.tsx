import type { Metadata } from "next";
import { NextIntlClientProvider } from "next-intl";
import { headers } from "next/headers";
import { getLocale, getMessages } from "next-intl/server";
import type { ReactNode } from "react";

import { appearanceScript } from "@/components/appearanceScript";
import { RateLimitToast } from "@/components/RateLimitToast";
import { StyleNonce } from "@/csp/StyleNonce";
import { fontVariables } from "@/fonts";
import { defineMessages } from "@/i18n";
import { localeDirection, pseudoLocaleEnabled } from "@/i18n/locales";
import { getFormatMessage } from "@/i18n/server";
import { clientMessagesFor } from "@/web/clientMessages";

import "./globals.css";

const messages = defineMessages({
  title: { id: "common.brand", defaultMessage: "Numo9", description: "Product name" },
  description: {
    id: "common.tagline",
    defaultMessage: "Numbers build a brighter tomorrow",
    description: "Product tagline (page meta description)",
  },
});

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  return { title: fm(messages.title), description: fm(messages.description) };
}

/**
 * Root layout: the request's locale (A-10-T13; profile → cookie → browser, ADR-0021) on
 * `<html lang dir>` (X-01-T21: `dir` from the locale, ready for a right-to-left one) and in the
 * i18n provider; the rate-limit toast (S-06-T06) on every page. The
 * browser receives only the messages its page needs: the `web`, `common` and `auth` namespaces on
 * public website pages (Q-01), the route segment's message units on app pages (X-01-T10,
 * src/i18n/routeMessages.ts) — the whole catalogue is ~170 kB gzip.
 *
 * Z-02-T02: a tiny inline script (with the request's CSP nonce) applies the person's dark or
 * system appearance on app pages before the first paint, so a dark choice never flashes light.
 * `suppressHydrationWarning` covers the `data-theme` attribute it may add to <html>.
 */
export default async function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  const [locale, all, headerList] = await Promise.all([getLocale(), getMessages(), headers()]);
  const catalogue = clientMessagesFor(all, headerList);
  return (
    // data-pseudo-locale: the language switcher offers en-XA here (dev, staging — X-01-T17).
    <html
      lang={locale}
      dir={localeDirection(locale)}
      className={fontVariables}
      data-pseudo-locale={pseudoLocaleEnabled() ? "1" : undefined}
      suppressHydrationWarning
    >
      <head>
        <script
          nonce={headerList.get("x-nonce") ?? undefined}
          // Static text (no request data): see appearanceScript.ts.
          dangerouslySetInnerHTML={{ __html: appearanceScript }}
        />
      </head>
      <body className="min-h-screen antialiased">
        <StyleNonce nonce={headerList.get("x-nonce") ?? undefined} />
        <NextIntlClientProvider locale={locale} messages={catalogue} timeZone="America/Toronto">
          {children}
          <RateLimitToast />
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
