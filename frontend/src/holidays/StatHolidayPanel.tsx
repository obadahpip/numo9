"use client";

/**
 * "Statutory holidays in this period" (N-13-T11, wireframe n13-471) — shown on step 2 of the
 * pay-run wizard when the period holds a statutory holiday of a province in the run (nothing is
 * shown otherwise): the holidays with their day off and provinces; each employee's eligibility in
 * words with an icon (never colour alone) and the reason with its day, the formula from the
 * stat-pay rule data with its arithmetic, the holiday pay (or "In salary" for a salaried
 * employee), hours worked on the holiday and the premium; an amber "Review" note while a province's
 * rule isn't confirmed by the client, provinces without a rule and missing calendars named; the
 * totals; "Open holiday calendar".
 *
 * On a draft or calculated run a person who prepares runs records, per employee and holiday, the
 * hours worked on the holiday, a substitute day (where the rule allows it) and the days absent
 * without reason (`PUT …/stat-holidays/attendance`); the run becomes stale and Recalculate updates
 * the stub lines "Statutory holiday pay" and "Holiday premium". `onChanged` lets the wizard
 * reload the run (summary rail, stale flag).
 */
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { formatDay, formatMoney } from "@/payroll/runs/format";

import {
  fieldErrors,
  holidaysApi,
  isPanel,
  type PanelRow,
  type StatHolidayPanelData,
} from "./holidaysApi";
import { hm } from "./messages";

const FIELD = "min-h-11 w-24 rounded-md border border-border bg-surface px-2 text-sm text-fg";

