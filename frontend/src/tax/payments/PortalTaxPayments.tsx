"use client";

/**
 * Portal variant of tax payments (G-09-T32 for O-05-T07, wireframe G-09.4, 360–390 px first):
 * "Waiting for your approval" cards first (task-first portal) — "Approve & pay" for people who
 * may approve (never the initiator), a view-only sentence otherwise — then the taxes due (the
 * same figures as the dashboard tile and the Owing tab; refunds expected never payable).
 *
 * Seam: the client portal (O-05) is not built on this branch; it mounts this component with the
 * data of `numo9.taxpayments.widget.portal_summary` (served by its portal endpoint). Approving
 * goes through the G-09 API (`POST payments/<id>/approve`, which sends the payment).
 */
import { Button, type AppLocale, formatMoney } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import { firstError, taxPaymentsApi } from "./api";
import { TaxesDueBody, type TaxesDueData } from "./TaxesDueWidget";
import { wm } from "./widgetMessages";

export interface PortalApproval {
  id: string;
  label: string;
  amount: string;
  due_date: string;
  initiated_by: string;
  can_approve: boolean;
  href: string;
}

export interface PortalTaxData extends TaxesDueData {
  awaiting_approval: PortalApproval[];
}

export function PortalTaxPayments({ org, data }: Readonly<{ org: string; data: PortalTaxData }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [done, setDone] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");

  async function approve(id: string) {
    setBusy(id);
    const answer = await taxPaymentsApi.approve(org, id);
    setBusy("");
    setDone((current) => ({
      ...current,
      [id]: answer.status === 200 ? fm(wm.portalApproved) : (firstError(answer.body) ?? ""),
    }));
  }

  return (
    <section aria-labelledby="portal-taxes" className="flex flex-col gap-4" data-portal-taxes="">
      <h2 id="portal-taxes" className="text-lg font-semibold">
        {fm(wm.portalTitle)}
      </h2>
      {data.awaiting_approval.length ? (
        <div className="flex flex-col gap-3">
          <h3 className="font-semibold">{fm(wm.portalApprovals)}</h3>
          {data.awaiting_approval.map((item) => (
            <article
              key={item.id}
              className="flex flex-col gap-2 rounded-lg border border-border p-4"
            >
              <Link href={item.href} className="font-medium underline">
                {fm(wm.portalApprovalItem, {
                  label: item.label,
                  amount: formatMoney(item.amount, { locale }),
                  person: item.initiated_by,
                })}
              </Link>
              {item.can_approve && !done[item.id] ? (
                <Button
                  className="min-h-touch-target w-full sm:w-auto"
                  disabled={busy === item.id}
                  onClick={() => void approve(item.id)}
                >
                  {fm(wm.portalApprove)}
                </Button>
              ) : !item.can_approve ? (
                <p className="text-sm text-fg-muted">{fm(wm.portalViewOnly)}</p>
              ) : null}
              <p role="status" aria-live="polite" className="text-sm">
                {done[item.id] ?? ""}
              </p>
            </article>
          ))}
        </div>
      ) : null}
      <TaxesDueBody data={data} locale={locale} fm={fm} />
    </section>
  );
}
