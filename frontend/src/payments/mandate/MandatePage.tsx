"use client";

import { Badge, Button, SkeletonText } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import { mountSetupElement, type MountedSetup } from "../pay/stripeClient";
import {
  getMandatePage,
  getMandateStatus,
  startSetup,
  type MandateMethod,
  type MandatePageData,
} from "./api";

const m = defineMessages({
  forContact: {
    id: "payments.mandate.forContact",
    defaultMessage: "For {contact}",
    description: "Under the organisation name",
  },
  title: {
    id: "payments.mandate.title",
    defaultMessage: "Set up automatic payments",
    description: "Page heading",
  },
  intro: {
    id: "payments.mandate.intro",
    defaultMessage:
      "Your invoices will be collected automatically. You'll get each invoice by email first, and you can cancel at any time.",
    description: "Under the heading",
  },
  methodLabel: {
    id: "payments.mandate.methodLabel",
    defaultMessage: "Pay with",
    description: "Method choice legend",
  },
  bank: {
    id: "payments.mandate.bank",
    defaultMessage: "Bank account (PAD)",
    description: "Method: Canadian pre-authorized debit",
  },
  card: { id: "payments.mandate.card", defaultMessage: "Card", description: "Method" },
  authorizeBank: {
    id: "payments.mandate.authorizeBank",
    defaultMessage: "Authorize debits",
    description: "Primary button for PAD",
  },
  authorizeCard: {
    id: "payments.mandate.authorizeCard",
    defaultMessage: "Save card for automatic payments",
    description: "Primary button for a card",
  },
  trust: {
    id: "payments.mandate.trust",
    defaultMessage:
      "Your bank or card details go to Stripe, never to {org} or Numo9. You can cancel this authorization at any time.",
    description: "Trust note",
  },
  ready: {
    id: "payments.mandate.ready",
    defaultMessage: "Ready to authorize.",
    description: "Live status",
  },
  working: {
    id: "payments.mandate.working",
    defaultMessage: "Authorizing…",
    description: "Live status",
  },
  loading: {
    id: "payments.mandate.loading",
    defaultMessage: "Loading…",
    description: "Loading",
  },
  doneChip: {
    id: "payments.mandate.doneChip",
    defaultMessage: "Authorized",
    description: "Chip",
  },
  done: {
    id: "payments.mandate.done",
    defaultMessage: "Automatic payments are set up — {method}.",
    description: "Success",
  },
  doneNext: {
    id: "payments.mandate.doneNext",
    defaultMessage: "Invoices from {org} will be collected on their due date.",
    description: "Success detail",
  },
  pendingChip: {
    id: "payments.mandate.pendingChip",
    defaultMessage: "Verification pending",
    description: "Chip",
  },
  pending: {
    id: "payments.mandate.pending",
    defaultMessage: "We sent two small deposits to your bank account.",
    description: "Micro-deposits",
  },
  pendingNext: {
    id: "payments.mandate.pendingNext",
    defaultMessage:
      "Enter their amounts from the email Stripe sent you (1–2 business days) to finish.",
    description: "Micro-deposits detail",
  },
  expiredChip: {
    id: "payments.mandate.expiredChip",
    defaultMessage: "Link expired",
    description: "Chip",
  },
  expired: {
    id: "payments.mandate.expired",
    defaultMessage: "This setup link no longer works. Ask {org} for a new one.",
    description: "Expired or used link",
  },
  unavailable: {
    id: "payments.mandate.unavailable",
    defaultMessage: "Automatic payments can't be set up right now. Try again later.",
    description: "Gateway off",
  },
  notFound: {
    id: "payments.mandate.notFound",
    defaultMessage: "This setup link isn't valid.",
    description: "Unknown token",
  },
  failed: {
    id: "payments.mandate.failed",
    defaultMessage: "The authorization didn't go through: {reason}",
    description: "Error",
  },
});

const POLL_MS = 2_000;

