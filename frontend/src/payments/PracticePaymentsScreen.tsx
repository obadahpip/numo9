"use client";

import { PracticeDenied, refusalDetail } from "@/components/PracticeDenied";
import { Badge, Button, ErrorState, LoadingRegion, SkeletonText } from "@numo9/ui";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import {
  connectPracticeStripe,
  getPracticeGateway,
  practiceOnboardingLink,
  refreshPracticeGateway,
  type PracticeGatewayState,
} from "./api";
import { mountOnboarding } from "./onboarding";
import { BannerPanel, StepIndicator } from "./PaymentsSettingsScreen";

const m = defineMessages({
  title: {
    id: "payments.practice.title",
    defaultMessage: "Payouts for your services",
    description: "Page heading",
  },
  intro: {
    id: "payments.practice.intro",
    defaultMessage:
      "Connect your practice's own Stripe account so client organisations can buy your services in their portal. Practices are free on Numo9 and keep their whole service price; Stripe charges its own fees.",
    description: "Text under the heading",
  },
  connect: {
    id: "payments.practice.connect",
    defaultMessage: "Connect with Stripe",
    description: "Button",
  },
  finishSetup: {
    id: "payments.practice.finishSetup",
    defaultMessage: "Finish setup",
    description: "Button",
  },
  refresh: {
    id: "payments.practice.refresh",
    defaultMessage: "Refresh status",
    description: "Button",
  },
  hosted: {
    id: "payments.practice.hosted",
    defaultMessage: "Can't load the form? Open Stripe's secure page instead",
    description: "Link to the hosted onboarding",
  },
  embeddedFailed: {
    id: "payments.practice.embeddedFailed",
    defaultMessage: "Stripe's form couldn't load here. Use Stripe's secure page instead.",
    description: "When the embedded component fails",
  },
  ready: {
    id: "payments.practice.ready",
    defaultMessage: "Ready: client organisations can pay for your services online.",
    description: "Active state text",
  },
  loading: {
    id: "payments.practice.loading",
    defaultMessage: "Loading payouts…",
    description: "Loading state",
  },
  loadFailed: {
    id: "payments.practice.loadFailed",
    defaultMessage: "Payouts couldn't be loaded",
    description: "Error title",
  },
  retry: { id: "payments.practice.retry", defaultMessage: "Try again", description: "Retry" },
});

/** Practice ▸ Settings ▸ Payouts (P-01-T17): the practice's own Stripe Connect account. */
export function PracticePaymentsScreen({ practice }: Readonly<{ practice: string }>) {
  const fm = useFormatMessage();
  const search = useSearchParams();
  const [state, setState] = useState<PracticeGatewayState | null>(null);
  const [failed, setFailed] = useState(false);
  const [denied, setDenied] = useState<string | null>(null);
  const [busy, setBusy] = useState("");
  const [session, setSession] = useState<{ key: string; secret: string } | null>(null);
  const [embedFailed, setEmbedFailed] = useState(false);
  const holder = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    const back = search?.get("onboarding");
    let result = back ? await refreshPracticeGateway(practice) : await getPracticeGateway(practice);
    if (result.status === 409) result = await getPracticeGateway(practice);
    if (result.status === 200) {
      setState(result.body);
      setFailed(false);
    } else if (result.status === 403) {
      setDenied(refusalDetail(result.body) ?? "");
    } else setFailed(true);
  }, [practice, search]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!session || !holder.current) return;
    let made: { destroy: () => void } | null = null;
    mountOnboarding(holder.current, session.key, session.secret, () => void load())
      .then((onboarding) => {
        made = onboarding;
      })
      .catch(() => setEmbedFailed(true));
    return () => made?.destroy();
  }, [load, session]);

  const connect = async () => {
    setBusy("connect");
    const result = await connectPracticeStripe(practice);
    setBusy("");
    if (result.status !== 200) return;
    setState(result.body);
    if (result.body.client_secret && result.body.publishable_key)
      setSession({ key: result.body.publishable_key, secret: result.body.client_secret });
    else if (result.body.client_secret) setEmbedFailed(true);
  };

  const hosted = async () => {
    setBusy("hosted");
    const result = await practiceOnboardingLink(practice);
    setBusy("");
    if (result.status === 200) window.location.assign(result.body.url);
  };

  if (denied !== null) return <PracticeDenied detail={denied || undefined} />;
  if (failed)
    return (
      <ErrorState title={fm(m.loadFailed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />
    );
  if (!state)
    return (
      <LoadingRegion label={fm(m.loading)}>
        <SkeletonText lines={3} />
      </LoadingRegion>
    );
  const gateway = state.gateway;
  return (
    <section
      aria-labelledby="practice-payments-title"
      className="flex flex-col gap-6"
      data-practice-payments=""
    >
      <header>
        <h1 id="practice-payments-title" className="text-2xl font-semibold tracking-tight text-fg">
          {fm(m.title)}
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
      </header>
      <StepIndicator current={state.steps.current} done={state.steps.done} />
      {gateway && (
        <div className="flex flex-wrap items-center gap-3" data-payments-status={gateway.status}>
          <Badge tone={gateway.status === "active" ? "success" : "info"} dot>
            {gateway.status_label}
          </Badge>
          <span className="text-sm text-fg-muted">{gateway.account}</span>
        </div>
      )}
      {gateway?.banner && <BannerPanel banner={gateway.banner} />}
      {gateway?.status === "active" && <p>{fm(m.ready)}</p>}
      <div className="flex flex-wrap gap-3">
        {gateway?.status !== "active" && (
          <Button loading={busy === "connect"} onClick={() => void connect()}>
            {gateway ? fm(m.finishSetup) : fm(m.connect)}
          </Button>
        )}
        {gateway && (
          <Button variant="secondary" onClick={() => void load()}>
            {fm(m.refresh)}
          </Button>
        )}
      </div>
      {gateway && gateway.status !== "active" && (
        <div className="rounded-lg border border-dashed border-border p-4">
          <div ref={holder} data-payments-embedded="" />
          {embedFailed && (
            <p role="alert" className="text-fg-warning">
              {fm(m.embeddedFailed)}
            </p>
          )}
          <button
            type="button"
            className="mt-3 text-sm font-semibold underline"
            disabled={busy === "hosted"}
            onClick={() => void hosted()}
          >
            {fm(m.hosted)}
          </button>
        </div>
      )}
    </section>
  );
}
