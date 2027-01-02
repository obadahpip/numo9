"use client";

import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  ErrorState,
  Input,
  LoadingRegion,
  RadioGroup,
  SkeletonText,
  Tabs,
} from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useId, useState, type ReactNode } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import {
  createApp,
  createEndpoint,
  createKey,
  disableApp,
  disableEndpoint,
  enableEndpoint,
  firstError,
  getDelivery,
  listApps,
  listDeliveries,
  listEndpoints,
  listEventTypes,
  listKeys,
  listRequests,
  listScopes,
  redeliver,
  removeEndpoint,
  revealSecret,
  revokeKey,
  rotateSecret,
  sendTestEvent,
  type ApiKey,
  type Delivery,
  type OAuthApp,
  type RequestLogRow,
  type ScopeGroup,
  type WebhookEndpoint,
  type WebhookEventType,
} from "./api";

const m = defineMessages({
  title: { id: "developers.title", defaultMessage: "Developers", description: "Page heading" },
  intro: {
    id: "developers.intro",
    defaultMessage:
      "Connect your own scripts and other apps to this organisation through the Numo9 API. A key or app can only use the products you choose here, and only while they're in your package.",
    description: "Text under the heading",
  },
  portal: {
    id: "developers.portal",
    defaultMessage: "API reference and quick starts",
    description: "Link to the developer portal",
  },
  tabs: { id: "developers.tabs", defaultMessage: "Developer settings", description: "Tabs name" },
  tabKeys: { id: "developers.tabKeys", defaultMessage: "API keys", description: "Tab" },
  apiKey: { id: "developers.apiKey", defaultMessage: "API key", description: "What is copied" },
  tabApps: { id: "developers.tabApps", defaultMessage: "OAuth apps", description: "Tab" },
  tabWebhooks: { id: "developers.tabWebhooks", defaultMessage: "Webhooks", description: "Tab" },
  tabLog: { id: "developers.tabLog", defaultMessage: "Request log", description: "Tab" },
  loadFailed: {
    id: "developers.loadFailed",
    defaultMessage: "This list couldn't be loaded",
    description: "Error title",
  },
  loadFailedBody: {
    id: "developers.loadFailedBody",
    defaultMessage: "Verify your connection and try again.",
    description: "Error body",
  },
  retry: { id: "developers.retry", defaultMessage: "Try again", description: "Button" },
  loading: { id: "developers.loading", defaultMessage: "Loading…", description: "Loading label" },
  close: { id: "developers.close", defaultMessage: "Close", description: "Dialog close button" },
  cancel: { id: "developers.cancel", defaultMessage: "Cancel", description: "Button" },
  copy: { id: "developers.copy", defaultMessage: "Copy", description: "Copy button" },
  copied: { id: "developers.copied", defaultMessage: "Copied", description: "After copying" },
  copyWhat: {
    id: "developers.copyWhat",
    defaultMessage: "Copy {what}",
    description: "Accessible name of a copy button (starts with the visible word)",
  },
  name: { id: "developers.name", defaultMessage: "Name", description: "Field" },
  scopes: {
    id: "developers.scopes",
    defaultMessage: "What it can do",
    description: "Scope picker legend",
  },
  notInPackage: {
    id: "developers.notInPackage",
    defaultMessage: "Not in your package — compare packages in Settings › Subscription",
    description: "Disabled product in the scope picker",
  },
  newKey: { id: "developers.newKey", defaultMessage: "Create API key", description: "Button" },
  createKey: { id: "developers.createKey", defaultMessage: "Create key", description: "Submit" },
  noKeys: {
    id: "developers.noKeys",
    defaultMessage: "No API keys yet. Create one to call the API from your own scripts.",
    description: "Empty state",
  },
  keyRevealTitle: {
    id: "developers.keyRevealTitle",
    defaultMessage: "Copy your key now",
    description: "Reveal-once panel heading",
  },
  keyRevealBody: {
    id: "developers.keyRevealBody",
    defaultMessage:
      "This is the only time the full key is shown. Store it in your password manager or your app's secrets — if you lose it, revoke it and create a new one.",
    description: "Reveal-once panel text",
  },
  quickStart: {
    id: "developers.quickStart",
    defaultMessage: "Try it: this call returns your organisation",
    description: "Quick-start heading",
  },
  lastUsed: {
    id: "developers.lastUsed",
    defaultMessage: "Last used {when}",
    description: "Key metadata",
  },
  neverUsed: {
    id: "developers.neverUsed",
    defaultMessage: "Never used",
    description: "Key metadata",
  },
  createdBy: {
    id: "developers.createdBy",
    defaultMessage: "Created by {name}",
    description: "Key metadata",
  },
  revoked: { id: "developers.revoked", defaultMessage: "Revoked", description: "Status chip" },
  active: { id: "developers.active", defaultMessage: "Active", description: "Status chip" },
  disabled: { id: "developers.disabled", defaultMessage: "Disabled", description: "Status chip" },
  revoke: { id: "developers.revoke", defaultMessage: "Revoke", description: "Button" },
  revokeTitle: {
    id: "developers.revokeTitle",
    defaultMessage: "Revoke {name}?",
    description: "Dialog title",
  },
  revokeBody: {
    id: "developers.revokeBody",
    defaultMessage:
      "Every call with this key fails from now on. This can't be undone. Type the key's name to confirm.",
    description: "Dialog text",
  },
  typeName: {
    id: "developers.typeName",
    defaultMessage: "Type {name}",
    description: "Typed confirmation field label",
  },
  newApp: { id: "developers.newApp", defaultMessage: "Register app", description: "Button" },
  noApps: {
    id: "developers.noApps",
    defaultMessage:
      "No OAuth apps yet. Register one when another app needs to act for this organisation or its people.",
    description: "Empty state",
  },
  grant: { id: "developers.grant", defaultMessage: "How it signs in", description: "Field" },
  grantCode: {
    id: "developers.grantCode",
    defaultMessage: "For people — authorisation code with PKCE (mobile and web apps)",
    description: "Grant option",
  },
  grantServer: {
    id: "developers.grantServer",
    defaultMessage: "For a server — client credentials (no person involved)",
    description: "Grant option",
  },
  redirects: {
    id: "developers.redirects",
    defaultMessage: "Redirect URIs (one per line)",
    description: "Field",
  },
  clientId: { id: "developers.clientId", defaultMessage: "Client ID", description: "Label" },
  clientSecret: {
    id: "developers.clientSecret",
    defaultMessage: "Client secret — shown once",
    description: "Label",
  },
  disable: { id: "developers.disable", defaultMessage: "Disable", description: "Button" },
  disableAppTitle: {
    id: "developers.disableAppTitle",
    defaultMessage: "Disable {name}?",
    description: "Dialog title",
  },
  disableAppBody: {
    id: "developers.disableAppBody",
    defaultMessage:
      "Every token this app holds stops working now and it can't get new ones. Type the app's name to confirm.",
    description: "Dialog text",
  },
  newEndpoint: {
    id: "developers.newEndpoint",
    defaultMessage: "Add endpoint",
    description: "Button",
  },
  noEndpoints: {
    id: "developers.noEndpoints",
    defaultMessage:
      "No webhook endpoints yet. Add one to be told when invoices, payments or stock change.",
    description: "Empty state",
  },
  url: { id: "developers.url", defaultMessage: "Endpoint URL (HTTPS)", description: "Field" },
  description: {
    id: "developers.description",
    defaultMessage: "Description",
    description: "Field",
  },
  events: { id: "developers.events", defaultMessage: "Events to send", description: "Legend" },
  saveEndpoint: {
    id: "developers.saveEndpoint",
    defaultMessage: "Add endpoint",
    description: "Submit",
  },
  secret: { id: "developers.secret", defaultMessage: "Signing secret", description: "Label" },
  reveal: { id: "developers.reveal", defaultMessage: "Reveal", description: "Button" },
  rotate: { id: "developers.rotate", defaultMessage: "Rotate secret", description: "Button" },
  rotating: {
    id: "developers.rotating",
    defaultMessage: "The previous secret also signs until {when}.",
    description: "Rotation window note",
  },
  sendTest: { id: "developers.sendTest", defaultMessage: "Send test event", description: "Button" },
  testSent: {
    id: "developers.testSent",
    defaultMessage: "Test event sent: {result}",
    description: "Result of a test event (status or error)",
  },
  enable: {
    id: "developers.enable",
    defaultMessage: "Re-enable (resends the last 72 hours)",
    description: "Button",
  },
  disabledNotice: {
    id: "developers.disabledNotice",
    defaultMessage:
      "Disabled {when}: {reason} Fix the endpoint, then re-enable it — events of the last 72 hours are sent again.",
    description: "Disabled endpoint banner",
  },
  failingNotice: {
    id: "developers.failingNotice",
    defaultMessage:
      "Deliveries are failing ({count} in a row since {when}). After 3 days of failures the endpoint is disabled.",
    description: "Failing endpoint banner",
  },
  remove: { id: "developers.remove", defaultMessage: "Remove", description: "Button" },
  removeTitle: {
    id: "developers.removeTitle",
    defaultMessage: "Remove this endpoint?",
    description: "Dialog title",
  },
  removeBody: {
    id: "developers.removeBody",
    defaultMessage: "Numo9 stops sending events to {url}. Scheduled retries are dropped.",
    description: "Dialog text",
  },
  deliveries: {
    id: "developers.deliveries",
    defaultMessage: "Delivery log",
    description: "Heading",
  },
  noDeliveries: {
    id: "developers.noDeliveries",
    defaultMessage: "Nothing sent yet. Use “Send test event” to check your endpoint.",
    description: "Empty state",
  },
  colEvent: { id: "developers.colEvent", defaultMessage: "Event", description: "Column" },
  colAttempt: { id: "developers.colAttempt", defaultMessage: "Attempt", description: "Column" },
  colResult: { id: "developers.colResult", defaultMessage: "Result", description: "Column" },
  colWhen: { id: "developers.colWhen", defaultMessage: "When", description: "Column" },
  colLatency: { id: "developers.colLatency", defaultMessage: "Time", description: "Column" },
  latency: { id: "developers.latency", defaultMessage: "{ms} ms", description: "Latency" },
  details: { id: "developers.details", defaultMessage: "Details", description: "Button" },
  redeliver: { id: "developers.redeliver", defaultMessage: "Redeliver", description: "Button" },
  deliveryTitle: {
    id: "developers.deliveryTitle",
    defaultMessage: "{event} — attempt {attempt}",
    description: "Delivery detail dialog title",
  },
  sameEventId: {
    id: "developers.sameEventId",
    defaultMessage:
      "Event ID {id} — the same on every retry and redelivery, so your app can skip duplicates.",
    description: "Delivery detail note",
  },
  requestSent: {
    id: "developers.requestSent",
    defaultMessage: "Request body",
    description: "Heading",
  },
  responseGot: {
    id: "developers.responseGot",
    defaultMessage: "Response (first 2 kB)",
    description: "Heading",
  },
  statusPending: {
    id: "developers.statusPending",
    defaultMessage: "Scheduled",
    description: "Delivery status",
  },
  statusSucceeded: {
    id: "developers.statusSucceeded",
    defaultMessage: "Delivered",
    description: "Delivery status",
  },
  statusFailed: {
    id: "developers.statusFailed",
    defaultMessage: "Failed",
    description: "Delivery status",
  },
  statusAbandoned: {
    id: "developers.statusAbandoned",
    defaultMessage: "Given up",
    description: "Delivery status",
  },
  noRequests: {
    id: "developers.noRequests",
    defaultMessage: "No API calls in the last 30 days.",
    description: "Empty state",
  },
  logIntro: {
    id: "developers.logIntro",
    defaultMessage:
      "Calls made with this organisation's keys and apps in the last 30 days. Request and response bodies are never stored.",
    description: "Request log intro",
  },
  colCredential: {
    id: "developers.colCredential",
    defaultMessage: "Key or app",
    description: "Column",
  },
  colCall: { id: "developers.colCall", defaultMessage: "Call", description: "Column" },
  colStatus: { id: "developers.colStatus", defaultMessage: "Status", description: "Column" },
  colRequestId: {
    id: "developers.colRequestId",
    defaultMessage: "Request ID",
    description: "Column",
  },
  filterAll: { id: "developers.filterAll", defaultMessage: "All", description: "Filter" },
  filterErrors: {
    id: "developers.filterErrors",
    defaultMessage: "Errors (4xx)",
    description: "Filter",
  },
  filterServer: {
    id: "developers.filterServer",
    defaultMessage: "Server errors (5xx)",
    description: "Filter",
  },
});

