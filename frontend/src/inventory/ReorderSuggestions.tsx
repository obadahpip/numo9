"use client";

/**
 * Reorder suggestions (H-07-T13, wireframe H-07.2, flow F2), `/o/:org/inventory/reorder`: the
 * suggestions grouped by preferred supplier — on hand, on order, reorder point, reorder qty / EOQ
 * (with the EOQ status), the suggested quantity (editable; MOQ rounding shown) and unit cost; rows
 * without a supplier pick one ("Choose supplier"). Filters: location; below the reorder point
 * (default) or every rule. Select rows (checkbox, or `Space` on a focused row) → "Create draft
 * POs" (or `p`): one draft PO per supplier; the review drawer lists them with links to the PO
 * editor and "Submit for approval". Empty state when every item is above its point.
 *
 * H-11-T13 (EOQ): the formula-version banner ("Using EOQ formula v2 — Profitex, approved …",
 * linked to the Formula Registry), safety stock and EOQ reorder point columns, the EOQ note per
 * row (used / withheld with the engine's reason), an ⓘ explainer (each formula with its version,
 * inputs with units, result, notes, the MOQ rounding), one-click "Create PO" per row (the draft
 * PO's editor opens) and "Create PO for <supplier>" per group (the review drawer).
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  Drawer,
  EmptyState,
  ErrorState,
  Input,
  Select,
} from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type KeyboardEvent } from "react";

import { contactsApi, type ContactSummary } from "@/contacts/api";
import { useFormatMessage } from "@/i18n";
import { purchaseOrdersApi } from "@/purchases/orders/api";

import { stockApi, type LocationRow } from "./api";
import { bannerParts } from "./eoqApi";
import { esm } from "./eoqMessages";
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

function openUrl(url: string): void {
  window.location.assign(url);
}

export function ReorderSuggestions({
  org,
  navigate = openUrl,
}: Readonly<{ org: string; navigate?: (url: string) => void }>) {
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
  const [explained, setExplained] = useState<SuggestionRow | null>(null);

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

  const create = async (chosen: PickInput[] = picks, open = false) => {
    if (!chosen.length || busy) return;
    setBusy(true);
    setError("");
    const result = await reorderApi.createOrders(org, chosen);
    setBusy(false);
    if (result.status === 201) {
      if (open && result.body.orders.length === 1) {
        navigate(result.body.orders[0]!.url); // one click: the draft PO opens
        return;
      }
      setCreated(result.body.orders);
      setSubmitted(false);
      void load();
    } else {
      setError(refusalText(result.body));
    }
  };

  /** The pick of one row as typed (quantity / supplier over the suggestion). */
  const pickOf = (row: SuggestionRow): PickInput => {
    const choice = choices[row.rule] ?? { selected: true, qty: row.qty, supplier: "" };
    return picksOf([row], { [row.rule]: { ...choice, selected: true } })[0]!;
  };
  const eoqRef = rows.find((r) => r.formula_versions?.["inventory.eoq"])?.formula_versions?.[
    "inventory.eoq"
  ];
  const banner = bannerParts(eoqRef);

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
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(rsm.title)}</h1>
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
      {banner ? (
        <p
          className="flex flex-wrap items-center gap-2 rounded-md border border-border bg-surface-info-subtle px-3 py-2 text-sm text-fg"
          data-eoq-banner=""
        >
          <span>
            {fm(esm.banner, {
              version: banner.version,
              owner: banner.isDefault ? fm(esm.bannerDefault) : banner.owner || "Numo9",
              date: banner.date || "none",
            })}
          </span>
          <Link
            href={`/o/${org}/settings/formulas`}
            className="font-semibold underline underline-offset-2"
          >
            {fm(esm.manageFormulas)}
          </Link>
        </p>
      ) : null}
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
          <div className="flex flex-wrap items-center gap-2 bg-surface-muted px-3 py-2">
            <h2 className="text-sm font-semibold text-fg">
              {fm(rsm.groupHeading, {
                supplier: group.supplier?.name ?? fm(rsm.noSupplier),
                count: group.rows.length,
                total: group.total,
              })}
            </h2>
            {group.supplier ? (
              <Button
                variant="secondary"
                size="sm"
                className="ms-auto"
                disabled={busy || !group.rows.some((r) => Number(r.qty) > 0)}
                onClick={() => void create(group.rows.filter((r) => Number(r.qty) > 0).map(pickOf))}
              >
                {fm(esm.createGroup, { supplier: group.supplier.name })}
              </Button>
            ) : null}
          </div>
          <div className="relative overflow-x-auto" data-table-scroll="">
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
                  <th className={`${cell} text-end`} title={fm(esm.colSafetyFull)}>
                    {fm(esm.colSafety)}
                  </th>
                  <th className={`${cell} text-end`} title={fm(esm.colRopFull)}>
                    {fm(esm.colRop)}
                  </th>
                  <th className={`${cell} text-end`}>{fm(rsm.suggested)}</th>
                  <th className={`${cell} text-end`}>{fm(rsm.unitCost)}</th>
                  {group.supplier ? null : (
                    <th className={`${cell} text-start`}>{fm(rsm.supplier)}</th>
                  )}
                  <th className={cell} />
                </tr>
              </thead>
              <tbody>
                {group.rows.map((row) => {
                  const choice = choices[row.rule] ?? {
                    selected: false,
                    qty: row.qty,
                    supplier: "",
                  };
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
                        ) : row.eoq_status === "withheld" ? (
                          <span className="block text-xs text-fg-warning" title={row.eoq_message}>
                            {fm(esm.withheld)}
                          </span>
                        ) : null}
                        {row.explanation ? (
                          <Button
                            variant="link"
                            size="sm"
                            aria-label={fm(esm.explain, { item: names.item })}
                            onClick={() => setExplained(row)}
                          >
                            {fm(esm.info)}
                          </Button>
                        ) : null}
                      </td>
                      <td className={`${cell} text-end`} data-safety-stock="">
                        {row.safety_stock ?? ""}
                      </td>
                      <td className={`${cell} text-end`} data-eoq-rop="">
                        {row.eoq_reorder_point ?? ""}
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
                      <td className={cell}>
                        <Button
                          variant="secondary"
                          size="sm"
                          aria-label={fm(esm.createOneLabel, { item: names.item })}
                          disabled={busy || noSupplier || row.covered || !Number(choice.qty)}
                          onClick={() => void create([pickOf(row)], true)}
                        >
                          {fm(esm.createOne)}
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      <Dialog
        open={explained !== null}
        onOpenChange={(open) => {
          if (!open) setExplained(null);
        }}
        title={
          explained
            ? fm(esm.explainTitle, {
                item: fm(rm.codeName, { code: explained.item.code, name: explained.item.name }),
              })
            : ""
        }
        closeLabel={fm(esm.close)}
        size="lg"
      >
        {explained?.explanation ? (
          <div className="flex flex-col gap-3 text-sm" data-eoq-explainer="">
            {explained.explanation.message ? (
              <p className="text-fg-warning">{explained.explanation.message}</p>
            ) : null}
            {explained.explanation.formulas.map((f) => (
              <section key={f.key} className="flex flex-col gap-1" aria-label={f.name}>
                <h3 className="font-semibold">
                  {fm(esm.formulaLine, {
                    name: f.name,
                    version: f.version,
                    owner: f.is_default ? fm(esm.bannerDefault) : (f.owner ?? "Numo9"),
                  })}
                </h3>
                <code className="rounded bg-surface-subtle px-2 py-1 font-mono">
                  {f.expression}
                </code>
                <ul>
                  {f.inputs.map((i) => (
                    <li key={i.name}>
                      {fm(esm.inputLine, {
                        name: i.name,
                        value: i.value,
                        unit: i.unit,
                        label: i.label,
                      })}
                    </li>
                  ))}
                </ul>
                <p className="font-semibold">
                  {fm(esm.resultLine, { value: f.result, unit: f.unit })}
                </p>
              </section>
            ))}
            {explained.explanation.qty ? (
              <p className="font-semibold">
                {fm(esm.suggestedLine, {
                  qty: explained.explanation.qty,
                  moq: explained.explanation.moq ?? "none",
                })}
              </p>
            ) : null}
            <ul className="text-xs text-fg-muted">
              {explained.explanation.notes.map((n) => (
                <li key={n.code}>{n.text}</li>
              ))}
            </ul>
          </div>
        ) : null}
      </Dialog>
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
