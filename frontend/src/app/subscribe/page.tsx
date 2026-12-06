import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthLayout } from "@/auth/AuthLayout";
import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";
import { SubscribeRedirect } from "@/web/subscribe/SubscribeRedirect";

const messages = defineMessages({
  title: {
    id: "subscribe.pageTitle",
    defaultMessage: "Subscribe · Numo9",
    description: "Browser tab title of /subscribe",
  },
});

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  return { title: fm(messages.title), robots: { index: false } };
}

/**
 * `/subscribe?package=<code>&interval=month|year` (Q-01-T17): the end of the website's
 * "Subscribe now" path — opens U-04's Stripe Checkout for the organisation the user owns.
 */
export default function SubscribePage() {
  return (
    <AuthLayout>
      <Suspense>
        <SubscribeRedirect />
      </Suspense>
    </AuthLayout>
  );
}
