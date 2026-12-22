"use client";

/**
 * Interest run preview (FN-04-T15, wireframe FN-04.3): the date to charge interest up to, the
 * default exempt tax code and the mapped income account, drafts option; Preview lists one row per
 * customer and currency with its overdue invoices (days, overdue balance after partial payments,
 * rate, period charged, interest, minimum noted), the invoices not charged with the reason, what
 * happens, and the Dr AR / Cr interest income preview; Create posts the run with the preview's
 * total (a payment recorded in between makes the server refuse: preview again).
 * At `/o/:org/finance/credit-terms/interest-run`.
 */
import { Button, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { type Refusal, type RunPreview, type RunResult, screenApi } from "./screenApi";
import { sc } from "./screenMessages";

const INPUT = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const day = (value: string) => new Date(`${value}T12:00:00`);

/** The last day of the month before `today` (what the monthly job charges up to). */
export function lastMonthEnd(today = new Date()): string {
  const end = new Date(today.getFullYear(), today.getMonth(), 0);
  return `${end.getFullYear()}-${String(end.getMonth() + 1).padStart(2, "0")}-${String(end.getDate()).padStart(2, "0")}`;
}

const REASONS = {
  disputed: sc.reason_disputed,
  opted_out: sc.reason_opted_out,
  within_grace: sc.reason_within_grace,
  no_rate: sc.reason_no_rate,
  interest_invoice: sc.reason_interest_invoice,
  no_due_date: sc.reason_no_due_date,
  charged: sc.reason_charged,
} as const;

export function InterestRunScreen({ org, today }: Readonly<{ org: string; today?: Date }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [asAt, setAsAt] = useState(() => lastMonthEnd(today));
  const [drafts, setDrafts] = useState(false);
  const [preview, setPreview] = useState<RunPreview | null>(null);
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setError("");
    setResult(null);
    setBusy(true);
    const r = await screenApi.preview(org, asAt);
    setBusy(false);
    if (r.status === 200) setPreview(r.body);
    else setError((r.body as Refusal | null)?.detail || fm(sc.runFailed));
  };

  const create = async () => {
    if (!preview) return;
    setError("");
    setBusy(true);
    const r = await screenApi.run(org, {
      as_at: preview.as_at,
      expected_total: preview.total,
      drafts,
    });
    setBusy(false);
    if (r.status === 201) {
      setResult(r.body);
      setPreview(null);
      return;
    }
    const refusal = (r.body ?? {}) as Refusal;
    setError(
      refusal.code === "finance.interest_run.stale"
        ? fm(sc.stale)
        : refusal.detail || fm(sc.runFailed),
    );
  };

  const money = (value: string, currency = "CAD") => formatMoney(value, { locale, currency });
  const count = preview?.charges.length ?? 0;
  const account = preview?.account ? `${preview.account.code} ${preview.account.name}` : "";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(sc.runTitle)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(sc.runIntro)}</p>
      </div>
      <section className="flex flex-wrap items-end gap-4 rounded-lg border border-border bg-surface p-4">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-as-at`} className="text-sm font-semibold text-fg">
            {fm(sc.asAt)}
          </label>
          <input
            id={`${ids}-as-at`}
            type="date"
            className={INPUT}
            value={asAt}
            onChange={(e) => {
              setAsAt(e.target.value);
              setPreview(null);
            }}
          />
        </div>
        <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
          <input
            type="checkbox"
            className="size-5"
            checked={drafts}
            onChange={(e) => setDrafts(e.target.checked)}
          />
          {fm(sc.drafts)}
        </label>
        <Button variant="secondary" disabled={busy || !asAt} onClick={() => void load()}>
          {fm(sc.preview)}
        </Button>
        <div className="flex w-full flex-col gap-1 text-sm text-fg-muted">
          <p>{fm(sc.taxCode)}</p>
          {preview ? <p>{account ? fm(sc.account, { account }) : fm(sc.noAccount)}</p> : null}
        </div>
      </section>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {result ? (
        <div role="status" className="flex flex-col gap-2 text-sm text-fg">
          <p className="font-semibold text-fg-success">
            {fm(sc.created, { count: result.invoices.length, total: money(result.total) })}
          </p>
          <ul className="flex flex-col gap-1">
            {result.invoices.map((invoice) => (
              <li key={invoice.id} className="flex flex-wrap gap-1">
                <Link href={invoice.url} className="underline underline-offset-2">
                  {invoice.number || invoice.contact}
                </Link>
                {fm(sc.createdLine, {
                  contact: invoice.contact,
                  total: money(invoice.total, invoice.currency),
                })}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {preview ? (
        <section aria-labelledby={`${ids}-preview`} className="flex flex-col gap-4">
          <h2 id={`${ids}-preview`} className="sr-only">
            {fm(sc.preview)}
          </h2>
          {count === 0 ? (
            <p className="text-sm text-fg-muted" data-empty="">
              {fm(sc.nothing, { date: day(preview.as_at) })}
            </p>
          ) : null}
          {preview.charges.map((charge) => (
            <table
              key={`${charge.contact.id}-${charge.currency}`}
              className="w-full text-left text-sm"
              data-charge={charge.contact.id}
            >
              <caption className="py-2 text-left font-semibold text-fg">
                {fm(sc.customerTotal, {
                  name: charge.contact.name,
                  currency: charge.currency,
                  total: money(charge.total, charge.currency),
                })}
              </caption>
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="py-2 pr-4">
                    {fm(sc.colInvoice)}
                  </th>
                  <th scope="col" className="py-2 pr-4 text-right">
                    {fm(sc.colDays)}
                  </th>
                  <th scope="col" className="py-2 pr-4 text-right">
                    {fm(sc.colBalance)}
                  </th>
                  <th scope="col" className="py-2 pr-4">
                    {fm(sc.colRate)}
                  </th>
                  <th scope="col" className="py-2 pr-4">
                    {fm(sc.colPeriod)}
                  </th>
                  <th scope="col" className="py-2 text-right">
                    {fm(sc.colInterest)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {charge.lines.map((line) => (
                  <tr key={line.invoice.id} className="border-b border-border">
                    <th scope="row" className="py-2 pr-4 font-normal">
                      {line.invoice.number}
                    </th>
                    <td className="py-2 pr-4 text-right tabular-nums">
                      {line.calculation?.days ?? 0}
                    </td>
                    <td className="py-2 pr-4 text-right tabular-nums">
                      {money(line.calculation?.balance ?? line.balance, line.currency)}
                    </td>
                    <td className="py-2 pr-4">
                      {line.terms
                        ? fm(sc.rate, {
                            rate: Number(line.terms.rate_pct),
                            period: line.terms.period,
                          })
                        : ""}
                    </td>
                    <td className="py-2 pr-4">
                      {line.calculation
                        ? fm(sc.periodRange, {
                            start: day(line.calculation.start),
                            end: day(line.calculation.end),
                          })
                        : ""}
                    </td>
                    <td className="py-2 text-right tabular-nums">
                      {money(line.amount, line.currency)}
                      {line.calculation?.minimum_applied ? (
                        <span className="block text-xs text-fg-muted">{fm(sc.minimumApplied)}</span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
          {preview.skipped.length ? (
            <div className="flex flex-col gap-2" data-skipped="">
              <h3 className="text-base font-semibold text-fg">{fm(sc.skippedTitle)}</h3>
              <ul className="flex flex-col gap-1 text-sm text-fg">
                {preview.skipped.map((line) => (
                  <li key={line.invoice.id}>
                    {fm(sc.skippedLine, {
                      number: line.invoice.number,
                      contact: line.contact?.name ?? "",
                      reason:
                        line.skipped && line.skipped in REASONS
                          ? fm(REASONS[line.skipped as keyof typeof REASONS])
                          : (line.skipped ?? ""),
                    })}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {count > 0 ? (
            <div className="flex flex-col gap-3 rounded-md bg-surface-info-subtle p-4 text-sm text-fg">
              <p>{fm(sc.whatHappens, { date: day(preview.as_at) })}</p>
              <p data-posting="">{fm(sc.posting, { total: money(preview.total), account })}</p>
              <div>
                <Button variant="primary" disabled={busy} onClick={() => void create()}>
                  {fm(sc.create, { count })}
                </Button>
              </div>
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
