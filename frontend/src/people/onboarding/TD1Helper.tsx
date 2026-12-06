"use client";

import { Badge, Button, formatMoney } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import { uploadFile } from "@/files/upload";
import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import {
  onboardingApi,
  type FieldErrors,
  type TD1Answer,
  type TD1Claim,
  type TD1Form,
} from "./api";
import { tdm } from "./messages";

const FLAGS = ["multiple_employers", "non_resident", "exempt", "prescribed_zone"] as const;
type Flag = (typeof FLAGS)[number];
const PREVIEW_DELAY_MS = 250;

export interface TD1HelperProps {
  org: string;
  workerId: string;
  /** May the person change the forms (`hr.worker.edit`)? */
  canEdit?: boolean;
  /** The year shown first (this year by default). */
  year?: number;
}

/** Cents of a typed amount ("16,452.00", "16 452,00", "16452", "") — never a float sum. */
export function cents(raw: string): number {
  let clean = raw.replace(/[\s\u00a0\u202f$]/g, "");
  // French decimal comma ("16452,50"): a comma followed by one or two digits at the end.
  clean = /,\d{1,2}$/.test(clean) && !clean.includes(".") ? clean.replace(",", ".") : clean;
  clean = clean.replace(/,/g, "");
  if (!clean) return 0;
  const value = Number(clean);
  return Number.isFinite(value) && value >= 0 ? Math.round(value * 100) : 0;
}

export function asAmount(value: number): string {
  return (value / 100).toFixed(2);
}

/**
 * The TD1 helper (M-04-T12, wireframe m04-471) — the profile's Tax tab: the "TD1 missing"
 * warning, the tax year and the edition whose claim-code table applies, then one card per form
 * (federal TD1 and the province of employment's — TP-1015.3 in Québec): each line with its
 * plain-language guidance (the basic personal amount proposed from the payroll tables when no
 * form is on file), the **total claim amount computed as you type** (cents, never floats) and the
 * **claim code** of that total from the server's live preview (E exempt, X above the table, none
 * before tables are loaded); the flags (more than one employer or non-resident → claim 0, exempt,
 * northern zone), additional tax per pay (federal), signed on; Save; then upload the signed copy
 * (A-06, virus-scanned).
 */
