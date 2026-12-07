"use client";

import { Switch } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import {
  getPayLinkSetting,
  setPayLinkSetting,
  type PayLinkScope,
  type PayLinkSetting,
} from "./api";

const m = defineMessages({
  orgLabel: {
    id: "payments.payLink.orgLabel",
    defaultMessage: "Include a pay link on invoices, reminders and statements",
    description: "Switch in Settings ▸ Payments",
  },
  orgHelp: {
    id: "payments.payLink.orgHelp",
    defaultMessage:
      "A Pay now button in the emails and a QR code on the invoice PDF. Contacts and invoices can override this default.",
    description: "Under the organisation switch",
  },
  title: {
    id: "payments.payLink.title",
    defaultMessage: "Pay link",
    description: "Section heading of the setting",
  },
  contactLabel: {
    id: "payments.payLink.contactLabel",
    defaultMessage: "Pay link on this contact's invoices and statements",
    description: "Select label on the contact",
  },
  useDefault: {
    id: "payments.payLink.useDefault",
    defaultMessage: "Use the organisation default ({state})",
    description: "Select option",
  },
  always: {
    id: "payments.payLink.always",
    defaultMessage: "Always include",
    description: "Select option",
  },
  never: {
    id: "payments.payLink.never",
    defaultMessage: "Never include",
    description: "Select option",
  },
  on: { id: "payments.payLink.on", defaultMessage: "on", description: "Inherited state" },
  off: { id: "payments.payLink.off", defaultMessage: "off", description: "Inherited state" },
  invoiceLabel: {
    id: "payments.payLink.invoiceLabel",
    defaultMessage: "Include the pay link on this invoice's emails and PDF",
    description: "Switch on the invoice",
  },
  inherited: {
    id: "payments.payLink.inherited",
    defaultMessage:
      "{source, select, contact {From the contact} organisation {From the organisation default} other {Default}}: {state, select, on {included} other {not included}}.",
    description: "Where the invoice's setting comes from",
  },
  ownChoice: {
    id: "payments.payLink.ownChoice",
    defaultMessage: "Set on this invoice.",
    description: "The invoice has its own setting",
  },
  backToDefault: {
    id: "payments.payLink.backToDefault",
    defaultMessage: "Use the contact's setting",
    description: "Link button",
  },
  saved: { id: "payments.payLink.saved", defaultMessage: "Saved.", description: "Status" },
  failed: {
    id: "payments.payLink.failed",
    defaultMessage: "The setting couldn't be saved. Try again.",
    description: "Error",
  },
});

function usePayLinkSetting(org: string, scope: PayLinkScope) {
  const [setting, setSetting] = useState<PayLinkSetting | null>(null);
  const [message, setMessage] = useState<"saved" | "failed" | "">("");
  const [busy, setBusy] = useState(false);
  const key = scope.kind === "organisation" ? "organisation" : `${scope.kind}:${scope.id}`;

  useEffect(() => {
    let live = true;
    void getPayLinkSetting(org, scope).then((result) => {
      if (live && result.status === 200) setSetting(result.body);
    });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` identifies the scope
  }, [org, key]);

  const save = useCallback(
    async (value: boolean | null) => {
      setBusy(true);
      const result = await setPayLinkSetting(org, scope, value);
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

function Status({ message }: Readonly<{ message: "saved" | "failed" | "" }>) {
  const fm = useFormatMessage();
  return (
    <p
      role="status"
      aria-live="polite"
      className={message === "failed" ? "text-sm text-fg-danger" : "text-sm text-fg-muted"}
    >
      {message === "saved" ? fm(m.saved) : message === "failed" ? fm(m.failed) : ""}
    </p>
  );
}

/** Settings ▸ Payments: the organisation's default (D-08-T06, wireframe 632 marker 5). */
export function OrgPayLinkSetting({
  org,
  canManage,
}: Readonly<{ org: string; canManage: boolean }>) {
  const fm = useFormatMessage();
  const { setting, save, busy, message } = usePayLinkSetting(org, { kind: "organisation" });
  if (!setting) return null;
  return (
    <div className="rounded-lg border border-border p-6" data-pay-link-setting="organisation">
      <h2 className="text-lg font-bold">{fm(m.title)}</h2>
      <div className="mt-3">
        <Switch
          label={fm(m.orgLabel)}
          description={fm(m.orgHelp)}
          checked={setting.effective}
          disabled={!canManage || busy}
          onCheckedChange={(on: boolean) => void save(on)}
        />
      </div>
      <Status message={message} />
    </div>
  );
}

/** The contact's override (D-08-T06, wireframe 632 marker 6). */
export function ContactPayLinkSetting({
  org,
  contact,
}: Readonly<{ org: string; contact: string }>) {
  const fm = useFormatMessage();
  const name = useId();
  const { setting, save, busy, message } = usePayLinkSetting(org, { kind: "contact", id: contact });
  if (!setting) return null;
  const current = setting.value === null ? "default" : setting.value ? "always" : "never";
  const choices = [
    ["default", fm(m.useDefault, { state: fm(setting.inherited ? m.on : m.off) })],
    ["always", fm(m.always)],
    ["never", fm(m.never)],
  ] as const;
  return (
    <fieldset
      className="flex flex-col gap-2 rounded-lg border border-border p-4"
      data-pay-link-setting="contact"
      disabled={busy}
    >
      <legend className="px-1 text-base font-semibold">{fm(m.contactLabel)}</legend>
      {choices.map(([value, label]) => (
        <label key={value} className="flex min-h-11 items-center gap-2 text-sm">
          <input
            type="radio"
            name={name}
            value={value}
            checked={current === value}
            onChange={() => void save(value === "default" ? null : value === "always")}
          />
          {label}
        </label>
      ))}
      <Status message={message} />
    </fieldset>
  );
}

/** The per-invoice toggle (D-08-T06, wireframe 632 marker 4). */
export function InvoicePayLinkSetting({
  org,
  invoice,
  onChange,
}: Readonly<{ org: string; invoice: string; onChange?: (setting: PayLinkSetting) => void }>) {
  const fm = useFormatMessage();
  const { setting, save, busy, message } = usePayLinkSetting(org, { kind: "invoice", id: invoice });
  useEffect(() => {
    if (setting) onChange?.(setting);
  }, [onChange, setting]);
  if (!setting) return null;
  return (
    <div className="flex flex-col gap-1" data-pay-link-setting="invoice">
      <Switch
        label={fm(m.invoiceLabel)}
        checked={setting.effective}
        disabled={busy}
        onCheckedChange={(on: boolean) => void save(on)}
      />
      <p className="text-xs text-fg-muted">
        {setting.value === null
          ? fm(m.inherited, { source: setting.source, state: setting.effective ? "on" : "off" })
          : fm(m.ownChoice)}
        {setting.value !== null && (
          <button
            type="button"
            className="ms-2 underline"
            disabled={busy}
            onClick={() => void save(null)}
          >
            {fm(m.backToDefault)}
          </button>
        )}
      </p>
      <Status message={message} />
    </div>
  );
}
