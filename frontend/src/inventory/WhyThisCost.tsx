"use client";

/**
 * "Why this cost?" (H-05-T15, wireframe H-05.3): a button on each stock-card row with a value that
 * opens the numbers behind the movement's cost, exactly as `/movements/{id}/cost-explain` returns
 * them — the method and scope in force, the quantity and value before the movement with the
 * average's division, the movement's quantity × unit cost, the FIFO layers taken (oldest first),
 * a back-ordered quantity, the corrections linked to it and the effective cost. Keyboard: Enter
 * opens, Esc closes (Radix dialog).
 */
import { Button, Dialog } from "@numo9/ui";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import { costingApi, type CostExplanation } from "./costingApi";
import { cm } from "./costingMessages";

export function WhyThisCost({
  org,
  movement,
  cost,
}: Readonly<{ org: string; movement: string; cost: string }>) {
  const fm = useFormatMessage();
  const [open, setOpen] = useState(false);
  const [body, setBody] = useState<CostExplanation | null>(null);

  const change = (next: boolean) => {
    setOpen(next);
    if (next && !body) {
      void costingApi.explain(org, movement).then((r) => {
        if (r.status === 200) setBody(r.body);
      });
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={change}
      size="sm"
      closeLabel={fm(cm.close)}
      title={fm(cm.whyTitle, { cost: body?.effective_unit_cost ?? cost })}
      trigger={
        <Button variant="link" size="sm" data-why={movement}>
          {fm(cm.whyButton)}
        </Button>
      }
    >
      {body ? <Explanation body={body} /> : <p role="status">{fm(cm.loading)}</p>}
    </Dialog>
  );
}

export function Explanation({ body }: Readonly<{ body: CostExplanation }>) {
  const fm = useFormatMessage();
  const group = "font-semibold text-fg-muted";
  return (
    <div className="flex flex-col gap-3" data-explanation={body.movement}>
      <p className="text-fg-muted" data-why-scope="">
        {fm(cm.whyScope, {
          method: body.method_label,
          scope: body.per_location ? "location" : "other",
          location: body.scope?.name ?? "",
          basis: body.cost_basis_label,
        })}
      </p>
      <div>
        <h3 className={group}>{fm(cm.before)}</h3>
        <p data-why-before="">
          {fm(cm.beforeLine, { qty: body.before.qty, value: body.before.value })}
        </p>
        {body.method === "average" ? (
          <p className="font-semibold" data-why-average="">
            {fm(cm.averageLine, {
              value: body.before.value,
              qty: body.before.qty,
              average: body.before.average,
            })}
          </p>
        ) : null}
      </div>
      <div>
        <h3 className={group}>{fm(cm.thisMovement)}</h3>
        <p className="font-semibold" data-why-movement="">
          {fm(cm.movementLine, { qty: body.qty, unit: body.unit_cost, total: body.total_cost })}
        </p>
        {Number(body.backordered) > 0 ? (
          <p data-why-backordered="">{fm(cm.backordered, { qty: body.backordered })}</p>
        ) : null}
      </div>
      {body.layers.length ? (
        <div>
          <h3 className={group}>{fm(cm.layers)}</h3>
          <ul data-why-layers="">
            {body.layers.map((layer, index) => (
              <li key={`${layer.receipt ?? "opening"}-${index}`}>
                {fm(cm.layerLine, {
                  opening: layer.opening ? "yes" : "no",
                  date: layer.date ?? "",
                  qty: layer.qty,
                  unit: layer.unit_cost,
                  value: layer.value,
                })}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {body.corrections.length ? (
        <div>
          <h3 className={group}>{fm(cm.corrections)}</h3>
          <ul data-why-corrections="">
            {body.corrections.map((c) => (
              <li key={c.id}>
                {fm(cm.correctionLine, {
                  date: c.date,
                  amount: c.amount,
                  description: c.description,
                })}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <p className="font-semibold" data-why-effective="">
        {fm(cm.effective, { total: body.effective_total, unit: body.effective_unit_cost })}
      </p>
      {body.recalculation_pending ? (
        <p role="status">{fm(cm.pending, { expected: body.expected_total })}</p>
      ) : null}
      <p className="text-xs text-fg-muted">{fm(cm.source)}</p>
    </div>
  );
}