type Fm = ReturnType<typeof useFormatMessage>;

const SEP = " · ";

function curlQuickStart(key: string, origin: string): string {
  return `curl -H "Authorization: Bearer ${key}" \\\n  ${origin}/api/public/v1/organisation`;
}

function keyMeta(fm: Fm, key: ApiKey): string {
  const used = key.last_used_at
    ? fm(m.lastUsed, { when: when(key.last_used_at) })
    : fm(m.neverUsed);
  const by = key.created_by ? fm(m.createdBy, { name: key.created_by.name }) : "";
  return [key.scopes.join(SEP), used, by].filter(Boolean).join(SEP);
}

function appMeta(fm: Fm, app: OAuthApp): string {
  return [`${fm(m.clientId)}: ${app.client_id ?? ""}`, app.scopes.join(SEP)].join(SEP);
}

function eventLabel(type: WebhookEventType): string {
  return `${type.label} (${type.type})`;
}

function when(value: string | null): string {
  return value
    ? new Date(value).toLocaleString("en-CA", { dateStyle: "medium", timeStyle: "short" })
    : "";
}

/** Copy-to-clipboard button with a short "Copied" confirmation. */
function CopyButton({ value, label }: Readonly<{ value: string; label: string }>) {
  const fm = useFormatMessage();
  const [done, setDone] = useState(false);
  return (
    <Button
      size="sm"
      aria-label={fm(m.copyWhat, { what: label })}
      onClick={() => {
        void navigator.clipboard?.writeText(value);
        setDone(true);
      }}
    >
      {done ? fm(m.copied) : fm(m.copy)}
    </Button>
  );
}

