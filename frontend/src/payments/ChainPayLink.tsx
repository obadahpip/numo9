"use client";

import { Badge, Button, Input, type BadgeTone } from "@numo9/ui";
import { useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import type { InvoiceOnline } from "./api";

const m = defineMessages({
  title: {
    id: "payments.chain.title",
    defaultMessage: "Pay link on emails and PDF",
    description: "Heading of the invoice's chain pay link",
  },
  note: {
    id: "payments.chain.note",
    defaultMessage:
      "Printed on every version of the invoice and in its emails; it always pays the current version.",
    description: "Under the chain link",
  },
  copy: { id: "payments.chain.copy", defaultMessage: "Copy link", description: "Button" },
  copied: {
    id: "payments.chain.copied",
    defaultMessage: "Link copied.",
    description: "Announced after copying",
  },
  copyFailed: {
    id: "payments.chain.copyFailed",
    defaultMessage: "Couldn't copy: select the link and copy it.",
    description: "Clipboard unavailable",
  },
  qr: {
    id: "payments.chain.qr",
    defaultMessage: "QR code printed on the invoice PDF",
    description: "Alt text of the QR preview",
  },
  views: {
    id: "payments.chain.views",
    defaultMessage:
      "{views, plural, =0 {Not opened yet} one {Opened # time} other {Opened # times}}{last, select, none {} other { · last opened {last}}}",
    description: "Views of the chain link",
  },
  create: {
    id: "payments.chain.create",
    defaultMessage: "Issue a new link",
    description: "Button after the chain link was revoked",
  },
  active: { id: "payments.chain.st.active", defaultMessage: "Active", description: "Chip" },
  unavailable: {
    id: "payments.chain.st.unavailable",
    defaultMessage: "Online payments off",
    description: "Chip",
  },
  none: {
    id: "payments.chain.st.none",
    defaultMessage: "Not approved",
    description: "Chip: draft or void invoice",
  },
  not_included: {
    id: "payments.chain.st.notIncluded",
    defaultMessage: "Not included",
    description: "Chip: pay link turned off",
  },
  paid: { id: "payments.chain.st.paid", defaultMessage: "Paid", description: "Chip" },
  revoked: { id: "payments.chain.st.revoked", defaultMessage: "Revoked", description: "Chip" },
  explainUnavailable: {
    id: "payments.chain.explainUnavailable",
    defaultMessage: "Connect Stripe in Settings ▸ Payments to add a pay link to invoices.",
    description: "Why there is no link",
  },
  explainNone: {
    id: "payments.chain.explainNone",
    defaultMessage: "The pay link is added when the invoice is approved.",
    description: "Why there is no link",
  },
  explainNotIncluded: {
    id: "payments.chain.explainNotIncluded",
    defaultMessage: "Turned off for this invoice, its contact or the organisation.",
    description: "Why there is no link",
  },
  explainPaid: {
    id: "payments.chain.explainPaid",
    defaultMessage: "Nothing is owing, so emails and the PDF carry no pay link.",
    description: "Why there is no link",
  },
  explainRevoked: {
    id: "payments.chain.explainRevoked",
    defaultMessage: "The link was revoked: links already sent no longer work.",
    description: "Why there is no link",
  },
});

const TONE: Record<string, BadgeTone> = {
  active: "success",
  unavailable: "warning",
  none: "neutral",
  not_included: "neutral",
  paid: "success",
  revoked: "danger",
};
const EXPLAIN = {
  unavailable: m.explainUnavailable,
  none: m.explainNone,
  not_included: m.explainNotIncluded,
  paid: m.explainPaid,
  revoked: m.explainRevoked,
} as const;
const CHIP = {
  active: m.active,
  unavailable: m.unavailable,
  none: m.none,
  not_included: m.not_included,
  paid: m.paid,
  revoked: m.revoked,
} as const;

/** The invoice's chain pay link on the invoice page (D-08-T08, wireframe 632 markers 1–3). */
export function ChainPayLink({
  chain,
  onCreate,
  busy = false,
}: Readonly<{
  chain: NonNullable<InvoiceOnline["chain"]>;
  onCreate?: () => void;
  busy?: boolean;
}>) {
  const fm = useFormatMessage();
  const [announce, setAnnounce] = useState("");
  const copy = async () => {
    try {
      if (!navigator.clipboard) throw new Error("no clipboard");
      await navigator.clipboard.writeText(chain.url ?? "");
      setAnnounce(fm(m.copied));
    } catch {
      setAnnounce(fm(m.copyFailed));
    }
  };
  return (
    <div className="flex flex-col gap-2" data-chain-link={chain.status}>
      <div className="flex items-center gap-3">
        <h3 className="font-semibold">{fm(m.title)}</h3>
        <Badge tone={TONE[chain.status] ?? "neutral"} dot>
          {fm(CHIP[chain.status])}
        </Badge>
      </div>
      {chain.status === "active" && chain.url ? (
        <>
          <div className="flex gap-2">
            <Input readOnly value={chain.url} aria-label={fm(m.title)} />
            <Button variant="secondary" onClick={() => void copy()}>
              {fm(m.copy)}
            </Button>
          </div>
          <div className="flex flex-wrap items-start gap-4">
            {chain.qr_svg && (
              // An inline data: SVG drawn as a background (no <img> optimisation needed).
              <span
                role="img"
                aria-label={fm(m.qr)}
                className="inline-block size-[120px] shrink-0 bg-contain bg-no-repeat"
                style={{
                  backgroundImage: `url("data:image/svg+xml;charset=utf-8,${encodeURIComponent(chain.qr_svg)}")`,
                }}
                data-chain-qr=""
              />
            )}
            <div className="flex flex-col gap-1 text-sm">
              <p className="text-fg-muted">{fm(m.note)}</p>
              <p>
                {fm(m.views, {
                  views: chain.views,
                  last: chain.last_viewed_at ? chain.last_viewed_at.slice(0, 10) : "none",
                })}
              </p>
            </div>
          </div>
        </>
      ) : (
        <p className="text-sm text-fg-muted">
          {fm(EXPLAIN[chain.status as keyof typeof EXPLAIN])}
          {chain.status === "revoked" && onCreate && (
            <Button size="sm" className="ms-3" loading={busy} onClick={onCreate}>
              {fm(m.create)}
            </Button>
          )}
        </p>
      )}
      <p role="status" aria-live="polite" className="text-sm text-fg-success">
        {announce}
      </p>
    </div>
  );
}
