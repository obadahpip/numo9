"use client";

/**
 * Next 90 days (Z-03): one ticket per coming date — tax returns, pay days, payroll remittances,
 * loan payments, bills to pay and invoices customers should pay — in the colour of its product.
 * The strip is pulled with the finger, the mouse or the arrows and gives like rubber past its
 * ends. A ticket opens where it is, over the page, into what it is about and the way there.
 */
import {
  CloseIcon,
  RubberRail,
  Skeleton,
  formatDate,
  formatMoney,
  formatNumber,
  useStage,
  type AppLocale,
  type RubberRailHandle,
  type Tone,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import type { ApiResult } from "@/auth/client";
import { useFormatMessage } from "@/i18n";
import type { InvoiceListRow } from "@/sales/invoices/api";

import { hm } from "./homeMessages";
import { daysBetween, isoToday, type HomeSources } from "./homeSources";
import { shortDay } from "./ProductNotes";

export const HORIZON_DAYS = 90;
/** Of one kind at most this many, so a weekly pay schedule doesn't bury everything else. */
const PER_KIND = 4;
/** The width a ticket grows to, in px (20.375 rem, styles/notes.css). */
const OPEN_WIDTH = 326;

export interface Ticket {
  id: string;
  date: string;
  tone: Tone;
  title: string;
  amount: string;
  body: string;
  href: string;
  action: string;
}

const list = <T, R>(
  answer: PromiseSettledResult<ApiResult<T>>,
  read: (body: T) => R[] | undefined,
): R[] => {
  if (answer.status !== "fulfilled" || answer.value.status !== 200 || !answer.value.body) return [];
  const rows = read(answer.value.body);
  return Array.isArray(rows) ? rows : [];
};

/** The tickets, soonest first. Sources the person can't read are simply not in it. */
export async function readTickets(
  org: string,
  sources: HomeSources,
  fm: ReturnType<typeof useFormatMessage>,
  locale: AppLocale,
  today = isoToday(),
): Promise<Ticket[]> {
  const money = (value: string) => formatMoney(value, { locale });
  const day = (iso: string) => formatDate(iso, { locale });
  const soon = (date: string | null | undefined): date is string => {
    if (!date) return false;
    const days = daysBetween(today, date);
    return days >= 0 && days <= HORIZON_DAYS;
  };
  const [deadlines, schedules, remittances, loans, bills, invoices] = await Promise.allSettled([
    sources.deadlines(),
    sources.schedules(),
    sources.remittances(),
    sources.loans(),
    sources.openBills(),
    sources.openInvoices(),
  ]);

  const tickets: Ticket[][] = [
    list(deadlines, (body) => body.items)
      .filter((item) => soon(item.due_date))
      .map((item) => ({
        id: `return-${item.href}-${item.due_date}`,
        date: item.due_date,
        tone: "violet",
        title: fm(hm.ticketReturn, { kind: item.kind }),
        amount: "",
        body: fm(hm.ticketReturnBody, {
          label: item.label,
          start: day(item.period_start),
          end: day(item.period_end),
        }),
        href: item.href,
        action: fm(hm.openReturn),
      })),
    list(schedules, (body) => body.results)
      .filter((schedule) => schedule.active && !schedule.archived)
      .flatMap((schedule) =>
        (schedule.upcoming ?? [])
          .filter((period) => soon(period.pay_date))
          .map((period) => ({
            id: `pay-${schedule.id}-${period.pay_date}`,
            date: period.pay_date,
            tone: "blue" as const,
            title: fm(hm.ticketPay),
            amount: schedule.name,
            body: fm(hm.ticketPayBody, {
              start: day(period.start),
              end: day(period.end),
            }),
            href: `/o/${org}/payroll/runs`,
            action: fm(hm.openPayRuns),
          })),
      ),
    list(remittances, (body) => body.remittances)
      .filter((row) => soon(row.due_date) && Number(row.balance) > 0)
      .map((row) => ({
        id: `remittance-${row.id}`,
        date: row.due_date,
        tone: "blue",
        title: fm(hm.ticketRemittance),
        amount: money(row.balance),
        body: fm(hm.ticketRemittanceBody, {
          start: day(row.period_start),
          end: day(row.period_end),
        }),
        href: `/o/${org}/payroll/remittances/${row.id}`,
        action: fm(hm.openRemittance),
      })),
    list(loans, (body) => body.results)
      .filter((loan) => loan.direction === "borrowed" && soon(loan.next_payment_date))
      .map((loan) => ({
        id: `loan-${loan.id}`,
        date: loan.next_payment_date!,
        tone: "rose",
        title: fm(hm.ticketLoan),
        amount: loan.label,
        body: fm(hm.ticketLoanBody, {
          balance: money(loan.balance),
          rate: formatNumber(loan.nominal_annual_rate, { locale, maximumFractionDigits: 3 }),
        }),
        href: `/o/${org}/finance/loans/${loan.id}`,
        action: fm(hm.openLoan),
      })),
    list(bills, (body) => body.results)
      .filter((bill) => soon(bill.due_date))
      .map((bill) => ({
        id: `bill-${bill.id}`,
        date: bill.due_date!,
        tone: "green",
        title: fm(hm.ticketBill, { supplier: bill.supplier.name }),
        amount: money(bill.amount_due),
        body: fm(hm.ticketBillBody, { number: bill.supplier_invoice_no || bill.number }),
        href: bill.url,
        action: fm(hm.openBill),
      })),
    // The tab lists invoices only (credit notes have their own).
    list(invoices, (body) => body.results as InvoiceListRow[])
      .filter((row) => soon(row.due_date))
      .map((row) => ({
        id: `invoice-${row.id}`,
        date: row.due_date!,
        tone: "green",
        title: fm(hm.ticketInvoice, { customer: row.customer.name }),
        amount: money(row.amount_due),
        body: fm(hm.ticketInvoiceBody, { number: row.number_display || row.number }),
        href: row.url,
        action: fm(hm.openInvoice),
      })),
  ];
  return tickets
    .flatMap((kind) => kind.sort((a, b) => a.date.localeCompare(b.date)).slice(0, PER_KIND))
    .sort((a, b) => a.date.localeCompare(b.date));
}

function Arrow({ back = false }: Readonly<{ back?: boolean }>) {
  return (
    <svg
      aria-hidden="true"
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="rtl:-scale-x-100"
    >
      <path d={back ? "M15 6l-6 6 6 6" : "M9 6l6 6-6 6"} />
    </svg>
  );
}

function TicketCard({
  ticket,
  open,
  onToggle,
  onLeave,
}: Readonly<{
  ticket: Ticket;
  open: boolean;
  onToggle: (element: HTMLElement) => void;
  onLeave: () => void;
}>) {
  const locale = useLocale() as AppLocale;
  const id = useId();
  const card = useRef<HTMLLIElement>(null);
  useStage(card, open, onLeave);
  useEffect(() => {
    // The open ticket is taller than its place in the strip: bring all of it on screen.
    if (open)
      card.current?.firstElementChild?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }, [open]);
  const [number, ...month] = shortDay(ticket.date, locale).split(" ");
  return (
    <li
      ref={card}
      data-tone={ticket.tone}
      data-ticket={ticket.id}
      data-open={open ? "true" : "false"}
      className="n9-ticket"
    >
      <div className="n9-ticket-sheet">
        <button
          type="button"
          className="n9-ticket-face"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => card.current && onToggle(card.current)}
        >
          <span className="flex items-baseline gap-1.5">
            <span className="figure text-[1.75rem] leading-none">{number}</span>
            <span className="text-sm font-semibold">{month.join(" ")}</span>
          </span>
          <span className="mt-2 line-clamp-2 block max-w-44 leading-tight font-semibold text-balance">
            {ticket.title}
          </span>
          {ticket.amount ? (
            <span className="mt-0.5 block max-w-full truncate text-sm">{ticket.amount}</span>
          ) : null}
        </button>
        <span className="n9-ticket-close">
          <CloseIcon />
        </span>
        <div id={id} className="n9-ticket-more">
          <p className="leading-snug">{ticket.body}</p>
          <Link
            href={ticket.href}
            className="n9-press flex min-h-11 items-center justify-center rounded-[0.8125rem] bg-surface px-4 font-semibold text-fg"
          >
            {ticket.action}
          </Link>
        </div>
      </div>
    </li>
  );
}

