"use client";

/**
 * EOQ parameters grid (H-11-T12), `/o/:org/inventory/eoq`: one row per tracked item for every
 * location (plus any location rows) with the EOQ inputs — annual demand D (a "Derived" badge when
 * it came from history), σ of daily demand, ordering cost S, holding cost H as an amount or a % of
 * unit cost, service level, typed safety stock, lead time (placeholder: the preferred supplier's,
 * else the organisation default). Bulk edit: changed cells are kept until "Save changes", which
 * sends every changed row at once (all or nothing); client checks (numbers, ≥ 0, H > 0, service
 * level 50–99.99, lead time ≤ 730) and the server's refusals show under the cell they name.
 * Select rows → "Derive from history" (D and σ from H-10 sales velocity × 365).
 */
import { Badge, Button, Checkbox, EmptyState, ErrorState, Input, Select } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { eoqApi, type EoqGrid, type EoqParamsRow, type EoqValues, type RowInput } from "./eoqApi";
import { eqm } from "./eoqMessages";
import { rm } from "./reorderMessages";

const PAGE = 50;
type Field = keyof EoqValues;
type Edits = Record<string, Partial<EoqValues>>;

export const rowKey = (row: Pick<EoqParamsRow, "item" | "location">): string =>
  `${row.item.id}:${row.location?.id ?? "*"}`;

const NUMBER = /^\d+(\.\d+)?$/;

/** The client-side refusal of one value (message key), or null. */
export function checkValue(field: Field, value: unknown): keyof typeof eqm | null {
  if (value === null || value === undefined || value === "") return null;
  if (field === "holding_mode") return null;
  const text = String(value).trim();
  if (text.startsWith("-")) return "errNegative";
  if (!NUMBER.test(text)) return field === "lead_time_days" ? "errLead" : "errNumber";
  const n = Number(text);
  if (field === "holding_cost" && n <= 0) return "errHolding";
  if (field === "service_level" && (n < 50 || n > 99.99)) return "errService";
  if (field === "lead_time_days" && (!Number.isInteger(n) || n > 730)) return "errLead";
  return null;
}

/** The bulk request: one row per changed item × location (blank cells → null). */
export function rowsToSave(rows: EoqParamsRow[], edits: Edits): RowInput[] {
  return rows
    .filter((row) => edits[rowKey(row)] && Object.keys(edits[rowKey(row)]!).length)
    .map((row) => {
      const change = edits[rowKey(row)]!;
      const out: RowInput = { item: row.item.id, location: row.location?.id ?? null };
      for (const [field, value] of Object.entries(change) as [Field, unknown][]) {
        if (field === "lead_time_days")
          out.lead_time_days = value === "" || value === null ? null : Number(value);
        else if (field === "holding_mode") out.holding_mode = value as EoqValues["holding_mode"];
        else (out as unknown as Record<string, unknown>)[field] = value === "" ? null : value;
      }
      return out;
    });
}

const COLUMNS: { field: Field; label: keyof typeof eqm }[] = [
  { field: "annual_demand", label: "colDemand" },
  { field: "demand_sigma", label: "colSigma" },
  { field: "ordering_cost", label: "colOrdering" },
  { field: "holding_mode", label: "colHoldingMode" },
  { field: "holding_cost", label: "colHolding" },
  { field: "service_level", label: "colService" },
  { field: "safety_stock", label: "colSafety" },
  { field: "lead_time_days", label: "colLead" },
];

