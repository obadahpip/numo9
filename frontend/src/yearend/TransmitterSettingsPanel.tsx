"use client";

/**
 * Transmitter settings panel of the Payroll settings (N-08-T04, wireframe N-08.1 marker 6): the
 * T619 transmitter number (the format recognised is shown), whose returns are transmitted, the
 * transmitter name, the filing language and the technical contact. Before the first save the
 * values come prefilled from the organisation settings. Save sends every field; refused fields
 * show their message under the field. The chip says whether the T619 has what it needs (icon +
 * words, never colour alone). At `/o/:org/payroll/settings`.
 */
import { Button } from "@numo9/ui";
import { useEffect, useId, useState, type ChangeEvent } from "react";

import { useFormatMessage } from "@/i18n";

import {
  TRANSMITTER_FIELDS,
  transmitterApi,
  type Transmitter,
  type TransmitterField,
  type TransmitterRefusal,
  type TransmitterValues,
} from "./transmitterApi";
import { tm } from "./transmitterMessages";

/** Status icons beside the words (never colour alone). */
const ICON = { ok: "\u2713", check: "!" } as const;

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

function valuesOf(data: Transmitter): TransmitterValues {
  return Object.fromEntries(TRANSMITTER_FIELDS.map((f) => [f, data[f] ?? ""])) as TransmitterValues;
}

export function TransmitterSettingsPanel({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [data, setData] = useState<Transmitter | null>(null);
  const [values, setValues] = useState<TransmitterValues | null>(null);
  const [errors, setErrors] = useState<Partial<Record<TransmitterField, string>>>({});
  const [failed, setFailed] = useState("");
  const [status, setStatus] = useState("");
  const [refused, setRefused] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void transmitterApi.get(org).then((r) => {
      if (r.status !== 200) {
        setFailed((r.body as TransmitterRefusal | null)?.detail || fm(tm.unavailable));
        return;
      }
      setData(r.body);
      setValues(valuesOf(r.body));
    });
  }, [org, fm]);

  if (failed) {
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {failed}
      </p>
    );
  }
  if (!data || !values) return null;

  const set = (field: TransmitterField) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setValues({ ...values, [field]: e.target.value });

  const save = async () => {
    setBusy(true);
    setStatus("");
    setRefused(false);
    setErrors({});
    const r = await transmitterApi.save(org, values);
    setBusy(false);
    if (r.status === 200) {
      setData(r.body);
      setValues(valuesOf(r.body));
      setStatus(fm(tm.saved));
      return;
    }
    const refusal = (r.body ?? {}) as TransmitterRefusal;
    const found: Partial<Record<TransmitterField, string>> = {};
    for (const [field, messages] of Object.entries(refusal.errors ?? {})) {
      if (messages?.[0] && field !== "__all__") found[field as TransmitterField] = messages[0];
    }
    setErrors(found);
    setRefused(true);
  };

  const describe = (field: TransmitterField, hint?: string) =>
    [errors[field] ? `${ids}-${field}-error` : "", hint ? `${ids}-${field}-hint` : ""]
      .filter(Boolean)
      .join(" ") || undefined;

  const input = (
    field: TransmitterField,
    label: string,
    options: { type?: string; hint?: string; maxLength?: number; autoComplete?: string } = {},
  ) => (
    <div className="flex flex-col gap-1">
      <label htmlFor={`${ids}-${field}`} className="text-sm font-semibold text-fg">
        {label}
      </label>
      <input
        id={`${ids}-${field}`}
        type={options.type ?? "text"}
        className={FIELD}
        value={values[field]}
        maxLength={options.maxLength}
        autoComplete={options.autoComplete ?? "off"}
        aria-invalid={errors[field] ? true : undefined}
        aria-describedby={describe(field, options.hint)}
        onChange={set(field)}
      />
      {options.hint ? (
        <p id={`${ids}-${field}-hint`} className="text-sm text-fg-muted">
          {options.hint}
        </p>
      ) : null}
      {errors[field] ? (
        <p id={`${ids}-${field}-error`} className="text-sm text-fg-danger">
          {errors[field]}
        </p>
      ) : null}
    </div>
  );

  const select = (field: "transmitter_type" | "language", label: string) => (
    <div className="flex flex-col gap-1">
      <label htmlFor={`${ids}-${field}`} className="text-sm font-semibold text-fg">
        {label}
      </label>
      <select
        id={`${ids}-${field}`}
        className={FIELD}
        value={values[field]}
        aria-invalid={errors[field] ? true : undefined}
        aria-describedby={describe(field)}
        onChange={set(field)}
      >
        {data.choices[field].map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.label}
          </option>
        ))}
      </select>
      {errors[field] ? (
        <p id={`${ids}-${field}-error`} className="text-sm text-fg-danger">
          {errors[field]}
        </p>
      ) : null}
    </div>
  );

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex max-w-2xl flex-col gap-4 rounded-lg border border-border bg-surface p-6"
      data-transmitter-settings=""
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-col gap-1">
          <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
            {fm(tm.title)}
          </h2>
          <p className="text-sm text-fg-muted">{fm(tm.intro)}</p>
        </div>
        <span
          className="rounded-full border border-border px-3 py-1 text-xs font-semibold text-fg"
          data-transmitter-state={data.complete ? "complete" : "incomplete"}
        >
          <span aria-hidden="true">{data.complete ? ICON.ok : ICON.check} </span>
          {data.complete ? fm(tm.complete) : fm(tm.incomplete, { count: data.missing.length })}
        </span>
      </div>
      {!data.saved ? <p className="text-sm text-fg-muted">{fm(tm.notSaved)}</p> : null}
      {input("transmitter_number", fm(tm.number), { hint: fm(tm.numberHint), maxLength: 15 })}
      {data.number_kind ? (
        <p className="text-sm text-fg-muted" data-number-kind={data.number_kind}>
          {fm(tm.numberKind, { kind: data.number_kind })}
        </p>
      ) : null}
      {select("transmitter_type", fm(tm.type))}
      {input("transmitter_name", fm(tm.name), {
        hint: fm(tm.maxLength, { max: 35 }),
        maxLength: 35,
        autoComplete: "organization",
      })}
      {select("language", fm(tm.language))}
      <fieldset className="flex flex-col gap-4">
        <legend className="mb-2 text-base font-semibold text-fg">{fm(tm.contact)}</legend>
        {input("contact_name", fm(tm.contactName), { maxLength: 35, autoComplete: "name" })}
        <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
          {input("contact_phone", fm(tm.contactPhone), { type: "tel", autoComplete: "tel" })}
          {input("contact_extension", fm(tm.contactExtension), { maxLength: 12 })}
        </div>
        {input("contact_email", fm(tm.contactEmail), {
          type: "email",
          maxLength: 60,
          autoComplete: "email",
        })}
        {input("contact_email_2", fm(tm.contactEmail2), { type: "email", maxLength: 60 })}
      </fieldset>
      {refused ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(tm.failed)}
        </p>
      ) : null}
      {status ? (
        <p role="status" className="text-sm text-fg-success">
          {status}
        </p>
      ) : null}
      <div className="flex justify-end">
        <Button variant="primary" disabled={busy} onClick={() => void save()}>
          {fm(tm.save)}
        </Button>
      </div>
    </section>
  );
}
