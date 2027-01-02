"use client";

import {
  ErrorState,
  LoadingRegion,
  PageBand,
  SkeletonText,
  Tabs,
  useGlide,
  usePageBand,
  usePageTone,
} from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import { DELIVERY, OAUTH, PROBLEM, QUICK_START, VERIFY, VERSION_HEADERS } from "./snippets";

export type PortalPage = "overview" | "authentication" | "webhooks" | "reference" | "changelog";

const m = defineMessages({
  brand: {
    id: "devPortal.brand",
    defaultMessage: "Numo9 for developers",
    description: "Portal name",
  },
  nav: { id: "devPortal.nav", defaultMessage: "Developer documentation", description: "Nav name" },
  navOverview: { id: "devPortal.navOverview", defaultMessage: "Quick start", description: "Nav" },
  navAuth: { id: "devPortal.navAuth", defaultMessage: "Authentication", description: "Nav" },
  navWebhooks: { id: "devPortal.navWebhooks", defaultMessage: "Webhooks", description: "Nav" },
  navReference: {
    id: "devPortal.navReference",
    defaultMessage: "API reference",
    description: "Nav",
  },
  navChangelog: {
    id: "devPortal.navChangelog",
    defaultMessage: "Changelog and deprecation",
    description: "Nav",
  },
  codeTabs: { id: "devPortal.codeTabs", defaultMessage: "Code samples", description: "Tabs name" },
  overviewTitle: {
    id: "devPortal.overviewTitle",
    defaultMessage: "Build on your books",
    description: "Heading",
  },
  overviewIntro: {
    id: "devPortal.overviewIntro",
    defaultMessage:
      "The Numo9 API (v1) reads and changes an organisation's books — contacts, items, invoices and their revisions, bills, payments, tax codes and more — through the same rules as the app. Every request needs a credential that belongs to one organisation.",
    description: "Text",
  },
  step1: {
    id: "devPortal.step1",
    defaultMessage:
      "1. In Numo9, open Settings › Developers and create an API key. Choose only the products it needs; the key is shown once.",
    description: "Quick-start step",
  },
  step2: {
    id: "devPortal.step2",
    defaultMessage:
      "2. Call the API with the key as a bearer token. This first call returns the organisation the key belongs to.",
    description: "Quick-start step",
  },
  step3: {
    id: "devPortal.step3",
    defaultMessage:
      "3. Want to experiment first? Create a sandbox in Settings › Developers: sample data and a test key (n9_test_…) that works only there.",
    description: "Quick-start step",
  },
  conventionsTitle: {
    id: "devPortal.conventionsTitle",
    defaultMessage: "Conventions",
    description: "Heading",
  },
  conventions: {
    id: "devPortal.conventions",
    defaultMessage:
      'Money is a decimal string ("1017.00") with an ISO 4217 currency; dates are ISO 8601; ids are UUIDs. Lists return data, has_more and next_cursor — pass next_cursor back as cursor. Send an Idempotency-Key on POST to retry safely, and If-Match with the ETag you read when you change a record.',
    description: "Text",
  },
  authTitle: {
    id: "devPortal.authTitle",
    defaultMessage: "Authentication",
    description: "Heading",
  },
  keysTitle: { id: "devPortal.keysTitle", defaultMessage: "API keys", description: "Heading" },
  keys: {
    id: "devPortal.keys",
    defaultMessage:
      "For your organisation's own scripts. A key looks like n9_live_PREFIX_SECRET; Numo9 stores only a keyed hash, so it can't show it again. Revoking a key stops it on the next request.",
    description: "Text",
  },
  scopesTitle: {
    id: "devPortal.scopesTitle",
    defaultMessage: "Scopes are products",
    description: "Heading",
  },
  scopes: {
    id: "devPortal.scopes",
    defaultMessage:
      "Each scope (accounting:read, accounting:write, tax:read, payroll:read, inventory:read, inventory:write, finance:read, files:write, webhooks:manage) belongs to a product. A missing scope answers 403 scope_missing; a product that isn't in the organisation's package answers 402 product_not_in_package — checked on every call.",
    description: "Text",
  },
  oauthTitle: { id: "devPortal.oauthTitle", defaultMessage: "OAuth 2.0", description: "Heading" },
  oauth: {
    id: "devPortal.oauth",
    defaultMessage:
      "For apps acting for a person, use the authorisation code flow with PKCE (S256): the person sees the products your app asks for and approves them. For a server with no person involved, use client credentials. Access tokens last one hour; refresh tokens rotate.",
    description: "Text",
  },
  errorsTitle: {
    id: "devPortal.errorsTitle",
    defaultMessage: "Errors and limits",
    description: "Heading",
  },
  errors: {
    id: "devPortal.errors",
    defaultMessage:
      "Errors are RFC 9457 problem+json with a stable code. Rate limits apply per credential and per organisation; every response carries RateLimit-Limit, RateLimit-Remaining and RateLimit-Reset, and a 429 says when to retry.",
    description: "Text",
  },
  webhooksTitle: {
    id: "devPortal.webhooksTitle",
    defaultMessage: "Webhooks",
    description: "Heading",
  },
  webhooksIntro: {
    id: "devPortal.webhooksIntro",
    defaultMessage:
      "Add an HTTPS endpoint in Settings › Developers › Webhooks and choose events. Numo9 sends a signed POST for each event, at least once: answer any 2xx within 10 seconds. Failures are retried after 1 min, 5 min, 30 min, 2 h, 6 h, 12 h, then every 12 h for 72 hours; an endpoint failing for 3 days is disabled and its owners are told.",
    description: "Text",
  },
  verifyTitle: {
    id: "devPortal.verifyTitle",
    defaultMessage: "Verify every delivery",
    description: "Heading",
  },
  verify: {
    id: "devPortal.verify",
    defaultMessage:
      "Compute HMAC-SHA256 of the timestamp t, a dot and the raw body with your endpoint's secret and compare it, in constant time, with each v1 value of Numo9-Signature. Reject timestamps more than 5 minutes away. During a secret rotation two v1 values are sent for 24 hours.",
    description: "Text",
  },
  dedupeTitle: {
    id: "devPortal.dedupeTitle",
    defaultMessage: "Deduplicate on the event id",
    description: "Heading",
  },
  dedupe: {
    id: "devPortal.dedupe",
    defaultMessage:
      "Retries, Redeliver and re-enabling an endpoint send the same event again with the same id. Store the ids you processed and acknowledge duplicates without doing the work twice.",
    description: "Text",
  },
  eventsTitle: { id: "devPortal.eventsTitle", defaultMessage: "Events", description: "Heading" },
  referenceTitle: {
    id: "devPortal.referenceTitle",
    defaultMessage: "API reference",
    description: "Heading",
  },
  referenceIntro: {
    id: "devPortal.referenceIntro",
    defaultMessage:
      "Generated from the OpenAPI 3.1 document the API serves at /api/public/v1/openapi.json — use it for typed clients and contract tests.",
    description: "Text",
  },
  referenceFailed: {
    id: "devPortal.referenceFailed",
    defaultMessage: "The reference couldn't be loaded",
    description: "Error title",
  },
  referenceFailedBody: {
    id: "devPortal.referenceFailedBody",
    defaultMessage: "Verify your connection and try again, or download the OpenAPI document.",
    description: "Error body",
  },
  retry: { id: "devPortal.retry", defaultMessage: "Try again", description: "Button" },
  loading: {
    id: "devPortal.loading",
    defaultMessage: "Loading the reference…",
    description: "Loading",
  },
  download: {
    id: "devPortal.download",
    defaultMessage: "Download the OpenAPI document",
    description: "Link",
  },
  responses: {
    id: "devPortal.responses",
    defaultMessage: "Responses: {codes}",
    description: "Operation responses",
  },
  parameters: {
    id: "devPortal.parameters",
    defaultMessage: "Parameters: {names}",
    description: "Operation parameters",
  },
  webhookOps: {
    id: "devPortal.webhookOps",
    defaultMessage: "Webhook events",
    description: "Heading",
  },
  changelogTitle: {
    id: "devPortal.changelogTitle",
    defaultMessage: "Changelog and deprecation policy",
    description: "Heading",
  },
  policyTitle: {
    id: "devPortal.policyTitle",
    defaultMessage: "Deprecation policy",
    description: "Heading",
  },
  policy: {
    id: "devPortal.policy",
    defaultMessage:
      "Within v1 we only add: new resources, optional parameters, response fields, enum values and event types — ignore what you don't know. A breaking change ships as v2 beside v1. From that day every v1 response carries Deprecation and Sunset headers with at least 12 months' notice and a link here; after the sunset date v1 answers 410 Gone.",
    description: "Text",
  },
  changesTitle: { id: "devPortal.changesTitle", defaultMessage: "Changes", description: "Heading" },
  change1: {
    id: "devPortal.change1",
    defaultMessage:
      "December 2026 — v1 released: API keys and OAuth 2.0, scopes by product, contacts, items, invoices with revisions, bills, payments, credit notes, accounts, tax codes and tracking; signed webhooks with delivery log and redelivery; developer sandboxes; request log.",
    description: "Changelog entry",
  },
});

