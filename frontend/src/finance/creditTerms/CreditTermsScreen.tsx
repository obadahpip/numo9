"use client";

/**
 * Credit terms & interest (FN-04-T15, wireframe FN-04.4): four tabs — Discounts captured,
 * Discounts missed (E-07 discounts as FN-04-T10 reports them: by supplier, customer or month),
 * Interest charged (to customers) and Interest received (from suppliers) — for a period (default:
 * this quarter to date), with tiles, a table with its total row, the GL tie-out strip, an empty
 * state, export of the tab (CSV / XLSX), "Run interest…" and the link to the accounts mapping.
 * At `/o/:org/finance/credit-terms`.
 */
import { formatMoney, Tabs, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  type DiscountAnalytics,
  type InterestAnalytics,
  type Period,
  screenApi,
  type Tab,
} from "./screenApi";
import { sc } from "./screenMessages";

const INPUT = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const LINK =
  "inline-flex min-h-touch-target items-center rounded-md border border-border bg-surface px-3 text-sm font-semibold text-fg";
type By = "supplier" | "customer" | "month";

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** This calendar quarter to date (the screen's default period). */
export function quarterToDate(today = new Date()): Period {
  const start = new Date(today.getFullYear(), Math.floor(today.getMonth() / 3) * 3, 1);
  return { date_from: iso(start), date_to: iso(today) };
}

const day = (value: string) => new Date(`${value}T12:00:00`);

function TieOut({ text, difference }: Readonly<{ text: string; difference: string }>) {
  const fm = useFormatMessage();
  const ok = Number(difference) === 0;
  return (
    <p
      className={`rounded-md p-3 text-sm text-fg ${ok ? "bg-surface-success-subtle" : "bg-surface-warning-subtle"}`}
      data-tieout={ok ? "ok" : "off"}
    >
      {fm(sc.tieoutLine, { status: ok ? fm(sc.tieoutOk) : fm(sc.tieoutOff), text })}
    </p>
  );
}

function DiscountsTab({
  data,
  tab,
}: Readonly<{ data: DiscountAnalytics; tab: "captured" | "missed" }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string) => formatMoney(value, { locale });
  const share = (value: string | null) =>
    value === null ? fm(sc.noShare) : fm(sc.sharePct, { value: Number(value) });
  const groups = data.groups.filter((g) =>
    tab === "captured" ? g.captured_count > 0 : g.missed_count > 0,
  );
  if (!groups.length) {
    return (
      <p className="text-sm text-fg-muted" data-empty="">
        {fm(sc.emptyDiscounts, { from: day(data.date_from), to: day(data.date_to) })}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 md:grid-cols-3">
        <div className="rounded-md border border-border p-3" data-tile="captured">
          <p className="text-sm text-fg-muted">{fm(sc.tileCaptured)}</p>
          <p className="text-xl font-semibold tabular-nums">{money(data.captured)}</p>
          <p className="text-sm text-fg-muted">
            {fm(sc.documents, { count: data.captured_count })}
          </p>
        </div>
        <div className="rounded-md border border-border p-3" data-tile="missed">
          <p className="text-sm text-fg-muted">{fm(sc.tileMissed)}</p>
          <p className="text-xl font-semibold tabular-nums">{money(data.missed)}</p>
          <p className="text-sm text-fg-muted">{fm(sc.documents, { count: data.missed_count })}</p>
        </div>
        <div className="rounded-md border border-border p-3" data-tile="share">
          <p className="text-sm text-fg-muted">{fm(sc.tileShare)}</p>
          <p className="text-xl font-semibold tabular-nums">{share(data.share)}</p>
          <p className="text-sm text-fg-muted">{fm(sc.tileShareNote)}</p>
        </div>
      </div>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-border">
              <th scope="col" className="py-2 pr-4">
                {data.group_by === "month" ? fm(sc.colMonth) : fm(sc.colContact)}
              </th>
              <th scope="col" className="py-2 pr-4 text-right">
                {fm(sc.colCapturedCount)}
              </th>
              <th scope="col" className="py-2 pr-4 text-right">
                {fm(sc.colCaptured)}
              </th>
              <th scope="col" className="py-2 pr-4 text-right">
                {fm(sc.colMissedCount)}
              </th>
              <th scope="col" className="py-2 pr-4 text-right">
                {fm(sc.colMissed)}
              </th>
              <th scope="col" className="py-2 text-right">
                {fm(sc.colShare)}
              </th>
            </tr>
          </thead>
          <tbody>
            {groups.map((g) => (
              <tr key={g.key} className="border-b border-border" data-group={g.key}>
                <th scope="row" className="py-2 pr-4 font-normal">
                  {g.label}
                </th>
                <td className="py-2 pr-4 text-right tabular-nums">{g.captured_count}</td>
                <td className="py-2 pr-4 text-right tabular-nums">{money(g.captured)}</td>
                <td className="py-2 pr-4 text-right tabular-nums">{g.missed_count}</td>
                <td className="py-2 pr-4 text-right tabular-nums">{money(g.missed)}</td>
                <td className="py-2 text-right tabular-nums">{share(g.share)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="font-semibold" data-total="">
              <th scope="row" className="py-2 pr-4">
                {fm(sc.total)}
              </th>
              <td className="py-2 pr-4 text-right tabular-nums">{data.captured_count}</td>
              <td className="py-2 pr-4 text-right tabular-nums">{money(data.captured)}</td>
              <td className="py-2 pr-4 text-right tabular-nums">{data.missed_count}</td>
              <td className="py-2 pr-4 text-right tabular-nums">{money(data.missed)}</td>
              <td className="py-2 text-right tabular-nums">{share(data.share)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <TieOut
        difference={data.tieout.difference}
        text={fm(sc.tieoutDiscount, {
          captured: money(data.captured),
          gl: money(data.tieout.gl_discount),
          tax: money(data.tieout.gl_tax_share),
          difference: money(data.tieout.difference),
        })}
      />
      <p className="text-sm text-fg-muted">{fm(sc.note)}</p>
    </div>
  );
}

function InterestTab({ data }: Readonly<{ data: InterestAnalytics }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string) => formatMoney(value, { locale });
  const received = data.kind === "received";
  if (!data.groups.length) {
    return (
      <p className="text-sm text-fg-muted" data-empty="">
        {fm(sc.emptyInterest, { from: day(data.date_from), to: day(data.date_to) })}
      </p>
    );
  }
  const accounts = data.tieout.accounts.map((a) => `${a.code} ${a.name}`).join(", ");
  return (
    <div className="flex flex-col gap-4">
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-border">
              <th scope="col" className="py-2 pr-4">
                {received ? fm(sc.colSupplier) : fm(sc.colCustomer)}
              </th>
              <th scope="col" className="py-2 pr-4 text-right">
                {received ? fm(sc.colBills) : fm(sc.colInvoices)}
              </th>
              <th scope="col" className="py-2 pr-4 text-right">
                {received ? fm(sc.colRecords) : fm(sc.colCharged)}
              </th>
              <th scope="col" className="py-2 pr-4 text-right">
                {fm(sc.colAmount)}
              </th>
              {received ? (
                <th scope="col" className="py-2 text-right">
                  {fm(sc.colNonDeductible)}
                </th>
              ) : null}
            </tr>
          </thead>
          <tbody>
            {data.groups.map((g) => (
              <tr key={g.key} className="border-b border-border" data-group={g.key}>
                <th scope="row" className="py-2 pr-4 font-normal">
                  {g.label}
                </th>
                <td className="py-2 pr-4 text-right tabular-nums">{g.documents}</td>
                <td className="py-2 pr-4 text-right tabular-nums">{g.items}</td>
                <td className="py-2 pr-4 text-right tabular-nums">{money(g.amount)}</td>
                {received ? (
                  <td className="py-2 text-right tabular-nums">{money(g.non_deductible)}</td>
                ) : null}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="font-semibold" data-total="">
              <th scope="row" className="py-2 pr-4">
                {fm(sc.total)}
              </th>
              <td className="py-2 pr-4 text-right tabular-nums">{data.documents}</td>
              <td className="py-2 pr-4 text-right tabular-nums">{data.items}</td>
              <td className="py-2 pr-4 text-right tabular-nums">{money(data.total)}</td>
              {received ? (
                <td className="py-2 text-right tabular-nums">{money(data.non_deductible)}</td>
              ) : null}
            </tr>
          </tfoot>
        </table>
      </div>
      <TieOut
        difference={data.tieout.difference}
        text={fm(sc.tieoutInterest, {
          total: money(data.total),
          accounts,
          gl: money(data.tieout.gl),
          difference: money(data.tieout.difference),
        })}
      />
    </div>
  );
}

export function CreditTermsScreen({ org, today }: Readonly<{ org: string; today?: Date }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [tab, setTab] = useState<Tab>("captured");
  const [period, setPeriod] = useState<Period>(() => quarterToDate(today));
  const [by, setBy] = useState<By>("supplier");
  const [side, setSide] = useState<"purchase" | "sales">("purchase");
  const [discounts, setDiscounts] = useState<DiscountAnalytics | null>(null);
  const [interest, setInterest] = useState<InterestAnalytics | null>(null);
  const [failed, setFailed] = useState(false);
  const groupBy = by === "month" ? "month" : "contact";
  const discountTab = tab === "captured" || tab === "missed";

  useEffect(() => {
    let live = true;
    setFailed(false);
    if (discountTab) {
      setDiscounts(null);
      void screenApi.discounts(org, period, side, groupBy).then((r) => {
        if (!live) return;
        if (r.status === 200) setDiscounts(r.body);
        else setFailed(true);
      });
    } else {
      setInterest(null);
      const call = tab === "charged" ? screenApi.charged : screenApi.received;
      void call(org, period).then((r) => {
        if (!live) return;
        if (r.status === 200) setInterest(r.body);
        else setFailed(true);
      });
    }
    return () => {
      live = false;
    };
  }, [org, period, side, groupBy, tab, discountTab]);

  const choose = (value: By) => {
    setBy(value);
    if (value === "supplier") setSide("purchase");
    if (value === "customer") setSide("sales");
  };

  const body = failed ? (
    <p role="alert" className="text-sm text-fg-danger">
      {fm(sc.unavailable)}
    </p>
  ) : discountTab ? (
    discounts ? (
      <DiscountsTab data={discounts} tab={tab} />
    ) : null
  ) : interest ? (
    <InterestTab data={interest} />
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(sc.pageTitle)}</h1>
        <div className="flex flex-wrap gap-2">
          <Link href={`/o/${org}/finance/credit-terms/interest-run`} className={LINK}>
            {fm(sc.runInterest)}
          </Link>
          <a
            href={screenApi.exportUrl(org, tab, "csv", period, side, groupBy)}
            className={LINK}
            download
          >
            {fm(sc.exportCsv)}
          </a>
          <a
            href={screenApi.exportUrl(org, tab, "xlsx", period, side, groupBy)}
            className={LINK}
            download
          >
            {fm(sc.exportXlsx)}
          </a>
          <Link href={`/o/${org}/finance/settings`} className={LINK}>
            {fm(sc.accountsLink)}
          </Link>
        </div>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-from`} className="text-sm font-semibold text-fg">
            {fm(sc.from)}
          </label>
          <input
            id={`${ids}-from`}
            type="date"
            className={INPUT}
            value={period.date_from}
            onChange={(e) => e.target.value && setPeriod({ ...period, date_from: e.target.value })}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-to`} className="text-sm font-semibold text-fg">
            {fm(sc.to)}
          </label>
          <input
            id={`${ids}-to`}
            type="date"
            className={INPUT}
            value={period.date_to}
            onChange={(e) => e.target.value && setPeriod({ ...period, date_to: e.target.value })}
          />
        </div>
        {discountTab ? (
          <div role="radiogroup" aria-label={fm(sc.by)} className="flex gap-3">
            {(
              [
                ["supplier", sc.bySupplier],
                ["customer", sc.byCustomer],
                ["month", sc.byMonth],
              ] as const
            ).map(([value, label]) => (
              <label key={value} className="flex min-h-11 items-center gap-2 text-sm text-fg">
                <input
                  type="radio"
                  name={`${ids}-by`}
                  className="size-5"
                  checked={by === value}
                  onChange={() => choose(value)}
                />
                {fm(label)}
              </label>
            ))}
          </div>
        ) : null}
      </div>
      <Tabs
        label={fm(sc.tabs)}
        value={tab}
        onValueChange={(value) => setTab(value as Tab)}
        items={[
          {
            value: "captured",
            label: fm(sc.tabCaptured),
            content: tab === "captured" ? body : null,
          },
          { value: "missed", label: fm(sc.tabMissed), content: tab === "missed" ? body : null },
          { value: "charged", label: fm(sc.tabCharged), content: tab === "charged" ? body : null },
          {
            value: "received",
            label: fm(sc.tabReceived),
            content: tab === "received" ? body : null,
          },
        ]}
      />
    </div>
  );
}
