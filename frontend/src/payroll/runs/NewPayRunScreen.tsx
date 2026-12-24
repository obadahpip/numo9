"use client";

/**
 * New pay run — wizard step 1 before the run exists (N-02-T15, wireframe n02-440 markers 2–3),
 * `/o/:org/payroll/runs/new` (also `Alt+P`, N-02-T19): run type (regular or off-cycle); for a
 * regular run the pay schedule and the pay period — the next period pre-selected — with its pay
 * date (period end + offset, the schedule's holiday rule applied, why it moved, the 27th pay date
 * flagged); for an off-cycle run the pay date and what it's for (required for a correction).
 * "Create draft run" creates it (populated) and opens its step 1 with the pre-flight checklist.
 * Opened from the practice payroll page (N-10-T06) the due schedule and period come pre-selected
 * (`?schedule=<id>&period_start=<date>`; ignored when the organisation has no such schedule or
 * period).
 */
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useId, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { sm } from "../schedules/messages";
import { scheduleApi, type PayPeriod, type PaySchedule } from "../schedules/scheduleApi";
import { formatDay } from "./format";
import { pfm } from "./periodMessages";
import { RunStepper } from "./RunStepper";
import { isSummary, payRunsApi, refusalMessage, type NewRun } from "./runApi";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const TYPES: NewRun["run_type"][] = ["regular", "bonus", "termination", "correction"];