const NAV: [PortalPage, string, keyof typeof m][] = [
  ["overview", "/developers", "navOverview"],
  ["authentication", "/developers/authentication", "navAuth"],
  ["webhooks", "/developers/webhooks", "navWebhooks"],
  ["reference", "/developers/reference", "navReference"],
  ["changelog", "/developers/changelog", "navChangelog"],
];

const EVENTS = [
  "invoice.posted",
  "invoice.revised",
  "invoice.voided",
  "payment.received",
  "payment.refunded",
  "bill.approved",
  "stock.moved",
  "payrun.posted",
  "tax_payment.confirmed",
  "contact.updated",
];

function Code({ children }: Readonly<{ children: string }>) {
  return (
    <pre
      className="overflow-x-auto rounded-md bg-surface-inverse p-4 text-xs text-fg-inverse"
      data-code=""
    >
      <code>{children}</code>
    </pre>
  );
}

function CodeTabs({ samples }: Readonly<{ samples: Record<string, string> }>) {
  const fm = useFormatMessage();
  const labels: Record<string, string> = {
    curl: "curl",
    python: "Python",
    javascript: "JavaScript",
  };
  return (
    <Tabs
      label={fm(m.codeTabs)}
      defaultValue={Object.keys(samples)[0]}
      items={Object.entries(samples).map(([key, code]) => ({
        value: key,
        label: labels[key] ?? key,
        content: <Code>{code}</Code>,
      }))}
    />
  );
}

