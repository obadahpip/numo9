"use client";

/**
 * The five product notes of Home (Z-03): Accounting, Tax, Payroll, Inventory and Finance, each on
 * its own colour with the one figure that matters now. Pressing a note grows it in place and its
 * paper slides up with the next three things to look at and the way in. A note loads, fails and is
 * gated on its own; one the person's role can't see isn't shown.
 */
import {
  NAV_ICONS,
  NoteStrip,
  PRODUCT_TONES,
  Skeleton,
  formatDate,
  formatMoney,
  formatNumber,
  intlLocale,
  type AppLocale,
  type StripNote,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import type { ApiResult } from "@/auth/client";
import { useFormatMessage } from "@/i18n";
import type { InvoiceListRow } from "@/sales/invoices/api";

import { hm } from "./homeMessages";
import { daysBetween, isoToday, type HomeSources } from "./homeSources";

type Product = "accounting" | "tax" | "payroll" | "inventory" | "finance";
type State = "loading" | "ready" | "gated" | "hidden" | "failed";

interface Answer<T> {
  state: State;
  data?: T;
}

/** One answer as a state: outside the package is "gated", outside the role "hidden". */
export function useAnswer<T>(
  load: () => Promise<ApiResult<T>>,
  good: (body: T) => boolean,
  on = true,
): Answer<T> {
  const [answer, setAnswer] = useState<Answer<T>>({ state: "loading" });
  const check = useRef(good);
  useEffect(() => {
    if (!on) return;
    let live = true;
    load()
      .then((result) => {
        if (!live) return;
        if (result.status === 200 && result.body && check.current(result.body))
          setAnswer({ state: "ready", data: result.body });
        else if (result.status === 402) setAnswer({ state: "gated" });
        else if (result.status === 403) setAnswer({ state: "hidden" });
        else setAnswer({ state: "failed" });
      })
      .catch(() => live && setAnswer({ state: "failed" }));
    return () => {
      live = false;
    };
  }, [load, on]);
  return answer;
}

interface Row {
  key: string;
  title: string;
  detail: string;
  value: string;
  href: string;
}

interface Content {
  state: State;
  figure?: string;
  caption?: string;
  /** `null` while they load. */
  rows?: Row[] | null;
  /** Instead of rows, when there is none. */
  nothing?: string;
  link: { label: string; href: string };
}

function Face({ figure, caption }: Readonly<{ figure: ReactNode; caption: string }>) {
  // Words ("No pay day yet") and long amounts are set smaller than a short figure.
  const long = typeof figure === "string" && (figure.length > 11 || /^\p{L}{3}/u.test(figure));
  return (
    <>
      <span
        className={`figure block leading-tight ${long ? "text-lg min-[1280px]:max-[1439px]:text-base" : "text-[1.4375rem] min-[1280px]:max-[1439px]:text-lg"}`}
      >
        {figure}
      </span>
      <span className="n9-strip-caption mt-1 block text-sm leading-snug">{caption}</span>
    </>
  );
}

const LINE = "flex min-h-[3.125rem] items-center gap-2.5 text-sm leading-tight";

function Paper({ content }: Readonly<{ content: Content }>) {
  const { rows, nothing, link } = content;
  return (
    <ul className="[&>li+li]:border-t [&>li+li]:border-[var(--n9-border-base)]">
      {rows === null
        ? [0, 1, 2].map((i) => (
            <li key={i} className={LINE} aria-hidden="true">
              <Skeleton className="h-4 w-full" />
            </li>
          ))
        : (rows ?? []).slice(0, 3).map((row) => (
            <li key={row.key}>
              <Link href={row.href} className={`group ${LINE}`}>
                <span className="min-w-0 flex-1">
                  <span className="block truncate">{row.title}</span>
                  <span className="block truncate text-xs text-fg-muted">{row.detail}</span>
                </span>
                <span className="font-semibold whitespace-nowrap underline-offset-4 group-hover:underline">
                  {row.value}
                </span>
              </Link>
            </li>
          ))}
      {nothing && rows?.length === 0 ? (
        <li className={`${LINE} text-fg-muted`}>{nothing}</li>
      ) : null}
      <li>
        <Link
          href={link.href}
          className={`${LINE} font-semibold underline-offset-4 hover:underline`}
        >
          {link.label}
        </Link>
      </li>
    </ul>
  );
}

/** "8 Jan", "8 janv.": the day on a note or a ticket. */
export function shortDay(iso: string, locale: AppLocale): string {
  const parts = new Intl.DateTimeFormat(intlLocale(locale), {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).formatToParts(new Date(`${iso}T00:00:00Z`));
  const part = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${part("day")} ${part("month")}`;
}

export function ProductNotes({ org, sources }: Readonly<{ org: string; sources: HomeSources }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [open, setOpen] = useState<string | null>("accounting");
  // A note's rows load when the pointer or the focus gets to it, or it opens.
  const [reached, setReached] = useState<ReadonlySet<string>>(() => new Set(["accounting"]));
  const today = useMemo(() => isoToday(), []);
  const at = (path: string) => `/o/${org}/${path}`;
  const money = (value: string | number) => formatMoney(String(value), { locale });
  const quantity = (value: string) => formatNumber(value, { locale, maximumFractionDigits: 2 });
  const day = (iso: string) => formatDate(iso, { locale });

  // ---- accounting ---------------------------------------------------------------------------
  const owed = useAnswer(sources.owed, (body) => body.total !== undefined);
  const late = Number(owed.data?.overdue_count ?? 0);
  const nobody = Number(owed.data?.open_count ?? 0) === 0;
  const invoices = useAnswer(
    late > 0 ? sources.lateInvoices : sources.openInvoices,
    (body) => Array.isArray(body.results),
    owed.state === "ready" && !nobody && reached.has("accounting"),
  );
  const accounting: Content = {
    state: owed.state,
    figure: money(owed.data?.total ?? "0.00"),
    caption: late > 0 ? fm(hm.owedLate, { count: late }) : fm(hm.owedOnTime),
    rows: nobody
      ? []
      : invoices.state === "loading"
        ? null
        : ((invoices.data?.results ?? []) as InvoiceListRow[]).map((row) => ({
            key: row.id,
            title: row.customer.name,
            detail:
              row.due_date && row.due_date < today
                ? fm(hm.daysLate, { count: daysBetween(row.due_date, today) })
                : row.due_date
                  ? fm(hm.dueOn, { date: day(row.due_date) })
                  : "",
            value: money(row.amount_due),
            href: row.url,
          })),
    nothing: fm(hm.noInvoices),
    link: { label: fm(hm.allInvoices), href: at("sales/invoices") },
  };

  // ---- tax ------------------------------------------------------------------------------------
  const taxes = useAnswer(sources.taxesDue, (body) => Array.isArray(body.items));
  const returns = useAnswer(sources.deadlines, (body) => Array.isArray(body.items));
  const toPay = taxes.data?.items ?? [];
  const coming = (returns.data?.items ?? []).filter((item) => item.due_date >= today);
  const tax: Content = {
    state: taxes.state === "ready" && returns.state === "loading" ? "loading" : taxes.state,
    link: toPay.length
      ? { label: fm(hm.taxPayments), href: at("tax/payments") }
      : { label: fm(hm.taxReturns), href: at("tax/returns") },
    ...(toPay.length
      ? {
          figure: money(taxes.data?.amount ?? "0.00"),
          caption: taxes.data?.overdue?.count
            ? fm(hm.taxLate, { count: taxes.data.overdue.count })
            : fm(hm.taxBy, { date: shortDay(toPay[0]!.due_date, locale) }),
          rows: toPay.map((item) => ({
            key: item.id,
            title: item.label,
            detail: item.overdue
              ? fm(hm.daysLate, { count: daysBetween(item.due_date, today) })
              : fm(hm.dueOn, { date: day(item.due_date) }),
            value: money(item.balance),
            href: item.href,
          })),
        }
      : {
          figure: coming[0] ? shortDay(coming[0].due_date, locale) : fm(hm.nothingDue),
          caption: coming[0] ? fm(hm.nextReturn, { kind: coming[0].kind }) : fm(hm.noReturns),
          rows: coming.map((item) => ({
            key: item.href + item.due_date,
            title: item.label,
            detail: fm(hm.period, {
              start: shortDay(item.period_start, locale),
              end: shortDay(item.period_end, locale),
            }),
            value: shortDay(item.due_date, locale),
            href: item.href,
          })),
        }),
  };

  // ---- payroll --------------------------------------------------------------------------------
  const schedules = useAnswer(sources.schedules, (body) => Array.isArray(body.results));
  const payDays = (schedules.data?.results ?? [])
    .filter((schedule) => schedule.active && !schedule.archived)
    .flatMap((schedule) => schedule.upcoming.map((period) => ({ schedule, period })))
    .filter(({ period }) => period.pay_date >= today)
    .sort((a, b) => a.period.pay_date.localeCompare(b.period.pay_date));
  const payroll: Content = {
    state: schedules.state,
    figure: payDays[0] ? shortDay(payDays[0].period.pay_date, locale) : fm(hm.noPayDay),
    caption: payDays[0]
      ? fm(hm.payDay, { count: payDays[0].schedule.employees ?? 0 })
      : fm(hm.noPayDayHint),
    rows: payDays.map(({ schedule, period }) => ({
      key: `${schedule.id}-${period.pay_date}`,
      title: schedule.name,
      detail: fm(hm.period, {
        start: shortDay(period.start, locale),
        end: shortDay(period.end, locale),
      }),
      value: shortDay(period.pay_date, locale),
      href: at("payroll/runs"),
    })),
    link: payDays.length
      ? { label: fm(hm.payRuns), href: at("payroll/runs") }
      : { label: fm(hm.paySchedules), href: at("payroll/settings") },
  };

  // ---- inventory ------------------------------------------------------------------------------
  const stock = useAnswer(sources.lowStock, (body) => Array.isArray(body.results));
  const low = stock.data?.results ?? [];
  const inventory: Content = {
    state: stock.state,
    figure: fm(hm.toReorder, { count: stock.data?.items_below ?? 0 }),
    caption: fm(hm.toReorderHint),
    rows: low.map((alert) => ({
      key: alert.id,
      title: alert.item.name,
      detail: fm(hm.reorderAt, { quantity: quantity(alert.reorder_point) }),
      value: fm(hm.left, { quantity: quantity(alert.qty) }),
      href: at(`inventory/items/${alert.item.id}/stock`),
    })),
    nothing: fm(hm.stocked),
    link: low.length
      ? { label: fm(hm.reorder), href: at("inventory/reorder") }
      : { label: fm(hm.stock), href: at("inventory/stock") },
  };

  // ---- finance --------------------------------------------------------------------------------
  const lending = useAnswer(sources.loans, (body) => Array.isArray(body.results));
  const loans = (lending.data?.results ?? []).filter((loan) => loan.direction === "borrowed");
  const balance =
    loans.reduce((sum, loan) => sum + Math.round(Number(loan.balance) * 100), 0) / 100;
  const payments = loans.flatMap((loan) => loan.next_payment_date ?? []).sort();
  const finance: Content = {
    state: lending.state,
    figure: money(balance.toFixed(2)),
    caption: payments[0]
      ? fm(hm.loansNext, { count: loans.length, date: shortDay(payments[0], locale) })
      : fm(hm.loansOwed, { count: loans.length }),
    rows: loans.map((loan) => ({
      key: loan.id,
      title: loan.label,
      detail: loan.next_payment_date ? fm(hm.dueOn, { date: day(loan.next_payment_date) }) : "",
      value: money(loan.balance),
      href: at(`finance/loans/${loan.id}`),
    })),
    nothing: fm(hm.noLoans),
    link: { label: fm(hm.loans), href: at("finance/loans") },
  };

  const contents: [Product, Content][] = [
    ["accounting", accounting],
    ["tax", tax],
    ["payroll", payroll],
    ["inventory", inventory],
    ["finance", finance],
  ];
  const notes = contents.flatMap(([product, content]): StripNote[] => {
    if (content.state === "hidden") return [];
    const Icon = NAV_ICONS[product];
    const title = fm(hm[product]);
    const face =
      content.state === "loading" ? (
        <span role="status" className="flex flex-col gap-2 pt-1">
          <span className="sr-only">{fm(hm.loading)}</span>
          <Skeleton className="h-6 w-28" />
          <Skeleton className="h-3.5 w-20" />
        </span>
      ) : content.state === "gated" ? (
        <Face figure="" caption={fm(hm.notIncluded)} />
      ) : content.state === "failed" ? (
        <Face figure={fm(hm.failed)} caption={fm(hm.failedHint, { product: title })} />
      ) : (
        <Face figure={content.figure} caption={content.caption ?? ""} />
      );
    const paper: Content =
      content.state === "gated"
        ? {
            state: "gated",
            rows: [],
            nothing: fm(hm.notIncludedBody, { product: title }),
            link: { label: fm(hm.seePackages), href: at("settings/subscription") },
          }
        : content.state === "ready"
          ? content
          : { state: content.state, rows: [], link: content.link };
    return [
      {
        key: product,
        tone: PRODUCT_TONES[product] ?? "slate",
        icon: <Icon />,
        title,
        face,
        paper: <Paper content={paper} />,
      },
    ];
  });
  if (notes.length === 0) return null;
  return (
    <NoteStrip
      label={fm(hm.notes)}
      notes={notes}
      open={open}
      onOpenChange={setOpen}
      onReach={(key) => setReached((known) => (known.has(key) ? known : new Set(known).add(key)))}
    />
  );
}
