"use client";

import {
  Badge,
  Button,
  ErrorState,
  LoadingRegion,
  Select,
  SkeletonText,
  Switch,
  type BadgeTone,
} from "@numo9/ui";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import {
  connectStripe,
  dashboardLink,
  getGateway,
  onboardingLink,
  refreshGateway,
  saveMapping,
  saveMethods,
  type Banner,
  type GatewayState,
  type Mapping,
  type MethodKey,
  type StepKey,
} from "./api";
import { DisconnectSection } from "./DisconnectSection";
import { AutoCollectSetting } from "./AutoCollect";
import { OrgPayLinkSetting } from "./PayLinkSettings";
import { mountOnboarding, type EmbeddedOnboarding } from "./onboarding";

const m = defineMessages({
  title: {
    id: "payments.settings.title",
    defaultMessage: "Online payments",
    description: "Page heading",
  },
  intro: {
    id: "payments.settings.intro",
    defaultMessage:
      "Let customers pay your invoices by card, Apple Pay / Google Pay or pre-authorized debit (PAD). Money goes to your own Stripe account — you are the merchant, and Numo9 takes no fee.",
    description: "Text under the heading",
  },
  stepsLabel: {
    id: "payments.settings.steps",
    defaultMessage: "Setup steps",
    description: "Accessible name of the step indicator",
  },
  stepConnect: {
    id: "payments.settings.step.connect",
    defaultMessage: "Connect",
    description: "Step 1",
  },
  stepVerify: {
    id: "payments.settings.step.verify",
    defaultMessage: "Verify",
    description: "Step 2",
  },
  stepMethods: {
    id: "payments.settings.step.methods",
    defaultMessage: "Choose methods",
    description: "Step 3",
  },
  stepDone: {
    id: "payments.settings.step.done",
    defaultMessage: "{step} (done)",
    description: "Screen-reader text of a finished step",
  },
  connectTitle: {
    id: "payments.settings.connectTitle",
    defaultMessage: "Get paid online",
    description: "Card heading before connecting",
  },
  connect: {
    id: "payments.settings.connect",
    defaultMessage: "Connect with Stripe",
    description: "Button",
  },
  connectNote: {
    id: "payments.settings.connectNote",
    defaultMessage:
      "Takes about 5 minutes. You'll need your business number, a bank account for payouts and ID for the business representative.",
    description: "Under the connect button",
  },
  setsUpTitle: {
    id: "payments.settings.setsUpTitle",
    defaultMessage: "What Numo9 sets up for you",
    description: "Heading",
  },
  setsUpClearing: {
    id: "payments.settings.setsUpClearing",
    defaultMessage: "A “Stripe Clearing” account where payments wait until Stripe pays them out",
    description: "List item",
  },
  setsUpFees: {
    id: "payments.settings.setsUpFees",
    defaultMessage: "“Payment processing fees” for Stripe's fees — you can change both accounts",
    description: "List item",
  },
  setsUpPayouts: {
    id: "payments.settings.setsUpPayouts",
    defaultMessage:
      "Payouts post to your bank account and are suggested for matching with your bank import",
    description: "List item",
  },
  testMode: { id: "payments.settings.testMode", defaultMessage: "Test mode", description: "Chip" },
  testModeNote: {
    id: "payments.settings.testModeNote",
    defaultMessage: "Test mode: no real money moves.",
    description: "Next to the test-mode chip",
  },
  finishSetup: {
    id: "payments.settings.finishSetup",
    defaultMessage: "Finish setup",
    description: "Button",
  },
  hostedFallback: {
    id: "payments.settings.hostedFallback",
    defaultMessage: "Can't load the form? Open Stripe's secure page instead",
    description: "Link to the hosted onboarding",
  },
  verifyNote: {
    id: "payments.settings.verifyNote",
    defaultMessage: "Stripe checks identity. Numo9 never sees ID documents or full bank numbers.",
    description: "Under the onboarding form",
  },
  embeddedFailed: {
    id: "payments.settings.embeddedFailed",
    defaultMessage: "Stripe's form couldn't load here. Use Stripe's secure page instead.",
    description: "When the embedded component fails",
  },
  due: {
    id: "payments.settings.due",
    defaultMessage: "Due by {date}",
    description: "Requirement deadline",
  },
  status: { id: "payments.settings.status", defaultMessage: "Status", description: "Card heading" },
  chargesOn: {
    id: "payments.settings.chargesOn",
    defaultMessage: "Accepting payments",
    description: "Status line",
  },
  chargesOff: {
    id: "payments.settings.chargesOff",
    defaultMessage: "Not accepting payments yet",
    description: "Status line",
  },
  payoutsOn: {
    id: "payments.settings.payoutsOn",
    defaultMessage: "Payouts enabled",
    description: "Status line",
  },
  payoutsOff: {
    id: "payments.settings.payoutsOff",
    defaultMessage: "Payouts paused",
    description: "Status line",
  },
  refreshed: {
    id: "payments.settings.refreshed",
    defaultMessage: "Last update from Stripe {time}",
    description: "Status line",
  },
  refresh: {
    id: "payments.settings.refresh",
    defaultMessage: "Refresh status",
    description: "Button",
  },
  dashboard: {
    id: "payments.settings.dashboard",
    defaultMessage: "Open Stripe Express dashboard",
    description: "Button",
  },
  methodsTitle: {
    id: "payments.settings.methodsTitle",
    defaultMessage: "Payment methods",
    description: "Card heading",
  },
  methodCard: {
    id: "payments.settings.method.card",
    defaultMessage: "Visa, Mastercard and American Express",
    description: "Cards method description",
  },
  methodWallets: {
    id: "payments.settings.method.wallets",
    defaultMessage: "Shown on phones and browsers that support them; needs cards",
    description: "Wallets method description",
  },
  methodPad: {
    id: "payments.settings.method.pad",
    defaultMessage: "Canadian bank accounts; shown as pending until the payment clears",
    description: "PAD method description",
  },
  accountsTitle: {
    id: "payments.settings.accountsTitle",
    defaultMessage: "Accounts",
    description: "Card heading",
  },
  clearing: {
    id: "payments.settings.clearing",
    defaultMessage: "Stripe clearing account",
    description: "Field",
  },
  fees: { id: "payments.settings.fees", defaultMessage: "Processing fees", description: "Field" },
  payouts: {
    id: "payments.settings.payouts",
    defaultMessage: "Payouts arrive in",
    description: "Field",
  },
  choose: {
    id: "payments.settings.choose",
    defaultMessage: "Choose an account",
    description: "Select placeholder",
  },
  saved: {
    id: "payments.settings.saved",
    defaultMessage: "Saved.",
    description: "Announced after a change",
  },
  readOnly: {
    id: "payments.settings.readOnly",
    defaultMessage: "Only people who manage online payments can change these settings.",
    description: "Note for viewers",
  },
  loading: {
    id: "payments.settings.loading",
    defaultMessage: "Loading online payments…",
    description: "Loading state",
  },
  loadFailed: {
    id: "payments.settings.loadFailed",
    defaultMessage: "Online payments couldn't be loaded",
    description: "Error title",
  },
  loadFailedBody: {
    id: "payments.settings.loadFailedBody",
    defaultMessage: "Verify your connection, then try again.",
    description: "Error body",
  },
  retry: { id: "payments.settings.retry", defaultMessage: "Try again", description: "Retry" },
  gated: {
    id: "payments.settings.gated",
    defaultMessage:
      "Online payments are included in the Accounting product, which isn't in your current package.",
    description: "Gate text (gap 6)",
  },
  comparePackages: {
    id: "payments.settings.comparePackages",
    defaultMessage: "Compare packages",
    description: "Link",
  },
  actionFailed: {
    id: "payments.settings.actionFailed",
    defaultMessage: "That didn't work: {reason}",
    description: "Generic action error with the server's reason",
  },
});