function Secret({ value, label }: Readonly<{ value: string; label: string }>) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <code
        className="rounded-md bg-surface-muted px-2 py-1 font-mono text-sm break-all"
        data-secret=""
      >
        {value}
      </code>
      <CopyButton value={value} label={label} />
    </div>
  );
}

function useList<T>(load: () => Promise<{ status: number; body: { results?: T[] } }>) {
  const [rows, setRows] = useState<T[] | null>(null);
  const [failed, setFailed] = useState(false);
  const reload = useCallback(async () => {
    setFailed(false);
    const answer = await load();
    if (answer.status === 200 && Array.isArray(answer.body.results)) setRows(answer.body.results);
    else setFailed(true);
  }, [load]);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { rows, failed, reload, setRows };
}

function ListState({
  failed,
  loading,
  empty,
  emptyText,
  onRetry,
  children,
}: Readonly<{
  failed: boolean;
  loading: boolean;
  empty: boolean;
  emptyText: string;
  onRetry: () => void;
  children: ReactNode;
}>) {
  const fm = useFormatMessage();
  if (failed)
    return (
      <ErrorState
        title={fm(m.loadFailed)}
        body={fm(m.loadFailedBody)}
        retryLabel={fm(m.retry)}
        onRetry={onRetry}
      />
    );
  if (loading)
    return (
      <LoadingRegion label={fm(m.loading)}>
        <SkeletonText lines={3} />
      </LoadingRegion>
    );
  if (empty)
    return (
      <p className="n9-none" data-size="page">
        {emptyText}
      </p>
    );
  return <>{children}</>;
}

