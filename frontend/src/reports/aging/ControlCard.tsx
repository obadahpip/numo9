"use client";

/**
 * AR / AP control reconciliation card (K-03-T08, gap-54): at the top of the control
 * reconciliation report — **green** when the control account equals the open items (difference
 * 0.00), **red** with the difference and each journal posted to the control account without a
 * contact, each a link to the journal, and what the list doesn't explain.
 */
import { formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";

import { useFormatMessage } from "@/i18n";

import type { ReportBody } from "../api";
import { am } from "./messages";

export const CONTROL_REPORTS = new Set(["ar_control_reconciliation", "ap_control_reconciliation"]);

export function journalHref(org: string, id: string): string {
  return `/o/${org}/accounting/journals/${id}`;
}

export function ControlCard({ org, body }: { org: string; body: ReportBody }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const value = (key: string) => body.rows.find((r) => r.key === key)?.values[0] ?? "0.00";
  const difference = body.totals.find((r) => r.key === "difference")?.values[0] ?? "0.00";
  const reconciled = Number(difference) === 0;
  const money = (amount: string) => formatMoney(amount, { locale });
  const journals = body.rows.filter((r) => r.key.startsWith("journal:"));
  const unexplained = body.rows.find((r) => r.key === "unexplained")?.values[0];
  return (
    <section
      aria-labelledby="control-card-title"
      data-control-card={reconciled ? "reconciled" : "difference"}
      className={
        reconciled
          ? "rounded-lg border-2 border-border-success bg-surface-success-subtle p-4"
          : "rounded-lg border-2 border-border-danger bg-surface-danger-subtle p-4"
      }
    >
      <h2 id="control-card-title" className="text-base font-semibold text-fg">
        {reconciled ? fm(am.reconciled) : fm(am.difference, { amount: money(difference) })}
      </h2>
      <p className="text-sm text-fg">
        {fm(reconciled ? am.reconciledBody : am.differenceBody, {
          control: money(value("control")),
          subledger: money(value("subledger")),
        })}
      </p>
      {journals.length ? (
        <ul className="mt-3 flex flex-col gap-1 text-sm" data-offending-journals="">
          {journals.map((row) => (
            <li key={row.key}>
              <Link
                href={journalHref(org, row.key.slice("journal:".length))}
                className="text-fg-accent underline"
              >
                {fm(am.journal, { journal: row.label, amount: money(row.values[0] ?? "0.00") })}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      {unexplained ? (
        <p className="mt-2 text-sm font-semibold text-fg">
          {fm(am.unexplained, { amount: money(unexplained) })}
        </p>
      ) : null}
    </section>
  );
}