export function TD1Helper({
  org,
  workerId,
  canEdit = true,
  year = new Date().getFullYear(),
}: TD1HelperProps) {
  const fm = useFormatMessage();
  const [taxYear, setTaxYear] = useState(year);
  const [answer, setAnswer] = useState<TD1Answer | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState("");

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    void onboardingApi.td1(org, workerId, taxYear).then((result) => {
      if (cancelled) return;
      if (result.status === 200) {
        setAnswer(result.body);
        setState("ready");
      } else setState("error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, workerId, taxYear, attempt]);

  if (state === "loading") return <p role="status">{fm(tdm.loading)}</p>;
  if (state === "error" || !answer)
    return (
      <div role="alert" className="flex flex-col items-start gap-3">
        <p>{fm(tdm.failed)}</p>
        <Button size="sm" variant="secondary" onClick={() => setAttempt((n) => n + 1)}>
          {fm(tdm.retry)}
        </Button>
      </div>
    );

  const thisYear = new Date().getFullYear();
  const years = Array.from(new Set([thisYear - 1, thisYear, thisYear + 1, taxYear])).sort();
  return (
    <section aria-labelledby="td1-heading" className="flex flex-col gap-4">
      <h2 id="td1-heading" className="text-lg font-semibold text-fg">
        {fm(tdm.heading)}
      </h2>
      {answer.missing_message ? (
        <p
          className="rounded-md border border-border-strong p-3 text-sm text-fg"
          data-td1-missing=""
        >
          <Badge tone="warning">{answer.missing_message}</Badge>
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-4">
        <label className="flex items-center gap-2 text-sm text-fg">
          {fm(tdm.year)}
          <select
            className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm"
            value={taxYear}
            onChange={(event) => setTaxYear(Number(event.target.value))}
          >
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </label>
        <p className="text-sm text-fg-muted">
          {answer.edition ? fm(tdm.edition, { edition: answer.edition }) : fm(tdm.noEdition)}
        </p>
      </div>
      <p className="text-sm text-fg">{fm(tdm.intro)}</p>
      {!canEdit ? <p className="text-sm text-fg-muted">{fm(tdm.readOnly)}</p> : null}
      <p role="status" aria-live="polite" className="text-sm text-fg">
        {status}
      </p>
      <div className="grid gap-4 lg:grid-cols-2">
        {answer.forms.map((form) => (
          <FormCard
            key={`${taxYear}-${form.jurisdiction}`}
            org={org}
            workerId={workerId}
            year={answer.tax_year}
            form={form}
            claim={
              [...answer.claims].reverse().find((c) => c.jurisdiction === form.jurisdiction) ?? null
            }
            flagsHelp={answer.flags_help}
            canEdit={canEdit}
            onStatus={setStatus}
            onSaved={() => setAttempt((n) => n + 1)}
          />
        ))}
      </div>
    </section>
  );
}

function FormCard({
  org,
  workerId,
  year,
  form,
  claim,
  flagsHelp,
  canEdit,
  onStatus,
  onSaved,
}: {
  org: string;
  workerId: string;
  year: number;
  form: TD1Form;
  claim: TD1Claim | null;
  flagsHelp: Record<string, string>;
  canEdit: boolean;
  onStatus: (text: string) => void;
  onSaved: () => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const id = useId();
  const federal = form.jurisdiction === "FED";
  const [lines, setLines] = useState<Record<string, string>>(() => {
    if (claim) return { ...claim.lines };
    return form.basic_personal_amount ? { basic_personal: form.basic_personal_amount } : {};
  });
  const [flags, setFlags] = useState<Record<Flag, boolean>>({
    multiple_employers: claim?.multiple_employers ?? false,
    non_resident: claim?.non_resident ?? false,
    exempt: claim?.exempt ?? false,
    prescribed_zone: claim?.prescribed_zone ?? false,
  });
  const [additionalTax, setAdditionalTax] = useState(claim?.additional_tax ?? "0.00");
  const [signedOn, setSignedOn] = useState(claim?.signed_on ?? "");
  const [code, setCode] = useState<string>(claim?.claim_code || "");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [saving, setSaving] = useState(false);
  const file = useRef<HTMLInputElement>(null);

  const zero = flags.multiple_employers || flags.non_resident;
  const total = useMemo(
    () => (zero ? 0 : form.lines.reduce((sum, line) => sum + cents(lines[line.key] ?? ""), 0)),
    [zero, form.lines, lines],
  );

  // The claim code of the total, from the edition in force (server preview), as you type.
  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      void onboardingApi
        .preview(org, {
          jurisdiction: form.jurisdiction,
          tax_year: year,
          total_claim_amount: asAmount(total),
          exempt: flags.exempt,
        })
        .then((result) => {
          if (!cancelled && result.status === 200) setCode(result.body.code);
        });
    }, PREVIEW_DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [org, form.jurisdiction, year, total, flags.exempt]);

  const money = (value: number) => formatMoney(asAmount(value), { locale, currency: "CAD" });

  const save = async () => {
    setSaving(true);
    const kept: Record<string, string> = {};
    if (!zero)
      for (const line of form.lines) {
        const value = cents(lines[line.key] ?? "");
        if (value > 0) kept[line.key] = asAmount(value);
      }
    const result = await onboardingApi.capture(org, {
      worker: workerId,
      jurisdiction: form.jurisdiction,
      tax_year: year,
      total_claim_amount: asAmount(total),
      lines: kept,
      additional_tax: federal ? asAmount(cents(additionalTax)) : "0.00",
      ...flags,
      signed_on: signedOn || null,
    });
    setSaving(false);
    if (result.status === 201) {
      const saved = result.body as TD1Claim;
      setErrors({});
      onStatus(
        saved.claim_code
          ? fm(tdm.saved, {
              form: form.form_name,
              amount: money(total),
              code: saved.claim_code,
            })
          : fm(tdm.savedNoCode, { form: form.form_name, amount: money(total) }),
      );
      onSaved();
    } else {
      const body = (result.status === 400 ? result.body : {}) as FieldErrors;
      setErrors(body);
      onStatus(
        fm(tdm.saveFailed, {
          form: form.form_name,
          reason: Object.values(body).flat().join(" ") || String(result.status),
        }),
      );
    }
  };

  const upload = async (picked: File) => {
    if (!claim) return;
    const state = await uploadFile(org, picked, () => undefined);
    if (state.kind !== "done") {
      onStatus(fm(tdm.uploadFailed, { name: picked.name }));
      return;
    }
    const linked = await onboardingApi.attachSigned(org, claim.id, state.document.id);
    if (linked.status === 201) {
      onStatus(fm(tdm.uploaded, { name: picked.name, form: form.form_name }));
      onSaved();
    } else onStatus(fm(tdm.uploadFailed, { name: picked.name }));
  };

  const errorText = (field: string) =>
    errors[field]?.length ? (
      <p id={`${id}-${field}-error`} className="text-sm text-fg-danger">
        {errors[field]?.join(" ")}
      </p>
    ) : null;

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-td1-form={form.jurisdiction}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={`${id}-title`} className="text-base font-semibold text-fg">
          {fm(tdm.form, { form: form.form_name, year })}
        </h3>
        <Badge tone={form.on_file ? "success" : "warning"}>
          {fm(tdm.onFile, { onFile: form.on_file ? "yes" : "no" })}
        </Badge>
      </div>
      {form.lines.map((line) => (
        <div key={line.key} className="flex flex-col gap-1">
          <label htmlFor={`${id}-${line.key}`} className="text-sm font-semibold text-fg">
            {fm(tdm.line, { line: line.line || "none", label: line.label })}
          </label>
          <input
            id={`${id}-${line.key}`}
            inputMode="decimal"
            className="min-h-11 w-48 rounded-md border border-border-strong bg-surface px-2 text-right text-sm tabular-nums"
            value={zero ? "" : (lines[line.key] ?? "")}
            disabled={!canEdit || zero}
            aria-describedby={`${id}-${line.key}-help`}
            onChange={(event) =>
              setLines((current) => ({ ...current, [line.key]: event.target.value }))
            }
          />
          <p id={`${id}-${line.key}-help`} className="text-xs text-fg-muted">
            {line.guidance}
          </p>
        </div>
      ))}
      <div className="rounded-md bg-surface-muted p-3" aria-live="polite" data-td1-total="">
        <p className="text-sm font-semibold text-fg">{fm(tdm.total, { amount: money(total) })}</p>
        <p className="text-sm text-fg" data-td1-code={code}>
          {fm(tdm.code, { code: code || "none" })}
        </p>
      </div>
      {errorText("total_claim_amount")}
      {errorText("lines")}
      <fieldset className="flex flex-col gap-1">
        <legend className="text-sm font-semibold text-fg">{fm(tdm.flags)}</legend>
        {FLAGS.filter((flag) => federal || flag !== "prescribed_zone").map((flag) => (
          <label key={flag} className="flex items-start gap-2 text-sm text-fg">
            <input
              type="checkbox"
              className="mt-1"
              checked={flags[flag]}
              disabled={!canEdit}
              aria-describedby={`${id}-${flag}-help`}
              onChange={(event) =>
                setFlags((current) => ({ ...current, [flag]: event.target.checked }))
              }
            />
            <span className="flex flex-col">
              {fm(tdm.flag, { flag })}
              <span id={`${id}-${flag}-help`} className="text-xs text-fg-muted">
                {flagsHelp[flag]}
              </span>
            </span>
          </label>
        ))}
      </fieldset>
      {federal ? (
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-additional`} className="text-sm font-semibold text-fg">
            {fm(tdm.additionalTax)}
          </label>
          <input
            id={`${id}-additional`}
            inputMode="decimal"
            className="min-h-11 w-48 rounded-md border border-border-strong bg-surface px-2 text-right text-sm tabular-nums"
            value={additionalTax}
            disabled={!canEdit}
            aria-describedby={`${id}-additional-help`}
            onChange={(event) => setAdditionalTax(event.target.value)}
          />
          <p id={`${id}-additional-help`} className="text-xs text-fg-muted">
            {flagsHelp.additional_tax}
          </p>
          {errorText("additional_tax")}
        </div>
      ) : null}
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-signed`} className="text-sm font-semibold text-fg">
          {fm(tdm.signedOn)}
        </label>
        <input
          id={`${id}-signed`}
          type="date"
          className="min-h-11 w-48 rounded-md border border-border-strong bg-surface px-2 text-sm"
          value={signedOn}
          disabled={!canEdit}
          onChange={(event) => setSignedOn(event.target.value)}
        />
      </div>
      {canEdit ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button size="sm" variant="primary" onClick={() => void save()} disabled={saving}>
            {saving ? fm(tdm.saving) : fm(tdm.save, { form: form.form_name })}
          </Button>
          <span className="text-sm text-fg-muted">
            {fm(tdm.signed, { count: claim?.signed_forms.length ?? 0 })}
          </span>
          <input
            ref={file}
            type="file"
            className="sr-only"
            aria-label={fm(tdm.upload, { form: form.form_name })}
            disabled={!claim}
            onChange={(event) => {
              const picked = event.target.files?.[0];
              if (picked) void upload(picked);
              event.target.value = "";
            }}
          />
          <Button
            size="sm"
            variant="secondary"
            disabled={!claim}
            title={claim ? undefined : fm(tdm.uploadFirst)}
            onClick={() => file.current?.click()}
          >
            {fm(tdm.upload, { form: form.form_name })}
          </Button>
        </div>
      ) : null}
    </section>
  );
}