const STATUS_TONE: Record<string, BadgeTone> = {
  onboarding: "info",
  active: "success",
  restricted: "warning",
  rejected: "danger",
  disconnected: "neutral",
};

const STEPS: StepKey[] = ["connect", "verify", "methods"];
/** Separators and marks (not words): kept out of the JSX text for the i18n lint rule. */
const SEP = " · ";
const CHECK = "✓ ";

function detail(body: unknown): string {
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>;
    if (typeof record.detail === "string") return record.detail;
    for (const value of Object.values(record))
      if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return "";
}

export function BannerPanel({ banner }: Readonly<{ banner: Banner }>) {
  const fm = useFormatMessage();
  const tone =
    banner.level === "warning"
      ? "border-border bg-surface-warning-subtle text-fg-warning"
      : banner.level === "error"
        ? "border-border-danger bg-surface-danger-subtle text-fg-danger"
        : "border-border bg-surface-info-subtle text-fg-info";
  return (
    <div
      className={`rounded-md border p-4 ${tone}`}
      role={banner.level === "info" ? "status" : "alert"}
      data-payments-banner={banner.level}
    >
      <p className="font-semibold">{banner.title}</p>
      {banner.items.length > 0 && (
        <ul className="mt-2 list-disc pl-5">
          {banner.items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )}
      {banner.deadline && (
        <p className="mt-2 text-sm text-fg-muted">
          {fm(m.due, { date: banner.deadline.slice(0, 10) })}
        </p>
      )}
    </div>
  );
}

export function StepIndicator({ current, done }: Readonly<{ current: StepKey; done: StepKey[] }>) {
  const fm = useFormatMessage();
  const names: Record<StepKey, string> = {
    connect: fm(m.stepConnect),
    verify: fm(m.stepVerify),
    methods: fm(m.stepMethods),
  };
  return (
    <ol aria-label={fm(m.stepsLabel)} className="flex flex-wrap gap-2" data-payments-steps="">
      {STEPS.map((step, index) => {
        const finished = done.includes(step);
        const isCurrent = step === current && !finished;
        return (
          <li
            key={step}
            aria-current={isCurrent ? "step" : undefined}
            data-step={step}
            data-state={finished ? "done" : isCurrent ? "current" : "todo"}
            className={
              finished
                ? "rounded-full bg-surface-success-subtle px-4 py-1 text-sm font-semibold text-fg-success"
                : isCurrent
                  ? "rounded-full bg-fg px-4 py-1 text-sm font-semibold text-surface"
                  : "rounded-full border border-border px-4 py-1 text-sm text-fg-muted"
            }
          >
            <span aria-hidden>{finished ? CHECK : String(index + 1).padEnd(2)}</span>
            {finished ? fm(m.stepDone, { step: names[step] }) : names[step]}
          </li>
        );
      })}
    </ol>
  );
}

export function PaymentsSettingsScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const search = useSearchParams();
  const [state, setState] = useState<GatewayState | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error" | "gated">("loading");
  const [busy, setBusy] = useState<string>("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [embedFailed, setEmbedFailed] = useState(false);
  const [session, setSession] = useState<{ key: string; secret: string } | null>(null);
  const holder = useRef<HTMLDivElement>(null);
  const embedded = useRef<EmbeddedOnboarding | null>(null);

  const apply = useCallback((result: { status: number; body: unknown }) => {
    if (result.status === 402) {
      setStatus("gated");
      return false;
    }
    if (result.status >= 200 && result.status < 300) {
      setState(result.body as GatewayState);
      setStatus("ready");
      setError("");
      return true;
    }
    setError(detail(result.body) || String(result.status));
    return false;
  }, []);

  const load = useCallback(async () => {
    setStatus("loading");
    const back = search?.get("onboarding");
    const result = back ? await refreshGateway(org) : await getGateway(org);
    if (result.status === 409 || (!apply(result) && result.status !== 402)) {
      const plain = await getGateway(org);
      if (!apply(plain) && plain.status !== 402) setStatus("error");
    }
  }, [apply, org, search]);

  useEffect(() => {
    void load();
    return () => embedded.current?.destroy();
  }, [load]);

  const hosted = async () => {
    setBusy("hosted");
    const result = await onboardingLink(org);
    setBusy("");
    if (result.status === 200) window.location.assign(result.body.url);
    else setError(detail(result.body) || String(result.status));
  };

  const startOnboarding = async () => {
    setBusy("connect");
    const result = await connectStripe(org);
    setBusy("");
    if (!apply(result)) return;
    const secret = result.body.client_secret;
    const key = result.body.publishable_key;
    if (!secret) return;
    if (!key) {
      setEmbedFailed(true);
      return;
    }
    setSession({ key, secret });
  };

  // Mount Stripe's embedded onboarding once the onboarding area is on the page.
  useEffect(() => {
    if (!session || !holder.current) return;
    let cancelled = false;
    embedded.current?.destroy();
    mountOnboarding(holder.current, session.key, session.secret, () => {
      void refreshGateway(org).then(apply);
    })
      .then((made) => {
        if (cancelled) made.destroy();
        else {
          embedded.current = made;
          setEmbedFailed(false);
        }
      })
      .catch(() => setEmbedFailed(true));
    return () => {
      cancelled = true;
    };
  }, [apply, org, session]);

  const run = async (name: string, action: () => Promise<{ status: number; body: unknown }>) => {
    setBusy(name);
    const result = await action();
    setBusy("");
    if (apply(result)) setNotice(fm(m.saved));
  };

  if (status === "loading" && !state)
    return (
      <LoadingRegion label={fm(m.loading)}>
        <SkeletonText lines={4} />
      </LoadingRegion>
    );
  if (status === "gated")
    return (
      <section aria-labelledby="payments-title" data-payments-gated="">
        <h1 id="payments-title" className="text-2xl font-semibold tracking-tight text-fg">
          {fm(m.title)}
        </h1>
        <p className="mt-4">{fm(m.gated)}</p>
        <Link className="underline" href={`/o/${org}/settings/package-features`}>
          {fm(m.comparePackages)}
        </Link>
      </section>
    );
  if (status === "error" || !state)
    return (
      <ErrorState
        title={fm(m.loadFailed)}
        body={fm(m.loadFailedBody)}
        retryLabel={fm(m.retry)}
        onRetry={() => void load()}
      />
    );

  const gateway = state.gateway;
  const manage = state.can.manage;
  const enabled = new Set(gateway?.methods.filter((row) => row.enabled).map((row) => row.method));
  const toggle = (method: MethodKey, on: boolean) => {
    const next = new Set(enabled);
    if (on) next.add(method);
    else next.delete(method);
    if (method === "card" && !on) next.delete("wallets");
    void run(`method-${method}`, () => saveMethods(org, [...next] as MethodKey[]));
  };
  const map = (key: keyof Mapping, value: string) =>
    void run(`map-${key}`, () => saveMapping(org, { [key]: value }));
  const descriptions: Record<MethodKey, string> = {
    card: fm(m.methodCard),
    wallets: fm(m.methodWallets),
    acss_debit: fm(m.methodPad),
  };

  return (
    <section
      aria-labelledby="payments-title"
      className="flex flex-col gap-6"
      data-payments-settings=""
    >
      <header>
        <h1 id="payments-title" className="text-2xl font-semibold tracking-tight text-fg">
          {fm(m.title)}
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
      </header>
      <StepIndicator current={state.steps.current} done={state.steps.done} />
      <p aria-live="polite" className="sr-only" data-payments-live="">
        {notice}
      </p>
      {error && (
        <p role="alert" className="text-fg-danger">
          {fm(m.actionFailed, { reason: error })}
        </p>
      )}
      {!manage && <p className="text-sm text-fg-muted">{fm(m.readOnly)}</p>}

      {!state.connected && (
        <div className="rounded-lg border border-border p-6" data-payments-connect="">
          <h2 className="text-lg font-bold">{fm(m.connectTitle)}</h2>
          <Button
            className="mt-4"
            loading={busy === "connect"}
            disabled={!manage}
            onClick={() => void startOnboarding()}
          >
            {fm(m.connect)}
          </Button>
          <p className="mt-3 text-sm text-fg-muted">{fm(m.connectNote)}</p>
          <h3 className="mt-6 font-semibold">{fm(m.setsUpTitle)}</h3>
          <ul className="mt-2 list-disc pl-5 text-sm">
            <li>{fm(m.setsUpClearing)}</li>
            <li>{fm(m.setsUpFees)}</li>
            <li>{fm(m.setsUpPayouts)}</li>
          </ul>
        </div>
      )}

      {gateway && (
        <div className="rounded-lg border border-border p-6" data-payments-status={gateway.status}>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-lg font-bold">{fm(m.status)}</h2>
            <Badge tone={STATUS_TONE[gateway.status] ?? "neutral"} dot>
              {gateway.status_label}
            </Badge>
            {gateway.mode === "test" && <Badge tone="warning">{fm(m.testMode)}</Badge>}
          </div>
          <p className="mt-2">
            {[
              gateway.charges_enabled ? fm(m.chargesOn) : fm(m.chargesOff),
              gateway.payouts_enabled ? fm(m.payoutsOn) : fm(m.payoutsOff),
              gateway.account,
              ...(gateway.mode === "test" ? [fm(m.testModeNote)] : []),
            ].join(SEP)}
          </p>
          {gateway.status_refreshed_at && (
            <p className="text-sm text-fg-muted">
              {fm(m.refreshed, {
                time: new Date(gateway.status_refreshed_at).toLocaleString(),
              })}
            </p>
          )}
          {gateway.banner && (
            <div className="mt-4">
              <BannerPanel banner={gateway.banner} />
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-3">
            {gateway.status !== "active" && manage && (
              <Button loading={busy === "connect"} onClick={() => void startOnboarding()}>
                {fm(m.finishSetup)}
              </Button>
            )}
            <Button
              variant="secondary"
              loading={busy === "refresh"}
              disabled={!manage}
              onClick={() => void run("refresh", () => refreshGateway(org))}
            >
              {fm(m.refresh)}
            </Button>
            {gateway.status === "active" && gateway.topology === "express" && manage && (
              <Button
                variant="secondary"
                loading={busy === "dashboard"}
                onClick={() => {
                  setBusy("dashboard");
                  void dashboardLink(org).then((result) => {
                    setBusy("");
                    if (result.status === 200) window.open(result.body.url, "_blank", "noopener");
                  });
                }}
              >
                {fm(m.dashboard)}
              </Button>
            )}
          </div>
        </div>
      )}

      {gateway && gateway.status !== "active" && (
        <div
          className="rounded-lg border border-dashed border-border p-4"
          data-payments-onboarding=""
        >
          <div ref={holder} data-payments-embedded="" />
          {embedFailed && (
            <p role="alert" className="text-fg-warning">
              {fm(m.embeddedFailed)}
            </p>
          )}
          <button
            type="button"
            className="mt-3 text-sm font-semibold underline"
            disabled={!manage || busy === "hosted"}
            onClick={() => void hosted()}
          >
            {fm(m.hostedFallback)}
          </button>
          <p className="mt-1 text-sm text-fg-muted">{fm(m.verifyNote)}</p>
        </div>
      )}

      {gateway && (
        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-lg border border-border p-6" data-payments-methods="">
            <h2 className="text-lg font-bold">{fm(m.methodsTitle)}</h2>
            <div className="mt-4 flex flex-col gap-4">
              {gateway.methods.map((row) => (
                <div key={row.method} data-method={row.method}>
                  <Switch
                    label={row.label}
                    description={row.available ? descriptions[row.method] : row.reason}
                    checked={row.enabled}
                    disabled={
                      !manage ||
                      busy !== "" ||
                      (!row.available && !row.enabled) ||
                      (row.method === "wallets" && !enabled.has("card"))
                    }
                    onCheckedChange={(on: boolean) => toggle(row.method, on)}
                  />
                </div>
              ))}
            </div>
          </div>
          <div className="rounded-lg border border-border p-6" data-payments-mapping="">
            <h2 className="text-lg font-bold">{fm(m.accountsTitle)}</h2>
            <p className="mt-1 text-sm text-fg-muted">{gateway.mapping.explanation}</p>
            {(
              [
                ["clearing_account", m.clearing, gateway.choices.clearing_accounts],
                ["fee_account", m.fees, gateway.choices.fee_accounts],
                ["payout_account", m.payouts, gateway.choices.payout_accounts],
              ] as const
            ).map(([key, label, options]) => (
              <div key={key} className="mt-4" data-mapping={key}>
                <label id={`payments-${key}`} className="text-sm font-semibold">
                  {fm(label)}
                </label>
                <Select
                  aria-labelledby={`payments-${key}`}
                  value={gateway.mapping[key]?.id}
                  placeholder={fm(m.choose)}
                  disabled={!manage || busy !== ""}
                  options={options.map((option) => ({
                    value: option.id,
                    label: `${option.code} · ${option.name}`,
                  }))}
                  onValueChange={(value) => map(key, value)}
                />
              </div>
            ))}
          </div>
        </div>
      )}
      {gateway && <OrgPayLinkSetting org={org} canManage={manage} />}
      {gateway && (
        <div className="rounded-lg border border-border p-6" data-auto-collect-settings="">
          <AutoCollectSetting org={org} scope={{ kind: "organisation" }} canManage={manage} />
        </div>
      )}
      {gateway && manage && <DisconnectSection org={org} onDisconnected={() => void load()} />}
    </section>
  );
}