function Section({ title, children }: Readonly<{ title: string; children: ReactNode }>) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-xl font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Overview() {
  const fm = useFormatMessage();
  return (
    <>
      <h1 className="page-title">{fm(m.overviewTitle)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(m.overviewIntro)}</p>
      <ol className="flex max-w-3xl flex-col gap-2">
        <li>{fm(m.step1)}</li>
        <li>{fm(m.step2)}</li>
      </ol>
      <CodeTabs samples={QUICK_START} />
      <p className="max-w-3xl">{fm(m.step3)}</p>
      <Section title={fm(m.conventionsTitle)}>
        <p className="max-w-3xl">{fm(m.conventions)}</p>
      </Section>
    </>
  );
}

function Authentication() {
  const fm = useFormatMessage();
  return (
    <>
      <h1 className="page-title">{fm(m.authTitle)}</h1>
      <Section title={fm(m.keysTitle)}>
        <p className="max-w-3xl">{fm(m.keys)}</p>
        <Code>{QUICK_START.curl}</Code>
      </Section>
      <Section title={fm(m.scopesTitle)}>
        <p className="max-w-3xl">{fm(m.scopes)}</p>
      </Section>
      <Section title={fm(m.oauthTitle)}>
        <p className="max-w-3xl">{fm(m.oauth)}</p>
        <Code>{OAUTH.authorize}</Code>
        <Code>{OAUTH.token}</Code>
        <Code>{OAUTH.clientCredentials}</Code>
      </Section>
      <Section title={fm(m.errorsTitle)}>
        <p className="max-w-3xl">{fm(m.errors)}</p>
        <Code>{PROBLEM}</Code>
      </Section>
    </>
  );
}

