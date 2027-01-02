"use client";

/**
 * The organisation home's widget bodies (K-05-T07): each renders one widget's answer from
 * `dashboard/widgets/<key>` — every figure links to the report that produced it, zero shows as
 * `$0.00` with an empty state that says what to do, charts use the design-system `BarChart`
 * (zero baseline, CAD axis, table fallback).
 */
import {
  AgingBar,
  BarChart,
  Badge,
  formatDate,
  formatMoney,
  intlLocale,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import type { ReactNode } from "react";

import type { MiniCalendarData } from "@/deadlines/api";
import { MiniCalendar } from "@/deadlines/MiniCalendar";
import { LoanPaymentsBody, type LoanPaymentsData } from "@/finance/postings/LoanPaymentsWidget";
import { TopItemsByMarginBody, type TopItemsData } from "@/inventory/TopItemsByMarginWidget";
import { ManagementKpisBody, type ManagementKpisData } from "@/kpis/ManagementKpisWidget";
import { DisputesBody, type DisputesTileData } from "@/refunds-disputes/DisputesWidget";
import { TaxesDueBody, type TaxesDueData } from "@/tax/payments/TaxesDueWidget";
import type { useFormatMessage } from "@/i18n";

import type { WidgetData } from "./api";
import { BankCashBody } from "./BankCashWidget";
import { dm } from "./messages";

type Fm = ReturnType<typeof useFormatMessage>;

interface BodyProps {
  org: string;
  data: WidgetData;
  locale: AppLocale;
  fm: Fm;
  /** In the colour band at the top of Home, not on a card (bank_cash, cash_in_out). */
  hero?: boolean;
}

const money = (value: unknown, locale: AppLocale) =>
  formatMoney(String(value ?? "0.00"), { locale });

function ReportLink({ href, fm, label }: { href?: string; fm: Fm; label?: string }) {
  return href ? (
    <Link
      href={href}
      className="mt-auto self-start text-sm font-medium text-fg-link underline underline-offset-2"
      data-widget-report=""
    >
      {label ?? fm(dm.open)}
    </Link>
  ) : null;
}

function Figure({ label, value, href }: { label: string; value: string; href?: string }) {
  const body = (
    <>
      <span className="text-sm text-fg-muted">{label}</span>
      <span className="text-sm font-semibold tabular-nums text-fg">{value}</span>
    </>
  );
  return href ? (
    <Link
      href={href}
      className="-mx-2 flex items-baseline justify-between gap-3 rounded-md px-2 py-1 hover:bg-surface-muted"
    >
      {body}
    </Link>
  ) : (
    <div className="flex items-baseline justify-between gap-3 py-1">{body}</div>
  );
}

interface CashMonth {
  month: string;
  start: string;
  in: string;
  out: string;
}

function CashInOut({ data, locale, fm }: BodyProps) {
  const months = (data.months as CashMonth[] | undefined) ?? [];
  const empty = months.every((m) => Number(m.in) === 0 && Number(m.out) === 0);
  if (empty) {
    // Nothing moved: a plain sentence, not a chart whose axis reads "$1 / $0".
    return (
      <div className="flex flex-col gap-2">
        <p className="n9-none">{fm(dm.noCashMoves, { months: months.length })}</p>
        <ReportLink href={data.href} fm={fm} />
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <BarChart
        categories={months.map((m) => ({
          key: m.month,
          label: new Intl.DateTimeFormat(intlLocale(locale), {
            month: "short",
            timeZone: "UTC",
          }).format(new Date(`${m.start}T00:00:00Z`)),
          title: new Intl.DateTimeFormat(intlLocale(locale), {
            month: "long",
            year: "numeric",
            timeZone: "UTC",
          }).format(new Date(`${m.start}T00:00:00Z`)),
        }))}
        series={[
          { key: "in", label: fm(dm.moneyIn), values: months.map((m) => m.in) },
          { key: "out", label: fm(dm.moneyOut), values: months.map((m) => m.out) },
        ]}
        locale={locale}
        labels={{
          chart: fm(dm.cashChart, { months: months.length }),
          showTable: fm(dm.showTable),
          showChart: fm(dm.showChart),
          category: fm(dm.month),
        }}
      />
      <ReportLink href={data.href} fm={fm} />
    </div>
  );
}

interface AgedBucket {
  key: string;
  label: string;
  amount: string;
}

/** The figure a card comes down to, over its name. */
function Headline({ label, value, href }: { label: string; value: string; href?: string }) {
  const body = (
    <>
      <span className="figure block text-2xl leading-tight underline-offset-4 group-hover:underline">
        {value}
      </span>
      <span className="block text-sm text-fg-muted">{label}</span>
    </>
  );
  return href ? (
    <Link href={href} className="group block rounded-md">
      {body}
    </Link>
  ) : (
    <div>{body}</div>
  );
}

function Aged({ data, locale, fm, side }: BodyProps & { side: "receivables" | "payables" }) {
  const buckets = (data.buckets as AgedBucket[] | undefined) ?? [];
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap gap-x-10 gap-y-3">
        <Headline
          label={fm(dm.owedTotal, { side, count: Number(data.open_count ?? 0) })}
          value={money(data.total, locale)}
          href={data.href}
        />
        <Headline
          label={fm(dm.overdue, { count: Number(data.overdue_count ?? 0) })}
          value={money(data.overdue, locale)}
          href={data.href}
        />
      </div>
      <AgingBar
        buckets={buckets.map((b) => ({ key: b.key, label: b.label, amount: b.amount }))}
        locale={locale}
        labels={{
          chart: (total) => fm(dm.agingBar, { total }),
          empty: fm(dm.nothingOwed, { side }),
        }}
      />
    </div>
  );
}

function Pnl({ data, locale, fm }: BodyProps) {
  const expensesCredit = Number(data.expenses ?? 0) < 0;
  return (
    <div className="flex flex-col gap-2 text-sm">
      <div className="mb-1 flex flex-wrap items-end justify-between gap-x-6">
        <Headline label={fm(dm.netProfit)} value={money(data.net, locale)} href={data.href} />
        <p className="text-sm text-fg-muted">
          {fm(dm.pnlPeriod, { period: String(data.period ?? "mtd") })}
        </p>
      </div>
      <Figure label={fm(dm.income)} value={money(data.income, locale)} href={data.href} />
      <Figure
        label={fm(dm.expenses)}
        // Expenses read as a positive amount; a period whose expenses net to a credit (a
        // reversal larger than the month's costs) says so instead of showing a minus sign
        // next to a positive net profit.
        value={
          expensesCredit
            ? fm(dm.creditAmount, {
                amount: money(String(data.expenses).replace(/^-/, ""), locale),
              })
            : money(data.expenses, locale)
        }
        href={data.href}
      />
    </div>
  );
}

interface Watched {
  id: string;
  code: string;
  name: string;
  balance: string;
  href: string;
}

function Watchlist({ data, locale, fm }: BodyProps) {
  const accounts = (data.accounts as Watched[] | undefined) ?? [];
  if (!accounts.length) return <p className="n9-none">{fm(dm.noAccounts)}</p>;
  return (
    <ul className="flex flex-col gap-1 text-sm">
      {accounts.map((a) => (
        <li key={a.id}>
          <Figure
            label={fm(dm.watchAccount, { code: a.code, name: a.name })}
            value={money(a.balance, locale)}
            href={a.href}
          />
        </li>
      ))}
    </ul>
  );
}

function Exceptions({ data, fm }: BodyProps) {
  const rows = (data.severities as { severity: string; count: number; href: string }[]) ?? [];
  return (
    <ul className="flex flex-wrap gap-2 text-sm" data-exception-counts="">
      {rows.map((row) => (
        <li key={row.severity}>
          <Link
            href={row.href}
            className={`n9-press flex min-h-11 items-center rounded-[0.8125rem] px-4 font-semibold ${
              row.severity === "critical" && row.count > 0
                ? "bg-surface-danger-subtle text-fg-danger"
                : "bg-tone-tint text-fg hover:bg-tone-note"
            }`}
            data-severity={row.severity}
          >
            {fm(dm.severity, { severity: row.severity, count: row.count })}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Approvals({ data, fm }: BodyProps) {
  const kinds =
    (data.kinds as { kind: string; label: string; count: number; href: string }[]) ?? [];
  return (
    <div className="flex flex-col gap-2 text-sm">
      <p className="text-base text-fg">
        {fm(dm.approvalsWaiting, { count: Number(data.waiting ?? 0) })}
      </p>
      <ul className="flex flex-wrap gap-3">
        {kinds.map((k) => (
          <li key={k.kind}>
            <Link href={k.href} className="hover:underline">
              {fm(dm.approvalKind, { label: k.label, count: k.count })}
            </Link>
          </li>
        ))}
      </ul>
      <ReportLink href={data.href} fm={fm} label={fm(dm.openApprovals)} />
    </div>
  );
}

interface DeadlineRow {
  label: string;
  due_date: string;
  status: string;
  href: string;
}

function Deadlines({ org, data, locale, fm }: BodyProps) {
  const items = (data.items as DeadlineRow[] | undefined) ?? [];
  if (!items.length) {
    return (
      <div className="flex flex-col gap-2 text-sm">
        <p className="n9-none">{fm(dm.noDeadlines)}</p>
        <Link
          href={`/o/${org}/settings/registrations`}
          className="self-start font-medium text-fg-link underline underline-offset-2"
          data-widget-setup=""
        >
          {fm(dm.setUpGst)}
        </Link>
      </div>
    );
  }
  return (
    <ul className="flex flex-col gap-2 text-sm">
      {items.slice(0, 4).map((item) => (
        <li key={item.label + item.due_date} className="flex items-center justify-between gap-2">
          <Link href={item.href} className="hover:underline">
            {fm(dm.deadlineLine, {
              label: item.label,
              date: formatDate(item.due_date, { locale }),
            })}
          </Link>
          <Badge
            tone={
              item.status === "overdue"
                ? "danger"
                : item.status === "due_soon"
                  ? "warning"
                  : "neutral"
            }
          >
            {fm(dm.deadlineStatus, { status: item.status })}
          </Badge>
        </li>
      ))}
    </ul>
  );
}

export function WidgetBody(props: BodyProps): ReactNode {
  switch (props.data.widget) {
    case "bank_cash":
      return <BankCashBody {...props} />;
    case "cash_in_out":
      return <CashInOut {...props} />;
    case "invoices_owed":
      return <Aged {...props} side="receivables" />;
    case "bills_to_pay":
      return <Aged {...props} side="payables" />;
    case "pnl_snapshot":
      return <Pnl {...props} />;
    case "account_watchlist":
      return <Watchlist {...props} />;
    case "exceptions":
      return <Exceptions {...props} />;
    case "approvals":
      return <Approvals {...props} />;
    case "deadlines":
      return <Deadlines {...props} />;
    case "loan_payments": // FN-03-T17
      return (
        <LoanPaymentsBody
          data={props.data as LoanPaymentsData}
          locale={props.locale}
          fm={props.fm}
        />
      );
    case "deadline_calendar": // O-04-T16 (also exported for the O-05 portal home)
      return (
        <MiniCalendar
          org={props.org}
          data={props.data as unknown as MiniCalendarData}
          locale={props.locale}
          t={props.fm}
          today={props.data.as_of}
        />
      );
    case "disputes": // P-05-T09
      return (
        <DisputesBody data={props.data as DisputesTileData} locale={props.locale} fm={props.fm} />
      );
    case "taxes_due": // G-09-T32
      return <TaxesDueBody data={props.data as TaxesDueData} locale={props.locale} fm={props.fm} />;
    case "top_items_by_margin": // H-09-T11
      return (
        <TopItemsByMarginBody
          data={props.data as TopItemsData}
          locale={props.locale}
          fm={props.fm}
        />
      );
    case "management_kpis": // H-13-T10
    case "finance_kpis": // FN-05-T13: the same tiles on the finance group
      return (
        <ManagementKpisBody
          data={props.data as ManagementKpisData}
          locale={props.locale}
          fm={props.fm}
        />
      );
    default:
      return null;
  }
}
