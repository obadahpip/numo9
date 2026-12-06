"use client";

/** The persistent summary rail of the pay-run wizard: gross, deductions, take-home pay, employer
 * cost, cash needed and the approval amount (gross + employer cost). On the review step the
 * employee deductions are broken down by kind (`details`: CPP/QPP, EI/QPIP, income tax, other —
 * N-02-T17) and the payroll tables used are named (`tables`). */
import { useLocale } from "next-intl";
import { useId } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney } from "./format";
import { rm } from "./messages";
import type { PayRunSummary } from "./runApi";

/** A sub-row under the employee deductions (label, amount as text "1250.37"). */
export interface RailDetail {
  label: string;
  amount: string;
}

export function SummaryRail({
  run,
  details,
  tables,
}: Readonly<{ run: PayRunSummary; details?: RailDetail[] | null; tables?: string | null }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const money = (value: string) => formatMoney(locale, value);
  const rows: [string, string, boolean][] = [
    [fm(rm.gross), money(run.totals.gross), true],
    [fm(rm.deductions), money(run.totals.employee_deductions), false],
    ...(details ?? []).map(({ label, amount }): [string, string, boolean] => [
      label,
      money(amount),
      false,
    ]),
    [fm(rm.net), money(run.totals.net), true],
    [fm(rm.employer), money(run.totals.employer_contributions), false],
    [fm(rm.cashNeeded), money(run.totals.cash_needed), true],
    [fm(rm.approvalAmount), money(run.totals.approval_amount), false],
  ];
  return (
    <aside
      aria-labelledby={`${id}-title`}
      data-summary-rail
      className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
    >
      <h2 id={`${id}-title`} className="text-base font-semibold text-fg">
        {fm(rm.railTitle)}
      </h2>
      <p className="text-sm text-fg-muted">
        {fm(rm.railSubtitle, {
          employees: run.employees,
          payDate: formatDay(locale, run.pay_date),
        })}
      </p>
      <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-sm">
        {rows.map(([label, value, strong]) => (
          <div key={label} className="contents">
            <dt className={strong ? "font-medium text-fg" : "text-fg-muted"}>{label}</dt>
            <dd
              className={`text-right tabular-nums ${strong ? "font-semibold text-fg" : "text-fg"}`}
            >
              {value}
            </dd>
          </div>
        ))}
      </dl>
      {tables ? (
        <p className="text-xs text-fg-muted" data-rail-tables="">
          {tables}
        </p>
      ) : null}
      {run.stale && (
        <p
          role="status"
          className="rounded-md border border-border p-2 text-sm font-medium text-fg-warning"
        >
          {fm(rm.staleWarning)}
        </p>
      )}
    </aside>
  );
}
