"use client";

/**
 * Pay schedules (N-02-T14), a section of payroll settings (`#pay-schedules`): the schedules with
 * their frequency (and periods a year), next pay date and employee count; "Add pay schedule" and
 * Edit open the form inline (never a modal) — name, frequency, first day of a pay period, days
 * from period end to pay date, the weekend / statutory holiday rule, whose holidays count, active.
 *
 * The **preview** lists the next 6 pay dates as the form stands (`POST /schedules/preview`,
 * debounced; nothing saved): each with its period, its rank in the year, why it moved (holiday
 * name or weekend, with the nominal date) and the 27th (53rd) pay date flagged; a banner names the
 * years with one pay date more than usual (income tax still annualised over 26 — T4127) and a year
 * without a holiday calendar is said, never read as "no holidays".
 *
 * Frequency and first day can't change once pay runs use a schedule (the server refuses too).
 * People without `payroll.schedules.manage` see the list read-only.
 */
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";
import { pm } from "@/people/messages";
import { PROVINCES } from "@/people/api";

import { formatDay, formatPeriod } from "../runs/format";
import { sm } from "./messages";
import {
  FREQUENCIES,
  HOLIDAY_RULES,
  isSchedule,
  scheduleApi,
  type FieldErrors,
  type PayPeriod,
  type PaySchedule,
  type ScheduleInput,
} from "./scheduleApi";

export const PREVIEW_DEBOUNCE_MS = 300;
const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

const BLANK: ScheduleInput = {
  name: "",
  frequency: "biweekly",
  anchor_date: "",
  pay_date_offset_days: 0,
  holiday_rule: "previous",
  holiday_jurisdiction: "",
  active: true,
};

function inputOf(schedule: PaySchedule): ScheduleInput {
  return {
    name: schedule.name,
    frequency: schedule.frequency,
    anchor_date: schedule.anchor_date,
    pay_date_offset_days: schedule.pay_date_offset_days,
    holiday_rule: schedule.holiday_rule,
    holiday_jurisdiction: schedule.holiday_jurisdiction,
    active: schedule.active,
  };
}

