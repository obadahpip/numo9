"use client";

/**
 * Remittances (N-07-T13, wireframe N-07.1), `/o/:org/payroll/remittances`: the remitter profile
 * (RP account, type, since), **Record payment…** beside **Pay from Numo9** — visible but disabled,
 * explained "Pay from Numo9 — available in Tax payments" (G-09) —, then two views:
 *
 * - **Calendar** — a month grid with today and each remittance due date (period, amount, status
 *   chip with icon + word; a period without a posted run says so), previous / next month;
 * - **List** — period, due date (moved past a weekend or holiday, or "holidays not checked"),
 *   amount, still to remit, status; a row opens the PD7A-style summary.
 *
 * Without a remitter profile: the empty state with **Set remitter type** (people who may manage).
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney, formatPeriod } from "../runs/format";
import { rmm } from "./messages";
import { remittanceApi, type CalendarPeriod, type RemittanceList } from "./remittanceApi";
import { RemitterTypeForm } from "./RemitterTypeForm";
import { StatusChip } from "./StatusChip";

const PREV = "\u2039";
const NEXT = "\u203A";
const SPACE = " ";
const ICON_CHECK = "\u26A0";

type View = "calendar" | "list";

function monthOf(day: string): string {
  return day.slice(0, 7);
}

function shiftMonth(month: string, by: number): string {
  const year = Number(month.slice(0, 4));
  const m = Number(month.slice(5, 7));
  const index = year * 12 + (m - 1) + by;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
}

/** The month's days as weeks (Monday first); null pads the first and last week. */
function weeks(month: string): (string | null)[][] {
  const year = Number(month.slice(0, 4));
  const m = Number(month.slice(5, 7));
  const first = new Date(Date.UTC(year, m - 1, 1));
  const days = new Date(Date.UTC(year, m, 0)).getUTCDate();
  const pad = (first.getUTCDay() + 6) % 7;
  const cells: (string | null)[] = Array.from({ length: pad }, () => null);
  for (let d = 1; d <= days; d += 1) cells.push(`${month}-${String(d).padStart(2, "0")}`);
  while (cells.length % 7) cells.push(null);
  const out: (string | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) out.push(cells.slice(i, i + 7));
  return out;
}