function isoDay(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function NewPayRunScreen({
  org,
  today = new Date(),
  navigate = (href) => window.location.assign(href),
  initialSchedule = "",
  initialPeriodStart = "",
}: Readonly<{
  org: string;
  today?: Date;
  navigate?: (href: string) => void;
  /** Pre-selected schedule and period start (N-10-T06: the practice payroll page). */
  initialSchedule?: string;
  initialPeriodStart?: string;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [schedules, setSchedules] = useState<PaySchedule[] | null>(null);
  const [runType, setRunType] = useState<NewRun["run_type"]>("regular");
  const [scheduleId, setScheduleId] = useState("");
  const [periods, setPeriods] = useState<PayPeriod[]>([]);
  const [periodStart, setPeriodStart] = useState("");
  const [payDate, setPayDate] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const todayIso = isoDay(today);

  useEffect(() => {
    void scheduleApi.list(org).then((answer) => {
      const found =
        answer.status === 200 && Array.isArray(answer.body?.results)
          ? answer.body.results.filter((s) => s.active)
          : [];
      setSchedules(found);
      const asked = found.find((s) => s.id === initialSchedule);
      setScheduleId((current) => current || (asked ?? found[0])?.id || "");
    });
  }, [org, initialSchedule]);

  useEffect(() => {
    if (!scheduleId) return;
    const from = new Date(today);
    from.setDate(from.getDate() - 45);
    void scheduleApi.periods(org, scheduleId, { from: isoDay(from), count: 8 }).then((answer) => {
      const found = answer.status === 200 ? (answer.body?.results ?? []) : [];
      setPeriods(found);
      const asked = scheduleId === initialSchedule ? initialPeriodStart : "";
      const next =
        found.find((p) => asked && p.start === asked) ??
        found.find((p) => p.pay_date >= todayIso) ??
        found[0];
      setPeriodStart(next?.start ?? "");
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `today` and the pre-selection are fixed for the screen
  }, [org, scheduleId, todayIso]);

  const schedule = schedules?.find((s) => s.id === scheduleId) ?? null;
  const period = periods.find((p) => p.start === periodStart) ?? null;
  const day = (value: string) => formatDay(locale, value);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    const body: NewRun =
      runType === "regular"
        ? { run_type: runType, schedule: scheduleId, period_start: periodStart }
        : { run_type: runType, pay_date: payDate, note, schedule: scheduleId || null };
    const answer = await payRunsApi.create(org, body);
    setBusy(false);
    if (answer.status === 201 && isSummary(answer.body)) {
      navigate(`/o/${org}/payroll/runs/${answer.body.id}`);
      return;
    }
    setError(refusalMessage(answer.body) || fm(pfm.notCreated));
  };

  return (
    <div className="flex flex-col gap-4 p-6" data-new-pay-run="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pfm.newTitle)}</h1>
      <RunStepper current={1} />
      <form
        onSubmit={(event) => void submit(event)}
        className="flex max-w-2xl flex-col gap-4 rounded-lg border border-border bg-surface p-4"
        aria-label={fm(pfm.newTitle)}
      >
        {error ? (
          <p role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-semibold text-fg">{fm(pfm.runType)}</legend>
          <div className="flex flex-wrap gap-3">
            {TYPES.map((type) => (
              <label key={type} className="flex min-h-11 items-center gap-2 text-sm text-fg">
                <input
                  type="radio"
                  name={`${id}-type`}
                  value={type}
                  checked={runType === type}
                  onChange={() => setRunType(type)}
                />
                {fm(pfm.runTypeOption, { type })}
              </label>
            ))}
          </div>
          <p className="text-sm text-fg-muted">{fm(pfm.offCycleHint)}</p>
        </fieldset>
        {schedules !== null && schedules.length === 0 && runType === "regular" ? (
          <p className="flex flex-wrap gap-1 text-sm text-fg">
            {fm(pfm.noSchedule)}
            <Link
              href={`/o/${org}/payroll/settings#pay-schedules`}
              className="text-fg-link underline"
            >
              {fm(pfm.settingsLink)}
            </Link>
          </p>
        ) : null}
        {schedules && schedules.length > 0 ? (
          <div className="flex flex-col gap-1 text-sm text-fg">
            <label htmlFor={`${id}-schedule`}>{fm(pfm.schedule)}</label>
            <select
              id={`${id}-schedule`}
              className={FIELD}
              value={scheduleId}
              onChange={(e) => setScheduleId(e.target.value)}
            >
              {schedules.map((s) => (
                <option key={s.id} value={s.id ?? ""}>
                  {fm(pfm.scheduleOption, { name: s.name, periods: s.periods_per_year })}
                </option>
              ))}
            </select>
          </div>
        ) : null}
        {runType === "regular" && periods.length > 0 ? (
          <>
            <div className="flex flex-col gap-1 text-sm text-fg">
              <label htmlFor={`${id}-period`}>{fm(pfm.period)}</label>
              <select
                id={`${id}-period`}
                className={FIELD}
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
              >
                {periods.map((p) => (
                  <option key={p.start} value={p.start}>
                    {fm(pfm.periodOption, {
                      start: day(p.start),
                      end: day(p.end),
                      number: p.number,
                      total: p.pay_dates_in_year,
                    })}
                  </option>
                ))}
              </select>
            </div>
            {period ? (
              <div className="flex flex-col gap-1 text-sm" data-pay-date-info={period.pay_date}>
                <p className="text-fg">
                  <span className="font-semibold">{fm(pfm.payDate)}</span> {day(period.pay_date)}
                </p>
                {schedule ? (
                  <p className="text-fg-muted">
                    {fm(pfm.payDateRule, {
                      offset: schedule.pay_date_offset_days,
                      rule: schedule.holiday_rule,
                    })}
                  </p>
                ) : null}
                {period.adjusted ? (
                  <p className="text-fg">
                    {period.moved_because === "holiday"
                      ? fm(sm.movedHoliday, {
                          nominal: day(period.nominal_pay_date),
                          holiday: period.holiday,
                        })
                      : fm(sm.movedWeekend, { nominal: day(period.nominal_pay_date) })}
                  </p>
                ) : null}
                {period.extra ? (
                  <p role="note" className="font-medium text-fg-warning">
                    {fm(pfm.extraPeriod, {
                      number: period.number,
                      total: period.pay_dates_in_year,
                      year: period.pay_date.slice(0, 4),
                      periods: period.periods_per_year,
                    })}
                  </p>
                ) : null}
                {period.calendar_missing ? (
                  <p className="text-fg-warning">
                    {fm(sm.calendarMissing, { year: period.pay_date.slice(0, 4) })}
                  </p>
                ) : null}
                <p className="text-fg-muted">
                  {fm(pfm.tablesByPayDate, { payDate: day(period.pay_date) })}
                </p>
              </div>
            ) : null}
          </>
        ) : null}
        {runType !== "regular" ? (
          <>
            <div className="flex flex-col gap-1 text-sm text-fg">
              <label htmlFor={`${id}-paydate`}>{fm(pfm.offCyclePayDate)}</label>
              <input
                id={`${id}-paydate`}
                type="date"
                required
                className={FIELD}
                value={payDate}
                onChange={(e) => setPayDate(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1 text-sm text-fg">
              <label htmlFor={`${id}-note`}>{fm(pfm.note)}</label>
              <input
                id={`${id}-note`}
                className={FIELD}
                value={note}
                maxLength={500}
                required={runType === "correction"}
                aria-describedby={`${id}-note-hint`}
                onChange={(e) => setNote(e.target.value)}
              />
              <span id={`${id}-note-hint`} className="text-fg-muted">
                {fm(pfm.noteHint)}
              </span>
            </div>
          </>
        ) : null}
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={busy || (runType === "regular" && !periodStart)}
            className="min-h-11 rounded-md bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover disabled:opacity-50"
          >
            {busy ? fm(pfm.creating) : fm(pfm.create)}
          </button>
        </div>
      </form>
    </div>
  );
}
