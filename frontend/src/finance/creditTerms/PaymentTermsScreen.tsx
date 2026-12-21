"use client";

/**
 * Settings › Payment terms (FN-04-T13, wireframe FN-04.1): the B-01 terms master with each term's
 * summary sentence, and the term editor — names (English, French), due date, early-payment
 * discount (E-07) and the late-interest section (FN-04-T02: rate per month or year, simple or
 * compound, grace days, minimum charge) with the live summary sentence in English and French
 * (FN-04-T03 `termsSummary`, both catalogues loaded on this page). A rate above 100 % a year (a
 * monthly rate × 12) is flagged as you type; the server's refusals show under their fields.
 * At `/o/:org/settings/payment-terms`.
 */
import { Button } from "@numo9/ui";
import { createTranslator, useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState } from "react";

import { type FormatMessage, useFormatMessage } from "@/i18n";
import { loadMessages } from "@/i18n/messages";

import { type PaymentTerm, type PaymentTermChanges, type TermRefusal, termsApi } from "./termsApi";
import { tm } from "./termsEditorMessages";
import { type TermsForSummary, termsSummary } from "./termsSummary";

const INPUT = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const TYPES = [
  "days_after_document",
  "days_after_month_end",
  "day_of_following_month",
  "day_of_current_month",
] as const;

interface Draft {
  nameEn: string;
  nameFr: string;
  terms_type: TermsForSummary["terms_type"];
  days: string;
  discount_pct: string;
  discount_days: string;
  discount_base: "total" | "pre_tax";
  discount_tax_adjust: boolean;
  late_interest_pct: string;
  late_interest_period: "month" | "year";
  late_interest_method: "simple" | "compound";
  late_interest_grace_days: string;
  late_interest_minimum: string;
}

const EMPTY: Draft = {
  nameEn: "",
  nameFr: "",
  terms_type: "days_after_document",
  days: "30",
  discount_pct: "0",
  discount_days: "0",
  discount_base: "total",
  discount_tax_adjust: false,
  late_interest_pct: "0",
  late_interest_period: "year",
  late_interest_method: "simple",
  late_interest_grace_days: "0",
  late_interest_minimum: "0.00",
};

export function draftOf(term: PaymentTerm): Draft {
  return {
    nameEn: term.name_i18n["en-ca"] ?? "",
    nameFr: term.name_i18n["fr-ca"] ?? "",
    terms_type: term.terms_type,
    days: String(term.days),
    discount_pct: term.discount_pct,
    discount_days: String(term.discount_days),
    discount_base: term.discount_base,
    discount_tax_adjust: term.discount_tax_adjust,
    late_interest_pct: term.late_interest_pct,
    late_interest_period: term.late_interest_period,
    late_interest_method: term.late_interest_method,
    late_interest_grace_days: String(term.late_interest_grace_days),
    late_interest_minimum: term.late_interest_minimum,
  };
}

const int = (value: string) => Math.max(0, Math.trunc(Number(value) || 0));

/** The draft as the summary reads it. */
export function summaryTerm(draft: Draft): TermsForSummary {
  return {
    terms_type: draft.terms_type,
    days: int(draft.days),
    discount_pct: draft.discount_pct || "0",
    discount_days: int(draft.discount_days),
    late_interest_pct: draft.late_interest_pct || "0",
    late_interest_period: draft.late_interest_period,
    late_interest_method: draft.late_interest_method,
    late_interest_grace_days: int(draft.late_interest_grace_days),
    late_interest_minimum: draft.late_interest_minimum || "0",
  };
}

/** The draft as the API takes it. */
export function changesOf(draft: Draft): PaymentTermChanges {
  const names: Record<string, string> = { "en-ca": draft.nameEn.trim() };
  if (draft.nameFr.trim()) names["fr-ca"] = draft.nameFr.trim();
  return {
    name_i18n: names,
    terms_type: draft.terms_type,
    days: int(draft.days),
    discount_pct: draft.discount_pct || "0",
    discount_days: int(draft.discount_days),
    discount_base: draft.discount_base,
    discount_tax_adjust: draft.discount_tax_adjust,
    late_interest_pct: draft.late_interest_pct || "0",
    late_interest_period: draft.late_interest_period,
    late_interest_method: draft.late_interest_method,
    late_interest_grace_days: int(draft.late_interest_grace_days),
    late_interest_minimum: draft.late_interest_minimum || "0",
  };
}

