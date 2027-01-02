"use client";

/**
 * Practice payroll overview (N-10-T06, wireframe n10-510): the organisations the signed-in member
 * runs payroll for in this practice — figures that filter the list, filter chips with counts, a
 * search, and one row per organisation with its next pay date, the run of the due period, a status
 * chip (icon + word, never colour alone), the remittance due and the action. Every action opens
 * the organisation itself (`/o/<org>/payroll/…`): "Run payroll" the pay-run wizard with the due
 * schedule and period pre-selected, "Continue / Open run" the existing run, "Set up a pay schedule"
 * the organisation's payroll settings. The filter lives in the address (`?filter=attention` is the
 * practice home tile's drill-down, N-10-T07; `&scope=mine` keeps a practice admin's "my
 * organisations").
 */
import { Badge, Button, EmptyState, ErrorState, SkeletonText, type BadgeTone } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { formatDay, formatMoney } from "@/payroll/runs/format";
import { practiceDirectoryUrl } from "@/routing/routes";

import {
  actionFor,
  practicePayrollApi,
  type OrgPayrollRow,
  type OverviewFilter,
  type OverviewScope,
  type PayrollOverview,
} from "./api";
import { m } from "./messages";

/** Shown in an empty cell (no schedule, no run, no remittance due). */
const NONE = "—";

const FILTER_LABELS = {
  all: m.filterAll,
  attention: m.filterAttention,
  due: m.filterDue,
  overdue: m.filterOverdue,
  awaiting: m.filterAwaiting,
  remittances: m.filterRemittances,
  no_schedule: m.filterNoSchedule,
} as const;

function matches(row: OrgPayrollRow, filter: OverviewFilter): boolean {
  switch (filter) {
    case "attention":
      return row.payroll_due || row.remittance_due;
    case "due":
      return row.payroll_due;
    case "overdue":
      return row.state === "overdue";
    case "awaiting":
      return row.awaiting_approval;
    case "remittances":
      return row.remittance_due;
    case "no_schedule":
      return row.state === "no_schedule";
    default:
      return true;
  }
}

