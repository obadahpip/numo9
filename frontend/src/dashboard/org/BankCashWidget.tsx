"use client";

/**
 * Bank & cash balances (K-05-T09; wireframes §1 marker 3 and 5): every bank, card and cash
 * account — **petty cash included** (F-01) — with its ledger balance and, when one was entered,
 * its statement balance; the total is **cash** under the organisation's cash definition (K-02-T09:
 * the cash flow statement's closing cash), and the accounts outside it say so. A **negative**
 * cash balance shows in parentheses in the danger colour with a warning icon and the text
 * "Negative balance — see the exception" (never colour alone), linking to the exceptions (K-09
 * NEG_CASH). Many accounts scroll inside the card (8 rows visible). Empty: $0.00 and Add bank
 * account. Z-03: in the colour band of Home (`hero`) the total is the largest figure of the page
 * and the accounts stand under it, straight on the colour.
 */
import { Badge, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";

import type { useFormatMessage } from "@/i18n";

import type { WidgetData } from "./api";
import { dm } from "./messages";

interface BankRow {
  id: string;
  name: string;
  code: string;
  type: string;
  balance: string;
  statement_balance: string | null;
  in_cash: boolean;
  negative: boolean;
  href: string;
  exception_href: string | null;
}

/** "-994.17" → "($994.17)": negatives in parentheses (accounting convention). */
export function signedMoney(amount: string, locale: AppLocale): string {
  const value = String(amount ?? "0.00");
  return value.startsWith("-")
    ? `(${formatMoney(value.slice(1), { locale })})`
    : formatMoney(value, { locale });
}

function WarningIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="size-4 shrink-0" fill="currentColor">
      <path d="M10 2l9 16H1L10 2zm-1 6v5h2V8H9zm0 6v2h2v-2H9z" />
    </svg>
  );
}

export function BankCashBody({
  org,
  data,
  locale,
  fm,
  hero = false,
}: {
  org: string;
  data: WidgetData;
  locale: AppLocale;
  fm: ReturnType<typeof useFormatMessage>;
  hero?: boolean;
}) {
  const accounts = (data.accounts as BankRow[] | undefined) ?? [];
  const types = ((data.cash_definition as string[] | undefined) ?? [])
    .map((type) => fm(dm.bankType, { type }))
    .join(", ");
  const total = signedMoney(String(data.total ?? "0.00"), locale);
  return (
    <div className="flex flex-col gap-2 text-sm" data-bank-cash="">
      {hero ? (
        <Link
          href={String(data.href ?? `/o/${org}/banking`)}
          className="group self-start rounded-md"
          data-total-cash=""
        >
          <span className="block text-base font-medium">{fm(dm.totalCash)}</span>
          <span className="figure block text-[clamp(2.5rem,4.4vw,3.875rem)] leading-[1.05] tracking-[-0.035em] decoration-2 underline-offset-8 group-hover:underline">
            {total}
          </span>
        </Link>
      ) : null}
      {accounts.length === 0 ? (
        <div className="flex flex-col items-start gap-2">
          <p className="n9-none">{fm(dm.noBank)}</p>
          <Link
            href={`/o/${org}/banking`}
            className="font-medium text-fg-link underline underline-offset-2"
          >
            {fm(dm.addBank)}
          </Link>
        </div>
      ) : (
        <ul
          className={
            hero
              ? "-mx-2.5 mt-1 flex max-h-56 flex-col overflow-y-auto [scrollbar-width:thin]"
              : "flex max-h-80 flex-col gap-1 overflow-y-auto"
          }
          aria-label={fm(dm.bankAccounts)}
        >
          {accounts.map((a) => (
            <li
              key={a.id}
              data-bank-account={a.code}
              data-negative={a.negative ? "true" : undefined}
              className={
                hero
                  ? "flex flex-col gap-0.5 border-t border-fg/10 px-2.5 py-2.5 first:border-t-transparent hover:rounded-[0.6875rem] hover:border-t-transparent hover:bg-tone-note"
                  : "flex flex-col gap-0.5 border-b border-border py-1.5 last:border-b-0"
              }
            >
              <div className="flex items-center justify-between gap-3">
                <span className="flex min-w-0 items-center gap-2">
                  <Link href={a.href} className="truncate hover:underline">
                    {a.name}
                  </Link>
                  <span className="text-xs text-fg-muted">{a.code}</span>
                  {a.type === "cash" ? <Badge tone="neutral">{fm(dm.pettyCash)}</Badge> : null}
                  {!a.in_cash ? <Badge tone="neutral">{fm(dm.notInCash)}</Badge> : null}
                </span>
                <span
                  className={`tabular-nums ${a.negative ? "font-semibold text-fg-danger" : "text-fg"} ${hero ? "text-base font-semibold" : ""}`}
                  data-balance=""
                >
                  {signedMoney(a.balance, locale)}
                </span>
              </div>
              {a.statement_balance !== null ? (
                <span className="text-end text-xs text-fg-muted">
                  {fm(dm.statement, { amount: signedMoney(a.statement_balance, locale) })}
                </span>
              ) : null}
              {a.negative && a.exception_href ? (
                <Link
                  href={a.exception_href}
                  className="flex items-center gap-1 text-xs font-semibold text-fg-danger underline"
                  data-negative-link=""
                >
                  <WarningIcon />
                  {fm(dm.negative)}
                </Link>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {hero ? null : (
        <Link
          href={String(data.href ?? `/o/${org}/banking`)}
          className="flex justify-between gap-3 border-t border-border pt-2 font-semibold hover:underline"
          data-total-cash=""
        >
          <span>{fm(dm.totalCash)}</span>
          <span className="tabular-nums">{total}</span>
        </Link>
      )}
      {types ? <p className="text-xs text-fg-muted">{fm(dm.cashDefinition, { types })}</p> : null}
      {hero ? null : (
        <Link href={`/o/${org}/banking`} className="text-sm text-fg-accent underline">
          {fm(dm.bankAccounts)}
        </Link>
      )}
    </div>
  );
}
