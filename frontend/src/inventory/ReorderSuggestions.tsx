"use client";

/**
 * Reorder suggestions (H-07-T13, wireframe H-07.2, flow F2), `/o/:org/inventory/reorder`: the
 * suggestions grouped by preferred supplier — on hand, on order, reorder point, reorder qty / EOQ
 * (with the EOQ status), the suggested quantity (editable; MOQ rounding shown) and unit cost; rows
 * without a supplier pick one ("Choose supplier"). Filters: location; below the reorder point
 * (default) or every rule. Select rows (checkbox, or `Space` on a focused row) → "Create draft
 * POs" (or `p`): one draft PO per supplier; the review drawer lists them with links to the PO
 * editor and "Submit for approval". Empty state when every item is above its point.
 */
import { Badge, Button, Checkbox, Drawer, EmptyState, ErrorState, Input, Select } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type KeyboardEvent } from "react";

import { contactsApi, type ContactSummary } from "@/contacts/api";
import { useFormatMessage } from "@/i18n";
import { purchaseOrdersApi } from "@/purchases/orders/api";

import { stockApi, type LocationRow } from "./api";
import {
  refusalText,
  reorderApi,
  type DraftOrder,
  type PickInput,
  type SuggestionRow,
  type Suggestions,
} from "./reorderApi";
import { rm, rsm } from "./reorderMessages";

interface RowChoice {
  selected: boolean;
  qty: string;
  supplier: string;
}

/** What "Create draft POs" sends for the selected rows (typed qty / chosen supplier only when
 * they differ from the suggestion). */
export function picksOf(rows: SuggestionRow[], choices: Record<string, RowChoice>): PickInput[] {
  return rows
    .filter((row) => choices[row.rule]?.selected)
    .map((row) => {
      const choice = choices[row.rule]!;
      const pick: PickInput = { rule: row.rule };
      if (choice.qty && choice.qty !== row.qty) pick.qty = choice.qty;
      if (choice.supplier && choice.supplier !== row.supplier?.id) pick.supplier = choice.supplier;
      return pick;
    });
}

function initialChoices(body: Suggestions): Record<string, RowChoice> {
  const found: Record<string, RowChoice> = {};
  for (const group of body.groups) {
    for (const row of group.rows) {
      found[row.rule] = {
        selected: Number(row.qty) > 0 && row.supplier !== null,
        qty: row.qty,
        supplier: row.supplier?.id ?? "",
      };
    }
  }
  return found;
}