export function PracticePayrollScreen({
  practice,
  initialFilter = "all",
  initialScope,
}: Readonly<{ practice: string; initialFilter?: OverviewFilter; initialScope?: OverviewScope }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const searchId = useId();
  const [data, setData] = useState<PayrollOverview | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [scope, setScope] = useState<OverviewScope | undefined>(initialScope);
  const [filter, setFilter] = useState<OverviewFilter>(initialFilter);
  const [query, setQuery] = useState("");

  useEffect(() => {
    let cancelled = false;
    void practicePayrollApi.overview(practice, { scope }).then((answer) => {
      if (cancelled) return;
      if (answer.status === 200 && Array.isArray(answer.body?.results)) {
        setData(answer.body);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [practice, scope, attempt]);

  const choose = (next: OverviewFilter) => {
    setFilter(next);
    const url = new URL(window.location.href);
    if (next === "all") url.searchParams.delete("filter");
    else url.searchParams.set("filter", next);
    window.history.replaceState(null, "", `${url.pathname}${url.search}`);
  };

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (data?.results ?? []).filter(
      (row) =>
        matches(row, filter) && (!needle || row.organisation.name.toLowerCase().includes(needle)),
    );
  }, [data, filter, query]);

  const header = (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="flex max-w-3xl flex-col gap-1">
        <h1 className="page-title">{fm(m.title)}</h1>
        {data ? (
          <p className="text-sm text-fg-muted">
            {fm(m.intro, { date: formatDay(locale, data.today) })}
          </p>
        ) : null}
      </div>
      {data && data.scopes.length > 1 ? (
        <ScopeSwitch value={data.scope} onChange={setScope} />
      ) : null}
    </div>
  );

  if (failed) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <ErrorState
          title={fm(m.loadFailed)}
          body={fm(m.loadFailedBody)}
          retryLabel={fm(m.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
          headingLevel={2}
        />
      </div>
    );
  }
  if (!data) {
    return (
      <div className="flex flex-col gap-6" aria-busy="true">
        {header}
        <p className="sr-only">{fm(m.loading)}</p>
        <SkeletonText lines={5} />
      </div>
    );
  }
  if (data.counts.all === 0) {
    return (
      <div className="flex flex-col gap-6" data-practice-payroll="">
        {header}
        <EmptyState
          title={fm(m.emptyTitle)}
          body={fm(m.emptyBody)}
          actions={[
            <Link
              key="directory"
              href={practiceDirectoryUrl(practice)}
              className="text-sm font-semibold text-fg-link underline"
            >
              {fm(m.emptyDirectory)}
            </Link>,
          ]}
        />
      </div>
    );
  }

  const figures: { key: OverviewFilter; label: string; count: number; danger?: boolean }[] = [
    { key: "due", label: fm(m.figureDue, { days: data.due_days }), count: data.counts.due },
    { key: "overdue", label: fm(m.figureOverdue), count: data.counts.overdue, danger: true },
    { key: "awaiting", label: fm(m.figureAwaiting), count: data.counts.awaiting },
    { key: "remittances", label: fm(m.figureRemittances), count: data.counts.remittances },
  ];

  return (
    <div className="flex flex-col gap-6" data-practice-payroll="">
      {header}
      <ul className="grid grid-cols-2 gap-4 lg:grid-cols-4" data-figures="">
        {figures.map((figure) => (
          <li key={figure.key}>
            <button
              type="button"
              aria-pressed={filter === figure.key}
              onClick={() => choose(filter === figure.key ? "all" : figure.key)}
              className={`flex w-full flex-col items-start gap-1 rounded-lg border p-4 text-left ${
                filter === figure.key
                  ? "border-transparent bg-tone-note"
                  : "border-border bg-surface hover:bg-tone-wash"
              }`}
              data-figure={figure.key}
            >
              <span
                className={`text-3xl font-bold tabular-nums ${
                  figure.danger && figure.count > 0 ? "text-fg-danger" : "text-fg"
                }`}
              >
                {String(figure.count)}
              </span>
              <span className="text-sm font-semibold text-fg">{figure.label}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label={fm(m.filters)} className="flex flex-wrap gap-2">
          {(Object.keys(FILTER_LABELS) as OverviewFilter[]).map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={filter === key}
              onClick={() => choose(key)}
              data-filter={key}
              className={`min-h-touch-target rounded-full border px-3 text-sm font-semibold ${
                filter === key
                  ? "border-tone-line bg-tone-note text-tone-ink"
                  : "border-border text-fg"
              }`}
            >
              {fm(m.filterChip, { label: fm(FILTER_LABELS[key]), count: data.counts[key] })}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor={searchId} className="text-sm text-fg-muted">
            {fm(m.search)}
          </label>
          <input
            id={searchId}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="min-h-11 w-64 rounded-md border border-border bg-surface px-2 text-sm text-fg"
          />
        </div>
      </div>
      {rows.length === 0 ? (
        <p role="status" className="n9-none" data-size="page">
          {fm(m.noMatch)}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full text-sm" aria-label={fm(m.tableLabel)}>
            <thead className="bg-surface-muted text-left text-fg-muted">
              <tr>
                <th scope="col" className="px-3 py-2">
                  {fm(m.colOrganisation)}
                </th>
                <th scope="col" className="px-3 py-2">
                  {fm(m.colSchedule)}
                </th>
                <th scope="col" className="px-3 py-2">
                  {fm(m.colPayDate)}
                </th>
                <th scope="col" className="px-3 py-2">
                  {fm(m.colRun)}
                </th>
                <th scope="col" className="px-3 py-2">
                  {fm(m.colStatus)}
                </th>
                <th scope="col" className="px-3 py-2">
                  {fm(m.colRemittance)}
                </th>
                <th scope="col" className="px-3 py-2 text-right">
                  {fm(m.colAction)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <Row key={row.organisation.id} row={row} locale={locale} />
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-fg-muted">{fm(m.count, { count: rows.length })}</p>
    </div>
  );
}

function StatusChip({ row }: { row: OrgPayrollRow }) {
  const fm = useFormatMessage();
  let tone: BadgeTone = "neutral";
  let text: string;
  let icon = "";
  if (row.state === "overdue") {
    tone = "danger";
    icon = "!";
    text = fm(m.statusOverdue);
  } else if (row.awaiting_approval) {
    tone = "info";
    icon = "…";
    text = fm(m.statusAwaiting);
  } else if (row.state === "due") {
    tone = "warning";
    icon = "◷";
    text = fm(m.statusDue, { days: row.next?.days ?? 0 });
  } else if (row.state === "upcoming") {
    text = fm(m.statusUpcoming);
  } else {
    text = fm(m.statusNoSchedule);
  }
  return (
    <Badge tone={tone} data-state={row.state}>
      {icon ? <span aria-hidden="true">{icon} </span> : null}
      {text}
    </Badge>
  );
}

function Row({ row, locale }: { row: OrgPayrollRow; locale: string }) {
  const fm = useFormatMessage();
  const next = row.next;
  const action = actionFor(row);
  const label =
    action.kind === "run"
      ? fm(m.actionRun)
      : action.kind === "setUp"
        ? fm(m.actionSetUp)
        : fm(action.kind === "continue" ? m.actionContinue : m.actionOpen, {
            number: next?.run?.number ?? "",
          });
  const remittance = row.remittance;
  return (
    <tr className="border-t border-border align-top" data-org={row.organisation.id}>
      <th scope="row" className="px-3 py-3 text-left font-semibold text-fg">
        {row.organisation.name}
        {row.open_off_cycle > 0 ? (
          <span className="block text-xs font-normal text-fg-muted">
            {fm(m.offCycle, { count: row.open_off_cycle })}
          </span>
        ) : null}
      </th>
      <td className="px-3 py-3">{next ? next.schedule.name : NONE}</td>
      <td className="px-3 py-3">
        {next ? (
          <>
            <span className="font-semibold">{formatDay(locale, next.pay_date)}</span>
            <span className={`block text-xs ${next.days < 0 ? "text-fg-danger" : "text-fg-muted"}`}>
              {next.days < 0
                ? fm(m.daysLate, { days: -next.days })
                : fm(m.daysToGo, { days: next.days })}
            </span>
          </>
        ) : (
          NONE
        )}
      </td>
      <td className="px-3 py-3">
        {next?.run
          ? fm(m.runNumber, { number: next.run.number, status: next.run.status })
          : next
            ? fm(m.notStarted)
            : NONE}
      </td>
      <td className="px-3 py-3">
        <StatusChip row={row} />
      </td>
      <td className="px-3 py-3">
        {remittance ? (
          <Badge tone={remittance.overdue ? "danger" : "warning"}>
            {fm(remittance.overdue ? m.remittanceOverdue : m.remittance, {
              date: formatDay(locale, remittance.due_date),
              amount: formatMoney(locale, remittance.amount),
            })}
          </Badge>
        ) : (
          NONE
        )}
      </td>
      <td className="px-3 py-3 text-right">
        <Button
          asChild
          size="sm"
          variant={action.kind === "run" && row.payroll_due ? "primary" : "secondary"}
        >
          <Link
            href={action.href}
            aria-label={fm(m.actionLabel, { action: label, organisation: row.organisation.name })}
            data-action={action.kind}
          >
            {label}
          </Link>
        </Button>
      </td>
    </tr>
  );
}

function ScopeSwitch({
  value,
  onChange,
}: {
  value: OverviewScope;
  onChange: (scope: OverviewScope) => void;
}) {
  const fm = useFormatMessage();
  const label = useId();
  const options: { value: OverviewScope; label: string }[] = [
    { value: "mine", label: fm(m.scopeMine) },
    { value: "all", label: fm(m.scopeAll) },
  ];
  return (
    <div role="group" aria-labelledby={label} className="flex items-center gap-2">
      <span id={label} className="text-sm text-fg-muted">
        {fm(m.scope)}
      </span>
      <div className="flex rounded-full border border-border p-0.5">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={value === option.value}
            className={`min-h-touch-target rounded-full px-3 text-sm font-semibold ${
              value === option.value ? "bg-tone-note text-tone-ink" : "text-fg"
            }`}
            onClick={() => onChange(option.value)}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  );
}
