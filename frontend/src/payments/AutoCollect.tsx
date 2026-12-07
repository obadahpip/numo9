"use client";

import { Badge, Button, Input, Switch, type BadgeTone } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import {
  getAutoCollect,
  getPaymentMethods,
  removePaymentMethod,
  sendSetupLink,
  setAutoCollect,
  type AutoCollectScope,
  type AutoCollectSetting,
  type ContactPaymentMethods,
  type PaymentMandateRow,
} from "./api";

const m = defineMessages({
  label: {
    id: "payments.auto.label",
    defaultMessage: "Collect automatically",
    description: "Switch",
  },
  contactLabel: {
    id: "payments.auto.contactLabel",
    defaultMessage: "Collect this customer's invoices automatically",
    description: "Switch on the contact",
  },
  orgLabel: {
    id: "payments.auto.orgLabel",
    defaultMessage: "Collect invoices automatically from the payment method on file",
    description: "Switch in Settings ▸ Payments",
  },
  help: {
    id: "payments.auto.help",
    defaultMessage: "Charged when the invoice is approved, at most once a day.",
    description: "Under the switch",
  },
  from: {
    id: "payments.auto.from",
    defaultMessage:
      "{source, select, recurring_invoice {From the recurring invoice} contact {From the contact} organisation {From the organisation default} other {Default}}: {state, select, on {on} other {off}}.",
    description: "Where the value comes from",
  },
  own: { id: "payments.auto.own", defaultMessage: "Set here.", description: "Own value" },
  reset: {
    id: "payments.auto.reset",
    defaultMessage: "Use the inherited setting",
    description: "Button",
  },
  retries: {
    id: "payments.auto.retries",
    defaultMessage: "Retries after a failed debit",
    description: "Field",
  },
  retryDays: {
    id: "payments.auto.retryDays",
    defaultMessage: "Days between retries",
    description: "Field",
  },
  saveRetries: {
    id: "payments.auto.saveRetries",
    defaultMessage: "Save retry policy",
    description: "Button",
  },
  retryHelp: {
    id: "payments.auto.retryHelp",
    defaultMessage:
      "After the last retry, owners are notified and the customer is emailed a pay link.",
    description: "Under the retry fields",
  },
  saved: { id: "payments.auto.saved", defaultMessage: "Saved.", description: "Status" },
  failed: {
    id: "payments.auto.failed",
    defaultMessage: "The setting couldn't be saved. Try again.",
    description: "Error",
  },
  panelTitle: {
    id: "payments.methods.title",
    defaultMessage: "Payment method on file",
    description: "Contact panel heading",
  },
  none: {
    id: "payments.methods.none",
    defaultMessage: "No payment method on file.",
    description: "Empty state",
  },
  unavailable: {
    id: "payments.methods.unavailable",
    defaultMessage: "Turn on online payments in Settings ▸ Payments to collect automatically.",
    description: "Gateway off",
  },
  pad: {
    id: "payments.methods.pad",
    defaultMessage: "Pre-authorized debit",
    description: "Method",
  },
  card: { id: "payments.methods.card", defaultMessage: "Card", description: "Method" },
  methodShown: {
    id: "payments.methods.shown",
    defaultMessage: "{method}{last4, select, none {} other { · {bank} •••• {last4}}}",
    description: "A payment method on file",
  },
  setupPending: {
    id: "payments.methods.setupPending",
    defaultMessage: "Setup link sent",
    description: "Chip",
  },
  verification: {
    id: "payments.methods.verification",
    defaultMessage: "Verification pending",
    description: "Chip",
  },
  active: { id: "payments.methods.active", defaultMessage: "Active", description: "Chip" },
  failedChip: {
    id: "payments.methods.failedChip",
    defaultMessage: "Setup failed",
    description: "Chip",
  },
  revoked: { id: "payments.methods.revoked", defaultMessage: "Revoked", description: "Chip" },
  removed: { id: "payments.methods.removed", defaultMessage: "Removed", description: "Chip" },
  remove: { id: "payments.methods.remove", defaultMessage: "Remove", description: "Button" },
  send: {
    id: "payments.methods.send",
    defaultMessage: "Send setup link",
    description: "Button: email the setup link",
  },
  copyLink: {
    id: "payments.methods.copyLink",
    defaultMessage: "Get setup link to copy",
    description: "Button: make a link without emailing",
  },
  sent: {
    id: "payments.methods.sent",
    defaultMessage: "Setup link emailed to the customer.",
    description: "Status",
  },
  linkNote: {
    id: "payments.methods.linkNote",
    defaultMessage: "Copy it now: for security it's shown only once.",
    description: "Under the URL",
  },
  removedNote: {
    id: "payments.methods.removedNote",
    defaultMessage: "Payment method removed.",
    description: "Status",
  },
  collections: {
    id: "payments.methods.collections",
    defaultMessage: "Automatic collections",
    description: "Sub-heading",
  },
  collectionLine: {
    id: "payments.methods.collectionLine",
    defaultMessage:
      "{number} · {status, select, scheduled {scheduled} processing {debit pending} succeeded {collected} other {stopped}}{next, select, none {} other { · next try {next}}}{error, select, none {} other { · last failure: {error}}}",
    description: "A collection",
  },
});

