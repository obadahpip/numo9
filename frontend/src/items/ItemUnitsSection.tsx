"use client";

/**
 * The item editor's "Units" section (H-02-T12): the base unit stock is held in (required for
 * tracked stock, locked with the reason once the item has movements or lines in it — H-02-T09),
 * the purchase and sales units the grids start with, the quantity precision; this item's
 * conversions with the global ones that apply (add and remove inline: 1 *from* = factor *to*,
 * for this item or all items); and the live tester — "2 box = 24 ea" with the path, updated
 * while typing. The tester reads the quantity as the grid does (codes, aliases) and asks the
 * server's converter (`units/convert`), so it shows exactly what lines will store.
 */
import { Button, Input, parseQuantity, type PickerUnit } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { unitsApi, type Conversion, type ConvertResult, type UnitRow } from "./api";
import { refusalText } from "./PriceListsScreen";
import { um } from "./unitMessages";

export interface ItemUnitValues {
  base_unit: string | null;
  purchase_unit: string | null;
  sales_unit: string | null;
  quantity_precision: string;
}

export interface ItemUnitsSectionProps {
  org: string;
  /** The saved item's id; null for a new item (its conversions come after the first save). */
  itemId: string | null;
  values: ItemUnitValues;
  onChange: <K extends keyof ItemUnitValues>(key: K, value: ItemUnitValues[K]) => void;
  /** Why the base unit is locked (from the item), else null. */
  locked: string | null;
  errors?: Partial<Record<keyof ItemUnitValues, string>>;
  /** Debounce of the live tester, ms (tests pass 0). */
  delay?: number;
}

export function pickerUnit(row: UnitRow): PickerUnit {
  return {
    id: row.id,
    code: row.code,
    name: row.name,
    dimension: row.dimension,
    aliases: row.aliases,
  };
}

type Tested =
  | { state: "idle" }
  | { state: "ok"; result: ConvertResult }
  | { state: "refused"; message: string };