function Webhooks() {
  const fm = useFormatMessage();
  return (
    <>
      <h1 className="page-title">{fm(m.webhooksTitle)}</h1>
      <p className="max-w-3xl">{fm(m.webhooksIntro)}</p>
      <Code>{DELIVERY}</Code>
      <Section title={fm(m.verifyTitle)}>
        <p className="max-w-3xl">{fm(m.verify)}</p>
        <CodeTabs samples={VERIFY} />
      </Section>
      <Section title={fm(m.dedupeTitle)}>
        <p className="max-w-3xl">{fm(m.dedupe)}</p>
      </Section>
      <Section title={fm(m.eventsTitle)}>
        <ul className="grid gap-1 sm:grid-cols-2" data-events="">
          {EVENTS.map((event) => (
            <li key={event}>
              <code>{event}</code>
            </li>
          ))}
        </ul>
      </Section>
    </>
  );
}

interface Operation {
  operationId?: string;
  summary?: string;
  description?: string;
  tags?: string[];
  parameters?: { name: string }[];
  responses?: Record<string, unknown>;
}

interface OpenApiDocument {
  paths: Record<string, Record<string, Operation>>;
  webhooks?: Record<string, { post: Operation }>;
}

const METHODS = ["get", "post", "put", "patch", "delete"];

