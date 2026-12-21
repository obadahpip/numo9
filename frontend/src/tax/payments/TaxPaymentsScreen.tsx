"use client";

/**
 * Tax ▸ Tax payments (G-09-T28, wireframe G-09.1), `/o/:org/tax/payments`:
 *
 * - the **route chip** (provider / bank file / assisted only — the assisted route is always
 *   available) with a link to Settings ▸ Tax payment route;
 * - **tabs** Owing / Scheduled / In progress / Paid with counts (one status vocabulary);
 * - **filters** type, program account and status, and the **total owing** of what is shown;
 * - **obligation cards grouped by due date**: type and period, program account, amount and
 *   balance, "return not marked filed" (a warning chip, never a block), "refund expected"
 *   (never payable), the payment in progress; the button names the amount ("Pay $1,234.56" — or
 *   "Record payment of …" on the assisted route);
 * - **bulk select** of payable obligations → "Schedule for their due dates"; with one selected,
 *   `P` opens its review (never while typing or with a dialog open);
 * - an explicit gate when payroll obligations are hidden (Payroll not in the package — gap 6);
 * - positive empty states ("Nothing owing right now. The next amount comes due …").
 *
 * The review (pre-flight, pay button, live status) opens beside the list (`?obligation=<id>`
 * opens it directly — the notifications' link).
 */
import { Badge, Button, Checkbox, cn, ErrorState, INPUT_BASE, SkeletonText, Tabs } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { taxPaymentsApi, type Obligation, type ObligationList, type Tab } from "./api";
import { formatDay, formatMoney } from "./format";
import { sm, tm } from "./messages";
import { TaxStatusChip } from "./StatusChip";
import { AGENCY_TERM, KIND_TERM } from "./terms";

const SEP = " · ";
const SPACE = " ";
const TABS: Tab[] = ["owing", "scheduled", "in_progress", "paid"];
const TAB_LABEL = {
  owing: tm.tabOwing,
  scheduled: tm.tabScheduled,
  in_progress: tm.tabInProgress,
  paid: tm.tabPaid,
} as const;
const EMPTY = {
  owing: tm.emptyOwing,
  scheduled: tm.emptyScheduled,
  in_progress: tm.emptyInProgress,
  paid: tm.emptyPaid,
} as const;

export interface TaxPaymentsScreenProps {
  org: string;
  /** Obligation whose review opens first (`?obligation=`). */
  initialObligation?: string;
  /** The review panel (G-09-T29): rendered for the obligation being paid. */
  renderReview?: (props: {
    obligationId: string;
    onClose: () => void;
    onChanged: () => void;
  }) => ReactNode;
}

function typing(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return (
    target.isContentEditable ||
    ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName.toUpperCase())
  );
}