export function ItemUnitsSection({
  org,
  itemId,
  values,
  onChange,
  locked,
  errors = {},
  delay = 250,
}: ItemUnitsSectionProps) {
  const fm = useFormatMessage();
  const ids = useId();
  const [units, setUnits] = useState<UnitRow[]>([]);
  const [conversions, setConversions] = useState<Conversion[]>([]);
  const [draft, setDraft] = useState({ from: "", factor: "", to: "", global: false });
  const [problem, setProblem] = useState("");
  const [probe, setProbe] = useState("");
  const [tested, setTested] = useState<Tested>({ state: "idle" });

  useEffect(() => {
    void unitsApi
      .list(org)
      .then((r) => setUnits(r.status === 200 ? r.body.results : []))
      .catch(() => setUnits([]));
  }, [org]);

  const loadConversions = useCallback(() => {
    void unitsApi
      .conversions(org, itemId ?? undefined)
      .then((r) => setConversions(r.status === 200 ? r.body.results : []))
      .catch(() => setConversions([]));
  }, [org, itemId]);
  useEffect(loadConversions, [loadConversions]);

  const pickers = useMemo(() => units.map(pickerUnit), [units]);
  const each = units.find((u) => u.code === "ea");
  const base = units.find((u) => u.id === values.base_unit) ?? (values.base_unit ? null : each);

  // The live tester: parse as the grid does, then ask the server's converter.
  useEffect(() => {
    const text = probe.trim();
    if (!text) {
      setTested({ state: "idle" });
      return;
    }
    const parsed = parseQuantity(text, pickers);
    if (!parsed.ok) {
      setTested({
        state: "refused",
        message:
          parsed.error === "unknown_unit"
            ? fm(um.unknownUnit, { unit: parsed.typed })
            : fm(um.badQuantity),
      });
      return;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      void unitsApi
        .convert(org, {
          qty: text,
          item: itemId ?? undefined,
          from: parsed.unit ? undefined : base?.code,
          to: base?.code,
        })
        .then((r) => {
          if (cancelled) return;
          if (r.status === 200 && r.body.text !== undefined)
            setTested({ state: "ok", result: r.body });
          else
            setTested({
              state: "refused",
              message: r.body?.detail || refusalText(r.body) || fm(um.badQuantity),
            });
        })
        .catch(() => undefined);
    }, delay);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [probe, pickers, org, itemId, base?.code, delay, fm]);

  const addConversion = async () => {
    if (!draft.from || !draft.to || !draft.factor.trim()) return;
    const r = await unitsApi.addConversion(org, {
      item: draft.global ? null : itemId,
      from_unit: draft.from,
      to_unit: draft.to,
      factor: draft.factor.trim(),
    });
    if (r.status === 201) {
      setDraft({ from: "", factor: "", to: "", global: false });
      setProblem("");
      loadConversions();
    } else setProblem(refusalText(r.body) || fm(um.failedPlain));
  };

  const removeConversion = async (conversion: Conversion) => {
    const r = await unitsApi.removeConversion(org, conversion.id);
    if (r.status === 204 || r.status === 200) loadConversions();
    else setProblem(refusalText(r.body) || fm(um.failedPlain));
  };

  const fid = (name: string) => `${ids}-${name}`;
  const select = "min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg";
  const label = "text-sm font-semibold text-fg";
  const option = (u: UnitRow) => (
    <option key={u.id} value={u.id}>
      {fm(um.unitOption, { code: u.code, name: u.name })}
    </option>
  );

  return (
    <div className="flex flex-col gap-5 md:col-span-2" data-item-units="">
      <div className="grid gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-1">
          <label htmlFor={fid("base")} className={label}>
            {fm(um.baseUnit)}
          </label>
          <select
            id={fid("base")}
            className={select}
            value={values.base_unit ?? each?.id ?? ""}
            disabled={Boolean(locked)}
            aria-describedby={locked ? fid("locked") : undefined}
            aria-invalid={errors.base_unit ? true : undefined}
            onChange={(e) => onChange("base_unit", e.target.value || null)}
          >
            {units.map(option)}
          </select>
          {locked ? (
            <p id={fid("locked")} className="text-xs text-fg-muted" data-base-locked="">
              {fm(um.locked, { reason: locked })}
            </p>
          ) : null}
          {errors.base_unit ? (
            <p className="text-sm text-fg-danger" role="alert">
              {errors.base_unit}
            </p>
          ) : null}
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={fid("precision")} className={label}>
            {fm(um.precision)}
          </label>
          <select
            id={fid("precision")}
            className={select}
            value={values.quantity_precision}
            onChange={(e) => onChange("quantity_precision", e.target.value)}
          >
            {[0, 1, 2, 3, 4, 5, 6].map((count) => (
              <option key={count} value={String(count)}>
                {fm(um.precisionOption, { count })}
              </option>
            ))}
          </select>
        </div>
        {(["purchase_unit", "sales_unit"] as const).map((key) => (
          <div key={key} className="flex flex-col gap-1">
            <label htmlFor={fid(key)} className={label}>
              {fm(key === "purchase_unit" ? um.purchaseUnit : um.salesUnit)}
            </label>
            <select
              id={fid(key)}
              className={select}
              value={values[key] ?? ""}
              aria-invalid={errors[key] ? true : undefined}
              onChange={(e) => onChange(key, e.target.value || null)}
            >
              <option value="">{fm(um.sameAsBase)}</option>
              {units.map(option)}
            </select>
            {errors[key] ? (
              <p className="text-sm text-fg-danger" role="alert">
                {errors[key]}
              </p>
            ) : null}
          </div>
        ))}
      </div>

      <section aria-labelledby={fid("conversions")} className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <h3 id={fid("conversions")} className="text-sm font-semibold text-fg">
            {fm(um.conversionsTitle)}
          </h3>
          <Link href={`/o/${org}/inventory/units`} className="text-sm text-fg-link underline">
            {fm(um.catalogueLink)}
          </Link>
        </div>
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" data-conversions="">
            <thead>
              <tr className="border-b border-border text-fg-muted">
                <th scope="col" className="py-2 text-start">
                  {fm(um.conversions)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(um.scope)}
                </th>
                <th scope="col" className="py-2 text-end">
                  <span className="sr-only">{fm(um.actions)}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {conversions.length === 0 ? (
                <tr>
                  <td colSpan={3} className="py-2 text-fg-muted">
                    {fm(um.noConversions)}
                  </td>
                </tr>
              ) : (
                conversions.map((c) => (
                  <tr key={c.id} className="border-b border-border">
                    <td className="py-2 tabular-nums" translate="no">
                      {c.label}
                    </td>
                    <td className="py-2">
                      {c.scope === "item" ? fm(um.scopeItem) : fm(um.scopeGlobal)}
                    </td>
                    <td className="py-2 text-end">
                      {c.scope === "item" ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={fm(um.removeConversion, { conversion: c.label })}
                          onClick={() => void removeConversion(c)}
                        >
                          {fm(um.remove)}
                        </Button>
                      ) : null}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {itemId ? (
          <div className="grid items-end gap-2 md:grid-cols-5" data-add-conversion="">
            <div className="flex flex-col gap-1">
              <label htmlFor={fid("from")} className={label}>
                {fm(um.from)}
              </label>
              <select
                id={fid("from")}
                className={select}
                value={draft.from}
                onChange={(e) => setDraft({ ...draft, from: e.target.value })}
              >
                <option value="">{fm(um.chooseUnit)}</option>
                {units.map(option)}
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor={fid("factor")} className={label}>
                {fm(um.factor)}
              </label>
              <Input
                id={fid("factor")}
                inputMode="decimal"
                value={draft.factor}
                aria-describedby={fid("factor-hint")}
                onChange={(e) => setDraft({ ...draft, factor: e.target.value })}
              />
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor={fid("to")} className={label}>
                {fm(um.to)}
              </label>
              <select
                id={fid("to")}
                className={select}
                value={draft.to}
                onChange={(e) => setDraft({ ...draft, to: e.target.value })}
              >
                <option value="">{fm(um.chooseUnit)}</option>
                {units.map(option)}
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor={fid("scope")} className={label}>
                {fm(um.scope)}
              </label>
              <select
                id={fid("scope")}
                className={select}
                value={draft.global ? "global" : "item"}
                onChange={(e) => setDraft({ ...draft, global: e.target.value === "global" })}
              >
                <option value="item">{fm(um.scopeItem)}</option>
                <option value="global">{fm(um.scopeGlobal)}</option>
              </select>
            </div>
            <Button type="button" onClick={() => void addConversion()}>
              {fm(um.addConversion)}
            </Button>
            <p id={fid("factor-hint")} className="text-xs text-fg-muted md:col-span-5">
              {fm(um.factorHint)}
            </p>
          </div>
        ) : (
          <p className="text-sm text-fg-muted">{fm(um.saveFirst)}</p>
        )}
        {problem ? (
          <p role="alert" className="text-sm text-fg-danger">
            {problem}
          </p>
        ) : null}
      </section>

      <section
        aria-labelledby={fid("tester")}
        className="flex flex-col gap-2 rounded-md bg-surface-muted p-3"
      >
        <h3 id={fid("tester")} className="text-sm font-semibold text-fg">
          {fm(um.tester)}
        </h3>
        <label htmlFor={fid("probe")} className="sr-only">
          {fm(um.testerInput)}
        </label>
        <Input
          id={fid("probe")}
          value={probe}
          placeholder={fm(um.testerPlaceholder)}
          autoComplete="off"
          aria-describedby={`${fid("probe-hint")} ${fid("probe-result")}`}
          onChange={(e) => setProbe(e.target.value)}
          className="max-w-48"
        />
        <p id={fid("probe-hint")} className="text-xs text-fg-muted">
          {fm(um.testerHint)}
        </p>
        <div id={fid("probe-result")} aria-live="polite" data-tester-result="">
          {tested.state === "ok" ? (
            <p className="text-sm text-fg">
              <span className="text-base font-semibold tabular-nums" translate="no">
                {fm(um.testerResult, {
                  quantity: tested.result.quantity,
                  from: tested.result.from.code,
                  result: tested.result.result,
                  to: tested.result.to.code,
                })}
              </span>
              {tested.result.path.length > 2 ? (
                <span className="ms-2 text-fg-muted">
                  {fm(um.testerPath, { path: tested.result.path.join(" → ") })}
                </span>
              ) : null}
            </p>
          ) : tested.state === "refused" ? (
            <p className="text-sm text-fg-danger">{tested.message}</p>
          ) : null}
        </div>
      </section>
    </div>
  );
}
