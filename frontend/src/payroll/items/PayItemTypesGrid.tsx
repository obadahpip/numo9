"use client";

/**
 * Pay item types grid (N-03-T13, wireframe n03-490): category tabs with counts, a search over
 * name, code and slip boxes (`/` focuses it), and one row per type — treatment flags as icon-free
 * word chips (never colour alone), calculation, T4 box / code, RL-1 box, GL account, system or
 * custom. "New type" (`N`) and each row open the editor; a system type keeps its treatment,
 * calculation and slip boxes (those fields are read-only and the server refuses them too). The
 * slip boxes are chosen with the box / code picker; "Not reported" is an explicit choice. The
 * server's refusals (N-03-T05 rules) are shown next to their field and in a "Fix before saving"
 * list.
 */
import { Button, Dialog } from "@numo9/ui";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { BoxCodePicker } from "./BoxCodePicker";
import {
  CATEGORIES,
  FLAGS,
  fieldErrors,
  itemsApi,
  reportingText,
  type Body,
  type BoxCode,
  type Category,
  type Flag,
  type ItemType,
} from "./itemsApi";
import { im } from "./messages";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const TAX_FLAGS: Flag[] = ["taxable_federal", "taxable_provincial", "taxable_quebec"];
const CHIP_FLAGS: Flag[] = [
  "taxable_federal",
  "taxable_quebec",
  "pensionable",
  "insurable",
  "qpip_insurable",
  "vacationable",
];

interface Draft {
  name: string;
  code: string;
  category: Category;
  calc_method: string;
  multiplier: string;
  percent_base: string;
  flags: Record<Flag, boolean>;
  t4_box: string;
  t4_code: string;
  rl1_box: string;
  not_reported: boolean;
  active: boolean;
}

function emptyDraft(): Draft {
  return {
    name: "",
    code: "",
    category: "earning",
    calc_method: "fixed",
    multiplier: "1",
    percent_base: "",
    flags: Object.fromEntries(FLAGS.map((f) => [f, false])) as Record<Flag, boolean>,
    t4_box: "",
    t4_code: "",
    rl1_box: "",
    not_reported: false,
    active: true,
  };
}

function draftOf(type: ItemType): Draft {
  return {
    name: type.name,
    code: type.code,
    category: type.category,
    calc_method: type.calc_method,
    multiplier: String(Number(type.multiplier)),
    percent_base: type.percent_base,
    flags: { ...type.flags },
    t4_box: type.t4_box,
    t4_code: type.t4_code,
    rl1_box: type.rl1_box,
    not_reported: type.not_reported,
    active: type.active,
  };
}

const isDeduction = (category: Category) =>
  category === "pre_tax_deduction" || category === "post_tax_deduction";

export function TreatmentChips({ type }: Readonly<{ type: Pick<ItemType, "category" | "flags"> }>) {
  const fm = useFormatMessage();
  const chip = (text: string, muted = false) => (
    <span
      key={text}
      className={`rounded-full border px-2 py-0.5 text-xs font-semibold ${
        muted ? "border-border text-fg-muted" : "border-transparent bg-tone-note text-tone-ink"
      }`}
    >
      {text}
    </span>
  );
  if (isDeduction(type.category)) {
    const reduced = TAX_FLAGS.filter((f) => type.flags[f]);
    if (!reduced.length) return <span className="text-xs text-fg-muted">{fm(im.notReported)}</span>;
    return (
      <span className="flex flex-wrap gap-1">
        {chip(fm(im.reduces, { flag: fm(im.flag, { flag: "taxable_federal" }) }), true)}
      </span>
    );
  }
  const on = CHIP_FLAGS.filter((f) => type.flags[f]);
  if (!on.length) return <span className="text-xs text-fg-muted">{fm(im.notReported)}</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {on.map((f) => chip(fm(im.flag, { flag: f })))}
      {type.flags.non_cash && chip(fm(im.flag, { flag: "non_cash" }), true)}
    </span>
  );
}

interface Props {
  org: string;
  /** May the person change types (`payroll.items.manage`)? */
  canManage?: boolean;
}

