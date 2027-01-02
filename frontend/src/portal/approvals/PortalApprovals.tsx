"use client";

/**
 * The portal's approvals inbox (O-05-T11, wireframe o05-643): bills, pay runs, tax payments,
 * engagements (and the other kinds the person may approve), each with Approve and Send back
 * (a reason is required) — decided by the item's own service, so the A-03 limits apply: above the
 * person's limit the server's message ("This bill is for $5,001.00, above your approval limit of
 * $5,000.00. Ask …") is shown in place. Items the person may only follow say why; engagements
 * are approved by signing the letter; journals and time open in the full app.
 */
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  formatDate,
  formatMoney,
  Skeleton,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import { failureText, portalApi, type ApprovalItem } from "../api";
import { usePortal } from "../PortalShell";
import { pv } from "./messages";

const KIND: Record<string, MessageDescriptor> = {
  bill: pv.kindBill,
  purchase_order: pv.kindPurchaseOrder,
  expense_claim: pv.kindExpenseClaim,
  pay_run: pv.kindPayRun,
  invoice: pv.kindInvoice,
  tax_payment: pv.kindTaxPayment,
  engagement: pv.kindEngagement,
};

function Row({ item, onDone }: { item: ApprovalItem; onDone: (id: string) => void }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org } = usePortal();
  const id = useId();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  async function act(action: "approve" | "reject") {
    setBusy(true);
    const answer = await portalApi.decide(org, item.kind, item.id, action, reason);
    setBusy(false);
    if (answer.status === 200) {
      setNote(fm(action === "approve" ? pv.approved : pv.rejected));
      onDone(item.id);
      return;
    }
    setNote(failureText(answer.body) ?? fm(pv.failed));
  }

  const blocked = (() => {
    switch (item.blocked) {
      case "self":
        return fm(pv.blockedSelf);
      case "limit":
        return fm(pv.blockedLimit, { limit: formatMoney(item.limit ?? "0", { locale }) });
      case "no_limit":
        return fm(pv.blockedNoLimit);
      case "owner_only":
        return fm(pv.blockedOwner);
      default:
        return fm(pv.blockedOther);
    }
  })();
  const amount = Number(item.amount) ? formatMoney(item.amount, { locale }) : "";
  const date = item.date ? formatDate(item.date, { locale }) : "";
  return (
    <li>
      <article
        aria-labelledby={`${id}-title`}
        data-approval={item.kind}
        className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4"
      >
        <p>
          <Badge tone="neutral">{fm(KIND[item.kind] ?? pv.kindOther)}</Badge>
        </p>
        <h2 id={`${id}-title`} className="text-base font-semibold">
          {item.title}
        </h2>
        {item.subtitle ? <p className="text-sm text-fg-muted">{item.subtitle}</p> : null}
        {amount || date ? (
          <p className="text-sm">
            {amount && date ? fm(pv.meta, { amount, date }) : amount || date}
          </p>
        ) : null}
        {!item.can_approve ? <p className="text-sm text-fg-muted">{blocked}</p> : null}
        {item.can_approve && item.sign ? (
          <Link
            href={item.url}
            className="n9-press flex min-h-touch-target items-center self-start rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-medium text-fg-on-accent hover:bg-surface-accent-hover"
          >
            {fm(pv.sign)}
          </Link>
        ) : null}
        {item.can_approve && !item.sign && item.portal ? (
          <div className="flex flex-wrap gap-2">
            <Button
              variant="primary"
              className="min-h-touch-target"
              disabled={busy}
              onClick={() => void act("approve")}
            >
              {fm(pv.approve)}
            </Button>
            {item.can_reject && !rejecting ? (
              <Button
                className="min-h-touch-target"
                disabled={busy}
                onClick={() => setRejecting(true)}
              >
                {fm(pv.reject)}
              </Button>
            ) : null}
          </div>
        ) : null}
        {item.can_approve && item.sign && item.can_reject && !rejecting ? (
          <Button className="min-h-touch-target self-start" onClick={() => setRejecting(true)}>
            {fm(pv.reject)}
          </Button>
        ) : null}
        {!item.portal ? (
          <a href={item.url} className="text-sm underline">
            {fm(pv.openApp)}
          </a>
        ) : null}
        {rejecting ? (
          <div className="flex flex-col gap-2">
            <label htmlFor={`${id}-reason`} className="text-sm font-medium">
              {fm(pv.reason)}
            </label>
            <textarea
              id={`${id}-reason`}
              value={reason}
              rows={2}
              maxLength={500}
              onChange={(event) => setReason(event.target.value)}
              className="w-full rounded-md border border-border-strong p-2"
            />
            <div className="flex flex-wrap gap-2">
              <Button
                variant="danger"
                className="min-h-touch-target"
                disabled={busy || !reason.trim()}
                onClick={() => void act("reject")}
              >
                {fm(pv.confirmReject)}
              </Button>
              <Button className="min-h-touch-target" onClick={() => setRejecting(false)}>
                {fm(pv.cancel)}
              </Button>
            </div>
          </div>
        ) : null}
        <p role="status" aria-live="polite" className="text-sm" data-approval-status="">
          {note}
        </p>
      </article>
    </li>
  );
}

export function PortalApprovals() {
  const fm = useFormatMessage();
  const { org, counts, setCounts } = usePortal();
  const [items, setItems] = useState<ApprovalItem[] | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => {
    setFailed(false);
    void portalApi.approvals(org).then((answer) => {
      if (answer.status !== 200) return setFailed(true);
      setItems(answer.body.results);
    });
  }, [org]);
  useEffect(load, [load]);

  function done(id: string) {
    const waiting = (items ?? []).filter((i) => i.id !== id && i.can_approve).length;
    setCounts({ ...counts, approvals: waiting });
  }

  return (
    <div className="flex flex-col gap-4" data-portal-approvals="">
      <h1 className="page-title">{fm(pv.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(pv.intro)}</p>
      {failed ? (
        <ErrorState title={fm(pv.loadFailed)} retryLabel={fm(pv.retry)} onRetry={load} />
      ) : items === null ? (
        <div aria-busy="true">
          <p role="status" className="sr-only">
            {fm(pv.loading)}
          </p>
          <Skeleton className="h-24 w-full" />
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          title={fm(pv.empty)}
          body={fm(pv.emptyBody)}
          illustration="inbox"
          headingLevel={2}
        />
      ) : (
        <ul className="flex flex-col gap-3">
          {items.map((item) => (
            <Row key={`${item.kind}:${item.id}`} item={item} onDone={done} />
          ))}
        </ul>
      )}
    </div>
  );
}
