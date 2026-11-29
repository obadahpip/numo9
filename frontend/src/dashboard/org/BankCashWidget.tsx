"use client";

/** Bank & cash balances (K-05-T07): every bank and cash account's ledger balance and the total
 * cash, each linking to its account. */
import { formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";

import type { useFormatMessage } from "@/i18n";

import type { WidgetData } from "./api";
import { dm } from "./messages";

interface BankRow {
  id: string;
  name: string;
  code: string;
  balance: string;
  href: string;
}

export function BankCashBody({
  data,
  locale,
  fm,
}: {
  org: string;
  data: WidgetData;
  locale: AppLocale;
  fm: ReturnType<typeof useFormatMessage>;
}) {
  const accounts = (data.accounts as BankRow[] | undefined) ?? [];
  return (
    <div className="flex flex-col gap-2 text-sm">
      <ul className="flex flex-col gap-1">
        {accounts.map((a) => (
          <li key={a.id} className="flex justify-between gap-3">
            <Link href={a.href} className="hover:underline">
              {a.name}
            </Link>
            <span className="tabular-nums">{formatMoney(a.balance, { locale })}</span>
          </li>
        ))}
      </ul>
      <p className="flex justify-between gap-3 border-t border-border pt-2 font-semibold">
        <span>{fm(dm.totalCash)}</span>
        <span className="tabular-nums">
          {formatMoney(String(data.total ?? "0.00"), { locale })}
        </span>
      </p>
    </div>
  );
}
