"use client";

/**
 * Landed cost on a posted bill (H-05-T14, wireframe H-05.2): each cost line of the bill (no
 * stock item) gets "Allocate to receipts" — a dialog to choose goods receipts (the bill's
 * supplier's first, searchable), the basis (by value, quantity or weight — a weight per receipt),
 * the split previewed by the API (on-hand part → Inventory, sold part → COGS; the penny remainder
 * to the largest line) and Apply, which posts it. Applied allocations are listed with their
 * journal and can be reversed. Shown under a posted bill's lines (`BillPanels`); hidden when the
 * organisation has no Inventory (the API refuses).
 */
import { Button, Checkbox, Dialog, Input, RadioGroup } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusal } from "./api";
import {
  costingApi,
  type LandedCostAllocation,
  type LandedCostBasis,
  type LandedCostPlan,
  type ReceiptRef,
} from "./costingApi";
import { cm } from "./costingMessages";

export interface CostLine {
  id: string;
  description: string;
  amount: string;
}

export function LandedCostPanel({
  org,
  bill,
  lines,
}: Readonly<{ org: string; bill: string; lines: readonly CostLine[] }>) {
  const fm = useFormatMessage();
  const [allocations, setAllocations] = useState<LandedCostAllocation[] | null>(null);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    void costingApi.allocations(org, bill).then((r) => {
      setAllocations(r.status === 200 ? r.body.results : null);
    });
  }, [org, bill, refresh]);
  if (allocations === null || !lines.length) return null;
  const applied = new Set(
    allocations.filter((a) => a.status === "applied").map((a) => a.bill_line),
  );
  return (
    <section
      aria-label={fm(cm.allocate)}
      className="flex flex-col gap-2 rounded-md border border-border bg-surface-subtle p-3 text-sm"
      data-landed-cost=""
    >
      {lines.map((line) => (
        <div key={line.id} className="flex flex-wrap items-center gap-3" data-cost-line={line.id}>
          <span className="text-fg">
            {fm(cm.costLine, { description: line.description, amount: line.amount })}
          </span>
          {applied.has(line.id) ? null : (
            <LandedCostDialog org={org} line={line} onApplied={() => setRefresh((n) => n + 1)} />
          )}
        </div>
      ))}
      {allocations.map((allocation) => (
        <p key={allocation.id} className="text-fg-muted" data-allocation={allocation.status}>
          {fm(cm.previewTotal, {
            amount: allocation.amount,
            toInventory: allocation.to_inventory,
            toCogs: allocation.to_cogs,
          })}
          {allocation.journal?.url ? (
            <Link href={allocation.journal.url} className="ms-2 text-fg-link underline">
              {allocation.journal.number}
            </Link>
          ) : null}
        </p>
      ))}
    </section>
  );
}