export function NextNinety({ org, sources }: Readonly<{ org: string; sources: HomeSources }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [tickets, setTickets] = useState<Ticket[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const rail = useRef<RubberRailHandle>(null);
  const titleId = useId();
  const words = useMemo(() => ({ fm, locale }), [fm, locale]);

  useEffect(() => {
    let live = true;
    void readTickets(org, sources, words.fm, words.locale).then(
      (found) => live && setTickets(found),
    );
    return () => {
      live = false;
    };
  }, [org, sources, words]);

  const close = useCallback(() => {
    setOpen(null);
    rail.current?.settle();
  }, []);
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      close();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, close]);

  const arrow =
    "n9-press inline-flex size-11 items-center justify-center rounded-xl text-fg hover:bg-tone-note";
  return (
    <section aria-labelledby={titleId} data-next-ninety="" className="pt-8 pb-3">
      <div className="mb-3.5 flex items-center gap-1">
        <h2 id={titleId} className="me-auto text-xl font-bold text-fg">
          {fm(hm.next)}
        </h2>
        {tickets && tickets.length > 1 ? (
          <>
            <button
              type="button"
              className={arrow}
              aria-label={fm(hm.earlier)}
              onClick={() => rail.current?.nudge(-1)}
            >
              <Arrow back />
            </button>
            <button
              type="button"
              className={arrow}
              aria-label={fm(hm.later)}
              onClick={() => rail.current?.nudge(1)}
            >
              <Arrow />
            </button>
          </>
        ) : null}
      </div>
      {tickets === null ? (
        <div role="status" className="flex gap-2.5 overflow-hidden">
          <span className="sr-only">{fm(hm.loading)}</span>
          {[0, 1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-31 w-51 shrink-0 rounded-2xl" />
          ))}
        </div>
      ) : tickets.length === 0 ? (
        <p className="rounded-2xl bg-tone-tint px-5 py-6 text-fg" data-next-empty="">
          {fm(hm.nothingNext)}
        </p>
      ) : (
        <RubberRail
          list
          handle={rail}
          locked={open !== null}
          className="-mx-4 px-4 md:-mx-6 md:px-6 lg:-mx-8 lg:px-8"
        >
          {tickets.map((ticket) => (
            <TicketCard
              key={ticket.id}
              ticket={ticket}
              open={open === ticket.id}
              onLeave={close}
              onToggle={(element) => {
                if (open === ticket.id) return close();
                setOpen(ticket.id);
                rail.current?.reveal(element, OPEN_WIDTH);
              }}
            />
          ))}
        </RubberRail>
      )}
    </section>
  );
}