export function ReorderSuggestions({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const [body, setBody] = useState<Suggestions | null>(null);
  const [failed, setFailed] = useState(false);
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [suppliers, setSuppliers] = useState<ContactSummary[]>([]);
  const [location, setLocation] = useState("");
  const [every, setEvery] = useState(false);
  const [choices, setChoices] = useState<Record<string, RowChoice>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<DraftOrder[] | null>(null);
  const [submitted, setSubmitted] = useState(false);

  const load = useCallback(async () => {
    setFailed(false);
    const result = await reorderApi.suggestions(org, {
      location: location || undefined,
      all: every,
    });
    if (result.status !== 200) {
      setFailed(true);
      return;
    }
    setBody(result.body);
    setChoices(initialChoices(result.body));
  }, [org, location, every]);

  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    void stockApi.locations(org).then((r) => {
      if (r.status === 200) setLocations(r.body.results);
    });
    void contactsApi.list(org, { role: "supplier", status: "active" }).then((r) => {
      if (r.status === 200) setSuppliers(r.body.results);
    });
  }, [org]);

  const rows = useMemo(() => (body ? body.groups.flatMap((g) => g.rows) : []), [body]);
  const picks = picksOf(rows, choices);
  const set = (rule: string, patch: Partial<RowChoice>) =>
    setChoices((all) => ({ ...all, [rule]: { ...all[rule]!, ...patch } }));

  const create = async () => {
    if (!picks.length || busy) return;
    setBusy(true);
    setError("");
    const result = await reorderApi.createOrders(org, picks);
    setBusy(false);
    if (result.status === 201) {
      setCreated(result.body.orders);
      setSubmitted(false);
      void load();
    } else {
      setError(refusalText(result.body));
    }
  };

  const submitAll = async () => {
    if (!created) return;
    setBusy(true);
    for (const order of created) await purchaseOrdersApi.action(org, order.id, "submit");
    setBusy(false);
    setSubmitted(true);
  };

  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const target = event.target as HTMLElement;
    if (target.tagName === "INPUT" || target.closest("[role=combobox]")) return;
    if (event.key === "p") {
      event.preventDefault();
      void create();
      return;
    }
    const rule = target.closest<HTMLElement>("tr[data-rule]")?.dataset.rule;
    if (event.key === " " && rule && choices[rule]) {
      event.preventDefault();
      set(rule, { selected: !choices[rule].selected });
    }
  };

  const supplierOptions = suppliers.map((s) => ({ value: s.id, label: s.display_name }));
  const cell = "px-2 py-2 align-middle";

  return (
    <div className="flex flex-col gap-4" data-reorder-suggestions="" onKeyDown={onKey}>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold text-fg">{fm(rsm.title)}</h1>
        {body ? (
          <Badge tone={body.count ? "inverse" : "neutral"} data-count={body.count}>
            {fm(rsm.countBadge, { count: body.count })}
          </Badge>
        ) : null}
      </div>
      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface-subtle p-3">
        <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
          {fm(rsm.locationFilter)}
          <Select
            aria-label={fm(rsm.locationFilter)}
            value={location || "all"}
            onValueChange={(value) => setLocation(value === "all" ? "" : value)}
            options={[
              { value: "all", label: fm(rsm.allLocations) },
              ...locations.map((l) => ({
                value: l.id,
                label: fm(rm.codeName, { code: l.code, name: l.name }),
              })),
            ]}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
          {fm(rsm.show)}
          <Select
            aria-label={fm(rsm.show)}
            value={every ? "all" : "below"}
            onValueChange={(value) => setEvery(value === "all")}
            options={[
              { value: "below", label: fm(rsm.belowOnly) },
              { value: "all", label: fm(rsm.everyRule) },
            ]}
          />
        </label>
        <span className="text-xs text-fg-muted">{fm(rsm.shortcuts)}</span>
        <Button
          variant="primary"
          className="ms-auto"
          disabled={!picks.length || busy}
          onClick={() => void create()}
        >
          {fm(rsm.create, { count: picks.length })}
        </Button>
      </div>
      <p className="text-xs text-fg-muted">{fm(rsm.explain)}</p>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {failed ? (
        <ErrorState
          title={fm(rsm.loadFailed)}
          retryLabel={fm(rsm.retry)}
          onRetry={() => void load()}
          headingLevel={2}
        />
      ) : null}
      {body && !rows.length ? (
        <EmptyState title={fm(rsm.empty)} body={fm(rsm.emptyBody)} headingLevel={2} />
      ) : null}
      {body?.groups.map((group) => (
        <section
          key={group.supplier?.id ?? "none"}
          aria-label={group.supplier?.name ?? fm(rsm.noSupplier)}
          className="overflow-x-auto rounded-lg border border-border"
          data-supplier-group={group.supplier?.name ?? ""}
        >
          <h2 className="bg-surface-muted px-3 py-2 text-sm font-semibold text-fg">
            {fm(rsm.groupHeading, {
              supplier: group.supplier?.name ?? fm(rsm.noSupplier),
              count: group.rows.length,
              total: group.total,
            })}
          </h2>
          <table className="w-full min-w-[60rem] text-sm">
            <thead>
              <tr className="border-b border-border text-xs text-fg-muted">
                <th className={cell} />
                <th className={`${cell} text-start`}>{fm(rsm.item)}</th>
                <th className={`${cell} text-start`}>{fm(rm.location)}</th>
                <th className={`${cell} text-end`}>{fm(rsm.onHand)}</th>
                <th className={`${cell} text-end`}>{fm(rsm.point)}</th>
                <th className={`${cell} text-end`}>{fm(rsm.onOrder)}</th>
                <th className={`${cell} text-end`}>{fm(rsm.reorderQty)}</th>
                <th className={`${cell} text-end`}>{fm(rsm.suggested)}</th>
                <th className={`${cell} text-end`}>{fm(rsm.unitCost)}</th>
                {group.supplier ? null : (
                  <th className={`${cell} text-start`}>{fm(rsm.supplier)}</th>
                )}
              </tr>
            </thead>
            <tbody>
              {group.rows.map((row) => {
                const choice = choices[row.rule] ?? { selected: false, qty: row.qty, supplier: "" };
                const names = {
                  item: fm(rm.codeName, { code: row.item.code, name: row.item.name }),
                  location: row.location.name,
                };
                const noSupplier = !row.supplier && !choice.supplier;
                return (
                  <tr
                    key={row.rule}
                    data-rule={row.rule}
                    tabIndex={0}
                    aria-selected={choice.selected}
                    className="border-b border-border focus:outline focus:outline-2"
                  >
                    <td className={cell}>
                      <Checkbox
                        aria-label={fm(rsm.select, names)}
                        checked={choice.selected}
                        disabled={noSupplier}
                        onCheckedChange={(value) => set(row.rule, { selected: value === true })}
                      />
                    </td>
                    <td className={`${cell} font-semibold text-fg`}>{names.item}</td>
                    <td className={cell}>{row.location.code}</td>
                    <td className={`${cell} text-end`} data-on-hand="">
                      {row.on_hand}
                    </td>
                    <td className={`${cell} text-end`}>{row.reorder_point}</td>
                    <td className={`${cell} text-end`}>{row.on_order}</td>
                    <td className={`${cell} text-end`}>
                      <span>{row.reorder_qty}</span>
                      {row.eoq_status === "unavailable" ? (
                        <span className="block text-xs text-fg-warning">
                          {fm(rsm.eoqUnavailable)}
                        </span>
                      ) : row.eoq_status === "used" ? (
                        <span className="block text-xs text-fg-muted">
                          {fm(rsm.eoqUsed, { eoq: row.eoq ?? "" })}
                        </span>
                      ) : null}
                    </td>
                    <td className={`${cell} text-end`}>
                      {row.covered ? (
                        <span className="text-xs text-fg-muted">{fm(rsm.covered)}</span>
                      ) : (
                        <div className="flex flex-col items-end gap-1">
                          <Input
                            numeric
                            inputMode="decimal"
                            className="w-24"
                            aria-label={fm(rsm.qtyLabel, names)}
                            value={choice.qty}
                            onChange={(e) => set(row.rule, { qty: e.target.value })}
                          />
                          {row.moq && row.base_qty !== row.qty ? (
                            <span className="text-xs text-fg-muted">
                              {fm(rsm.moq, { base: row.base_qty, qty: row.qty, moq: row.moq })}
                            </span>
                          ) : null}
                        </div>
                      )}
                    </td>
                    <td className={`${cell} text-end`}>{row.unit_cost ?? ""}</td>
                    {group.supplier ? null : (
                      <td className={cell}>
                        <Select
                          aria-label={fm(rsm.chooseSupplier)}
                          placeholder={fm(rsm.chooseSupplier)}
                          value={choice.supplier || undefined}
                          onValueChange={(value) =>
                            set(row.rule, { supplier: value, selected: Number(choice.qty) > 0 })
                          }
                          options={supplierOptions}
                        />
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      ))}
      <Drawer
        open={created !== null}
        onOpenChange={(open) => {
          if (!open) setCreated(null);
        }}
        title={fm(rsm.reviewTitle, { count: created?.length ?? 0 })}
        closeLabel={fm(rsm.close)}
        footer={
          submitted ? (
            <p role="status" className="text-sm text-fg-success">
              {fm(rsm.submitted)}
            </p>
          ) : (
            <Button variant="primary" disabled={busy} onClick={() => void submitAll()}>
              {fm(rsm.submitAll)}
            </Button>
          )
        }
      >
        <ul className="flex flex-col gap-2" data-review-drawer="">
          {created?.map((order) => (
            <li key={order.id} className="flex items-center justify-between gap-2 text-sm">
              <span>
                {fm(rsm.reviewRow, {
                  supplier: order.supplier.name,
                  lines: order.lines,
                  total: order.total,
                })}
              </span>
              <Link href={order.url} className="font-semibold underline underline-offset-2">
                {fm(rsm.open)}
              </Link>
            </li>
          ))}
        </ul>
      </Drawer>
    </div>
  );
}