export function EoqParametersGrid({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const [grid, setGrid] = useState<EoqGrid | null>(null);
  const [failed, setFailed] = useState(false);
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [edits, setEdits] = useState<Edits>({});
  const [errors, setErrors] = useState<Record<string, Record<string, string>>>({});
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [notice, setNotice] = useState("");
  const [alert, setAlert] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setFailed(false);
    const result = await eoqApi.grid(org, { q: q || undefined, limit: PAGE, offset });
    if (result.status !== 200) {
      setFailed(true);
      return;
    }
    setGrid(result.body);
  }, [org, q, offset]);

  useEffect(() => {
    void load();
  }, [load]);

  const merge = (fresh: EoqParamsRow[]) =>
    setGrid((g) => {
      if (!g) return g;
      const items = new Set(fresh.map((r) => r.item.id));
      const kept = g.results.filter((r) => !items.has(r.item.id));
      const order = g.results.map((r) => r.item.id);
      const all = [...kept, ...fresh].sort(
        (a, b) =>
          order.indexOf(a.item.id) - order.indexOf(b.item.id) ||
          (a.location?.code ?? "").localeCompare(b.location?.code ?? ""),
      );
      return { ...g, results: all };
    });

  const value = (row: EoqParamsRow, field: Field): string => {
    const change = edits[rowKey(row)];
    const raw = change && field in change ? change[field] : row[field];
    return raw === null || raw === undefined ? "" : String(raw);
  };

  const edit = (row: EoqParamsRow, field: Field, next: string) => {
    const key = rowKey(row);
    setEdits((all) => ({ ...all, [key]: { ...all[key], [field]: next } }));
    const problem = checkValue(field, next);
    setErrors((all) => {
      const mine = { ...all[key] };
      if (problem) mine[field] = fm(eqm[problem]);
      else delete mine[field];
      return { ...all, [key]: mine };
    });
  };

  const rows = grid?.results ?? [];
  const changed = rowsToSave(rows, edits);
  const hasErrors = Object.values(errors).some((e) => Object.keys(e).length);

  const save = async () => {
    if (!changed.length || hasErrors) return;
    setBusy(true);
    setNotice("");
    setAlert("");
    const result = await eoqApi.save(org, changed);
    setBusy(false);
    if (result.status === 200) {
      merge(result.body.results);
      setEdits({});
      setErrors({});
      setNotice(fm(eqm.saved, { count: changed.length }));
      return;
    }
    const found: Record<string, Record<string, string>> = {};
    for (const e of result.body.errors ?? []) {
      const sent = changed[e.row];
      if (!sent) continue;
      const key = `${sent.item}:${sent.location ?? "*"}`;
      found[key] = { ...found[key], [e.field]: e.detail };
    }
    setErrors(found);
    setAlert(fm(eqm.fixErrors));
  };

  const derive = async () => {
    if (!selected.size) return;
    setBusy(true);
    setNotice("");
    const result = await eoqApi.derive(org, [...selected]);
    setBusy(false);
    if (result.status === 200) {
      merge(result.body.results);
      setSelected(new Set());
      setNotice(fm(eqm.derived, { count: result.body.count }));
    } else setAlert(result.body.detail ?? fm(eqm.fixErrors));
  };

  const settings = grid?.settings;
  const itemIds = [...new Set(rows.map((r) => r.item.id))];
  const cell = "px-1 py-1 align-top";
  return (
    <div className="flex flex-col gap-4" data-eoq-grid="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(eqm.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(eqm.intro)}</p>
      {settings ? (
        <p className="text-xs text-fg-muted" data-eoq-defaults="">
          {fm(eqm.defaults, {
            lead: settings.default_lead_time_days,
            service: settings.default_service_level,
            holding: settings.default_holding_pct,
            ordering: settings.default_ordering_cost ?? fm(eqm.noDefault),
          })}
        </p>
      ) : null}
      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface-subtle p-3">
        <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
          {fm(eqm.search)}
          <Input
            type="search"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
          />
        </label>
        <div className="flex flex-col gap-1">
          <Button
            variant="secondary"
            disabled={!selected.size || busy}
            onClick={() => void derive()}
          >
            {fm(eqm.derive, { count: selected.size })}
          </Button>
          <span className="text-xs text-fg-muted">
            {fm(eqm.deriveHelp, { days: settings?.derive_window ?? 365 })}
          </span>
        </div>
        <Button
          variant="primary"
          className="ms-auto"
          disabled={!changed.length || hasErrors || busy}
          onClick={() => void save()}
        >
          {fm(eqm.save, { count: changed.length })}
        </Button>
      </div>
      {notice ? (
        <p role="status" className="text-sm text-fg-success">
          {notice}
        </p>
      ) : null}
      {alert ? (
        <p role="alert" className="text-sm text-fg-danger">
          {alert}
        </p>
      ) : null}
      {failed ? (
        <ErrorState
          title={fm(eqm.loadFailed)}
          retryLabel={fm(eqm.retry)}
          onRetry={() => void load()}
          headingLevel={2}
        />
      ) : null}
      {grid && !rows.length ? <EmptyState title={fm(eqm.empty)} headingLevel={2} /> : null}
      {rows.length ? (
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full min-w-[72rem] text-sm">
            <thead>
              <tr className="border-b border-border text-xs text-fg-muted">
                <th className={cell}>
                  <Checkbox
                    aria-label={fm(eqm.selectAll)}
                    checked={itemIds.length > 0 && itemIds.every((id) => selected.has(id))}
                    onCheckedChange={(v) => setSelected(v === true ? new Set(itemIds) : new Set())}
                  />
                </th>
                <th className={`${cell} text-start`}>{fm(eqm.colItem)}</th>
                <th className={`${cell} text-start`}>{fm(eqm.colLocation)}</th>
                {COLUMNS.map((c) => (
                  <th key={c.field} className={`${cell} text-start`}>
                    {fm(eqm[c.label])}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const key = rowKey(row);
                const item = fm(rm.codeName, { code: row.item.code, name: row.item.name });
                const where = row.location?.name ?? fm(eqm.allLocations);
                const mine = errors[key] ?? {};
                return (
                  <tr key={key} className="border-b border-border" data-eoq-row={key}>
                    <td className={cell}>
                      {row.location ? null : (
                        <Checkbox
                          aria-label={fm(eqm.select, { item })}
                          checked={selected.has(row.item.id)}
                          onCheckedChange={(v) =>
                            setSelected((s) => {
                              const next = new Set(s);
                              if (v === true) next.add(row.item.id);
                              else next.delete(row.item.id);
                              return next;
                            })
                          }
                        />
                      )}
                    </td>
                    <td className={`${cell} font-semibold text-fg`}>{item}</td>
                    <td className={cell}>{where}</td>
                    {COLUMNS.map(({ field, label }) => {
                      const name = fm(eqm.cell, {
                        column: fm(eqm[label]),
                        item,
                        location: where,
                      });
                      const problem = mine[field];
                      return (
                        <td key={field} className={cell}>
                          {field === "holding_mode" ? (
                            <Select
                              aria-label={name}
                              value={value(row, field) || "percent"}
                              onValueChange={(v) => edit(row, field, v)}
                              options={[
                                { value: "percent", label: fm(eqm.modePercent) },
                                { value: "amount", label: fm(eqm.modeAmount) },
                              ]}
                            />
                          ) : (
                            <div className="flex flex-col gap-1">
                              <Input
                                numeric
                                inputMode="decimal"
                                className="w-28"
                                aria-label={name}
                                invalid={!!problem}
                                value={value(row, field)}
                                placeholder={
                                  field === "lead_time_days"
                                    ? row.supplier_lead_time !== null
                                      ? fm(eqm.leadSupplier, { days: row.supplier_lead_time })
                                      : fm(eqm.leadDefault, {
                                          days: settings?.default_lead_time_days ?? "",
                                        })
                                    : undefined
                                }
                                onChange={(e) => edit(row, field, e.target.value)}
                              />
                              {field === "annual_demand" &&
                              row.demand_source === "derived" &&
                              !(edits[key] && "annual_demand" in edits[key]!) ? (
                                <Badge tone="info">{fm(eqm.sourceDerived)}</Badge>
                              ) : null}
                              {problem ? (
                                <span className="text-xs text-fg-danger" data-cell-error={field}>
                                  {problem}
                                </span>
                              ) : null}
                            </div>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
      {grid && grid.count > PAGE ? (
        <div className="flex items-center gap-3">
          <Button
            variant="secondary"
            size="sm"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(offset - PAGE, 0))}
          >
            {fm(eqm.previous)}
          </Button>
          <span className="text-xs text-fg-muted">
            {fm(eqm.page, {
              from: offset + 1,
              to: Math.min(offset + PAGE, grid.count),
              count: grid.count,
            })}
          </span>
          <Button
            variant="secondary"
            size="sm"
            disabled={offset + PAGE >= grid.count}
            onClick={() => setOffset(offset + PAGE)}
          >
            {fm(eqm.next)}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