export function PayItemTypesGrid({ org, canManage = true }: Readonly<Props>) {
  const fm = useFormatMessage();
  const ids = useId();
  const searchRef = useRef<HTMLInputElement>(null);
  const [types, setTypes] = useState<ItemType[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [tab, setTab] = useState<Category | "all">("all");
  const [query, setQuery] = useState("");
  const [editing, setEditing] = useState<ItemType | "new" | null>(null);
  const [draft, setDraft] = useState<Draft>(emptyDraft());
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [picker, setPicker] = useState<"t4_box" | "t4_code" | "rl1_box" | null>(null);

  useEffect(() => {
    let live = true;
    setFailed(false);
    void itemsApi.types(org).then((r) => {
      if (!live) return;
      if (r.status !== 200) {
        setFailed(true);
        return;
      }
      setTypes(r.body.results);
    });
    return () => {
      live = false;
    };
  }, [org, attempt]);

  const open = useCallback((target: ItemType | "new") => {
    setEditing(target);
    setDraft(target === "new" ? emptyDraft() : draftOf(target));
    setErrors({});
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName)) return;
      if (event.key === "/") {
        event.preventDefault();
        searchRef.current?.focus();
      } else if ((event.key === "n" || event.key === "N") && canManage && !editing) {
        event.preventDefault();
        open("new");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canManage, editing, open]);

  const counts = useMemo(() => {
    const out: Record<string, number> = {};
    for (const t of types ?? []) out[t.category] = (out[t.category] ?? 0) + 1;
    return out;
  }, [types]);

  const shown = useMemo(() => {
    const text = query.trim().toLowerCase();
    return (types ?? []).filter(
      (t) =>
        (tab === "all" || t.category === tab) &&
        (!text ||
          t.display_name.toLowerCase().includes(text) ||
          t.code.includes(text) ||
          [t.t4_box, t.t4_code, t.rl1_box].some((b) => b.toLowerCase() === text)),
    );
  }, [types, tab, query]);

  const locked = (field: string) =>
    !canManage || (editing !== "new" && editing !== null && editing.locked.includes(field));
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setDraft((d) => ({ ...d, [key]: value }));

  const save = async () => {
    if (!editing) return;
    setBusy(true);
    const body: Body = {
      name: draft.name,
      active: draft.active,
    };
    const system = editing !== "new" && editing.is_system;
    if (!system) {
      Object.assign(body, {
        category: draft.category,
        calc_method: draft.calc_method,
        multiplier: draft.multiplier || "1",
        percent_base: draft.calc_method === "percent" ? draft.percent_base : "",
        flags: draft.flags,
        t4_box: draft.t4_box,
        t4_code: draft.t4_code,
        rl1_box: draft.rl1_box,
        not_reported: draft.not_reported,
      });
      if (editing === "new") body.code = draft.code;
    }
    const answer =
      editing === "new"
        ? await itemsApi.createType(org, body)
        : await itemsApi.updateType(org, editing.id, body);
    setBusy(false);
    if (answer.status === 200 || answer.status === 201) {
      const saved = answer.body as ItemType;
      setTypes((list) => {
        const rest = (list ?? []).filter((t) => t.id !== saved.id);
        return [...rest, saved].sort((a, b) => a.sort - b.sort || a.name.localeCompare(b.name));
      });
      setStatus(fm(im.saved, { name: saved.display_name }));
      setEditing(null);
      return;
    }
    setErrors(fieldErrors(answer.body));
  };

  const boxButton = (field: "t4_box" | "t4_code" | "rl1_box", label: string) => (
    <div className="flex flex-col gap-1">
      <span className="text-sm font-medium text-fg">{label}</span>
      <div className="flex gap-2">
        <Button
          type="button"
          disabled={locked(field) || draft.not_reported}
          onClick={() => setPicker(field)}
          aria-describedby={errors[field] ? `${ids}-${field}-error` : undefined}
        >
          {draft[field] || fm(im.choose)}
        </Button>
        {draft[field] && !locked(field) && (
          <Button type="button" variant="ghost" onClick={() => set(field, "")}>
            {fm(im.clear)}
          </Button>
        )}
      </div>
      {errors[field] && (
        <p id={`${ids}-${field}-error`} className="text-xs text-fg-danger">
          {errors[field]}
        </p>
      )}
    </div>
  );

  if (failed) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-fg-danger">{fm(im.unavailable)}</p>
        <Button onClick={() => setAttempt((n) => n + 1)}>{fm(im.retry)}</Button>
      </div>
    );
  }
  if (!types) {
    return (
      <p role="status" className="text-sm text-fg-muted">
        {fm(im.loading)}
      </p>
    );
  }

  const errorList = Object.entries(errors);
  return (
    <section className="flex flex-col gap-4" data-pay-item-types="">
      <header className="flex flex-col gap-1">
        <h1 className="page-title">{fm(im.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(im.intro)}</p>
      </header>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div role="tablist" aria-label={fm(im.categoriesLabel)} className="flex flex-wrap gap-2">
          {(["all", ...CATEGORIES] as const).map((key) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={`min-h-11 rounded-full border px-4 text-sm font-semibold ${
                tab === key
                  ? "border-tone-line bg-tone-note text-tone-ink"
                  : "border-border text-fg"
              }`}
            >
              {key === "all"
                ? fm(im.all, { count: types.length })
                : fm(im.categoryTab, { category: key, count: counts[key] ?? 0 })}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-search`}>
            {fm(im.search)}
            <input
              id={`${ids}-search`}
              ref={searchRef}
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className={FIELD}
            />
          </label>
          {canManage && (
            <Button variant="primary" onClick={() => open("new")} aria-keyshortcuts="N">
              {fm(im.newType)}
            </Button>
          )}
        </div>
      </div>
      {status && (
        <p role="status" className="text-sm text-fg">
          {status}
        </p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border text-left text-fg-muted">
              <th scope="col" className="p-2">
                {fm(im.colName)}
              </th>
              <th scope="col" className="p-2">
                {fm(im.colCategory)}
              </th>
              <th scope="col" className="p-2">
                {fm(im.colTreatment)}
              </th>
              <th scope="col" className="p-2">
                {fm(im.colCalculation)}
              </th>
              <th scope="col" className="p-2">
                {fm(im.colT4)}
              </th>
              <th scope="col" className="p-2">
                {fm(im.colRl1)}
              </th>
              <th scope="col" className="p-2">
                {fm(im.colAccount)}
              </th>
              <th scope="col" className="p-2">
                {fm(im.colType)}
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((t) => (
              <tr key={t.id} className="border-b border-border" data-type={t.code}>
                <td className="p-2">
                  <button
                    type="button"
                    className="text-left font-semibold text-fg underline-offset-2 hover:underline"
                    onClick={() => open(t)}
                  >
                    {t.display_name}
                  </button>
                </td>
                <td className="p-2">{fm(im.category, { category: t.category })}</td>
                <td className="p-2">
                  <TreatmentChips type={t} />
                </td>
                <td className="p-2">
                  {fm(im.calc, {
                    method: t.calc_method,
                    multiplier: String(Number(t.multiplier)),
                    base: t.percent_base,
                    formula: t.formula,
                  })}
                </td>
                <td className="p-2 font-semibold tabular-nums">
                  {[t.t4_box, t.t4_code].filter(Boolean).join(" · ") || fm(im.none)}
                </td>
                <td className="p-2 font-semibold">{t.rl1_box || fm(im.none)}</td>
                <td className="p-2">
                  {t.gl_account
                    ? [t.gl_account.code, t.gl_account.name].join(" ")
                    : fm(im.noAccount)}
                </td>
                <td className="p-2">
                  <span className="rounded-full border border-border px-2 py-0.5 text-xs font-semibold text-fg">
                    {t.is_system ? fm(im.system) : fm(im.custom)}
                  </span>
                  {!t.active && (
                    <span className="ml-1 text-xs text-fg-muted">{fm(im.inactive)}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {shown.length === 0 && <p className="n9-none">{fm(im.empty)}</p>}
      </div>
      <p className="text-xs text-fg-muted">{fm(im.chipsLegend)}</p>

      <Dialog
        open={editing !== null}
        onOpenChange={(next) => !busy && !next && setEditing(null)}
        title={
          editing === "new" || editing === null
            ? fm(im.newTitle)
            : fm(im.editTitle, { name: editing.display_name })
        }
        description={
          editing !== "new" && editing?.is_system
            ? fm(im.systemNote)
            : reportingText(editing === "new" || !editing ? { reporting: [] } : editing)
        }
        closeLabel={fm(im.close)}
        footer={
          <>
            <Button onClick={() => setEditing(null)} disabled={busy}>
              {fm(im.cancel)}
            </Button>
            {canManage && (
              <Button variant="primary" disabled={busy} onClick={() => void save()}>
                {busy ? fm(im.saving) : fm(im.save)}
              </Button>
            )}
          </>
        }
      >
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          {errorList.length > 0 && (
            <div role="alert" className="rounded-md border border-fg-danger p-3">
              <p className="text-sm font-semibold text-fg-danger">{fm(im.fixFirst)}</p>
              <ul className="list-disc pl-5 text-sm text-fg-danger">
                {errorList.map(([field, message]) => (
                  <li key={field}>{message}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="grid gap-3 md:grid-cols-2">
            <label className="flex flex-col gap-1 text-sm text-fg">
              {fm(im.fieldName)}
              <input
                className={FIELD}
                value={draft.name}
                disabled={!canManage}
                onChange={(e) => set("name", e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm text-fg">
              {fm(im.fieldCode)}
              <input
                className={FIELD}
                value={draft.code}
                disabled={editing !== "new"}
                onChange={(e) => set("code", e.target.value)}
              />
              <span className="text-xs text-fg-muted">{fm(im.fieldCodeHint)}</span>
            </label>
            <label className="flex flex-col gap-1 text-sm text-fg">
              {fm(im.fieldCategory)}
              <select
                className={FIELD}
                value={draft.category}
                disabled={locked("category")}
                onChange={(e) => set("category", e.target.value as Category)}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {fm(im.category, { category: c })}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm text-fg">
              {fm(im.fieldCalc)}
              <select
                className={FIELD}
                value={draft.calc_method}
                disabled={locked("calc_method")}
                onChange={(e) => set("calc_method", e.target.value)}
              >
                <option value="fixed">{fm(im.methodFixed)}</option>
                <option value="hours">{fm(im.methodHours)}</option>
                <option value="percent">{fm(im.methodPercent)}</option>
                {draft.calc_method === "formula" && (
                  <option value="formula">{fm(im.methodFormula)}</option>
                )}
              </select>
            </label>
            {draft.calc_method === "hours" && (
              <label className="flex flex-col gap-1 text-sm text-fg">
                {fm(im.fieldMultiplier)}
                <input
                  className={FIELD}
                  inputMode="decimal"
                  value={draft.multiplier}
                  disabled={!canManage || (editing !== "new" && editing?.is_system)}
                  onChange={(e) => set("multiplier", e.target.value)}
                />
              </label>
            )}
            {draft.calc_method === "percent" && (
              <label className="flex flex-col gap-1 text-sm text-fg">
                {fm(im.fieldBase)}
                <select
                  className={FIELD}
                  value={draft.percent_base}
                  disabled={locked("percent_base")}
                  onChange={(e) => set("percent_base", e.target.value)}
                >
                  <option value="">{fm(im.choose)}</option>
                  <option value="gross">{fm(im.baseGross)}</option>
                  <option value="regular">{fm(im.baseRegular)}</option>
                  <option value="vacationable">{fm(im.baseVacationable)}</option>
                </select>
              </label>
            )}
          </div>
          <fieldset className="flex flex-col gap-2">
            <legend className="text-sm font-semibold text-fg">{fm(im.treatment)}</legend>
            <div className="grid gap-2 md:grid-cols-3">
              {FLAGS.map((flag) => (
                <label key={flag} className="flex min-h-11 items-center gap-2 text-sm text-fg">
                  <input
                    type="checkbox"
                    checked={draft.flags[flag]}
                    disabled={locked(flag)}
                    onChange={(e) => set("flags", { ...draft.flags, [flag]: e.target.checked })}
                  />
                  {fm(im.flagLong, { flag })}
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="flex flex-col gap-2">
            <legend className="text-sm font-semibold text-fg">{fm(im.reporting)}</legend>
            <div className="grid gap-3 md:grid-cols-3">
              {boxButton("t4_box", fm(im.t4Box))}
              {boxButton("t4_code", fm(im.t4Code))}
              {boxButton("rl1_box", fm(im.rl1Box))}
            </div>
            <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                checked={draft.not_reported}
                disabled={locked("not_reported")}
                onChange={(e) => set("not_reported", e.target.checked)}
              />
              {fm(im.notReportedField)}
            </label>
            {errors.not_reported && <p className="text-xs text-fg-danger">{errors.not_reported}</p>}
          </fieldset>
          <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
            <input
              type="checkbox"
              checked={draft.active}
              disabled={!canManage}
              onChange={(e) => set("active", e.target.checked)}
            />
            {fm(im.fieldActive)}
          </label>
        </form>
      </Dialog>
      {picker && (
        <BoxCodePicker
          org={org}
          open
          onOpenChange={(next) => !next && setPicker(null)}
          slips={picker === "rl1_box" ? ["RL1"] : ["T4"]}
          kind={picker === "t4_code" ? "code" : "box"}
          allowNotReported
          onPick={(choice: BoxCode | null) => {
            if (choice === null) {
              setDraft((d) => ({ ...d, t4_box: "", t4_code: "", rl1_box: "", not_reported: true }));
            } else {
              set(picker, choice.code);
            }
          }}
        />
      )}
    </section>
  );
}