/** Scope picker grouped by product; products outside the package are disabled and say so. */
function ScopePicker({
  groups,
  value,
  onChange,
}: Readonly<{ groups: ScopeGroup[]; value: string[]; onChange: (next: string[]) => void }>) {
  const fm = useFormatMessage();
  return (
    <fieldset className="flex flex-col gap-3" data-scope-picker="">
      <legend className="mb-1 font-semibold">{fm(m.scopes)}</legend>
      {groups.map((group) => (
        <div key={group.product} className="flex flex-col gap-1" data-product={group.product}>
          <p className="text-sm font-semibold">{group.product_name}</p>
          {group.in_package ? null : (
            <p className="text-sm text-fg-muted" data-not-in-package="">
              {fm(m.notInPackage)}
            </p>
          )}
          {group.scopes.map((scope) => (
            <Checkbox
              key={scope.name}
              label={scope.label}
              description={scope.description}
              disabled={!group.in_package}
              checked={value.includes(scope.name)}
              onCheckedChange={(on) =>
                onChange(
                  on === true ? [...value, scope.name] : value.filter((s) => s !== scope.name),
                )
              }
            />
          ))}
        </div>
      ))}
    </fieldset>
  );
}

/** Typed-confirmation dialog: the action button works only once the name is typed exactly. */
function TypedConfirm({
  trigger,
  title,
  body,
  name,
  action,
  onConfirm,
}: Readonly<{
  trigger: ReactNode;
  title: string;
  body: string;
  name: string;
  action: string;
  onConfirm: (typed: string) => Promise<string | null>;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        setTyped("");
        setError(null);
      }}
      title={title}
      description={body}
      closeLabel={fm(m.close)}
      trigger={trigger}
      footer={
        <>
          <Button onClick={() => setOpen(false)}>{fm(m.cancel)}</Button>
          <Button
            variant="danger"
            disabled={typed.trim() !== name}
            loading={busy}
            onClick={() => {
              setBusy(true);
              void onConfirm(typed).then((problem) => {
                setBusy(false);
                if (problem) setError(problem);
                else setOpen(false);
              });
            }}
          >
            {action}
          </Button>
        </>
      }
    >
      <label htmlFor={id} className="text-sm font-semibold">
        {fm(m.typeName, { name })}
      </label>
      <Input id={id} value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
      {error ? <p className="text-sm text-fg-danger">{error}</p> : null}
    </Dialog>
  );
}

// ---- API keys ------------------------------------------------------------------------------------

