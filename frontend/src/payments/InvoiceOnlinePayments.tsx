"use client";

import Link from "next/link";
import { Badge, Button, formatMoney, Input, Switch, type BadgeTone } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import type { AppLocale } from "@/i18n/locales";
import { defineMessages, useFormatMessage } from "@/i18n";
import { m as refundMessages } from "@/refunds-disputes/messages";
import { RefundDialog } from "@/refunds-disputes/RefundDialog";

import { AutoCollectSetting } from "./AutoCollect";
import { ChainPayLink } from "./ChainPayLink";
import { InvoicePayLinkSetting } from "./PayLinkSettings";
import {
  createChainLink,
  createPayLink,
  getInvoiceOnline,
  payLinkAction,
  type InvoiceOnline,
  type PayLinkSetting,
} from "./api";

const m = defineMessages({
  collection: {
    id: "payments.invoice.collection",
    defaultMessage:
      "Automatic collection: {status, select, scheduled {scheduled} processing {debit pending} succeeded {collected} other {stopped}}{next, select, none {} other { · next try {next}}}",
    description: "The invoice's automatic collection (P-04-T10)",
  },
  title: {
    id: "payments.invoice.title",
    defaultMessage: "Online payments",
    description: "Panel heading",
  },
  none: {
    id: "payments.invoice.none",
    defaultMessage: "No online payments yet.",
    description: "Empty list",
  },
  date: { id: "payments.invoice.date", defaultMessage: "Date", description: "Column" },
  method: { id: "payments.invoice.method", defaultMessage: "Method", description: "Column" },
  amount: { id: "payments.invoice.amount", defaultMessage: "Amount", description: "Column" },
  status: { id: "payments.invoice.status", defaultMessage: "Status", description: "Column" },
  revision: { id: "payments.invoice.revision", defaultMessage: "Revision", description: "Column" },
  pending: {
    id: "payments.invoice.pending",
    defaultMessage: "{amount} payment pending — not deducted from the amount due until it clears.",
    description: "Pending PAD note",
  },
  linkTitle: {
    id: "payments.invoice.linkTitle",
    defaultMessage: "Pay link",
    description: "Section heading",
  },
  linkNote: {
    id: "payments.invoice.linkNote",
    defaultMessage:
      "The link always pays the invoice's current version. Copy it now: for security it's shown only once.",
    description: "Under the new link",
  },
  connect: {
    id: "payments.invoice.connect",
    defaultMessage: "Connect Stripe in Settings › Payments",
    description: "Link shown on an invoice when online payments are off",
  },
  create: {
    id: "payments.invoice.create",
    defaultMessage: "Create pay link",
    description: "Button",
  },
  copy: { id: "payments.invoice.copy", defaultMessage: "Copy", description: "Button" },
  copied: { id: "payments.invoice.copied", defaultMessage: "Copied", description: "After copying" },
  revoke: { id: "payments.invoice.revoke", defaultMessage: "Revoke", description: "Button" },
  regenerate: {
    id: "payments.invoice.regenerate",
    defaultMessage: "Regenerate",
    description: "Button",
  },
  expires: {
    id: "payments.invoice.expires",
    defaultMessage: "Expires on (optional)",
    description: "Field",
  },
  partial: {
    id: "payments.invoice.partial",
    defaultMessage: "Allow partial payments",
    description: "Switch",
  },
  linkRow: {
    id: "payments.invoice.linkRow",
    defaultMessage: "Link …{hint} · {views, plural, one {# view} other {# views}}",
    description: "A pay link in the history",
  },
  active: { id: "payments.invoice.active", defaultMessage: "Active", description: "Link chip" },
  revoked: { id: "payments.invoice.revoked", defaultMessage: "Revoked", description: "Link chip" },
  expired: { id: "payments.invoice.expired", defaultMessage: "Expired", description: "Link chip" },
  unavailable: {
    id: "payments.invoice.unavailable",
    defaultMessage:
      "Online payments aren't active for this organisation: customers will see that they can't pay online yet.",
    description: "Gateway not active",
  },
});