export function LandedCostDialog({
  org,
  line,
  onApplied,
}: Readonly<{ org: string; line: CostLine; onApplied: () => void }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [open, setOpen] = useState(false);
  const [receipts, setReceipts] = useState<ReceiptRef[]>([]);
  const [q, setQ] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [basis, setBasis] = useState<LandedCostBasis>("value");
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [plan, setPlan] = useState<LandedCostPlan | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    void costingApi.receipts(org, line.id, q).then((r) => {
      if (r.status === 200) setReceipts(r.body.results);
    });
  }, [org, line.id, q, open]);

  const request = { bill_line: line.id, receipts: chosen, basis, weights };
  const key = JSON.stringify(request);
  useEffect(() => {
    if (!open || !chosen.length) {
      setPlan(null);
      return;
    }
    let cancelled = false;
    void costingApi.preview(org, JSON.parse(key) as typeof request).then((r) => {
      if (cancelled) return;
      if (r.status === 200) {
        setPlan(r.body);
        setError("");
      } else {
        setPlan(null);
        setError(refusal(r.body));
      }
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the request is in `key`
  }, [org, key, open]);

  const toggle = (id: string, on: boolean) =>
    setChosen((now) => (on ? [...now, id] : now.filter((x) => x !== id)));

  const applyIt = async () => {
    setBusy(true);
    const r = await costingApi.apply(org, request);
    setBusy(false);
    if (r.status === 201) {
      setOpen(false);
      onApplied();
    } else {
      setError(refusal(r.body));
    }
  };

  const byId = new Map(receipts.map((r) => [r.id, r]));
  return (
    <Dialog
      open={open}
      onOpenChange={setOpen}
      size="lg"
      closeLabel={fm(cm.close)}
      title={fm(cm.landedTitle, { amount: line.amount })}
      description={fm(cm.landedIntro)}
      trigger={
        <Button variant="secondary" size="sm" data-allocate={line.id}>
          {fm(cm.allocate)}
        </Button>
      }
      footer={
        <>
          <Button variant="secondary" onClick={() => setOpen(false)} disabled={busy}>
            {fm(cm.cancel)}
          </Button>
          <Button variant="primary" onClick={() => void applyIt()} disabled={busy || !plan}>
            {fm(cm.apply)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <fieldset className="flex flex-col gap-2">
          <legend className="font-semibold text-fg">{fm(cm.receipts)}</legend>
          <Input
            aria-label={fm(cm.searchReceipts)}
            placeholder={fm(cm.searchReceipts)}
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <ul className="flex max-h-60 flex-col gap-1 overflow-y-auto" data-receipts="">
            {receipts.map((receipt) => (
              <li key={receipt.id} className="flex flex-wrap items-center gap-2">
                <Checkbox
                  label={fm(cm.receiptLabel, {
                    source: receipt.source?.label ?? "",
                    date: receipt.date,
                    item: receipt.item.code,
                    qty: receipt.qty,
                    unit: receipt.item.base_unit ?? "",
                    value: receipt.value,
                  })}
                  checked={chosen.includes(receipt.id)}
                  onCheckedChange={(checked) => toggle(receipt.id, checked === true)}
                  data-receipt={receipt.id}
                />
                {receipt.same_supplier ? (
                  <span className="rounded-full bg-surface-muted px-2 text-xs text-fg">
                    {fm(cm.sameSupplier)}
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        </fieldset>
        <div className="flex flex-col gap-2">
          <span id={`${ids}-basis`} className="font-semibold text-fg">
            {fm(cm.basis)}
          </span>
          <RadioGroup
            aria-labelledby={`${ids}-basis`}
            value={basis}
            onValueChange={(value) => setBasis(value as LandedCostBasis)}
            options={[
              { value: "value", label: fm(cm.byValue) },
              { value: "quantity", label: fm(cm.byQuantity) },
              { value: "weight", label: fm(cm.byWeight) },
            ]}
          />
          {basis === "weight"
            ? chosen.map((id) => {
                const receipt = byId.get(id);
                const label = fm(cm.weightOf, {
                  item: receipt?.item.code ?? "",
                  date: receipt?.date ?? "",
                });
                return (
                  <Input
                    key={id}
                    aria-label={label}
                    placeholder={label}
                    inputMode="decimal"
                    value={weights[id] ?? ""}
                    onChange={(e) => setWeights((now) => ({ ...now, [id]: e.target.value }))}
                    data-weight={id}
                  />
                );
              })
            : null}
        </div>
        <section aria-label={fm(cm.preview)} className="flex flex-col gap-1" data-preview="">
          <h3 className="font-semibold text-fg">{fm(cm.preview)}</h3>
          {plan ? (
            <>
              <ul className="flex flex-col gap-1">
                {plan.lines.map((row) => (
                  <li key={row.receipt.id} data-preview-line={row.receipt.id}>
                    {fm(cm.previewRow, {
                      item: row.receipt.item.code,
                      amount: row.amount,
                      onHand: row.on_hand_qty,
                      toInventory: row.to_inventory,
                      toCogs: row.to_cogs,
                    })}
                  </li>
                ))}
              </ul>
              <p className="font-semibold text-fg" data-preview-total="">
                {fm(cm.previewTotal, {
                  amount: plan.amount,
                  toInventory: plan.to_inventory,
                  toCogs: plan.to_cogs,
                })}
              </p>
              <p className="text-fg-muted">{fm(cm.pennyRule)}</p>
            </>
          ) : (
            <p className="text-fg-muted">{fm(cm.chooseReceipts)}</p>
          )}
        </section>
        {error ? (
          <p
            role="alert"
            className="rounded-md border border-border-danger bg-surface-danger-subtle p-3 text-fg"
          >
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