function AttendanceEditor({
  org,
  run,
  row,
  onSaved,
}: Readonly<{
  org: string;
  run: string;
  row: PanelRow;
  onSaved: (panel: StatHolidayPanelData) => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [hours, setHours] = useState(row.hours_worked);
  const [substitute, setSubstitute] = useState(row.substitute_day);
  const [absent, setAbsent] = useState(row.absent_days.join(", "));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const names = { name: row.worker.name, holiday: row.holiday_name };

  const save = async () => {
    setSaving(true);
    const answer = await holidaysApi.attendance(org, run, {
      worker: row.worker.id,
      holiday: row.holiday,
      hours_worked: hours || "0",
      substitute_day: substitute,
      absent_days: absent
        .split(",")
        .map((d) => d.trim())
        .filter(Boolean),
    });
    setSaving(false);
    if (answer.status === 200 && isPanel(answer.body)) {
      setError("");
      onSaved(answer.body);
      return;
    }
    const errors = fieldErrors(answer.body);
    setError(Object.values(errors)[0] ?? fm(hm.notSaved));
  };

  return (
    <div className="flex flex-wrap items-end gap-2" data-attendance={row.worker.id}>
      <input
        id={`${id}-hours`}
        type="number"
        min={0}
        max={24}
        step="0.25"
        inputMode="decimal"
        className={FIELD}
        value={hours}
        aria-label={fm(hm.hoursFor, names)}
        onChange={(e) => setHours(e.target.value)}
      />
      {row.substitute_allowed ? (
        <label className="flex min-h-11 items-center gap-1 text-sm text-fg">
          <input
            type="checkbox"
            checked={substitute}
            onChange={(e) => setSubstitute(e.target.checked)}
          />
          {fm(hm.substituteFor)}
        </label>
      ) : null}
      <label className="flex flex-col gap-1 text-sm text-fg">
        <span>{fm(hm.absentBefore)}</span>
        <input
          type="text"
          className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg"
          value={absent}
          aria-label={fm(hm.absentFor, names)}
          onChange={(e) => setAbsent(e.target.value)}
        />
      </label>
      <button
        type="button"
        disabled={saving}
        onClick={() => void save()}
        className="min-h-11 rounded-md border border-border px-3 text-sm text-fg"
      >
        {saving ? fm(hm.saving) : fm(hm.saveRow, { name: row.worker.name })}
      </button>
      {error ? (
        <span role="alert" className="text-sm text-fg-danger">
          {error}
        </span>
      ) : null}
    </div>
  );
}

export function StatHolidayPanel({
  org,
  runId,
  canPrepare = true,
  onChanged,
}: Readonly<{
  org: string;
  runId: string;
  canPrepare?: boolean;
  onChanged?: () => void;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [panel, setPanel] = useState<StatHolidayPanelData | null>(null);

  const load = useCallback(async () => {
    const answer = await holidaysApi.panel(org, runId);
    setPanel(answer.status === 200 && isPanel(answer.body) ? answer.body : null);
  }, [org, runId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!panel || (!panel.holidays.length && !panel.missing_calendars.length)) return null;

  const money = (value: string) => formatMoney(locale, value);
  const day = (value: string) => formatDay(locale, value);
  const editable = canPrepare && panel.editable;
  const saved = (next: StatHolidayPanelData) => {
    setPanel(next);
    onChanged?.();
  };

  return (
    <section
      aria-labelledby={`${id}-title`}
      data-stat-holiday-panel=""
      className="mt-6 flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
          {fm(hm.panelTitle)}
        </h2>
        <span className="text-sm text-fg-muted">
          {fm(hm.panelSummary, { count: panel.holidays.length, eligible: panel.eligible })}
        </span>
      </div>
      <ul className="flex flex-wrap gap-2">
        {panel.holidays.map((h) => (
          <li
            key={h.observed_on}
            data-period-holiday={h.code}
            className="rounded-md border border-border px-3 py-1 text-sm text-fg"
          >
            {fm(hm.panelHoliday, {
              name: h.name,
              date: day(h.date),
              moved: String(h.date !== h.observed_on),
              dayOff: day(h.observed_on),
              provinces: h.provinces.join(" · "),
            })}
          </li>
        ))}
      </ul>
      {panel.missing_calendars.map((m) => (
        <p key={`${m.jurisdiction}-${m.year}`} role="note" className="text-sm text-fg-warning">
          {fm(hm.missingCalendar, { year: m.year, jurisdiction: m.jurisdiction })}
        </p>
      ))}
      {panel.rows.length ? (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">{fm(hm.panelCaption)}</caption>
            <thead>
              <tr className="border-b border-border text-fg-muted">
                <th scope="col" className="p-2">
                  {fm(hm.colEmployee)}
                </th>
                <th scope="col" className="p-2">
                  {fm(hm.colProvince)}
                </th>
                <th scope="col" className="p-2">
                  {fm(hm.colEligible)}
                </th>
                <th scope="col" className="p-2">
                  {fm(hm.colFormula)}
                </th>
                <th scope="col" className="p-2 text-right">
                  {fm(hm.colHolidayPay)}
                </th>
                <th scope="col" className="p-2">
                  {fm(hm.colWorked)}
                </th>
                <th scope="col" className="p-2 text-right">
                  {fm(hm.colPremium)}
                </th>
              </tr>
            </thead>
            <tbody>
              {panel.rows.map((row) => (
                <tr
                  key={`${row.worker.id}-${row.holiday}`}
                  data-panel-row={row.status}
                  className="border-b border-border align-top"
                >
                  <th scope="row" className="p-2 font-medium text-fg">
                    {row.worker.name}
                    <span className="block font-normal text-fg-muted">{row.holiday_name}</span>
                  </th>
                  <td className="p-2">{row.province}</td>
                  <td className="p-2">
                    <span
                      className={
                        row.status === "eligible"
                          ? "text-fg-success"
                          : row.status === "pending"
                            ? "text-fg-muted"
                            : "text-fg-danger"
                      }
                    >
                      {fm(hm.status, { status: row.status })}
                    </span>
                    {row.reasons.map((r) => (
                      <span key={r.code} className="block text-fg-muted">
                        {r.message}
                      </span>
                    ))}
                  </td>
                  <td className="p-2 font-mono text-xs">{row.formula}</td>
                  <td className="p-2 text-right">
                    {row.in_salary
                      ? fm(hm.inSalary, { amount: money(row.computed ?? "0") })
                      : money(row.holiday_pay)}
                  </td>
                  <td className="p-2">
                    {editable ? (
                      <AttendanceEditor org={org} run={runId} row={row} onSaved={saved} />
                    ) : (
                      row.hours_worked
                    )}
                  </td>
                  <td className="p-2 text-right">
                    {money(row.premium)}
                    {row.premium_formula ? (
                      <span className="block text-xs text-fg-muted">{row.premium_formula}</span>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="font-semibold text-fg">
                <th scope="row" colSpan={4} className="p-2">
                  {fm(hm.total)}
                </th>
                <td className="p-2 text-right" data-total-holiday-pay="">
                  {money(panel.totals.holiday_pay)}
                </td>
                <td />
                <td className="p-2 text-right" data-total-premium="">
                  {money(panel.totals.premium)}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      ) : null}
      {panel.unconfirmed.length ? (
        <p
          role="note"
          data-unconfirmed=""
          className="rounded-md bg-surface-warning p-2 text-sm text-fg"
        >
          {fm(hm.unconfirmed, { provinces: panel.unconfirmed.join(", ") })}
        </p>
      ) : null}
      {panel.no_rule.length ? (
        <p role="note" className="text-sm text-fg-warning">
          {fm(hm.noRule, { provinces: panel.no_rule.join(", ") })}
        </p>
      ) : null}
      {panel.stale ? (
        <p role="status" className="text-sm text-fg">
          {fm(hm.stale)}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="text-fg-muted">{fm(hm.stubLines)}</span>
        <Link
          href={`/o/${org}/payroll/settings/holidays`}
          className="font-semibold text-fg underline underline-offset-2"
        >
          {fm(hm.openCalendar)}
        </Link>
      </div>
    </section>
  );
}
