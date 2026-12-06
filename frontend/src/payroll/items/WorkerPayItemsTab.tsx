"use client";

/**
 * The employee profile's Benefits & pay items tab (N-03-T14, wireframe n03-492): the worker's
 * effective-dated pay items — item, category, amount or rate, frequency, from / to, treatment
 * chips and status (current, scheduled, ended: words, never colour alone) — and "Add pay item"
 * (`A`): the type (its calculation decides the fields: amount, hours × rate, percentage), the
 * frequency and the dates. For the automobile benefit the calculator modal fills the amount per
 * pay and keeps its inputs on the pay item. The server's refusals (overlap, missing amount…) are
 * shown next to their field.
 */
import { Button, Dialog } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { AutomobileCalculator, type CalculatorInputs } from "./AutomobileCalculator";
import { fieldErrors, itemsApi, type ItemType, type PayItem } from "./itemsApi";
import { im } from "./messages";
import { TreatmentChips } from "./PayItemTypesGrid";
import { pm } from "./tabMessages";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

interface Draft {
  item_type: string;
  amount: string;
  quantity: string;
  rate: string;
  frequency: string;
  effective_from: string;
  effective_to: string;
  inputs: Record<string, unknown>;
}

function today(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

const emptyDraft = (): Draft => ({
  item_type: "",
  amount: "",
  quantity: "",
  rate: "",
  frequency: "every_pay",
  effective_from: today(),
  effective_to: "",
  inputs: {},
});

interface Props {
  org: string;
  worker: { id: string; display_name?: string };
  /** May the person change pay items (`payroll.pay_items.manage`)? */
  canEdit?: boolean;
}

export function WorkerPayItemsTab({ org, worker, canEdit = true }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [items, setItems] = useState<PayItem[] | null>(null);
  const [types, setTypes] = useState<ItemType[]>([]);
  const [failed, setFailed] = useState(false);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState<Draft>(emptyDraft());
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [calculator, setCalculator] = useState(false);

  useEffect(() => {
    let live = true;
    void Promise.all([itemsApi.payItems(org, worker.id), itemsApi.types(org)]).then(
      ([listed, typed]) => {
        if (!live) return;
        if (listed.status !== 200) {
          setFailed(true);
          return;
        }
        setItems(listed.body.results);
        if (typed.status === 200) setTypes(typed.body.results.filter((t) => t.active));
      },
    );
    return () => {
      live = false;
    };
  }, [org, worker.id]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName)) return;
      if ((event.key === "a" || event.key === "A") && canEdit && !adding && !event.altKey) {
        event.preventDefault();
        setDraft(emptyDraft());
        setErrors({});
        setAdding(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canEdit, adding]);

  const money = (value: string) =>
    new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" }).format(Number(value));
  const number = (value: string) => new Intl.NumberFormat(locale).format(Number(value));
  const day = (value: string) =>
    new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "UTC" }).format(
      new Date(`${value}T00:00:00Z`),
    );
  const chosen = types.find((t) => t.id === draft.item_type);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setDraft((d) => ({ ...d, [key]: value }));

  const amountText = (row: PayItem): string => {
    const method = row.item_type.calc_method;
    if (method === "hours" && row.quantity) {
      return row.rate
        ? fm(pm.hoursRate, { hours: number(row.quantity), rate: money(row.rate) })
        : fm(pm.hoursOnly, { hours: number(row.quantity) });
    }
    if (method === "percent" && row.rate) {
      return fm(pm.percentOf, { rate: number(row.rate), base: fm(im.baseGross) });
    }
    if (row.amount) return fm(pm.perPay, { amount: money(row.amount) });
    return fm(pm.formulaInputs);
  };

  const save = async () => {
    setBusy(true);
    const body: Record<string, unknown> = {
      item_type: draft.item_type || undefined,
      frequency: draft.frequency,
      effective_from: draft.effective_from || undefined,
      effective_to: draft.effective_to || null,
      inputs: draft.inputs,
    };
    if (draft.amount) body.amount = draft.amount;
    if (draft.quantity) body.quantity = draft.quantity;
    if (draft.rate) body.rate = draft.rate;
    const answer = await itemsApi.createPayItem(org, worker.id, body);
    setBusy(false);
    if (answer.status === 201) {
      const saved = answer.body as PayItem;
      setItems((list) => [...(list ?? []), saved]);
      setStatus(fm(pm.saved, { name: saved.item_type.name }));
      setAdding(false);
      return;
    }
    setErrors(fieldErrors(answer.body));
  };

  const field = (key: "amount" | "quantity" | "rate", label: string) => (
    <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-${key}`}>
      {label}
      <input
        id={`${ids}-${key}`}
        inputMode="decimal"
        className={FIELD}
        value={draft[key]}
        aria-invalid={errors[key] ? true : undefined}
        aria-describedby={errors[key] ? `${ids}-${key}-error` : undefined}
        onChange={(event) => set(key, event.target.value)}
      />
      {errors[key] && (
        <span id={`${ids}-${key}-error`} className="text-xs text-fg-danger">
          {errors[key]}
        </span>
      )}
    </label>
  );

  if (failed) {
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {fm(pm.unavailable)}
      </p>
    );
  }
  if (!items) {
    return (
      <p role="status" className="text-sm text-fg-muted">
        {fm(pm.loading)}
      </p>
    );
  }

  const errorList = Object.entries(errors);
  return (
    <section className="flex flex-col gap-3" data-pay-items-tab="">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-fg">{fm(pm.title)}</h2>
          <p className="text-sm text-fg-muted">{fm(pm.intro)}</p>
        </div>
        {canEdit && (
          <Button
            variant="primary"
            aria-keyshortcuts="A"
            onClick={() => {
              setDraft(emptyDraft());
              setErrors({});
              setAdding(true);
            }}
          >
            {fm(pm.add)}
          </Button>
        )}
      </div>
      {status && (
        <p role="status" className="text-sm text-fg">
          {status}
        </p>
      )}
      {items.length === 0 ? (
        <p className="rounded-md border border-dashed border-border p-4 text-sm text-fg-muted">
          {fm(pm.empty)}
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-fg-muted">
                <th scope="col" className="p-2">
                  {fm(pm.colItem)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colCategory)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colAmount)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colFrequency)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colFrom)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colTo)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colTreatment)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colStatus)}
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((row) => (
                <tr
                  key={row.id}
                  className="border-b border-border"
                  data-pay-item={row.item_type.code}
                >
                  <td className="p-2 font-semibold text-fg">{row.item_type.name}</td>
                  <td className="p-2">{fm(im.category, { category: row.item_type.category })}</td>
                  <td className="p-2 tabular-nums">{amountText(row)}</td>
                  <td className="p-2">{fm(pm.frequency, { frequency: row.frequency })}</td>
                  <td className="p-2">{day(row.effective_from)}</td>
                  <td className="p-2">{row.effective_to ? day(row.effective_to) : fm(pm.noEnd)}</td>
                  <td className="p-2">
                    <TreatmentChips type={row.item_type} />
                  </td>
                  <td className="p-2">
                    <span className="rounded-full border border-border px-2 py-0.5 text-xs font-semibold text-fg">
                      {fm(pm.status, { status: row.status })}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Dialog
        open={adding}
        onOpenChange={(next) => !busy && !next && setAdding(false)}
        title={fm(pm.addTitle)}
        closeLabel={fm(pm.close)}
        footer={
          <>
            <Button onClick={() => setAdding(false)} disabled={busy}>
              {fm(pm.cancel)}
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void save()}>
              {busy ? fm(pm.saving) : fm(pm.save)}
            </Button>
          </>
        }
      >
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          {errorList.length > 0 && (
            <div role="alert" className="rounded-md border border-fg-danger p-3">
              <p className="text-sm font-semibold text-fg-danger">{fm(pm.fixFirst)}</p>
              <ul className="list-disc pl-5 text-sm text-fg-danger">
                {errorList.map(([key, message]) => (
                  <li key={key}>{message}</li>
                ))}
              </ul>
            </div>
          )}
          <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-type`}>
            {fm(pm.itemType)}
            <select
              id={`${ids}-type`}
              className={FIELD}
              value={draft.item_type}
              onChange={(event) =>
                setDraft({
                  ...emptyDraft(),
                  item_type: event.target.value,
                  effective_from: draft.effective_from,
                })
              }
            >
              <option value="">{fm(pm.chooseType)}</option>
              {types.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.display_name}
                </option>
              ))}
            </select>
          </label>
          {chosen && (
            <p className="text-xs text-fg-muted">
              {fm(pm.calculation, {
                method: chosen.calc_method,
                multiplier: String(Number(chosen.multiplier)),
                base: chosen.percent_base,
              })}
            </p>
          )}
          <div className="grid gap-3 md:grid-cols-2">
            {chosen?.calc_method === "hours" && (
              <>
                {field("quantity", fm(pm.hours))}
                {field("rate", fm(pm.rate))}
              </>
            )}
            {chosen?.calc_method === "percent" && field("rate", fm(pm.percent))}
            {chosen &&
              ["fixed", "formula"].includes(chosen.calc_method) &&
              field("amount", fm(pm.amount))}
            <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-frequency`}>
              {fm(pm.frequencyField)}
              <select
                id={`${ids}-frequency`}
                className={FIELD}
                value={draft.frequency}
                onChange={(event) => set("frequency", event.target.value)}
              >
                {(["every_pay", "monthly", "once"] as const).map((value) => (
                  <option key={value} value={value}>
                    {fm(pm.frequency, { frequency: value })}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-from`}>
              {fm(pm.from)}
              <input
                id={`${ids}-from`}
                type="date"
                className={FIELD}
                value={draft.effective_from}
                onChange={(event) => set("effective_from", event.target.value)}
              />
              {errors.effective_from && (
                <span className="text-xs text-fg-danger">{errors.effective_from}</span>
              )}
            </label>
            <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-to`}>
              {fm(pm.to)}
              <input
                id={`${ids}-to`}
                type="date"
                className={FIELD}
                value={draft.effective_to}
                onChange={(event) => set("effective_to", event.target.value)}
              />
            </label>
          </div>
          {chosen?.formula === "automobile" && (
            <Button type="button" onClick={() => setCalculator(true)}>
              {fm(pm.openCalculator)}
            </Button>
          )}
        </form>
      </Dialog>
      {calculator && (
        <AutomobileCalculator
          org={org}
          open
          onOpenChange={(next) => !next && setCalculator(false)}
          initial={draft.inputs as Partial<CalculatorInputs>}
          payDate={draft.effective_from || today()}
          onUse={(amount, inputs) =>
            setDraft((d) => ({
              ...d,
              amount,
              inputs: inputs as unknown as Record<string, unknown>,
            }))
          }
        />
      )}
    </section>
  );
}
