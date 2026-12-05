"use client";

/**
 * The computation waterfall (G-08-T15) — wireframe G-08.1 (g08-280) markers 5–7: the eight steps
 * of a version, each a disclosure (`<details>`, keyboard and screen-reader friendly) with its
 * amount in the summary and its **source** link: profit and loss (step 1, accounting book), the
 * Schedule 1 reconciliation and the journals behind each category (steps 2–3), the loss
 * carry-forwards on the CCA screen (step 4), the rates (steps 5–6). Read-only: it shows what the
 * server computed (`steps` of the version), never recomputes on the client.
 */
import { formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { ccaUrl, journalUrl, ratesUrl, reportUrl, type Steps, type TaxPart } from "./api";
import { corporateMessages as m } from "./messages";

export function useMoney(): (amount: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback(
    (amount: string) => formatMoney(amount, { locale, currency: "CAD", accounting: true }),
    [locale],
  );
}

export function useDay(): (iso: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback((iso: string) => formatDate(iso.slice(0, 10), { locale }), [locale]);
}

function negate(amount: string): string {
  return amount.startsWith("-") ? amount.slice(1) : amount === "0.00" ? amount : `-${amount}`;
}

function Row({ label, value, testId }: { label: ReactNode; value: string; testId?: string }) {
  return (
    <li className="flex items-baseline justify-between gap-4 py-1 text-sm">
      <span>{label}</span>
      <span className="font-semibold tabular-nums" data-testid={testId}>
        {value}
      </span>
    </li>
  );
}

function Step({
  number,
  label,
  amount,
  source,
  testId,
  open = false,
  tone,
  children,
}: {
  number?: number;
  label: string;
  amount: string;
  source?: ReactNode;
  testId: string;
  open?: boolean;
  tone?: "danger" | "success";
  children?: ReactNode;
}) {
  const fm = useFormatMessage();
  const tones = { danger: "text-fg-danger", success: "text-fg-success" };
  return (
    <li className="rounded-md border border-border-accent bg-surface" data-step={testId}>
      <details open={open}>
        <summary className="flex cursor-pointer items-center justify-between gap-4 p-3">
          <span className="font-semibold">
            {number ? fm(m.numbered, { number, label }) : label}
          </span>
          <span
            className={`font-bold tabular-nums ${tone ? tones[tone] : ""}`}
            data-testid={`corporate-${testId}`}
          >
            {amount}
          </span>
        </summary>
        <div className="flex flex-col gap-2 border-t border-border p-3">
          {children}
          {source ? <p className="text-sm">{source}</p> : null}
        </div>
      </details>
    </li>
  );
}

function Part({ kind, part }: { kind: "smallBusiness" | "general"; part: TaxPart }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const segments = part.rate_detail.segments;
  return (
    <>
      <Row
        label={fm(m[kind], { income: money(part.income), rate: part.rate })}
        value={money(part.tax)}
      />
      {segments.length > 1 ? (
        <li>
          <ul className="ps-4 text-xs text-fg-muted">
            {segments.map((segment) => (
              <li key={segment.start}>
                {fm(m.rateChange, {
                  rate: Number(segment.rate).toString(),
                  start: day(segment.start),
                  end: day(segment.end),
                  days: segment.days,
                })}
              </li>
            ))}
          </ul>
        </li>
      ) : null}
    </>
  );
}

export function Waterfall({ org, year, steps }: { org: string; year: number; steps: Steps }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const range = { date_from: steps.year.start, date_to: steps.year.end };
  const { income, loss, federal, provincial, balance, instalments } = steps;
  const adjustments = [...income.additions, ...income.deductions];
  const sumAdjustments = (Number(income.total_additions) - Number(income.total_deductions)).toFixed(
    2,
  );
  const each = instalments.schedule[0]?.amount ?? "0.00";
  return (
    <ol className="flex flex-col gap-2" aria-label={fm(m.intro)} data-testid="corporate-waterfall">
      <Step
        number={1}
        label={fm(m.step1)}
        amount={money(income.accounting_net_income)}
        testId="step-1"
        source={
          <Link
            className="underline"
            href={reportUrl(org, "profit_and_loss", { ...range, book: "accounting" })}
          >
            {fm(m.sourcePnl)}
          </Link>
        }
      />
      <Step
        number={2}
        label={fm(m.step2)}
        amount={money(sumAdjustments)}
        testId="step-2"
        open
        source={
          <Link className="underline" href={reportUrl(org, "book_reconciliation", range)}>
            {fm(m.sourceSchedule1)}
          </Link>
        }
      >
        {adjustments.length === 0 ? <p className="text-sm">{fm(m.noAdjustments)}</p> : null}
        <ul>
          {adjustments.map((item) => (
            <li key={`${item.kind}-${item.key}`} className="flex flex-col py-1 text-sm">
              <span className="flex items-baseline justify-between gap-4">
                <span>
                  {fm(item.kind === "addition" ? m.addition : m.deduction, {
                    line: item.schedule1_line || "—",
                    label: item.label,
                  })}
                  {item.source === "cca_pending" ? (
                    <Link className="ms-2 text-xs underline" href={ccaUrl(org, year)}>
                      {fm(m.ccaPending)}
                    </Link>
                  ) : null}
                </span>
                <span className="font-semibold tabular-nums">
                  {money(item.kind === "addition" ? item.amount : negate(item.amount))}
                </span>
              </span>
              {item.journals.length > 0 ? (
                <span className="flex flex-wrap gap-2 ps-4 text-xs">
                  {item.journals.map((journal) => (
                    <Link
                      key={journal.entry}
                      className="underline"
                      href={journalUrl(org, journal.entry)}
                    >
                      {fm(m.sourceJournal, { number: String(journal.number ?? "") })}
                    </Link>
                  ))}
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      </Step>
      <Step
        number={3}
        label={fm(m.step3)}
        amount={money(income.net_income_for_tax)}
        testId="step-3"
        source={
          <Link className="underline" href={reportUrl(org, "book_reconciliation", range)}>
            {fm(m.sourceSchedule1)}
          </Link>
        }
      />
      <Step
        number={4}
        label={fm(m.step4)}
        amount={money(negate(loss.applied))}
        testId="step-4"
        source={
          <Link className="underline" href={ccaUrl(org, year)}>
            {fm(m.sourceLosses)}
          </Link>
        }
      >
        {Number(loss.loss_created) > 0 ? (
          <p className="text-sm font-semibold text-fg-warning">
            {fm(m.lossYear, { amount: money(loss.loss_created) })}
          </p>
        ) : null}
        {loss.available.length === 0 ? <p className="text-sm">{fm(m.noLosses)}</p> : null}
        <ul>
          {loss.available.map((item) => {
            const used = loss.allocation.find((a) => a.loss_year === item.loss_year);
            return (
              <Row
                key={item.loss_year}
                label={fm(m.lossFrom, {
                  year: item.loss_year,
                  remaining: money(item.remaining),
                  last: item.last_year,
                })}
                value={fm(m.lossApplied, { amount: money(used?.amount ?? "0.00") })}
              />
            );
          })}
        </ul>
        {loss.expired.length > 0 ? (
          <p className="text-xs text-fg-muted">
            {fm(m.expiredLosses, { years: loss.expired.map((e) => e.loss_year).join(", ") })}
          </p>
        ) : null}
      </Step>
      <Step label={fm(m.taxableIncome)} amount={money(loss.taxable_income)} testId="taxable" />
      <Step
        number={5}
        label={fm(m.step5)}
        amount={money(federal.total)}
        testId="step-5"
        open
        source={
          <Link className="underline" href={ratesUrl(org)}>
            {fm(m.sourceRates)}
          </Link>
        }
      >
        {federal.ccpc ? (
          <p className="text-xs text-fg-muted">
            {fm(m.limitLine, {
              limit: money(federal.business_limit),
              base: money(federal.base_limit ?? "0.00"),
              share: federal.terms.share,
              reduction: federal.terms.reduction,
              fraction: federal.terms.fraction,
            })}
          </p>
        ) : (
          <p className="text-sm">{fm(m.notCcpc)}</p>
        )}
        <ul>
          <Part kind="smallBusiness" part={federal.small_business} />
          <Part kind="general" part={federal.general} />
        </ul>
      </Step>
      <Step
        number={6}
        label={fm(m.step6)}
        amount={money(provincial.total)}
        testId="step-6"
        open
        source={
          <Link className="underline" href={ratesUrl(org)}>
            {fm(m.sourceRates)}
          </Link>
        }
      >
        {provincial.provinces.map((province) => (
          <div key={province.province} data-province={province.province}>
            <p className="text-sm font-semibold">
              {fm(m.province, {
                province: province.province,
                percent: province.percent,
                income: money(province.allocated_income),
              })}
            </p>
            <ul>
              <Part kind="smallBusiness" part={province.small_business} />
              <Part kind="general" part={province.general} />
            </ul>
          </div>
        ))}
      </Step>
      <Step
        number={7}
        label={fm(m.step7)}
        amount={money(balance.balance)}
        testId="step-7"
        tone={
          balance.position === "owing"
            ? "danger"
            : balance.position === "refund"
              ? "success"
              : undefined
        }
        open
      >
        <ul>
          <Row label={fm(m.totalTax)} value={money(balance.total_tax)} testId="corporate-total" />
          <Row label={fm(m.paid)} value={money(negate(balance.paid))} />
          <Row
            label={
              balance.position === "owing"
                ? fm(m.owing, { date: day(balance.due_date) })
                : balance.position === "refund"
                  ? fm(m.refund)
                  : fm(m.nil)
            }
            value={money(balance.balance)}
          />
        </ul>
      </Step>
      <Step
        number={8}
        label={fm(m.step8)}
        amount={
          instalments.required
            ? fm(
                instalments.frequency === "quarterly"
                  ? m.instalmentsQuarterly
                  : m.instalmentsMonthly,
                {
                  count: instalments.schedule.length,
                  amount: money(each),
                },
              )
            : money("0.00")
        }
        testId="step-8"
      >
        {instalments.required ? (
          <ul>
            {instalments.schedule.map((item) => (
              <Row
                key={item.due_date}
                label={fm(m.dueOn, { date: day(item.due_date) })}
                value={money(item.amount)}
              />
            ))}
          </ul>
        ) : (
          <p className="text-sm">
            {fm(m.noInstalments, { threshold: money(instalments.threshold) })}
          </p>
        )}
      </Step>
    </ol>
  );
}