function KeysTab({ org, groups }: Readonly<{ org: string; groups: ScopeGroup[] }>) {
  const fm = useFormatMessage();
  const nameId = useId();
  const load = useCallback(() => listKeys(org), [org]);
  const { rows, failed, reload } = useList<ApiKey>(load);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [revealed, setRevealed] = useState<ApiKey | null>(null);

  const submit = async () => {
    setError(null);
    const answer = await createKey(org, name, scopes);
    if (answer.status === 201) {
      setRevealed(answer.body as ApiKey);
      setCreating(false);
      setName("");
      setScopes([]);
      void reload();
    } else setError(firstError(answer.body) ?? fm(m.loadFailed));
  };
  const origin = typeof window === "undefined" ? "" : window.location.origin;

  return (
    <section className="flex flex-col gap-4" aria-label={fm(m.tabKeys)}>
      {revealed?.key ? (
        <div
          className="flex flex-col gap-2 rounded-lg border-2 border-accent p-4"
          data-reveal-once=""
        >
          <h2 className="font-semibold">{fm(m.keyRevealTitle)}</h2>
          <p className="text-sm">{fm(m.keyRevealBody)}</p>
          <Secret value={revealed.key} label={fm(m.apiKey)} />
          <p className="mt-2 text-sm font-semibold">{fm(m.quickStart)}</p>
          <pre
            className="overflow-x-auto rounded-md bg-surface-muted p-2 text-xs"
            data-quick-start=""
          >
            {curlQuickStart(revealed.key, origin)}
          </pre>
          <Button className="self-start" onClick={() => setRevealed(null)}>
            {fm(m.close)}
          </Button>
        </div>
      ) : null}
      {creating ? (
        <form
          className="flex max-w-xl flex-col gap-3 rounded-lg border border-border p-4"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <label htmlFor={nameId} className="font-semibold">
            {fm(m.name)}
          </label>
          <Input id={nameId} value={name} onChange={(e) => setName(e.target.value)} required />
          <ScopePicker groups={groups} value={scopes} onChange={setScopes} />
          {error ? (
            <p className="text-sm text-fg-danger" role="alert">
              {error}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" variant="primary" disabled={!name.trim() || !scopes.length}>
              {fm(m.createKey)}
            </Button>
            <Button onClick={() => setCreating(false)}>{fm(m.cancel)}</Button>
          </div>
        </form>
      ) : (
        <Button variant="primary" className="self-start" onClick={() => setCreating(true)}>
          {fm(m.newKey)}
        </Button>
      )}
      <ListState
        failed={failed}
        loading={rows === null}
        empty={rows?.length === 0}
        emptyText={fm(m.noKeys)}
        onRetry={() => void reload()}
      >
        <ul className="flex flex-col divide-y divide-border">
          {rows?.map((key) => (
            <li
              key={key.id}
              className="flex flex-wrap items-center gap-3 py-3"
              data-key={key.prefix}
            >
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="font-semibold">{key.name}</span>
                <code className="text-sm text-fg-muted">{key.prefix}</code>
                <span className="text-sm text-fg-muted">{keyMeta(fm, key)}</span>
              </div>
              <Badge tone={key.active ? "success" : "neutral"} dot>
                {key.active ? fm(m.active) : fm(m.revoked)}
              </Badge>
              {key.active ? (
                <TypedConfirm
                  trigger={<Button variant="ghost">{fm(m.revoke)}</Button>}
                  title={fm(m.revokeTitle, { name: key.name })}
                  body={fm(m.revokeBody)}
                  name={key.name}
                  action={fm(m.revoke)}
                  onConfirm={async (typed) => {
                    const answer = await revokeKey(org, key.id, typed);
                    if (answer.status !== 200) return firstError(answer.body) ?? fm(m.loadFailed);
                    void reload();
                    return null;
                  }}
                />
              ) : null}
            </li>
          ))}
        </ul>
      </ListState>
    </section>
  );
}

// ---- OAuth apps ----------------------------------------------------------------------------------

function AppsTab({ org, groups }: Readonly<{ org: string; groups: ScopeGroup[] }>) {
  const fm = useFormatMessage();
  const nameId = useId();
  const urisId = useId();
  const load = useCallback(() => listApps(org), [org]);
  const { rows, failed, reload } = useList<OAuthApp>(load);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [grant, setGrant] = useState<OAuthApp["grant"]>("client_credentials");
  const [uris, setUris] = useState("");
  const [scopes, setScopes] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<OAuthApp | null>(null);

  const submit = async () => {
    setError(null);
    const answer = await createApp(org, {
      name,
      grant,
      scopes,
      redirect_uris: uris.split(/\s+/).filter(Boolean),
    });
    if (answer.status === 201) {
      setCreated(answer.body as OAuthApp);
      setCreating(false);
      setName("");
      setScopes([]);
      setUris("");
      void reload();
    } else setError(firstError(answer.body) ?? fm(m.loadFailed));
  };

  return (
    <section className="flex flex-col gap-4" aria-label={fm(m.tabApps)}>
      {created ? (
        <div
          className="flex flex-col gap-2 rounded-lg border-2 border-accent p-4"
          data-reveal-once=""
        >
          <p className="text-sm font-semibold">{fm(m.clientId)}</p>
          <Secret value={created.client_id ?? ""} label={fm(m.clientId)} />
          {created.client_secret ? (
            <>
              <p className="text-sm font-semibold">{fm(m.clientSecret)}</p>
              <Secret value={created.client_secret} label={fm(m.clientSecret)} />
            </>
          ) : null}
          <Button className="self-start" onClick={() => setCreated(null)}>
            {fm(m.close)}
          </Button>
        </div>
      ) : null}
      {creating ? (
        <form
          className="flex max-w-xl flex-col gap-3 rounded-lg border border-border p-4"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <label htmlFor={nameId} className="font-semibold">
            {fm(m.name)}
          </label>
          <Input id={nameId} value={name} onChange={(e) => setName(e.target.value)} required />
          <RadioGroup
            aria-label={fm(m.grant)}
            value={grant}
            onValueChange={(v) => setGrant(v as OAuthApp["grant"])}
            options={[
              { value: "client_credentials", label: fm(m.grantServer) },
              { value: "authorization_code", label: fm(m.grantCode) },
            ]}
          />
          {grant === "authorization_code" ? (
            <>
              <label htmlFor={urisId} className="font-semibold">
                {fm(m.redirects)}
              </label>
              <textarea
                id={urisId}
                className="min-h-20 rounded-md border border-border p-2"
                value={uris}
                onChange={(e) => setUris(e.target.value)}
              />
            </>
          ) : null}
          <ScopePicker groups={groups} value={scopes} onChange={setScopes} />
          {error ? (
            <p className="text-sm text-fg-danger" role="alert">
              {error}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" variant="primary" disabled={!name.trim() || !scopes.length}>
              {fm(m.newApp)}
            </Button>
            <Button onClick={() => setCreating(false)}>{fm(m.cancel)}</Button>
          </div>
        </form>
      ) : (
        <Button variant="primary" className="self-start" onClick={() => setCreating(true)}>
          {fm(m.newApp)}
        </Button>
      )}
      <ListState
        failed={failed}
        loading={rows === null}
        empty={rows?.length === 0}
        emptyText={fm(m.noApps)}
        onRetry={() => void reload()}
      >
        <ul className="flex flex-col divide-y divide-border">
          {rows?.map((app) => (
            <li key={app.id} className="flex flex-wrap items-center gap-3 py-3" data-app={app.name}>
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="font-semibold">{app.name}</span>
                <span className="text-sm text-fg-muted">
                  {app.grant === "client_credentials" ? fm(m.grantServer) : fm(m.grantCode)}
                </span>
                <span className="text-sm text-fg-muted">{appMeta(fm, app)}</span>
              </div>
              <Badge tone={app.active ? "success" : "neutral"} dot>
                {app.active ? fm(m.active) : fm(m.disabled)}
              </Badge>
              {app.active ? (
                <TypedConfirm
                  trigger={<Button variant="ghost">{fm(m.disable)}</Button>}
                  title={fm(m.disableAppTitle, { name: app.name })}
                  body={fm(m.disableAppBody)}
                  name={app.name}
                  action={fm(m.disable)}
                  onConfirm={async (typed) => {
                    const answer = await disableApp(org, app.id, typed);
                    if (answer.status !== 200) return firstError(answer.body) ?? fm(m.loadFailed);
                    void reload();
                    return null;
                  }}
                />
              ) : null}
            </li>
          ))}
        </ul>
      </ListState>
    </section>
  );
}

// ---- Webhooks ------------------------------------------------------------------------------------

function deliveryStatus(fm: Fm, row: Delivery): string {
  const label = {
    pending: fm(m.statusPending),
    succeeded: fm(m.statusSucceeded),
    failed: fm(m.statusFailed),
    abandoned: fm(m.statusAbandoned),
  }[row.status];
  const code = row.status_code ? ` · ${row.status_code}` : row.error ? ` · ${row.error}` : "";
  return `${label}${code}`;
}

function DeliveryLog({
  org,
  endpoint,
  version,
  onChanged,
}: Readonly<{ org: string; endpoint: WebhookEndpoint; version: number; onChanged: () => void }>) {
  const fm = useFormatMessage();
  const load = useCallback(
    () => listDeliveries(org, endpoint.id),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `version` reloads after an action
    [org, endpoint.id, version],
  );
  const { rows, failed, reload } = useList<Delivery>(load);
  const [detail, setDetail] = useState<Delivery | null>(null);

  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">{fm(m.deliveries)}</h3>
      <ListState
        failed={failed}
        loading={rows === null}
        empty={rows?.length === 0}
        emptyText={fm(m.noDeliveries)}
        onRetry={() => void reload()}
      >
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-left text-sm" data-delivery-log="">
            <thead>
              <tr className="text-fg-muted">
                <th scope="col">{fm(m.colEvent)}</th>
                <th scope="col">{fm(m.colAttempt)}</th>
                <th scope="col">{fm(m.colResult)}</th>
                <th scope="col">{fm(m.colLatency)}</th>
                <th scope="col">{fm(m.colWhen)}</th>
                <th scope="col">
                  <span className="sr-only">{fm(m.details)}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows?.map((row) => (
                <tr
                  key={row.id}
                  className="border-t border-border"
                  data-delivery-status={row.status}
                >
                  <td>{row.event_type}</td>
                  <td>{row.attempt}</td>
                  <td>{deliveryStatus(fm, row)}</td>
                  <td>{row.latency_ms === null ? "" : fm(m.latency, { ms: row.latency_ms })}</td>
                  <td>{when(row.attempted_at ?? row.scheduled_at)}</td>
                  <td className="flex gap-1 py-1">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        void getDelivery(org, endpoint.id, row.id).then((answer) => {
                          if (answer.status === 200) setDetail(answer.body);
                        })
                      }
                    >
                      {fm(m.details)}
                    </Button>
                    {endpoint.status === "active" ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          void redeliver(org, endpoint.id, row.id).then(() => {
                            onChanged();
                          })
                        }
                      >
                        {fm(m.redeliver)}
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ListState>
      <Dialog
        open={detail !== null}
        onOpenChange={(open) => (open ? null : setDetail(null))}
        title={
          detail ? fm(m.deliveryTitle, { event: detail.event_type, attempt: detail.attempt }) : ""
        }
        description={detail ? fm(m.sameEventId, { id: detail.event_id }) : undefined}
        closeLabel={fm(m.close)}
        size="lg"
      >
        {detail ? (
          <div className="flex flex-col gap-2 text-sm">
            <p>{deliveryStatus(fm, detail)}</p>
            <p className="font-semibold">{fm(m.requestSent)}</p>
            <pre className="max-h-60 overflow-auto rounded-md bg-surface-muted p-2 text-xs">
              {detail.request_body}
            </pre>
            <p className="font-semibold">{fm(m.responseGot)}</p>
            <pre className="max-h-60 overflow-auto rounded-md bg-surface-muted p-2 text-xs">
              {detail.response_excerpt}
            </pre>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}

function EndpointCard({
  org,
  endpoint,
  onChange,
  onRemoved,
}: Readonly<{
  org: string;
  endpoint: WebhookEndpoint;
  onChange: (next: WebhookEndpoint) => void;
  onRemoved: () => void;
}>) {
  const fm = useFormatMessage();
  const [secret, setSecret] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [confirm, setConfirm] = useState(false);
  const bump = () => setVersion((v) => v + 1);

  return (
    <li
      className="flex flex-col gap-3 rounded-lg border border-border p-4"
      data-endpoint={endpoint.url}
    >
      <div className="flex flex-wrap items-center gap-2">
        <code className="min-w-0 flex-1 font-mono text-sm break-all">{endpoint.url}</code>
        <Badge tone={endpoint.status === "active" ? "success" : "danger"} dot>
          {endpoint.status === "active" ? fm(m.active) : fm(m.disabled)}
        </Badge>
      </div>
      {endpoint.description ? (
        <p className="text-sm text-fg-muted">{endpoint.description}</p>
      ) : null}
      <p className="text-sm">{endpoint.events.join(" · ")}</p>
      {endpoint.status === "disabled" ? (
        <p className="rounded-md bg-surface-muted p-2 text-sm" role="status">
          {fm(m.disabledNotice, {
            when: when(endpoint.disabled_at),
            reason: endpoint.disabled_reason,
          })}
        </p>
      ) : endpoint.failure_count > 0 && endpoint.failing_since ? (
        <p className="rounded-md bg-surface-muted p-2 text-sm" role="status">
          {fm(m.failingNotice, {
            count: endpoint.failure_count,
            when: when(endpoint.failing_since),
          })}
        </p>
      ) : null}
      <div className="flex flex-col gap-1">
        <p className="text-sm font-semibold">{fm(m.secret)}</p>
        {secret ? (
          <Secret value={secret} label={fm(m.secret)} />
        ) : (
          <Button
            size="sm"
            className="self-start"
            onClick={() =>
              void revealSecret(org, endpoint.id).then((answer) => {
                if (answer.status === 200) setSecret(answer.body.secret);
              })
            }
          >
            {fm(m.reveal)}
          </Button>
        )}
        {endpoint.rotating_until ? (
          <p className="text-sm text-fg-muted">
            {fm(m.rotating, { when: when(endpoint.rotating_until) })}
          </p>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-2">
        {endpoint.status === "active" ? (
          <>
            <Button
              onClick={() =>
                void sendTestEvent(org, endpoint.id).then((answer) => {
                  const row = answer.body as Delivery;
                  setNote(
                    fm(m.testSent, { result: row.status_code ?? row.error ?? answer.status }),
                  );
                  bump();
                })
              }
            >
              {fm(m.sendTest)}
            </Button>
            <Button
              onClick={() =>
                void rotateSecret(org, endpoint.id).then((answer) => {
                  if (answer.status === 200) {
                    const next = answer.body as WebhookEndpoint;
                    setSecret(next.secret ?? null);
                    onChange(next);
                  }
                })
              }
            >
              {fm(m.rotate)}
            </Button>
            <Button
              variant="ghost"
              onClick={() =>
                void disableEndpoint(org, endpoint.id).then((answer) => {
                  if (answer.status === 200) onChange(answer.body as WebhookEndpoint);
                })
              }
            >
              {fm(m.disable)}
            </Button>
          </>
        ) : (
          <Button
            variant="primary"
            onClick={() =>
              void enableEndpoint(org, endpoint.id).then((answer) => {
                if (answer.status === 200) {
                  onChange(answer.body as WebhookEndpoint);
                  bump();
                }
              })
            }
          >
            {fm(m.enable)}
          </Button>
        )}
        <Dialog
          open={confirm}
          onOpenChange={setConfirm}
          title={fm(m.removeTitle)}
          description={fm(m.removeBody, { url: endpoint.url })}
          closeLabel={fm(m.close)}
          trigger={<Button variant="ghost">{fm(m.remove)}</Button>}
          footer={
            <>
              <Button onClick={() => setConfirm(false)}>{fm(m.cancel)}</Button>
              <Button
                variant="danger"
                onClick={() =>
                  void removeEndpoint(org, endpoint.id).then(() => {
                    setConfirm(false);
                    onRemoved();
                  })
                }
              >
                {fm(m.remove)}
              </Button>
            </>
          }
        />
      </div>
      {note ? (
        <p className="text-sm" role="status" data-test-result="">
          {note}
        </p>
      ) : null}
      <DeliveryLog org={org} endpoint={endpoint} version={version} onChanged={bump} />
    </li>
  );
}

function WebhooksTab({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const urlId = useId();
  const descId = useId();
  const load = useCallback(() => listEndpoints(org), [org]);
  const { rows, failed, reload, setRows } = useList<WebhookEndpoint>(load);
  const [types, setTypes] = useState<WebhookEventType[]>([]);
  const [creating, setCreating] = useState(false);
  const [url, setUrl] = useState("https://");
  const [description, setDescription] = useState("");
  const [events, setEvents] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [newSecret, setNewSecret] = useState<string | null>(null);

  useEffect(() => {
    void listEventTypes(org).then((answer) => {
      if (answer.status === 200) setTypes(answer.body.results);
    });
  }, [org]);

  const submit = async () => {
    setError(null);
    const answer = await createEndpoint(org, url, events, description);
    if (answer.status === 201) {
      setNewSecret((answer.body as WebhookEndpoint).secret ?? null);
      setCreating(false);
      setUrl("https://");
      setDescription("");
      setEvents([]);
      void reload();
    } else setError(firstError(answer.body) ?? fm(m.loadFailed));
  };

  return (
    <section className="flex flex-col gap-4" aria-label={fm(m.tabWebhooks)}>
      {newSecret ? (
        <div className="flex flex-col gap-2 rounded-lg border-2 border-accent p-4">
          <p className="text-sm font-semibold">{fm(m.secret)}</p>
          <Secret value={newSecret} label={fm(m.secret)} />
          <Button className="self-start" onClick={() => setNewSecret(null)}>
            {fm(m.close)}
          </Button>
        </div>
      ) : null}
      {creating ? (
        <form
          className="flex max-w-xl flex-col gap-3 rounded-lg border border-border p-4"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <label htmlFor={urlId} className="font-semibold">
            {fm(m.url)}
          </label>
          <Input
            id={urlId}
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            required
          />
          <label htmlFor={descId} className="font-semibold">
            {fm(m.description)}
          </label>
          <Input id={descId} value={description} onChange={(e) => setDescription(e.target.value)} />
          <fieldset className="flex flex-col gap-1">
            <legend className="mb-1 font-semibold">{fm(m.events)}</legend>
            {types.map((type) => (
              <Checkbox
                key={type.type}
                label={eventLabel(type)}
                description={type.description}
                checked={events.includes(type.type)}
                onCheckedChange={(on) =>
                  setEvents(
                    on === true ? [...events, type.type] : events.filter((e) => e !== type.type),
                  )
                }
              />
            ))}
          </fieldset>
          {error ? (
            <p className="text-sm text-fg-danger" role="alert">
              {error}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" variant="primary" disabled={!events.length}>
              {fm(m.saveEndpoint)}
            </Button>
            <Button onClick={() => setCreating(false)}>{fm(m.cancel)}</Button>
          </div>
        </form>
      ) : (
        <Button variant="primary" className="self-start" onClick={() => setCreating(true)}>
          {fm(m.newEndpoint)}
        </Button>
      )}
      <ListState
        failed={failed}
        loading={rows === null}
        empty={rows?.length === 0}
        emptyText={fm(m.noEndpoints)}
        onRetry={() => void reload()}
      >
        <ul className="flex flex-col gap-4">
          {rows?.map((endpoint) => (
            <EndpointCard
              key={endpoint.id}
              org={org}
              endpoint={endpoint}
              onChange={(next) =>
                setRows((current) => current?.map((e) => (e.id === next.id ? next : e)) ?? null)
              }
              onRemoved={() => void reload()}
            />
          ))}
        </ul>
      </ListState>
    </section>
  );
}

// ---- Request log ---------------------------------------------------------------------------------

function RequestLogTab({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const [band, setBand] = useState("");
  const load = useCallback(() => listRequests(org, band), [org, band]);
  const { rows, failed, reload } = useList<RequestLogRow>(load);
  return (
    <section className="flex flex-col gap-3" aria-label={fm(m.tabLog)}>
      <p className="text-sm text-fg-muted">{fm(m.logIntro)}</p>
      <div className="flex gap-2">
        {(
          [
            { value: "", label: fm(m.filterAll) },
            { value: "4xx", label: fm(m.filterErrors) },
            { value: "5xx", label: fm(m.filterServer) },
          ] as const
        ).map(({ value, label }) => (
          <Button
            key={value}
            size="sm"
            variant={band === value ? "chosen" : "secondary"}
            aria-pressed={band === value}
            onClick={() => setBand(value)}
          >
            {label}
          </Button>
        ))}
      </div>
      <ListState
        failed={failed}
        loading={rows === null}
        empty={rows?.length === 0}
        emptyText={fm(m.noRequests)}
        onRetry={() => void reload()}
      >
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-left text-sm" data-request-log="">
            <thead>
              <tr className="text-fg-muted">
                <th scope="col">{fm(m.colWhen)}</th>
                <th scope="col">{fm(m.colCredential)}</th>
                <th scope="col">{fm(m.colCall)}</th>
                <th scope="col">{fm(m.colStatus)}</th>
                <th scope="col">{fm(m.colLatency)}</th>
                <th scope="col">{fm(m.colRequestId)}</th>
              </tr>
            </thead>
            <tbody>
              {rows?.map((row) => (
                <tr key={row.id} className="border-t border-border">
                  <td>{when(row.created_at)}</td>
                  <td>{row.credential_name}</td>
                  <td>
                    <code>
                      {row.method} {row.path}
                    </code>
                  </td>
                  <td>{row.status_code}</td>
                  <td>{fm(m.latency, { ms: row.latency_ms })}</td>
                  <td>
                    <code className="text-xs">{row.request_id}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ListState>
    </section>
  );
}

/**
 * Settings › Developers (W-01-T28, wireframes 900–903): API keys (scope picker grouped by
 * product, reveal once with a curl quick start, revoke with a typed confirmation), OAuth apps,
 * webhooks (events, secret reveal / rotate, send test event, delivery log with details and
 * redeliver, re-enable) and the request log.
 */
export function DevelopersScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const [groups, setGroups] = useState<ScopeGroup[]>([]);
  useEffect(() => {
    void listScopes(org).then((answer) => {
      if (answer.status === 200) setGroups(answer.body.results);
    });
  }, [org]);
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="page-title">{fm(m.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
        <Link className="self-start text-sm underline" href="/developers">
          {fm(m.portal)}
        </Link>
      </header>
      <Tabs
        label={fm(m.tabs)}
        defaultValue="keys"
        items={[
          { value: "keys", label: fm(m.tabKeys), content: <KeysTab org={org} groups={groups} /> },
          { value: "apps", label: fm(m.tabApps), content: <AppsTab org={org} groups={groups} /> },
          { value: "webhooks", label: fm(m.tabWebhooks), content: <WebhooksTab org={org} /> },
          { value: "log", label: fm(m.tabLog), content: <RequestLogTab org={org} /> },
        ]}
      />
    </div>
  );
}
