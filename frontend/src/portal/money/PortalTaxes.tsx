"use client";

/**
 * Tax payments in the portal (O-05-T07, wireframes o05-642 / G-09.4): the G-09 portal variant
 * (`PortalTaxPayments`: "Waiting for your approval" first — "Approve & pay" for people who may
 * approve, never the initiator — then the taxes due with their pay links into the G-09 flow) fed
 * by `GET o/<org>/portal/taxes`. Someone who may follow but not approve sees the view-only
 * sentences; a role without tax payments gets an explanation instead of the data (403).
 */
import { ErrorState, ExplainPanel, Skeleton } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { PortalTaxPayments } from "@/tax/payments/PortalTaxPayments";

import { isGate, portalApi, type GateBody, type PortalTaxes as TaxData } from "../api";
import { PortalGate } from "../PortalGate";
import { usePortal } from "../PortalShell";
import { pm } from "./messages";

export function PortalTaxes() {
  const fm = useFormatMessage();
  const { org } = usePortal();
  const [data, setData] = useState<TaxData | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "forbidden" | "failed">("loading");
  const [gate, setGate] = useState<GateBody | null>(null);

  const load = useCallback(() => {
    setState("loading");
    void portalApi.taxes(org).then((answer) => {
      if (isGate(answer.status, answer.body)) return setGate(answer.body);
      if (answer.status === 403) return setState("forbidden");
      if (answer.status !== 200) return setState("failed");
      setData(answer.body);
      setState("ready");
    });
  }, [org]);
  useEffect(load, [load]);

  if (gate) return <PortalGate gate={gate} />;
  if (state === "forbidden") {
    return (
      <ExplainPanel
        kind="permission"
        title={fm(pm.taxesForbiddenTitle)}
        body={fm(pm.taxesForbiddenBody)}
      />
    );
  }
  if (state === "failed") {
    return <ErrorState title={fm(pm.taxesLoadFailed)} retryLabel={fm(pm.retry)} onRetry={load} />;
  }
  if (data === null) {
    return (
      <div aria-busy="true">
        <p role="status" className="sr-only">
          {fm(pm.loading)}
        </p>
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }
  return (
    <div
      className="flex flex-col gap-3"
      data-portal-taxes-view={data.may_approve ? "approve" : "view"}
    >
      {!data.may_approve && data.awaiting_approval.length ? (
        <p className="text-sm text-fg-muted">{fm(pm.taxesViewOnly)}</p>
      ) : null}
      <PortalTaxPayments org={org} data={data} />
    </div>
  );
}
