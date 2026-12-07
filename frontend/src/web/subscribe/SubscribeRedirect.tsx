"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { startCheckout } from "@/billing/api";
import { defineMessages, useFormatMessage } from "@/i18n";
import { loadMyOrganisations, type MyOrganisation } from "@/org/myOrganisations";

import { trackEvent } from "../analytics";
import {
  clearPendingSubscription,
  readPendingSubscription,
  type PendingSubscription,
} from "../funnel/subscribeIntent";

const messages = defineMessages({
  working: {
    id: "subscribe.working",
    defaultMessage: "Taking you to secure payment…",
    description: "Subscribe page while Stripe Checkout is being opened",
  },
  workingBody: {
    id: "subscribe.workingBody",
    defaultMessage:
      "{package}, billed {interval, select, year {yearly} other {monthly}}. Payment is handled by Stripe.",
    description: "Subscribe page body; {package} is the package code",
  },
  noChoice: {
    id: "subscribe.noChoice",
    defaultMessage: "Choose a package first",
    description: "Subscribe page without a package",
  },
  noChoiceBody: {
    id: "subscribe.noChoiceBody",
    defaultMessage: "Pick a package on the pricing page, then choose Subscribe now.",
    description: "Subscribe page without a package: what to do",
  },
  pricing: { id: "subscribe.pricing", defaultMessage: "See packages", description: "Link" },
  signIn: {
    id: "subscribe.signIn",
    defaultMessage: "Sign in to continue to payment",
    description: "Subscribe page when signed out",
  },
  noOrganisation: {
    id: "subscribe.noOrganisation",
    defaultMessage:
      "You don't own an organisation yet. Start a free trial to create one, then subscribe.",
    description: "Subscribe page when the user owns no organisation",
  },
  alreadySubscribed: {
    id: "subscribe.alreadySubscribed",
    defaultMessage:
      "This organisation already pays for a package. Change it from the subscription page.",
    description: "409 billing.already_subscribed",
  },
  subscriptionPage: {
    id: "subscribe.subscriptionPage",
    defaultMessage: "Open the subscription page",
    description: "Link to Settings › Subscription",
  },
  failed: {
    id: "subscribe.failed",
    defaultMessage: "We couldn't open the payment page.",
    description: "Checkout could not start",
  },
  retry: { id: "subscribe.retry", defaultMessage: "Try again", description: "Retry button" },
});

type State =
  | { kind: "working"; choice: PendingSubscription }
  | { kind: "noChoice" }
  | { kind: "signedOut"; choice: PendingSubscription }
  | { kind: "noOrganisation" }
  | { kind: "error"; message: string; org?: string };

/** The organisation to subscribe: one the user owns, a trial first (the one just created). */
export function organisationToSubscribe(orgs: MyOrganisation[]): MyOrganisation | null {
  const owned = orgs.filter((o) => o.membership?.role === "owner");
  return owned.find((o) => o.status === "trial") ?? owned[0] ?? null;
}

/** `?package=growth&interval=year`, else the choice remembered by the trial funnel. */
export function choiceFrom(query: URLSearchParams): PendingSubscription | null {
  const pkg = query.get("package") ?? "";
  if (/^[a-z0-9_-]{1,32}$/.test(pkg)) {
    return { package: pkg, interval: query.get("interval") === "year" ? "year" : "month" };
  }
  return readPendingSubscription();
}

/**
 * `/subscribe` (Q-01-T17): the "Subscribe now" path from the pricing page ends here after
 * sign-up, verification and the first sign-in — it starts U-04's Stripe Checkout for the chosen
 * package and interval on the organisation the user owns (`POST /api/v1/o/<org>/billing/checkout`)
 * and sends the browser to Stripe. The subscription itself is recorded by U-04's webhooks.
 */
export function SubscribeRedirect() {
  const fm = useFormatMessage();
  const query = useSearchParams();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<State>(() => {
    const choice = choiceFrom(new URLSearchParams(query?.toString() ?? ""));
    return choice ? { kind: "working", choice } : { kind: "noChoice" };
  });

  useEffect(() => {
    const choice = choiceFrom(new URLSearchParams(query?.toString() ?? ""));
    if (!choice) {
      setState({ kind: "noChoice" });
      return;
    }
    let cancelled = false;
    setState({ kind: "working", choice });
    void (async () => {
      let orgs: MyOrganisation[];
      try {
        orgs = await loadMyOrganisations();
      } catch {
        if (!cancelled) setState({ kind: "signedOut", choice });
        return;
      }
      const org = organisationToSubscribe(orgs);
      if (!org) {
        if (!cancelled) setState({ kind: "noOrganisation" });
        return;
      }
      const result = await startCheckout(org.id, {
        package: choice.package,
        interval: choice.interval,
      });
      if (cancelled) return;
      if (result.status === 200 || result.status === 201) {
        clearPendingSubscription();
        trackEvent("checkout_started", { package: choice.package, interval: choice.interval });
        window.location.assign(result.body.url);
        return;
      }
      const code = (result.body as { code?: string }).code;
      const detail = (result.body as { message?: string; detail?: string }).message;
      setState({
        kind: "error",
        message:
          code === "billing.already_subscribed"
            ? fm(messages.alreadySubscribed)
            : (detail ?? fm(messages.failed)),
        org: org.id,
      });
    })();
    return () => {
      cancelled = true;
    };
  }, [query, attempt, fm]);

  if (state.kind === "working")
    return (
      <div aria-busy="true" aria-live="polite">
        <h1 className="text-2xl font-semibold">{fm(messages.working)}</h1>
        <p className="mt-2 text-fg-muted">
          {fm(messages.workingBody, {
            package: state.choice.package,
            interval: state.choice.interval,
          })}
        </p>
      </div>
    );
  if (state.kind === "noChoice" || state.kind === "noOrganisation")
    return (
      <div>
        <h1 className="text-2xl font-semibold">{fm(messages.noChoice)}</h1>
        <p className="mt-2">
          {fm(state.kind === "noChoice" ? messages.noChoiceBody : messages.noOrganisation)}
        </p>
        <Link href="/en/pricing" className="mt-4 inline-block font-semibold text-fg-link underline">
          {fm(messages.pricing)}
        </Link>
      </div>
    );
  if (state.kind === "signedOut") {
    const next = `/subscribe?package=${encodeURIComponent(state.choice.package)}&interval=${state.choice.interval}`;
    return (
      <div>
        <h1 className="text-2xl font-semibold">{fm(messages.signIn)}</h1>
        <Link
          href={`/login?next=${encodeURIComponent(next)}`}
          className="mt-4 inline-block font-semibold text-fg-link underline"
        >
          {fm(messages.signIn)}
        </Link>
      </div>
    );
  }
  return (
    <div role="alert">
      <h1 className="text-2xl font-semibold">{fm(messages.failed)}</h1>
      <p className="mt-2">{state.message}</p>
      <div className="mt-4 flex gap-4">
        <button
          type="button"
          onClick={() => setAttempt((a) => a + 1)}
          className="font-semibold text-fg-link underline"
        >
          {fm(messages.retry)}
        </button>
        {state.org ? (
          <Link
            href={`/o/${state.org}/settings/subscription`}
            className="font-semibold text-fg-link underline"
          >
            {fm(messages.subscriptionPage)}
          </Link>
        ) : null}
      </div>
    </div>
  );
}