function Reference() {
  const fm = useFormatMessage();
  const [doc, setDoc] = useState<OpenApiDocument | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    try {
      const response = await fetch("/api/public/v1/openapi.json", {
        headers: { Accept: "application/json" },
      });
      if (!response.ok) throw new Error(String(response.status));
      setDoc((await response.json()) as OpenApiDocument);
    } catch {
      setFailed(true);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const groups = new Map<string, { method: string; path: string; op: Operation }[]>();
  for (const [path, item] of Object.entries(doc?.paths ?? {})) {
    for (const method of METHODS) {
      const op = item[method];
      if (!op) continue;
      const tag = op.tags?.[0] ?? "API";
      groups.set(tag, [...(groups.get(tag) ?? []), { method, path, op }]);
    }
  }

  return (
    <>
      <h1 className="page-title">{fm(m.referenceTitle)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(m.referenceIntro)}</p>
      <a className="self-start underline" href="/api/public/v1/openapi.json" download>
        {fm(m.download)}
      </a>
      {failed ? (
        <ErrorState
          title={fm(m.referenceFailed)}
          body={fm(m.referenceFailedBody)}
          retryLabel={fm(m.retry)}
          onRetry={() => void load()}
        />
      ) : doc === null ? (
        <LoadingRegion label={fm(m.loading)}>
          <SkeletonText lines={6} />
        </LoadingRegion>
      ) : (
        <div className="flex flex-col gap-8" data-reference="">
          {[...groups.entries()].map(([tag, ops]) => (
            <Section key={tag} title={tag}>
              <ul className="flex flex-col gap-3">
                {ops.map(({ method, path, op }) => (
                  <li
                    key={`${method} ${path}`}
                    id={op.operationId}
                    className="flex flex-col gap-1 rounded-md border border-border p-3"
                    data-operation={op.operationId}
                  >
                    <p className="font-mono text-sm break-all">
                      <span className="mr-2 rounded bg-surface-muted px-1 font-semibold uppercase">
                        {method}
                      </span>
                      {path}
                    </p>
                    <p className="font-semibold">{op.summary}</p>
                    <p className="text-sm text-fg-muted">{op.description}</p>
                    {op.parameters?.length ? (
                      <p className="text-sm">
                        {fm(m.parameters, { names: op.parameters.map((p) => p.name).join(", ") })}
                      </p>
                    ) : null}
                    <p className="text-sm">
                      {fm(m.responses, { codes: Object.keys(op.responses ?? {}).join(", ") })}
                    </p>
                  </li>
                ))}
              </ul>
            </Section>
          ))}
          <Section title={fm(m.webhookOps)}>
            <ul className="flex flex-col gap-2">
              {Object.entries(doc.webhooks ?? {}).map(([name, item]) => (
                <li key={name} className="rounded-md border border-border p-3" data-webhook={name}>
                  <p className="font-mono text-sm font-semibold">{name}</p>
                  <p className="text-sm text-fg-muted">{item.post.description}</p>
                </li>
              ))}
            </ul>
          </Section>
        </div>
      )}
    </>
  );
}

function Changelog() {
  const fm = useFormatMessage();
  return (
    <>
      <h1 className="page-title">{fm(m.changelogTitle)}</h1>
      <Section title={fm(m.policyTitle)}>
        <p className="max-w-3xl">{fm(m.policy)}</p>
        <Code>{VERSION_HEADERS}</Code>
      </Section>
      <Section title={fm(m.changesTitle)}>
        <ul className="flex max-w-3xl flex-col gap-2">
          <li>{fm(m.change1)}</li>
        </ul>
      </Section>
    </>
  );
}

const PAGES: Record<PortalPage, () => ReactNode> = {
  overview: Overview,
  authentication: Authentication,
  webhooks: Webhooks,
  reference: Reference,
  changelog: Changelog,
};

/**
 * Developer portal `/developers` (W-01-T32, wireframe 903): quick start (curl / Python /
 * JavaScript), authentication guide (keys, scopes = products, OAuth 2.0, errors and limits),
 * webhooks guide with signature-verification snippets, the API reference rendered from the
 * served OpenAPI document, changelog and deprecation policy. Public — no sign-in.
 */
export function DeveloperPortal({ page }: Readonly<{ page: PortalPage }>) {
  const fm = useFormatMessage();
  const Page = PAGES[page];
  const { workspace, main } = usePageBand();
  const { list, pill } = useGlide<HTMLUListElement>({ remember: "developer-nav", watch: page });
  usePageTone("blue");
  return (
    <div
      ref={workspace}
      data-tone="blue"
      className="n9-toned relative flex min-h-screen flex-col bg-surface"
    >
      <PageBand />
      <header className="relative mx-auto flex min-h-19 w-full max-w-6xl items-center px-4 md:px-6">
        <Link
          href="/developers"
          className="figure inline-flex items-center gap-3 rounded-md text-xl"
        >
          <span
            aria-hidden="true"
            data-mark="N9"
            className="inline-flex size-9.5 items-center justify-center rounded-[9px] bg-surface-accent text-base text-fg-on-accent before:content-[attr(data-mark)]"
          />
          {fm(m.brand)}
        </Link>
      </header>
      <div className="relative mx-auto flex w-full max-w-6xl flex-col gap-x-10 gap-y-6 px-4 pt-3 pb-16 md:flex-row md:px-6">
        <nav aria-label={fm(m.nav)} className="md:w-60 md:shrink-0">
          <ul ref={list} className="relative flex flex-wrap gap-1 md:flex-col">
            <li aria-hidden="true">
              <span ref={pill} className="n9-glide rounded-md bg-tone-note" />
            </li>
            {NAV.map(([key, href, label]) => (
              <li key={key}>
                <Link
                  href={href}
                  aria-current={key === page ? "page" : undefined}
                  data-glide={key === page ? "on" : undefined}
                  className="relative flex min-h-touch-target items-center rounded-md px-4 text-base hover:bg-tone-tint data-[glide=on]:bg-transparent data-[glide=on]:font-semibold"
                >
                  {fm(m[label])}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <main ref={main} id="main" className="flex min-w-0 flex-1 flex-col gap-5">
          <Page />
        </main>
      </div>
    </div>
  );
}