/** The preview list of pay dates (also used by the run's period step). */
export function PayDatePreview({
  periods,
  extraYears = [],
  periodsPerYear,
  title,
}: Readonly<{
  periods: PayPeriod[];
  extraYears?: number[];
  periodsPerYear?: number;
  title?: string;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const day = (value: string) => formatDay(locale, value);
  return (
    <section
      aria-labelledby={`${id}-title`}
      data-pay-date-preview=""
      className="flex flex-col gap-2"
    >
      <h3 id={`${id}-title`} className="text-base font-semibold text-fg">
        {title ?? fm(sm.previewTitle)}
      </h3>
      {extraYears.length > 0 && periodsPerYear ? (
        <p role="note" className="rounded-md border border-border p-2 text-sm text-fg-warning">
          {fm(sm.extraYears, {
            years: extraYears.join(", "),
            count: extraYears.length,
            periods: periodsPerYear,
          })}
        </p>
      ) : null}
      <ol className="flex flex-col gap-2">
        {periods.map((p) => (
          <li
            key={p.start}
            data-pay-date={p.pay_date}
            className="rounded-md border border-border p-2 text-sm"
          >
            <span className="font-semibold text-fg">
              {fm(sm.previewItem, {
                payDate: day(p.pay_date),
                start: day(p.start),
                end: day(p.end),
              })}
            </span>
            <span className="block text-fg-muted">
              {fm(sm.previewNumber, {
                number: p.number,
                total: p.pay_dates_in_year,
                year: p.pay_date.slice(0, 4),
              })}
            </span>
            {p.adjusted ? (
              <span className="block text-fg">
                {p.moved_because === "holiday"
                  ? fm(sm.movedHoliday, { nominal: day(p.nominal_pay_date), holiday: p.holiday })
                  : fm(sm.movedWeekend, { nominal: day(p.nominal_pay_date) })}
              </span>
            ) : null}
            {p.extra ? (
              <span className="block font-medium text-fg-warning" data-extra-pay-date="">
                {fm(sm.extraPayDate, { total: p.pay_dates_in_year })}
              </span>
            ) : null}
            {p.calendar_missing ? (
              <span className="block text-fg-warning">
                {fm(sm.calendarMissing, { year: p.pay_date.slice(0, 4) })}
              </span>
            ) : null}
          </li>
        ))}
      </ol>
    </section>
  );
}

function ScheduleForm({
  org,
  editing,
  onSaved,
  onArchived,
  onCancel,
}: Readonly<{
  org: string;
  editing: PaySchedule | null;
  onSaved: (schedule: PaySchedule) => void;
  onArchived: (schedule: PaySchedule) => void;
  onCancel: () => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [values, setValues] = useState<ScheduleInput>(editing ? inputOf(editing) : BLANK);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [failed, setFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [preview, setPreview] = useState<PaySchedule | null>(editing);
  const frozen = Boolean(editing?.has_runs);

  useEffect(() => {
    if (!values.anchor_date) {
      setPreview(null);
      return;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      void scheduleApi.preview(org, { ...values, name: values.name || "Preview" }).then((r) => {
        if (cancelled) return;
        setPreview(r.status === 200 && isSchedule(r.body) ? r.body : null);
      });
    }, PREVIEW_DEBOUNCE_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [org, values]);

  const set = <K extends keyof ScheduleInput>(key: K, value: ScheduleInput[K]) =>
    setValues((current) => ({ ...current, [key]: value }));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    const body: Partial<ScheduleInput> = { ...values };
    if (frozen) {
      delete body.frequency;
      delete body.anchor_date;
    }
    const result = editing?.id
      ? await scheduleApi.update(org, editing.id, body)
      : await scheduleApi.create(org, values);
    setSaving(false);
    if ((result.status === 200 || result.status === 201) && isSchedule(result.body)) {
      onSaved(result.body);
      return;
    }
    setFailed(true);
    setErrors(result.status === 400 ? (result.body as FieldErrors) : {});
  };

  const archive = async () => {
    if (!editing?.id) return;
    const result = await scheduleApi.archive(org, editing.id);
    if (result.status === 204 || result.status === 200) onArchived(editing);
  };

  const error = (key: keyof FieldErrors) =>
    errors[key]?.length ? (
      <span id={`${id}-${key}-error`} className="text-sm text-fg-danger">
        {errors[key]?.[0]}
      </span>
    ) : null;
  const described = (key: keyof FieldErrors, hint?: string) =>
    [errors[key]?.length ? `${id}-${key}-error` : "", hint ?? ""].filter(Boolean).join(" ") ||
    undefined;

  return (
    <form
      onSubmit={(event) => void submit(event)}
      aria-labelledby={`${id}-heading`}
      data-schedule-form=""
      className="grid gap-6 rounded-lg border border-border bg-surface p-4 lg:grid-cols-[1fr_22rem]"
    >
      <div className="flex flex-col gap-3">
        <h3 id={`${id}-heading`} className="text-base font-semibold text-fg">
          {editing ? fm(sm.formEdit, { name: editing.name }) : fm(sm.formNew)}
        </h3>
        {failed ? (
          <p role="alert" className="text-sm text-fg-danger">
            {errors.non_field_errors?.[0] ?? fm(sm.notSaved)}
          </p>
        ) : null}
        <div className="flex flex-col gap-1 text-sm text-fg">
          <label htmlFor={`${id}-name`}>{fm(sm.name)}</label>
          <input
            id={`${id}-name`}
            className={FIELD}
            value={values.name}
            required
            maxLength={100}
            aria-invalid={Boolean(errors.name?.length)}
            aria-describedby={described("name")}
            onChange={(e) => set("name", e.target.value)}
          />
          {error("name")}
        </div>
        <div className="flex flex-col gap-1 text-sm text-fg">
          <label htmlFor={`${id}-frequency`}>{fm(sm.frequency)}</label>
          <select
            id={`${id}-frequency`}
            className={FIELD}
            value={values.frequency}
            disabled={frozen}
            aria-describedby={described("frequency", frozen ? `${id}-frozen` : undefined)}
            onChange={(e) => set("frequency", e.target.value as ScheduleInput["frequency"])}
          >
            {FREQUENCIES.map((f) => (
              <option key={f} value={f}>
                {fm(sm.frequencyOption, { frequency: f })}
              </option>
            ))}
          </select>
          {error("frequency")}
        </div>
        <div className="flex flex-col gap-1 text-sm text-fg">
          <label htmlFor={`${id}-anchor`}>{fm(sm.anchor)}</label>
          <input
            id={`${id}-anchor`}
            type="date"
            className={FIELD}
            value={values.anchor_date}
            required
            disabled={frozen}
            aria-invalid={Boolean(errors.anchor_date?.length)}
            aria-describedby={described("anchor_date", `${id}-anchor-hint`)}
            onChange={(e) => set("anchor_date", e.target.value)}
          />
          <span id={`${id}-anchor-hint`} className="text-fg-muted">
            {fm(sm.anchorHint)}
          </span>
          {error("anchor_date")}
        </div>
        {frozen ? (
          <p id={`${id}-frozen`} className="text-sm text-fg-muted">
            {fm(sm.frozen)}
          </p>
        ) : null}
        <div className="flex flex-col gap-1 text-sm text-fg">
          <label htmlFor={`${id}-offset`}>{fm(sm.offset)}</label>
          <input
            id={`${id}-offset`}
            type="number"
            min={-7}
            max={31}
            className={FIELD}
            value={values.pay_date_offset_days}
            aria-invalid={Boolean(errors.pay_date_offset_days?.length)}
            aria-describedby={described("pay_date_offset_days", `${id}-offset-hint`)}
            onChange={(e) => set("pay_date_offset_days", Number(e.target.value))}
          />
          <span id={`${id}-offset-hint`} className="text-fg-muted">
            {fm(sm.offsetHint)}
          </span>
          {error("pay_date_offset_days")}
        </div>
        <div className="flex flex-col gap-1 text-sm text-fg">
          <label htmlFor={`${id}-rule`}>{fm(sm.holidayRule)}</label>
          <select
            id={`${id}-rule`}
            className={FIELD}
            value={values.holiday_rule}
            onChange={(e) => set("holiday_rule", e.target.value as ScheduleInput["holiday_rule"])}
          >
            {HOLIDAY_RULES.map((rule) => (
              <option key={rule} value={rule}>
                {fm(sm.holidayRuleOption, { rule })}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1 text-sm text-fg">
          <label htmlFor={`${id}-jurisdiction`}>{fm(sm.jurisdiction)}</label>
          <select
            id={`${id}-jurisdiction`}
            className={FIELD}
            value={values.holiday_jurisdiction}
            onChange={(e) => set("holiday_jurisdiction", e.target.value)}
          >
            <option value="">{fm(sm.jurisdictionDefault)}</option>
            {PROVINCES.map((code) => (
              <option key={code} value={code}>
                {fm(pm.province, { code })}
              </option>
            ))}
          </select>
        </div>
        <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
          <input
            type="checkbox"
            checked={values.active}
            onChange={(e) => set("active", e.target.checked)}
          />
          {fm(sm.active)}
        </label>
        <div className="flex flex-wrap gap-2">
          <button
            type="submit"
            disabled={saving}
            className="n9-press min-h-11 rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
          >
            {saving ? fm(sm.saving) : fm(sm.save)}
          </button>
          <button
            type="button"
            onClick={onCancel}
            className="min-h-11 rounded-md border border-border px-4 text-sm text-fg"
          >
            {fm(sm.cancel)}
          </button>
          {editing?.id ? (
            confirming ? (
              <span className="flex flex-wrap items-center gap-2 text-sm text-fg" role="group">
                {fm(sm.archiveConfirm, { name: editing.name })}
                <button
                  type="button"
                  onClick={() => void archive()}
                  className="min-h-11 rounded-md border border-border px-4 text-sm font-semibold text-fg-danger"
                >
                  {fm(sm.archive)}
                </button>
              </span>
            ) : (
              <button
                type="button"
                onClick={() => setConfirming(true)}
                className="min-h-11 rounded-md border border-border px-4 text-sm text-fg-danger"
              >
                {fm(sm.archive)}
              </button>
            )
          ) : null}
        </div>
      </div>
      <div aria-live="polite">
        {preview ? (
          <PayDatePreview
            periods={preview.upcoming}
            extraYears={preview.extra_period_years}
            periodsPerYear={preview.periods_per_year}
          />
        ) : (
          <p className="n9-none">{fm(sm.previewEmpty)}</p>
        )}
      </div>
    </form>
  );
}

export function PaySchedulesPanel({
  org,
  canManage = true,
}: Readonly<{ org: string; canManage?: boolean }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [schedules, setSchedules] = useState<PaySchedule[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [editing, setEditing] = useState<PaySchedule | "new" | null>(null);
  const [said, setSaid] = useState("");

  const load = useCallback(async () => {
    const result = await scheduleApi.list(org);
    if (result.status === 200 && Array.isArray(result.body?.results)) {
      setSchedules(result.body.results);
      setFailed(false);
    } else setFailed(true);
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  const saved = (schedule: PaySchedule) => {
    setEditing(null);
    setSaid(fm(sm.saved, { name: schedule.name }));
    void load();
  };
  const archived = (schedule: PaySchedule) => {
    setEditing(null);
    setSaid(fm(sm.archived, { name: schedule.name }));
    void load();
  };

  return (
    <section
      id="pay-schedules"
      aria-labelledby={`${id}-title`}
      data-pay-schedules=""
      className="flex flex-col gap-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id={`${id}-title`} className="text-xl font-semibold text-fg">
          {fm(sm.title)}
        </h2>
        {canManage && editing === null ? (
          <button
            type="button"
            onClick={() => setEditing("new")}
            className="n9-press min-h-11 rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
          >
            {fm(sm.add)}
          </button>
        ) : null}
      </div>
      <p className="text-sm text-fg-muted">{fm(sm.intro)}</p>
      {!canManage ? <p className="text-sm text-fg-muted">{fm(sm.readOnly)}</p> : null}
      <p role="status" className="sr-only">
        {said}
      </p>
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(sm.unavailable)}
        </p>
      ) : schedules === null ? (
        <p role="status" className="text-sm text-fg-muted">
          {fm(sm.loading)}
        </p>
      ) : schedules.length === 0 ? (
        <p className="n9-none">{fm(sm.empty)}</p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-border text-fg-muted">
                <th scope="col" className="py-2 pr-3 font-medium">
                  {fm(sm.colName)}
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  {fm(sm.colFrequency)}
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  {fm(sm.colNext)}
                </th>
                <th scope="col" className="py-2 pr-3 text-right font-medium">
                  {fm(sm.colEmployees)}
                </th>
                <th scope="col" className="py-2">
                  <span className="sr-only">{fm(sm.edit, { name: "" })}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {schedules.map((s) => {
                const next = s.upcoming[0];
                return (
                  <tr key={s.id} className="border-b border-border" data-schedule-row={s.id}>
                    <th scope="row" className="py-2 pr-3 font-semibold text-fg">
                      {s.name}
                      {!s.active ? (
                        <span className="ml-2 rounded-full border border-border px-2 text-xs font-normal">
                          {fm(sm.inactive)}
                        </span>
                      ) : null}
                    </th>
                    <td className="py-2 pr-3 text-fg">
                      {fm(sm.frequencyCell, {
                        frequency: s.frequency_label,
                        periods: s.periods_per_year,
                      })}
                    </td>
                    <td className="py-2 pr-3 text-fg">
                      {next ? (
                        <span title={formatPeriod(locale, next.start, next.end)}>
                          {formatDay(locale, next.pay_date)}
                        </span>
                      ) : null}
                    </td>
                    <td className="py-2 pr-3 text-right tabular-nums text-fg">
                      {s.employees ?? 0}
                    </td>
                    <td className="py-2 text-right">
                      {canManage ? (
                        <button
                          type="button"
                          onClick={() => setEditing(s)}
                          className="min-h-11 rounded-md px-3 text-sm text-fg-link underline"
                        >
                          {fm(sm.edit, { name: s.name })}
                        </button>
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {editing !== null ? (
        <ScheduleForm
          key={editing === "new" ? "new" : (editing.id ?? "edit")}
          org={org}
          editing={editing === "new" ? null : editing}
          onSaved={saved}
          onArchived={archived}
          onCancel={() => setEditing(null)}
        />
      ) : null}
    </section>
  );
}