/** The annual equivalent of the draft's rate (a monthly rate × 12). */
export function annualRate(draft: Draft): number {
  const rate = Number(draft.late_interest_pct) || 0;
  return draft.late_interest_period === "month" ? rate * 12 : rate;
}

interface Translators {
  en: FormatMessage;
  fr: FormatMessage;
}

function useBothLanguages(): Translators | null {
  const [both, setBoth] = useState<Translators | null>(null);
  useEffect(() => {
    let live = true;
    void Promise.all([loadMessages("en-CA"), loadMessages("fr-CA")]).then(([en, fr]) => {
      if (!live) return;
      const make =
        (locale: string, messages: Record<string, unknown>): FormatMessage =>
        (descriptor, values) =>
          createTranslator({ locale, messages })(descriptor.id as never, values as never);
      setBoth({ en: make("en-CA", en), fr: make("fr-CA", fr) });
    });
    return () => {
      live = false;
    };
  }, []);
  return both;
}

const amount = (locale: string) => (value: number) =>
  new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(
    value,
  );

function TermEditor({
  org,
  term,
  onSaved,
  onCancel,
}: Readonly<{
  org: string;
  term: PaymentTerm | null;
  onSaved: (term: PaymentTerm) => void;
  onCancel: () => void;
}>) {
  const fm = useFormatMessage();
  const ids = useId();
  const both = useBothLanguages();
  const [draft, setDraft] = useState<Draft>(term ? draftOf(term) : EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failed, setFailed] = useState("");
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof Draft>(name: K, value: Draft[K]) =>
    setDraft((now) => ({ ...now, [name]: value }));

  const annual = annualRate(draft);
  const rateError =
    annual > 100 || annual < 0
      ? fm(tm.rateRange, { annual: Number(annual.toFixed(3)) })
      : errors.late_interest_pct;
  const sentences = useMemo(() => {
    if (!both) return term ? { en: term.summary["en-ca"], fr: term.summary["fr-ca"] } : null;
    const shape = summaryTerm(draft);
    return {
      en: termsSummary(shape, both.en, amount("en-CA")),
      fr: termsSummary(shape, both.fr, amount("fr-CA")),
    };
  }, [both, draft, term]);

  const save = async () => {
    setErrors({});
    setFailed("");
    if (annual > 100) return;
    setBusy(true);
    const body = changesOf(draft);
    const r = term ? await termsApi.update(org, term.id, body) : await termsApi.create(org, body);
    setBusy(false);
    if (r.status === 200 || r.status === 201) {
      onSaved(r.body);
      return;
    }
    const refusal = (r.body ?? {}) as TermRefusal;
    const found: Record<string, string> = {};
    for (const [field, messages] of Object.entries(refusal.errors ?? {})) {
      if (messages?.[0]) found[field === "name_i18n" ? "nameEn" : field] = messages[0];
    }
    setErrors(found);
    setFailed(refusal.detail || fm(tm.failed));
  };

  const field = (
    name: keyof Draft & string,
    label: string,
    props: React.InputHTMLAttributes<HTMLInputElement> = {},
    error?: string,
  ) => {
    const id = `${ids}-${name}`;
    const message = error ?? errors[name];
    return (
      <div className="flex flex-col gap-1">
        <label htmlFor={id} className="text-sm font-semibold text-fg">
          {label}
        </label>
        <input
          id={id}
          className={INPUT}
          value={String(draft[name])}
          aria-invalid={message ? true : undefined}
          aria-describedby={message ? `${id}-error` : undefined}
          onChange={(e) => set(name, e.target.value as never)}
          {...props}
        />
        {message ? (
          <p id={`${id}-error`} className="text-sm text-fg-danger">
            {message}
          </p>
        ) : null}
      </div>
    );
  };

  const select = (
    name: "terms_type" | "discount_base" | "late_interest_period",
    label: string,
    options: [string, string][],
  ) => (
    <div className="flex flex-col gap-1">
      <label htmlFor={`${ids}-${name}`} className="text-sm font-semibold text-fg">
        {label}
      </label>
      <select
        id={`${ids}-${name}`}
        className={INPUT}
        value={draft[name]}
        onChange={(e) => set(name, e.target.value as never)}
      >
        {options.map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
    </div>
  );

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="grid gap-6 rounded-lg border border-border bg-surface p-6 lg:grid-cols-2"
      data-term-editor=""
    >
      <div className="flex flex-col gap-4">
        <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
          {term ? fm(tm.editTitle, { name: term.name }) : fm(tm.newTitle)}
        </h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {field("nameEn", fm(tm.nameEn), { maxLength: 100 })}
          {field("nameFr", fm(tm.nameFr), { maxLength: 100 })}
        </div>
        <fieldset className="flex flex-col gap-3">
          <legend className="text-base font-semibold text-fg">{fm(tm.dueSection)}</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {select(
              "terms_type",
              fm(tm.termsType),
              TYPES.map((type) => [type, fm(tm[type])]),
            )}
            {field("days", fm(tm.days), { type: "number", min: 0, max: 365, inputMode: "numeric" })}
          </div>
        </fieldset>
        <fieldset className="flex flex-col gap-3">
          <legend className="text-base font-semibold text-fg">{fm(tm.discountSection)}</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {field("discount_pct", fm(tm.discountPct), {
              type: "number",
              min: 0,
              max: 99.99,
              step: 0.01,
              inputMode: "decimal",
            })}
            {field("discount_days", fm(tm.discountDays), {
              type: "number",
              min: 0,
              max: 365,
              inputMode: "numeric",
            })}
          </div>
          {select("discount_base", fm(tm.discountBase), [
            ["total", fm(tm.baseTotal)],
            ["pre_tax", fm(tm.basePreTax)],
          ])}
          <label className="flex items-center gap-2 text-sm text-fg">
            <input
              type="checkbox"
              className="size-5"
              checked={draft.discount_tax_adjust}
              onChange={(e) => set("discount_tax_adjust", e.target.checked)}
            />
            {fm(tm.taxAdjust)}
          </label>
        </fieldset>
        <fieldset className="flex flex-col gap-3" data-late-interest="">
          <legend className="text-base font-semibold text-fg">{fm(tm.interestSection)}</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {field(
              "late_interest_pct",
              fm(tm.rate),
              { type: "number", min: 0, step: 0.001, inputMode: "decimal" },
              rateError,
            )}
            {select("late_interest_period", fm(tm.period), [
              ["month", fm(tm.month)],
              ["year", fm(tm.year)],
            ])}
          </div>
          <div role="radiogroup" aria-label={fm(tm.method)} className="flex gap-4">
            {(["simple", "compound"] as const).map((method) => (
              <label key={method} className="flex min-h-11 items-center gap-2 text-sm text-fg">
                <input
                  type="radio"
                  name={`${ids}-method`}
                  className="size-5"
                  checked={draft.late_interest_method === method}
                  onChange={() => set("late_interest_method", method)}
                />
                {fm(tm[method])}
              </label>
            ))}
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {field("late_interest_grace_days", fm(tm.grace), {
              type: "number",
              min: 0,
              max: 365,
              inputMode: "numeric",
            })}
            {field("late_interest_minimum", fm(tm.minimum), {
              type: "number",
              min: 0,
              step: 0.01,
              inputMode: "decimal",
            })}
          </div>
          <p className="text-sm text-fg-muted">{fm(tm.basis)}</p>
        </fieldset>
        {failed ? (
          <p role="alert" className="text-sm text-fg-danger">
            {failed}
          </p>
        ) : null}
        <div className="flex flex-wrap gap-3">
          <Button variant="primary" disabled={busy} onClick={() => void save()}>
            {fm(tm.save)}
          </Button>
          <Button variant="secondary" onClick={onCancel}>
            {fm(tm.cancel)}
          </Button>
        </div>
      </div>
      <aside
        aria-labelledby={`${ids}-summary`}
        className="flex flex-col gap-3 rounded-md bg-surface-muted p-4"
        data-term-summary=""
      >
        <h3 id={`${ids}-summary`} className="text-base font-semibold text-fg">
          {fm(tm.summaryTitle)}
        </h3>
        <div aria-live="polite" className="flex flex-col gap-3">
          <div>
            <p className="text-sm font-semibold text-fg-muted">{fm(tm.english)}</p>
            <p lang="en-CA" className="text-sm text-fg" data-summary-en="">
              {sentences?.en ?? ""}
            </p>
          </div>
          <div>
            <p className="text-sm font-semibold text-fg-muted">{fm(tm.french)}</p>
            <p lang="fr-CA" className="text-sm text-fg" data-summary-fr="">
              {sentences?.fr ?? ""}
            </p>
          </div>
        </div>
        <p className="text-sm text-fg-muted">{fm(tm.summaryHint)}</p>
      </aside>
    </section>
  );
}

