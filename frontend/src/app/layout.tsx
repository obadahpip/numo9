import type { Metadata } from "next";
import { NextIntlClientProvider } from "next-intl";
import { headers } from "next/headers";
import { getLocale, getMessages } from "next-intl/server";
import type { ReactNode } from "react";

import { RateLimitToast } from "@/components/RateLimitToast";
import { defineMessages } from "@/i18n";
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
 * Root layout: the request's locale (A-10-T13) on `<html lang>` and in the i18n provider; the
 * rate-limit toast (S-06-T06) on every page. Public website pages (Q-01) send only the `web`,
 * `common` and `auth` namespaces to the browser (their client components use no others): the full
 * app catalogue is ~600 kB and would weigh on every marketing page.
 */
export default async function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  const [locale, all, headerList] = await Promise.all([getLocale(), getMessages(), headers()]);
  const catalogue = clientMessagesFor(all, headerList);
  return (
    <html lang={locale}>
      <body className="min-h-screen antialiased">
        <NextIntlClientProvider locale={locale} messages={catalogue} timeZone="America/Toronto">
          {children}
          <RateLimitToast />
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