const TONE: Record<string, BadgeTone> = {
  succeeded: "success",
  processing: "info",
  failed: "danger",
  canceled: "neutral",
  requires_payment: "neutral",
  refunded: "warning",
  disputed: "warning",
};
const LABEL = defineMessages({
  succeeded: {
    id: "payments.invoice.st.succeeded",
    defaultMessage: "Succeeded",
    description: "Status chip",
  },
  processing: {
    id: "payments.invoice.st.processing",
    defaultMessage: "Payment pending",
    description: "Status chip",
  },
  failed: {
    id: "payments.invoice.st.failed",
    defaultMessage: "Failed",
    description: "Status chip",
  },
  canceled: {
    id: "payments.invoice.st.canceled",
    defaultMessage: "Cancelled",
    description: "Status chip",
  },
  requires_payment: {
    id: "payments.invoice.st.requires",
    defaultMessage: "Started",
    description: "Status chip",
  },
  refunded: {
    id: "payments.invoice.st.refunded",
    defaultMessage: "Refunded",
    description: "Status chip",
  },
  disputed: {
    id: "payments.invoice.st.disputed",
    defaultMessage: "Disputed",
    description: "Status chip",
  },
});

/** Online payments and pay-link management on the invoice page (P-02-T15, wireframe 613). */
export function InvoiceOnlinePayments({
  org,
  invoice,
}: Readonly<{ org: string; invoice: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<InvoiceOnline | null>(null);
  const [url, setUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [expires, setExpires] = useState("");
  const [partial, setPartial] = useState(false);
  const [busy, setBusy] = useState("");
  const [refunding, setRefunding] = useState("");
  const expiresId = useId();

  const load = useCallback(async () => {
    const result = await getInvoiceOnline(org, invoice);
    if (result.status === 200) setData(result.body);
  }, [invoice, org]);

  useEffect(() => {
    void load();
  }, [load]);

  // The per-invoice setting changes what the chain link shows: reload after a change.
  const seen = useRef<string>("");
  const reloadOnSettingChange = useCallback(
    (setting: PayLinkSetting) => {
      const key = `${setting.value}:${setting.effective}`;
      if (seen.current && seen.current !== key) void load();
      seen.current = key;
    },
    [load],
  );

  if (!data) return null;
  const money = (value: string) => formatMoney(value, { locale });

  const create = async () => {
    setBusy("create");
    const result = await createPayLink(org, invoice, {
      expires_at: expires ? `${expires}T23:59:00` : null,
      allow_partial: partial,
    });
    setBusy("");
    if (result.status === 201) {
      setUrl(result.body.url);
      setCopied(false);
      void load();
    }
  };
  const act = async (link: string, action: "revoke" | "regenerate") => {
    setBusy(`${action}-${link}`);
    const result = await payLinkAction(org, invoice, link, action);
    setBusy("");
    if (result.status === 200) {
      setUrl(result.body.url ?? "");
      setCopied(false);
      void load();
    }
  };

  // Online payments are off (Stripe isn't connected) and nothing was ever paid online: say so
  // and point to where it is connected — no pay-link controls that can't work.
  if (!data.available && data.payments.length === 0) {
    return (
      <section
        className="flex flex-col gap-3 rounded-lg border border-border p-4"
        aria-labelledby="invoice-online-title"
        data-invoice-online="off"
      >
        <h2 id="invoice-online-title" className="text-base font-semibold">
          {fm(m.title)}
        </h2>
        <p className="text-sm text-fg-muted">{fm(m.unavailable)}</p>
        <Link
          href={`/o/${org}/settings/payments`}
          className="self-start text-sm font-medium text-fg-link underline underline-offset-2"
        >
          {fm(m.connect)}
        </Link>
      </section>
    );
  }

  return (
    <section
      className="flex flex-col gap-4 rounded-lg border border-border p-4"
      aria-labelledby="invoice-online-title"
      data-invoice-online=""
    >
      <h2 id="invoice-online-title" className="text-base font-semibold">
        {fm(m.title)}
      </h2>
      {!data.available && <p className="text-sm text-fg-warning">{fm(m.unavailable)}</p>}
      {data.payments.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(m.none)}</p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th className="text-start">{fm(m.date)}</th>
                <th className="text-start">{fm(m.method)}</th>
                <th className="text-end">{fm(m.amount)}</th>
                <th className="text-start">{fm(m.status)}</th>
                <th className="text-start">{fm(m.revision)}</th>
                <th className="text-end">
                  <span className="sr-only">{fm(refundMessages.refund)}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.payments.map((row) => (
                <tr key={row.id} data-online-payment={row.status}>
                  <td>{(row.succeeded_at ?? row.created_at).slice(0, 10)}</td>
                  <td>{row.method_detail || row.method}</td>
                  <td className="text-end">{money(row.amount)}</td>
                  <td>
                    <Badge tone={TONE[row.status] ?? "neutral"} dot>
                      {LABEL[row.status as keyof typeof LABEL]
                        ? fm(LABEL[row.status as keyof typeof LABEL])
                        : row.status}
                    </Badge>
                  </td>
                  <td>{row.revision}</td>
                  <td className="text-end">
                    {row.status === "succeeded" ? (
                      <Button variant="secondary" onClick={() => setRefunding(row.id)}>
                        {fm(refundMessages.refund)}
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data.pending.count > 0 && (
        <p className="text-sm font-semibold text-fg-warning" data-online-pending="">
          {fm(m.pending, { amount: money(data.pending.amount) })}
        </p>
      )}
      <div className="flex flex-col gap-3 border-t border-border pt-3">
        {data.chain && (
          <ChainPayLink
            chain={data.chain}
            busy={busy === "chain"}
            onCreate={() => {
              setBusy("chain");
              void createChainLink(org, invoice).then((result) => {
                setBusy("");
                if (result.status === 200) setData(result.body);
              });
            }}
          />
        )}
        <InvoicePayLinkSetting org={org} invoice={invoice} onChange={reloadOnSettingChange} />
        <AutoCollectSetting org={org} scope={{ kind: "invoice", id: invoice }} />
        {data.collection && (
          <p className="text-sm" data-invoice-collection={data.collection.status}>
            {fm(m.collection, {
              status: data.collection.status,
              next: data.collection.next_attempt_on ?? "none",
            })}
          </p>
        )}
        <h3 className="font-semibold">{fm(m.linkTitle)}</h3>
        {url && (
          <div className="flex flex-col gap-1" data-new-link="">
            <div className="flex gap-2">
              <Input readOnly value={url} aria-label={fm(m.linkTitle)} />
              <Button
                variant="secondary"
                onClick={() => {
                  void navigator.clipboard?.writeText(url);
                  setCopied(true);
                }}
              >
                {copied ? fm(m.copied) : fm(m.copy)}
              </Button>
            </div>
            <p className="text-xs text-fg-muted">{fm(m.linkNote)}</p>
          </div>
        )}
        <div className="flex flex-wrap items-end gap-4">
          <div className="flex flex-col gap-1">
            <label htmlFor={expiresId} className="text-sm">
              {fm(m.expires)}
            </label>
            <Input
              id={expiresId}
              type="date"
              value={expires}
              onChange={(e) => setExpires(e.target.value)}
            />
          </div>
          <Switch
            label={fm(m.partial)}
            checked={partial}
            onCheckedChange={(on: boolean) => setPartial(on)}
          />
          <Button loading={busy === "create"} onClick={() => void create()}>
            {fm(m.create)}
          </Button>
        </div>
        <ul className="flex flex-col gap-2 text-sm">
          {data.links.map((link) => (
            <li
              key={link.id}
              className="flex flex-wrap items-center gap-3"
              data-pay-link={link.active ? "active" : "inactive"}
            >
              <span>{fm(m.linkRow, { hint: link.hint, views: link.views })}</span>
              <Badge tone={link.active ? "success" : "neutral"}>
                {link.active ? fm(m.active) : link.revoked_at ? fm(m.revoked) : fm(m.expired)}
              </Badge>
              {link.active && (
                <>
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={busy === `regenerate-${link.id}`}
                    onClick={() => void act(link.id, "regenerate")}
                  >
                    {fm(m.regenerate)}
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={busy === `revoke-${link.id}`}
                    onClick={() => void act(link.id, "revoke")}
                  >
                    {fm(m.revoke)}
                  </Button>
                </>
              )}
            </li>
          ))}
        </ul>
      </div>
      {refunding ? (
        <RefundDialog
          org={org}
          payment={refunding}
          open={Boolean(refunding)}
          onOpenChange={(open) => {
            if (!open) setRefunding("");
          }}
          onDone={() => void load()}
        />
      ) : null}
    </section>
  );
}