export function TaxPaymentsScreen({
  org,
  initialObligation,
  renderReview,
}: Readonly<TaxPaymentsScreenProps>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [data, setData] = useState<ObligationList | null>(null);
  const [failed, setFailed] = useState(false);
  const [tab, setTab] = useState<Tab>("owing");
  const [kind, setKind] = useState("");
  const [account, setAccount] = useState("");
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [reviewing, setReviewing] = useState<string | null>(initialObligation ?? null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const money = useCallback((value: string) => formatMoney(locale, value), [locale]);

  const load = useCallback(async () => {
    setFailed(false);
    const answer = await taxPaymentsApi.obligations(org);
    if (answer.status === 200 && answer.body) setData(answer.body);
    else setFailed(true);
  }, [org]);
  useEffect(() => {
    void load();
  }, [load]);

  const assisted = data?.route.route === "assisted_only" || data?.route.route === "unavailable";
  const accounts = useMemo(
    () => [...new Set((data?.results ?? []).map((row) => row.program_account).filter(Boolean))],
    [data],
  );
  const filtered = useMemo(
    () =>
      (data?.results ?? []).filter(
        (row) =>
          (!kind || row.kind === kind) &&
          (!account || row.program_account === account) &&
          (!status || row.status === status),
      ),
    [data, kind, account, status],
  );
  const counts = useMemo(() => {
    const out: Record<Tab, number> = { owing: 0, scheduled: 0, in_progress: 0, paid: 0 };
    for (const row of filtered) out[row.tab] += 1;
    return out;
  }, [filtered]);
  const owingTotal = useMemo(
    () =>
      filtered
        .filter((row) => row.tab === "owing" && row.payable)
        .reduce((sum, row) => sum + Math.round(Number(row.balance) * 100), 0) / 100,
    [filtered],
  );

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key.toLowerCase() !== "p" || event.metaKey || event.ctrlKey || event.altKey) return;
      if (typing(event.target) || reviewing || selected.size !== 1) return;
      if (document.querySelector('[role="dialog"]')) return;
      event.preventDefault();
      setReviewing([...selected][0] ?? null);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [reviewing, selected]);

  const header = (
    <header className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(tm.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(tm.intro)}</p>
    </header>
  );
  if (failed || !data) {
    return (
      <div className="flex flex-col gap-6 p-6" data-tax-payments="">
        {header}
        {failed ? (
          <ErrorState
            title={fm(tm.loadFailed)}
            retryLabel={fm(tm.retry)}
            onRetry={() => void load()}
          />
        ) : (
          <div role="status" aria-label={fm(tm.loading)}>
            <SkeletonText lines={6} />
          </div>
        )}
      </div>
    );
  }

  const route = data.route;
  const routeText =
    route.route === "provider"
      ? fm(tm.routeProvider, { provider: route.label || route.provider_key })
      : route.route === "bank_file"
        ? fm(tm.routeBankFile)
        : route.route === "unavailable"
          ? fm(tm.routeUnavailable)
          : fm(tm.routeAssisted);

  function toggle(id: string, on: boolean) {
    setSelected((current) => {
      const next = new Set(current);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  async function scheduleSelected() {
    setBusy(true);
    setNotice("");
    let done = 0;
    let failedCount = 0;
    for (const row of filtered.filter((item) => selected.has(item.id))) {
      const answer = await taxPaymentsApi.pay(org, {
        obligation: row.id,
        scheduled_for: row.due_date,
      });
      if (answer.status === 201) done += 1;
      else failedCount += 1;
    }
    setBusy(false);
    setSelected(new Set());
    setNotice(fm(tm.scheduleDone, { done, failed: failedCount }));
    await load();
  }

  const nextDue = data.results
    .filter((row) => row.tab !== "paid" && row.status !== "refund_expected")
    .map((row) => row.due_date)
    .sort()[0];

  function card(row: Obligation) {
    const refund = row.status === "refund_expected";
    const partly = row.status === "partly_paid";
    return (
      <li
        key={row.id}
        data-obligation={row.id}
        className="flex flex-wrap items-start gap-3 rounded-lg border border-border bg-surface p-4"
      >
        {row.payable && data?.can.initiate ? (
          <Checkbox
            aria-label={fm(tm.selectObligation, { label: row.label })}
            checked={selected.has(row.id)}
            onCheckedChange={(value) => toggle(row.id, value === true)}
            className="mt-1"
          />
        ) : (
          <span className="w-5" aria-hidden="true" />
        )}
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-semibold text-fg">{row.label}</h3>
            <TaxStatusChip status={row.status} />
            {!row.return_filed && <Badge tone="neutral">{fm(tm.returnNotFiled)}</Badge>}
          </div>
          <p className="text-sm text-fg-muted">
            {[
              fm(KIND_TERM[row.kind]),
              fm(AGENCY_TERM[row.agency]),
              row.program_account ? fm(tm.programAccount, { number: row.program_account }) : "",
            ]
              .filter(Boolean)
              .join(SEP)}
          </p>
          {row.period_start && row.period_end && row.period_start !== row.period_end ? (
            <p className="text-sm text-fg-muted">
              {fm(tm.period, {
                start: formatDay(locale, row.period_start),
                end: formatDay(locale, row.period_end),
              })}
            </p>
          ) : null}
          {row.in_flight ? (
            <p className="text-sm text-fg">
              {row.in_flight.status === "scheduled" && row.in_flight.scheduled_for
                ? fm(tm.scheduledFor, { date: formatDay(locale, row.in_flight.scheduled_for) })
                : fm(tm.inFlight, {
                    amount: money(row.in_flight.amount),
                    status: fm(sm[row.in_flight.status]),
                  })}
              {SPACE}
              <Link
                className="font-semibold underline"
                href={`/o/${org}/tax/payments/${row.in_flight.id}`}
              >
                {fm(tm.openPayment)}
              </Link>
            </p>
          ) : null}
        </div>
        <div className="flex flex-col items-end gap-2 text-end">
          {refund ? (
            <p className="text-sm font-semibold text-fg">
              {fm(tm.refundExpected, { amount: money(String(-Number(row.balance))) })}
            </p>
          ) : (
            <p className="text-lg font-semibold text-fg tabular-nums">
              {fm(tm.balance, { amount: money(row.balance) })}
            </p>
          )}
          {partly ? (
            <p className="text-xs text-fg-muted">
              {fm(tm.paidSoFar, {
                paid: money(String(Number(row.amount_paid) + Number(row.paid_elsewhere))),
                due: money(row.amount_due),
              })}
            </p>
          ) : null}
          {row.payable && data?.can.initiate ? (
            <Button onClick={() => setReviewing(row.id)} data-pay={row.id}>
              {fm(assisted ? tm.recordAmount : tm.payAmount, { amount: money(row.balance) })}
            </Button>
          ) : null}
        </div>
      </li>
    );
  }

  function panel(name: Tab) {
    const rows = filtered
      .filter((row) => row.tab === name)
      .sort((a, b) => a.due_date.localeCompare(b.due_date));
    if (!rows.length) {
      const text =
        name === "owing" && nextDue
          ? fm(tm.emptyOwingNext, { date: formatDay(locale, nextDue) })
          : fm(EMPTY[name]);
      return (
        <p data-state="empty" className="py-8 text-center text-fg-muted">
          {text}
        </p>
      );
    }
    const groups = new Map<string, Obligation[]>();
    for (const row of rows) groups.set(row.due_date, [...(groups.get(row.due_date) ?? []), row]);
    return (
      <div className="flex flex-col gap-6 pt-4">
        {[...groups.entries()].map(([due, items]) => (
          <section key={due} aria-labelledby={`${ids}-${name}-${due}`}>
            <h2 id={`${ids}-${name}-${due}`} className="mb-2 text-sm font-semibold text-fg-muted">
              {fm(tm.dueGroup, { date: formatDay(locale, due) })}
            </h2>
            <ul className="flex flex-col gap-3">{items.map(card)}</ul>
          </section>
        ))}
      </div>
    );
  }

  const select = (
    id: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options: { value: string; label: string }[],
  ) => (
    <label className="flex flex-col gap-1 text-sm font-medium text-fg" htmlFor={id}>
      {label}
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={cn(INPUT_BASE, "min-w-40")}
      >
        <option value="">{fm(tm.filterAll)}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <div className="flex flex-col gap-6 p-6" data-tax-payments="">
      {header}
      <div className="flex flex-wrap items-center gap-3">
        <Badge
          tone={route.route === "unavailable" ? "warning" : "inverse"}
          data-route={route.route}
        >
          {routeText}
        </Badge>
        {route.sandbox ? <Badge tone="accent">{fm(tm.routeSandbox)}</Badge> : null}
        <Link className="text-sm underline" href={`/o/${org}/settings/tax-payment-route`}>
          {fm(tm.routeSettings)}
        </Link>
      </div>
      {data.gated.map((gate) => (
        <div
          key={gate.product}
          role="note"
          data-gate={gate.product}
          className="rounded-lg border border-border bg-surface-muted p-4 text-sm text-fg"
        >
          {fm(tm.gated, {
            count: gate.hidden,
            product: gate.product_name,
            packages: gate.packages.map((item) => item.name).join(", "),
          })}
          {SPACE}
          <Link className="font-semibold underline" href={`/o/${org}/settings/subscription`}>
            {fm(tm.comparePackages)}
          </Link>
        </div>
      ))}
      <div className="flex flex-wrap items-end gap-4">
        {select(
          `${ids}-kind`,
          fm(tm.filterKind),
          kind,
          setKind,
          data.kinds.map((item) => ({ value: item.value, label: fm(KIND_TERM[item.value]) })),
        )}
        {select(
          `${ids}-account`,
          fm(tm.filterAccount),
          account,
          setAccount,
          accounts.map((item) => ({ value: item, label: item })),
        )}
        {select(
          `${ids}-status`,
          fm(tm.filterStatus),
          status,
          setStatus,
          (["owing", "partly_paid", "paid", "refund_expected", "nothing_owing"] as const).map(
            (item) => ({ value: item, label: fm(sm[item]) }),
          ),
        )}
        <p className="ms-auto text-lg font-semibold text-fg tabular-nums" data-total-owing="">
          {fm(tm.totalOwing, { amount: money(String(owingTotal)) })}
        </p>
      </div>
      {data.can.initiate && selected.size > 0 ? (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface-muted p-3">
          <span className="text-sm font-semibold">
            {fm(tm.selectedCount, { count: selected.size })}
          </span>
          <Button onClick={() => void scheduleSelected()} disabled={busy}>
            {fm(tm.scheduleSelected)}
          </Button>
          <Button variant="ghost" onClick={() => setSelected(new Set())}>
            {fm(tm.clearSelection)}
          </Button>
          {selected.size === 1 ? (
            <span className="text-xs text-fg-muted">{fm(tm.shortcutHint)}</span>
          ) : null}
        </div>
      ) : null}
      <p role="status" aria-live="polite" className="text-sm text-fg">
        {notice}
      </p>
      <Tabs
        label={fm(tm.tabsLabel)}
        value={tab}
        onValueChange={(value) => setTab(value as Tab)}
        items={TABS.map((name) => ({
          value: name,
          label: fm(TAB_LABEL[name]),
          count: counts[name],
          content: panel(name),
        }))}
      />
      {reviewing && renderReview
        ? renderReview({
            obligationId: reviewing,
            onClose: () => setReviewing(null),
            onChanged: () => void load(),
          })
        : null}
    </div>
  );
}