export function RemittancesScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [data, setData] = useState<RemittanceList | null>(null);
  const [failed, setFailed] = useState(false);
  const [view, setView] = useState<View>("calendar");
  const [month, setMonth] = useState("");
  const [editing, setEditing] = useState(false);
  const money = (value: string) => formatMoney(locale, value);

  const load = useCallback(async () => {
    const answer = await remittanceApi.list(org);
    if (answer.status === 200) {
      setData(answer.body);
      setMonth((current) => current || monthOf(answer.body.today));
    } else setFailed(true);
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  const dueOn = useMemo(() => {
    const map = new Map<string, CalendarPeriod[]>();
    for (const period of data?.calendar ?? []) {
      map.set(period.due_date, [...(map.get(period.due_date) ?? []), period]);
    }
    return map;
  }, [data]);

  if (failed) {
    return (
      <p role="alert" className="p-6 text-sm text-fg-danger">
        {fm(rmm.unavailable)}
      </p>
    );
  }
  if (!data) {
    return (
      <p role="status" className="p-6 text-sm text-fg-muted">
        {fm(rmm.loading)}
      </p>
    );
  }
  const profile = data.profile;
  const days = [1, 2, 3, 4, 5, 6, 7].map((d) =>
    new Intl.DateTimeFormat(locale, { weekday: "short", timeZone: "UTC" }).format(
      new Date(Date.UTC(2024, 0, d)),
    ),
  );
  const monthLabel = month
    ? new Intl.DateTimeFormat(locale, { month: "long", year: "numeric", timeZone: "UTC" }).format(
        new Date(`${month}-01T00:00:00Z`),
      )
    : "";

  return (
    <div className="flex flex-col gap-4 p-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(rmm.title)}</h1>
        {profile && (
          <>
            <span className="rounded-full border border-border px-2 py-0.5 text-xs font-semibold text-fg">
              {fm(rmm.rpAccount, { number: profile.registration.number })}
            </span>
            <span className="rounded-full border border-border px-2 py-0.5 text-xs font-semibold text-fg">
              {profile.remitter_type_label}
            </span>
            <span className="text-sm text-fg-muted">
              {fm(rmm.since, { date: formatDay(locale, profile.effective_from) })}
            </span>
            {data.can.manage && (
              <Button variant="ghost" onClick={() => setEditing(true)}>
                {fm(rmm.changeType)}
              </Button>
            )}
          </>
        )}
        <div className="ms-auto flex flex-wrap items-center gap-3">
          <Button disabled aria-describedby={`${id}-pay`}>
            {fm(rmm.payButton)}
          </Button>
          <p id={`${id}-pay`} data-pay-state className="text-sm text-fg-muted">
            {data.pay.reason}
          </p>
        </div>
      </div>
      {(editing || !profile) && (
        <section className="rounded-lg border border-border bg-surface p-4">
          {!profile && (
            <>
              <p className="text-sm font-semibold text-fg">{data.empty_message}</p>
              <p className="mb-3 text-sm text-fg-muted">{fm(rmm.emptyHelp)}</p>
            </>
          )}
          {data.can.manage && (
            <RemitterTypeForm
              org={org}
              onCancel={profile ? () => setEditing(false) : undefined}
              onSaved={() => {
                setEditing(false);
                void load();
              }}
            />
          )}
        </section>
      )}
      {profile && (
        <>
          <div role="tablist" aria-label={fm(rmm.viewsLabel)} className="flex gap-2">
            {(["calendar", "list"] as View[]).map((name) => (
              <button
                key={name}
                type="button"
                role="tab"
                aria-selected={view === name}
                onClick={() => setView(name)}
                className={`min-h-11 border-b-2 px-3 text-sm ${
                  view === name
                    ? "border-fg font-semibold text-fg"
                    : "border-transparent text-fg-muted"
                }`}
              >
                {fm(name === "calendar" ? rmm.tabCalendar : rmm.tabList)}
              </button>
            ))}
          </div>
          {view === "calendar" ? (
            <section
              role="tabpanel"
              aria-label={fm(rmm.tabCalendar)}
              className="flex flex-col gap-3"
            >
              <div className="flex items-center gap-2">
                <Button variant="ghost" onClick={() => setMonth(shiftMonth(month, -1))}>
                  <span aria-hidden="true">{PREV}</span>
                  <span className="sr-only">{fm(rmm.previousMonth)}</span>
                </Button>
                <h2 className="text-lg font-semibold text-fg" aria-live="polite">
                  {monthLabel}
                </h2>
                <Button variant="ghost" onClick={() => setMonth(shiftMonth(month, 1))}>
                  <span aria-hidden="true">{NEXT}</span>
                  <span className="sr-only">{fm(rmm.nextMonth)}</span>
                </Button>
              </div>
              <div className="relative overflow-x-auto" data-table-scroll="">
                <table className="w-full table-fixed border-collapse text-sm">
                  <caption className="sr-only">{monthLabel}</caption>
                  <thead>
                    <tr>
                      {days.map((day) => (
                        <th
                          key={day}
                          scope="col"
                          className="border border-border p-1 text-start text-fg-muted"
                        >
                          {day}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {weeks(month).map((week, w) => (
                      <tr key={w}>
                        {week.map((day, d) => (
                          <td
                            key={day ?? `pad-${w}-${d}`}
                            data-day={day ?? undefined}
                            aria-current={day === data.today ? "date" : undefined}
                            className={`h-20 border border-border p-1 align-top ${
                              day === data.today ? "outline outline-2 outline-fg" : ""
                            }`}
                          >
                            {day && (
                              <>
                                <span className="text-xs font-semibold text-fg">
                                  {Number(day.slice(8))}
                                </span>
                                {day === data.today && (
                                  <span className="sr-only"> {fm(rmm.today)}</span>
                                )}
                                {(dueOn.get(day) ?? []).map((period) => (
                                  <div
                                    key={period.start}
                                    data-due
                                    className="mt-1 flex flex-col gap-0.5"
                                  >
                                    <span className="text-xs text-fg">
                                      {fm(rmm.dueMarker, {
                                        period: formatPeriod(locale, period.start, period.end),
                                      })}
                                    </span>
                                    {period.status && period.amount !== null ? (
                                      <>
                                        <span className="text-xs font-semibold text-fg">
                                          {money(period.amount)}
                                        </span>
                                        <StatusChip status={period.status} />
                                      </>
                                    ) : (
                                      <span className="text-xs text-fg-muted">
                                        {fm(rmm.noAmountYet)}
                                      </span>
                                    )}
                                  </div>
                                ))}
                              </>
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="flex flex-wrap items-center gap-2 text-sm text-fg-muted">
                {fm(rmm.legend)} <StatusChip status="open" /> <StatusChip status="due" />
                <StatusChip status="overdue" /> <StatusChip status="paid" />
              </p>
            </section>
          ) : (
            <section role="tabpanel" aria-label={fm(rmm.tabList)}>
              {data.remittances.length === 0 ? (
                <p className="text-sm text-fg-muted">{fm(rmm.emptyList)}</p>
              ) : (
                <div className="relative overflow-x-auto" data-table-scroll="">
                  <table className="w-full border-collapse text-sm">
                    <thead>
                      <tr className="text-start text-fg-muted">
                        <th scope="col" className="p-2 text-start">
                          {fm(rmm.colPeriod)}
                        </th>
                        <th scope="col" className="p-2 text-start">
                          {fm(rmm.colDue)}
                        </th>
                        <th scope="col" className="p-2 text-end">
                          {fm(rmm.colAmount)}
                        </th>
                        <th scope="col" className="p-2 text-end">
                          {fm(rmm.colBalance)}
                        </th>
                        <th scope="col" className="p-2 text-start">
                          {fm(rmm.colStatus)}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.remittances.map((row) => (
                        <tr key={row.id} className="border-t border-border">
                          <td className="p-2">
                            <Link
                              href={`/o/${org}/payroll/remittances/${row.id}`}
                              className="font-semibold text-fg-link underline"
                            >
                              {formatPeriod(locale, row.period_start, row.period_end)}
                            </Link>
                          </td>
                          <td className="p-2">
                            {formatDay(locale, row.due_date)}
                            {row.rolled && (
                              <span className="block text-xs text-fg-muted">
                                {fm(rmm.rolledFrom, {
                                  date: formatDay(locale, row.nominal_due_date),
                                })}
                              </span>
                            )}
                            {!row.holidays_checked && (
                              <span className="block text-xs text-fg-warning">
                                {fm(rmm.holidaysNotChecked)}
                              </span>
                            )}
                          </td>
                          <td className="p-2 text-end">{money(row.amount)}</td>
                          <td className="p-2 text-end">{money(row.balance)}</td>
                          <td className="p-2">
                            <StatusChip status={row.status} />
                            {row.recalculated_after_payment && (
                              <span className="ms-2 text-xs text-fg-warning">
                                <span aria-hidden="true">{ICON_CHECK}</span>
                                {SPACE}
                                {fm(rmm.recalculated)}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
