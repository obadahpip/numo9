"use client";

/**
 * Statutory holiday calendar editor (N-13-T11, wireframe n13-470), `/o/:org/payroll/settings/
 * holidays`: one province or territory (or Federal) and year at a time — the confirmation chip
 * ("Seeded from … · client to confirm" / "Confirmed by the client"), each holiday with its date,
 * the day off it moves to when it falls on a weekend, and its origin (⚖ Statutory / ★
 * Organisation, icon + word). "Add organisation holiday" and Edit open the form inline (name,
 * French name, date, day off, required reason); "Hide for us" hides a platform holiday for this
 * organisation only (reason required); hidden days are listed with "Show again". A year without a
 * calendar is named, never shown as an empty list. Without `payroll.holidays.manage` the page is
 * read-only (the server refuses changes anyway).
 */
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";
import { formatDay } from "@/payroll/runs/format";

import {
  fieldErrors,
  holidaysApi,
  JURISDICTIONS,
  type CalendarHoliday,
  type HolidayCalendar,
} from "./holidaysApi";
import { hm } from "./messages";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const BUTTON = "min-h-11 rounded-md border border-border px-3 text-sm text-fg";

type Editing =
  | { mode: "add" }
  | { mode: "edit"; holiday: CalendarHoliday }
  | { mode: "hide"; holiday: CalendarHoliday };

interface FormValues {
  name: string;
  name_fr: string;
  date: string;
  observed_on: string;
  reason: string;
}

function ChangeForm({
  org,
  jurisdiction,
  editing,
  onDone,
  onCancel,
}: Readonly<{
  org: string;
  jurisdiction: string;
  editing: Editing;
  onDone: () => void;
  onCancel: () => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const start: FormValues =
    editing.mode === "edit"
      ? {
          name: editing.holiday.name,
          name_fr: "",
          date: editing.holiday.date,
          observed_on: editing.holiday.observed_on,
          reason: editing.holiday.reason,
        }
      : { name: "", name_fr: "", date: "", observed_on: "", reason: "" };
  const [values, setValues] = useState<FormValues>(start);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const set = (key: keyof FormValues, value: string) =>
    setValues((current) => ({ ...current, [key]: value }));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    let answer;
    if (editing.mode === "hide") {
      answer = await holidaysApi.addChange(org, {
        jurisdiction,
        action: "hide",
        date: editing.holiday.date,
        reason: values.reason,
      });
    } else {
      const body: Record<string, unknown> = {
        name: values.name,
        date: values.date,
        observed_on: values.observed_on || null,
        reason: values.reason,
      };
      if (values.name_fr) body.name_fr = values.name_fr;
      answer =
        editing.mode === "edit" && editing.holiday.change
          ? await holidaysApi.updateChange(org, editing.holiday.change, body)
          : await holidaysApi.addChange(org, { ...body, jurisdiction, action: "add" });
    }
    setSaving(false);
    if (answer.status === 200 || answer.status === 201) {
      onDone();
      return;
    }
    setErrors({ ...fieldErrors(answer.body), _form: "1" });
  };

  const heading =
    editing.mode === "add"
      ? fm(hm.formAdd)
      : editing.mode === "edit"
        ? fm(hm.formEdit, { name: editing.holiday.name })
        : fm(hm.formHide, { name: editing.holiday.name });
  const field = (key: keyof FormValues, label: string, type = "text", required = false) => (
    <div className="flex flex-col gap-1 text-sm text-fg">
      <label htmlFor={`${id}-${key}`}>{label}</label>
      <input
        id={`${id}-${key}`}
        type={type}
        className={FIELD}
        value={values[key]}
        required={required}
        aria-invalid={Boolean(errors[key])}
        aria-describedby={errors[key] ? `${id}-${key}-error` : undefined}
        onChange={(e) => set(key, e.target.value)}
      />
      {errors[key] ? (
        <span id={`${id}-${key}-error`} className="text-sm text-fg-danger">
          {errors[key]}
        </span>
      ) : null}
    </div>
  );
  return (
    <form
      onSubmit={(event) => void submit(event)}
      aria-labelledby={`${id}-heading`}
      data-holiday-form=""
      className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
    >
      <h3 id={`${id}-heading`} className="text-base font-semibold text-fg">
        {heading}
      </h3>
      {errors._form ? (
        <p role="alert" className="text-sm text-fg-danger">
          {errors.non_field_errors ?? errors._ ?? fm(hm.notSaved)}
        </p>
      ) : null}
      {editing.mode !== "hide" ? (
        <>
          {field("name", fm(hm.name), "text", true)}
          {field("name_fr", fm(hm.nameFr))}
          {field("date", fm(hm.date), "date", true)}
          {field("observed_on", fm(hm.dayOff), "date")}
        </>
      ) : null}
      {field("reason", fm(hm.reason), "text", true)}
      <p className="text-sm text-fg-muted">{fm(hm.reasonHint)}</p>
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          disabled={saving}
          className="n9-press min-h-11 rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
        >
          {saving ? fm(hm.saving) : fm(hm.save)}
        </button>
        <button type="button" onClick={onCancel} className={BUTTON}>
          {fm(hm.cancel)}
        </button>
      </div>
    </form>
  );
}