/** `/mandate/<token>` — the public mandate setup page (P-04-T09, wireframe 640). */
export function MandatePage({ token }: Readonly<{ token: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const [page, setPage] = useState<MandatePageData | null>(null);
  const [missing, setMissing] = useState(false);
  const [method, setMethod] = useState<MandateMethod | null>(null);
  const [mountedFor, setMountedFor] = useState<MandateMethod | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [live, setLive] = useState("");
  const [error, setError] = useState("");
  const holder = useRef<HTMLDivElement>(null);
  const mounted = useRef<MountedSetup | null>(null);

  const load = useCallback(async () => {
    const result = await getMandatePage(token);
    if (result.status === 200) {
      setPage(result.body);
      setMethod((current) => current ?? result.body.methods[0] ?? null);
    } else setMissing(true);
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  // Start the setup for the chosen method and mount Stripe's element.
  useEffect(() => {
    if (!page || page.state !== "ready" || !page.available || !method || !holder.current) return;
    if (mountedFor === method) return;
    let cancelled = false;
    void (async () => {
      mounted.current?.destroy();
      mounted.current = null;
      const setup = await startSetup(token, method);
      if (cancelled) return;
      if (setup.status !== 200) {
        setError(setup.body.detail ?? "");
        return;
      }
      try {
        mounted.current = await mountSetupElement(holder.current as HTMLElement, {
          publishableKey: page.publishable_key,
          stripeAccount: page.stripe_account,
          clientSecret: setup.body.client_secret,
          locale,
        });
        setMountedFor(method);
        setLive(fm(m.ready));
      } catch {
        setError(fm(m.unavailable));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [fm, locale, method, mountedFor, page, token]);

  // After confirming, poll until Stripe's answer reaches Numo9 (webhook or status refresh).
  useEffect(() => {
    if (!confirmed || !page || page.state !== "ready") return;
    const timer = window.setTimeout(async () => {
      const next = await getMandateStatus(token);
      if (next.status === 200) setPage(next.body);
    }, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [confirmed, page, token]);

  const authorize = async () => {
    if (!mounted.current || busy) return;
    setBusy(true);
    setError("");
    setLive(fm(m.working));
    const result = await mounted.current.confirm(window.location.href);
    setBusy(false);
    if (result.error) {
      setError(result.error);
      setLive(fm(m.failed, { reason: result.error }));
      return;
    }
    setConfirmed(true);
    const next = await getMandateStatus(token);
    if (next.status === 200) setPage(next.body);
  };

  if (missing)
    return (
      <section className="mx-auto max-w-xl p-4" data-mandate-page="not-found">
        <p role="status">{fm(m.notFound)}</p>
      </section>
    );
  if (!page)
    return (
      <section className="mx-auto max-w-xl p-4" aria-busy>
        <p className="sr-only">{fm(m.loading)}</p>
        <SkeletonText lines={5} />
      </section>
    );

  const org = page.organisation.name;
  const shown = page.mandate.display_last4
    ? `${page.mandate.bank_name} •••• ${page.mandate.display_last4}`
    : page.mandate.bank_name;

  return (
    <section
      className="mx-auto flex max-w-xl flex-col gap-4 p-4"
      data-mandate-page={page.state}
      aria-labelledby="mandate-org"
    >
      <header className="flex items-center gap-3">
        <span
          aria-hidden
          className="flex h-11 w-11 items-center justify-center rounded-md bg-surface-accent font-bold text-fg-on-accent"
        >
          {org.slice(0, 2).toUpperCase()}
        </span>
        <div>
          <p id="mandate-org" className="text-lg font-bold">
            {org}
          </p>
          <p className="text-sm text-fg-muted">{fm(m.forContact, { contact: page.contact })}</p>
        </div>
      </header>
      <h1 className="text-xl font-bold">{fm(m.title)}</h1>

      {page.state === "active" && (
        <div className="flex flex-col gap-2" data-mandate-outcome="active">
          <Badge tone="success" dot>
            {fm(m.doneChip)}
          </Badge>
          <p className="font-semibold">{fm(m.done, { method: shown })}</p>
          <p className="text-sm text-fg-muted">{fm(m.doneNext, { org })}</p>
        </div>
      )}
      {page.state === "verification_pending" && (
        <div className="flex flex-col gap-2" data-mandate-outcome="verification">
          <Badge tone="info" dot>
            {fm(m.pendingChip)}
          </Badge>
          <p className="font-semibold">{fm(m.pending)}</p>
          <p className="text-sm text-fg-muted">{fm(m.pendingNext)}</p>
        </div>
      )}
      {page.state === "expired" && (
        <div className="flex flex-col gap-2" data-mandate-outcome="expired">
          <Badge tone="neutral" dot>
            {fm(m.expiredChip)}
          </Badge>
          <p>{fm(m.expired, { org })}</p>
        </div>
      )}
      {page.state === "ready" && !page.available && <p role="alert">{fm(m.unavailable)}</p>}

      {page.state === "ready" && page.available && (
        <>
          <p className="text-sm text-fg-muted">{fm(m.intro)}</p>
          <fieldset className="flex gap-2" disabled={busy || confirmed}>
            <legend className="sr-only">{fm(m.methodLabel)}</legend>
            {page.methods.map((choice) => (
              <label
                key={choice}
                className={`flex min-h-11 flex-1 cursor-pointer items-center justify-center rounded-md border px-3 text-sm font-semibold ${
                  method === choice
                    ? "border-surface-inverse bg-surface-inverse text-fg-on-inverse"
                    : "border-border"
                }`}
              >
                <input
                  type="radio"
                  className="sr-only"
                  name="mandate-method"
                  value={choice}
                  checked={method === choice}
                  onChange={() => setMethod(choice)}
                />
                {fm(choice === "acss_debit" ? m.bank : m.card)}
              </label>
            ))}
          </fieldset>
          <div ref={holder} className="min-h-40" data-setup-element="" />
          <Button
            size="md"
            disabled={!mountedFor || busy || confirmed}
            loading={busy}
            onClick={() => void authorize()}
          >
            {fm(method === "card" ? m.authorizeCard : m.authorizeBank)}
          </Button>
          <p className="text-xs text-fg-muted">{fm(m.trust, { org })}</p>
        </>
      )}
      {error && (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      )}
      <p role="status" aria-live="polite" className="text-sm">
        {live}
      </p>
    </section>
  );
}