const MANDATE_CHIP: Record<
  PaymentMandateRow["status"],
  { label: typeof m.active; tone: BadgeTone }
> = {
  setup_pending: { label: m.setupPending, tone: "info" },
  verification_pending: { label: m.verification, tone: "info" },
  active: { label: m.active, tone: "success" },
  failed: { label: m.failedChip, tone: "danger" },
  revoked: { label: m.revoked, tone: "danger" },
  removed: { label: m.removed, tone: "neutral" },
};

function useAutoCollect(org: string, scope: AutoCollectScope) {
  const [setting, setSetting] = useState<AutoCollectSetting | null>(null);
  const [message, setMessage] = useState<"saved" | "failed" | "">("");
  const [busy, setBusy] = useState(false);
  const key = scope.kind === "organisation" ? "organisation" : `${scope.kind}:${scope.id}`;
  useEffect(() => {
    let live = true;
    void getAutoCollect(org, scope).then((result) => {
      if (live && result.status === 200) setSetting(result.body);
    });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` identifies the scope
  }, [org, key]);
  const save = useCallback(
    async (body: { auto_collect: boolean | null; retries?: number; retry_days?: number }) => {
      setBusy(true);
      const result = await setAutoCollect(org, scope, body);
      setBusy(false);
      if (result.status === 200) {
        setSetting(result.body);
        setMessage("saved");
      } else setMessage("failed");
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` identifies the scope
    [org, key],
  );
  return { setting, save, busy, message };
}

/** "Collect automatically" for a contact, a recurring invoice or an invoice (P-04-T10,
 * wireframe 642); `organisation` adds the retry policy (P-04-T08). */
export function AutoCollectSetting({
  org,
  scope,
  canManage = true,
}: Readonly<{ org: string; scope: AutoCollectScope; canManage?: boolean }>) {
  const fm = useFormatMessage();
  const retriesId = useId();
  const daysId = useId();
  const { setting, save, busy, message } = useAutoCollect(org, scope);
  const [retries, setRetries] = useState("");
  const [days, setDays] = useState("");
  useEffect(() => {
    if (setting?.retries !== undefined) setRetries(String(setting.retries));
    if (setting?.retry_days !== undefined) setDays(String(setting.retry_days));
  }, [setting?.retries, setting?.retry_days]);
  if (!setting) return null;
  const label =
    scope.kind === "organisation"
      ? m.orgLabel
      : scope.kind === "contact"
        ? m.contactLabel
        : m.label;
  return (
    <div className="flex flex-col gap-1" data-auto-collect={scope.kind}>
      <Switch
        label={fm(label)}
        description={fm(m.help)}
        checked={setting.effective}
        disabled={busy || !canManage}
        onCheckedChange={(on: boolean) => void save({ auto_collect: on })}
      />
      {scope.kind !== "organisation" && (
        <p className="text-xs text-fg-muted">
          {setting.value === null
            ? fm(m.from, { source: setting.source, state: setting.effective ? "on" : "off" })
            : fm(m.own)}
          {setting.value !== null && (
            <button
              type="button"
              className="ms-2 underline"
              disabled={busy}
              onClick={() => void save({ auto_collect: null })}
            >
              {fm(m.reset)}
            </button>
          )}
        </p>
      )}
      {scope.kind === "organisation" && (
        <div className="mt-2 flex flex-wrap items-end gap-4">
          <div className="flex flex-col gap-1">
            <label htmlFor={retriesId} className="text-sm">
              {fm(m.retries)}
            </label>
            <Input
              id={retriesId}
              type="number"
              min={0}
              max={5}
              value={retries}
              disabled={!canManage}
              onChange={(e) => setRetries(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={daysId} className="text-sm">
              {fm(m.retryDays)}
            </label>
            <Input
              id={daysId}
              type="number"
              min={1}
              max={30}
              value={days}
              disabled={!canManage}
              onChange={(e) => setDays(e.target.value)}
            />
          </div>
          <Button
            variant="secondary"
            disabled={!canManage}
            loading={busy}
            onClick={() =>
              void save({
                auto_collect: setting.effective,
                retries: Number(retries),
                retry_days: Number(days),
              })
            }
          >
            {fm(m.saveRetries)}
          </Button>
          <p className="w-full text-xs text-fg-muted">{fm(m.retryHelp)}</p>
        </div>
      )}
      <p
        role="status"
        aria-live="polite"
        className={message === "failed" ? "text-sm text-fg-danger" : "text-sm text-fg-muted"}
      >
        {message === "saved" ? fm(m.saved) : message === "failed" ? fm(m.failed) : ""}
      </p>
    </div>
  );
}

/** The contact's "Payment method on file" panel (P-04-T10, wireframe 641). */
export function PaymentMethodPanel({ org, contact }: Readonly<{ org: string; contact: string }>) {
  const fm = useFormatMessage();
  const [data, setData] = useState<ContactPaymentMethods | null>(null);
  const [url, setUrl] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState("");
  const load = useCallback(async () => {
    const result = await getPaymentMethods(org, contact);
    if (result.status === 200) setData(result.body);
  }, [contact, org]);
  useEffect(() => {
    void load();
  }, [load]);
  if (!data) return null;

  const link = async (email: boolean) => {
    setBusy(email ? "send" : "copy");
    const result = await sendSetupLink(org, contact, email);
    setBusy("");
    if (result.status === 201) {
      setData(result.body);
      setUrl(email ? "" : result.body.url);
      setStatus(email ? fm(m.sent) : "");
    }
  };
  const remove = async (mandate: string) => {
    setBusy(`remove-${mandate}`);
    const result = await removePaymentMethod(org, contact, mandate);
    setBusy("");
    if (result.status === 200) {
      setData(result.body);
      setStatus(fm(m.removedNote));
    }
  };
  const visible = data.mandates.filter((row) => row.status !== "removed");

  return (
    <section
      className="flex flex-col gap-3 rounded-lg border border-border p-4"
      aria-labelledby="payment-method-title"
      data-payment-methods=""
    >
      <h2 id="payment-method-title" className="text-base font-semibold">
        {fm(m.panelTitle)}
      </h2>
      {!data.available && <p className="text-sm text-fg-warning">{fm(m.unavailable)}</p>}
      {visible.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(m.none)}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {visible.map((row) => {
            const chip = MANDATE_CHIP[row.status];
            return (
              <li
                key={row.id}
                className="flex flex-wrap items-center gap-3 rounded-md bg-surface-subtle p-3 text-sm"
                data-mandate={row.status}
              >
                <span className="font-semibold">
                  {fm(m.methodShown, {
                    method: fm(row.method === "acss_debit" ? m.pad : m.card),
                    bank: row.bank_name,
                    last4: row.display_last4 || "none",
                  })}
                </span>
                <Badge tone={chip.tone} dot>
                  {fm(chip.label)}
                </Badge>
                {(row.status === "active" || row.status === "verification_pending") && (
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={busy === `remove-${row.id}`}
                    onClick={() => void remove(row.id)}
                  >
                    {fm(m.remove)}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <AutoCollectSetting org={org} scope={{ kind: "contact", id: contact }} />
      {data.available && (
        <div className="flex flex-wrap gap-2">
          <Button loading={busy === "send"} onClick={() => void link(true)}>
            {fm(m.send)}
          </Button>
          <Button variant="secondary" loading={busy === "copy"} onClick={() => void link(false)}>
            {fm(m.copyLink)}
          </Button>
        </div>
      )}
      {url && (
        <div className="flex flex-col gap-1">
          <Input readOnly value={url} aria-label={fm(m.send)} />
          <p className="text-xs text-fg-muted">{fm(m.linkNote)}</p>
        </div>
      )}
      {data.collections.length > 0 && (
        <div className="flex flex-col gap-1 text-sm">
          <h3 className="font-semibold">{fm(m.collections)}</h3>
          <ul>
            {data.collections.map((row) => (
              <li key={row.invoice} data-collection={row.status}>
                {fm(m.collectionLine, {
                  number: row.number,
                  status: row.status,
                  next: row.next_attempt_on ?? "none",
                  error: row.last_error || "none",
                })}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p role="status" aria-live="polite" className="text-sm text-fg-muted">
        {status}
      </p>
    </section>
  );
}