export function PaymentTermsScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const language = useLocale().toLowerCase().startsWith("fr") ? "fr-ca" : "en-ca";
  const ids = useId();
  const [terms, setTerms] = useState<PaymentTerm[] | null>(null);
  const [failed, setFailed] = useState("");
  const [editing, setEditing] = useState<PaymentTerm | "new" | null>(null);
  const [status, setStatus] = useState("");

  useEffect(() => {
    void termsApi.list(org).then((r) => {
      if (r.status !== 200) {
        setFailed(fm(tm.unavailable));
        return;
      }
      setTerms(r.body.results);
    });
  }, [org, fm]);

  const replace = (saved: PaymentTerm) =>
    setTerms((now) => {
      const list = now ?? [];
      return list.some((t) => t.id === saved.id)
        ? list.map((t) => (t.id === saved.id ? saved : t))
        : [...list, saved];
    });

  const toggle = async (term: PaymentTerm) => {
    const r = await termsApi.update(org, term.id, {
      status: term.status === "active" ? "archived" : "active",
    });
    if (r.status === 200) replace(r.body);
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
            {fm(tm.title)}
          </h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(tm.intro)}</p>
        </div>
        <Button
          variant="primary"
          onClick={() => {
            setStatus("");
            setEditing("new");
          }}
        >
          {fm(tm.add)}
        </Button>
      </div>
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {failed}
        </p>
      ) : null}
      {status ? (
        <p role="status" className="text-sm text-fg-success">
          {status}
        </p>
      ) : null}
      {editing ? (
        <TermEditor
          key={editing === "new" ? "new" : editing.id}
          org={org}
          term={editing === "new" ? null : editing}
          onCancel={() => setEditing(null)}
          onSaved={(saved) => {
            replace(saved);
            setEditing(null);
            setStatus(fm(tm.saved, { name: saved.name }));
          }}
        />
      ) : null}
      {terms ? (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table aria-labelledby={`${ids}-title`} className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className="py-2 pr-4 font-semibold">
                  {fm(tm.colName)}
                </th>
                <th scope="col" className="py-2 pr-4 font-semibold">
                  {fm(tm.colSummary)}
                </th>
                <th scope="col" className="py-2 pr-4 font-semibold">
                  {fm(tm.colStatus)}
                </th>
                <td />
              </tr>
            </thead>
            <tbody>
              {terms.map((term) => (
                <tr key={term.id} className="border-b border-border" data-term-row={term.id}>
                  <th scope="row" className="py-2 pr-4 font-semibold">
                    {term.name}
                  </th>
                  <td className="py-2 pr-4">{term.summary[language] ?? term.summary["en-ca"]}</td>
                  <td className="py-2 pr-4">
                    {term.status === "active" ? fm(tm.active) : fm(tm.archived)}
                  </td>
                  <td className="flex flex-wrap justify-end gap-2 py-2">
                    <Button
                      variant="secondary"
                      aria-label={fm(tm.edit, { name: term.name })}
                      onClick={() => {
                        setStatus("");
                        setEditing(term);
                      }}
                    >
                      {fm(tm.editButton)}
                    </Button>
                    <Button variant="secondary" onClick={() => void toggle(term)}>
                      {term.status === "active" ? fm(tm.archive) : fm(tm.restore)}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