export function HolidayCalendarEditor({
  org,
  canManage = true,
  initialJurisdiction = "ON",
  initialYear,
}: Readonly<{
  org: string;
  canManage?: boolean;
  initialJurisdiction?: string;
  initialYear?: number;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [jurisdiction, setJurisdiction] = useState(initialJurisdiction);
  const [year, setYear] = useState(initialYear ?? new Date().getFullYear());
  const [calendar, setCalendar] = useState<HolidayCalendar | null>(null);
  const [failed, setFailed] = useState(false);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [said, setSaid] = useState("");

  const load = useCallback(async () => {
    const answer = await holidaysApi.calendar(org, jurisdiction, year);
    if (answer.status === 200 && Array.isArray(answer.body?.holidays)) {
      setCalendar(answer.body);
      setFailed(false);
    } else {
      setFailed(true);
    }
  }, [org, jurisdiction, year]);

  useEffect(() => {
    void load();
  }, [load]);

  const done = () => {
    setEditing(null);
    setSaid(fm(hm.saved));
    void load();
  };
  const remove = async (change: string) => {
    const answer = await holidaysApi.removeChange(org, change);
    if (answer.status === 204 || answer.status === 200) done();
  };

  const day = (value: string) => formatDay(locale, value);
  const years = calendar?.years.length ? calendar.years : [year];
  const statutory = calendar?.holidays.filter((h) => h.origin === "platform").length ?? 0;
  const own = calendar?.holidays.filter((h) => h.origin === "organisation").length ?? 0;

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-4" data-holiday-editor="">
      <div className="flex flex-col gap-1">
        <h1 id={`${id}-title`} className="page-title">
          {fm(hm.title)}
        </h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(hm.intro)}</p>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1 text-sm text-fg">
          <label htmlFor={`${id}-jurisdiction`}>{fm(hm.jurisdiction)}</label>
          <select
            id={`${id}-jurisdiction`}
            className={FIELD}
            value={jurisdiction}
            onChange={(e) => {
              setEditing(null);
              setJurisdiction(e.target.value);
            }}
          >
            {JURISDICTIONS.map((code) => (
              <option key={code} value={code}>
                {fm(hm.jurisdictionOption, { code })}
              </option>
            ))}
          </select>
        </div>
        <div role="group" aria-label={fm(hm.year)} className="flex gap-1">
          {[...new Set([...years, year])].sort().map((y) => (
            <button
              key={y}
              type="button"
              aria-pressed={y === year}
              onClick={() => {
                setEditing(null);
                setYear(y);
              }}
              className={`${BUTTON} ${y === year ? "bg-tone-note font-semibold text-tone-ink" : ""}`}
            >
              {y}
            </button>
          ))}
        </div>
        {calendar?.calendar ? (
          <span
            data-confirmation=""
            className={`rounded-full border border-border px-3 py-1 text-sm ${
              calendar.calendar.client_confirmed ? "text-fg" : "text-fg-warning"
            }`}
          >
            {calendar.calendar.client_confirmed && calendar.calendar.confirmed_on
              ? fm(hm.confirmed, { date: day(calendar.calendar.confirmed_on) })
              : fm(hm.seeded, { source: calendar.calendar.source })}
          </span>
        ) : null}
        {canManage && calendar?.calendar ? (
          <button
            type="button"
            onClick={() => setEditing({ mode: "add" })}
            className="n9-press min-h-11 rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
          >
            {fm(hm.add)}
          </button>
        ) : null}
      </div>
      <p role="status" aria-live="polite" className="text-sm text-fg">
        {said}
      </p>
      {!canManage ? <p className="text-sm text-fg-muted">{fm(hm.readOnly)}</p> : null}
      {editing ? (
        <ChangeForm
          org={org}
          jurisdiction={jurisdiction}
          editing={editing}
          onDone={done}
          onCancel={() => setEditing(null)}
        />
      ) : null}
      {failed ? (
        <div role="alert" className="flex flex-col items-start gap-2 text-sm text-fg-danger">
          {fm(hm.unavailable)}
          <button type="button" className={BUTTON} onClick={() => void load()}>
            {fm(hm.retry)}
          </button>
        </div>
      ) : !calendar ? (
        <p role="status" className="text-sm text-fg-muted">
          {fm(hm.loading)}
        </p>
      ) : calendar.missing ? (
        <p
          role="note"
          data-missing-year=""
          className="rounded-md border border-border p-3 text-sm text-fg-warning"
        >
          {fm(hm.missing, { year: calendar.year })}
        </p>
      ) : (
        <>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">
                {fm(hm.caption, { jurisdiction: calendar.jurisdiction_label, year: calendar.year })}
              </caption>
              <thead>
                <tr className="border-b border-border text-fg-muted">
                  <th scope="col" className="p-2">
                    {fm(hm.colHoliday)}
                  </th>
                  <th scope="col" className="p-2">
                    {fm(hm.colDate)}
                  </th>
                  <th scope="col" className="p-2">
                    {fm(hm.colDayOff)}
                  </th>
                  <th scope="col" className="p-2">
                    {fm(hm.colOrigin)}
                  </th>
                  <th scope="col" className="p-2">
                    {fm(hm.colActions)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {calendar.holidays.map((h) => (
                  <tr
                    key={`${h.code}-${h.date}`}
                    data-holiday={h.code}
                    className={`border-b border-border ${h.origin === "organisation" ? "bg-surface-muted" : ""}`}
                  >
                    <th scope="row" className="p-2 font-medium text-fg">
                      {h.name}
                    </th>
                    <td className="p-2">{day(h.date)}</td>
                    <td className="p-2">
                      <span className={h.moved ? "font-semibold" : ""}>{day(h.observed_on)}</span>
                      {h.moved ? <span className="block text-fg-muted">{fm(hm.moved)}</span> : null}
                    </td>
                    <td className="p-2">
                      {h.origin === "organisation" ? fm(hm.organisation) : fm(hm.statutory)}
                      {h.reason ? <span className="block text-fg-muted">{h.reason}</span> : null}
                    </td>
                    <td className="p-2">
                      {!canManage ? null : h.origin === "organisation" && h.change ? (
                        <span className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            className={BUTTON}
                            aria-label={fm(hm.editFor, { name: h.name })}
                            onClick={() => setEditing({ mode: "edit", holiday: h })}
                          >
                            {fm(hm.edit)}
                          </button>
                          <button
                            type="button"
                            className={`${BUTTON} text-fg-danger`}
                            aria-label={fm(hm.removeFor, { name: h.name })}
                            onClick={() => void remove(h.change ?? "")}
                          >
                            {fm(hm.remove)}
                          </button>
                        </span>
                      ) : (
                        <button
                          type="button"
                          className={BUTTON}
                          aria-label={fm(hm.hideFor, { name: h.name })}
                          onClick={() => setEditing({ mode: "hide", holiday: h })}
                        >
                          {fm(hm.hide)}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-sm text-fg-muted">{fm(hm.count, { statutory, own })}</p>
          {calendar.hidden.length ? (
            <section aria-labelledby={`${id}-hidden`} className="flex flex-col gap-2">
              <h2 id={`${id}-hidden`} className="text-base font-semibold text-fg">
                {fm(hm.hiddenTitle)}
              </h2>
              <ul className="flex flex-col gap-2">
                {calendar.hidden.map((change) => (
                  <li
                    key={change.id}
                    data-hidden={change.code}
                    className="flex flex-wrap items-center gap-2 text-sm"
                  >
                    {fm(hm.hiddenItem, {
                      name: change.name,
                      date: day(change.date),
                      reason: change.reason,
                    })}
                    {canManage ? (
                      <button
                        type="button"
                        className={BUTTON}
                        aria-label={fm(hm.showAgainFor, { name: change.name })}
                        onClick={() => void remove(change.id)}
                      >
                        {fm(hm.showAgain)}
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      )}
    </section>
  );
}
