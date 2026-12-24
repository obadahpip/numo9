"use client";

/**
 * Pay-runs list (N-02-T19), `/o/:org/payroll/runs`: every run, newest pay date first — number
 * (link to its wizard), type, schedule, period, pay date, employees, gross, net and a status chip
 * (words and a dot, never colour alone; "Needs recalculation" for a stale run). Status chips with
 * counts (several at once), run type and schedule filters, search by run number, saved views
 * (`payroll.runs`, personal, on the server). "New pay run" — also `Alt+P` anywhere (quick-create
 * registry) — opens the wizard. `/` focuses the search.
 *
 * States: loading, teaching empty state, no results, error with retry, the locked panel on a 402
 * (Payroll product — never a redirect).
 */
import { Can } from "@/org/Can";
import { Badge, type BadgeTone, type FeatureDecision } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";
import { SavedViewChips } from "@/sales/invoices/SavedViewChips";
import type { ListView } from "@/sales/invoices/savedViews";

import { scheduleApi, type PaySchedule } from "../schedules/scheduleApi";
import { formatDay, formatMoney, formatPeriod } from "./format";
import {
  EMPTY_FILTERS,
  RUN_STATUSES,
  RUN_TYPES,
  filtersOf,
  payRunListApi,
  viewFields,
  type PayRunFilters,
  type PayRunPage,
  type PayRunRow,
} from "./listApi";
import { lsm } from "./listMessages";
import type { RunStatus, RunType } from "./runApi";

export const SEARCH_DEBOUNCE_MS = 300;
const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const TONES: Record<RunStatus, BadgeTone> = {
  draft: "neutral",
  calculated: "info",
  submitted: "warning",
  approved: "accent",
  posted: "success",
  paid: "success",
  voided: "neutral",
};

export function newPayRunUrl(org: string): string {
  return `/o/${org}/payroll/runs/new`;
}

export function PayRunStatusChip({ status }: Readonly<{ status: RunStatus }>) {
  const fm = useFormatMessage();
  return (
    <Badge tone={TONES[status]} dot data-status={status}>
      {fm(lsm.status, { status })}
    </Badge>
  );
}

function isTyping(target: EventTarget | null): boolean {
  const node = target as HTMLElement | null;
  if (!node) return false;
  return ["INPUT", "TEXTAREA", "SELECT"].includes(node.tagName) || node.isContentEditable;
}

export function PayRunList({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const searchRef = useRef<HTMLInputElement>(null);
  const [filters, setFilters] = useState<PayRunFilters>(EMPTY_FILTERS);
  const [page, setPage] = useState<PayRunPage | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [schedules, setSchedules] = useState<PaySchedule[]>([]);
  const [views, setViews] = useState<ListView[]>([]);
  const [activeView, setActiveView] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    const timer = setTimeout(
      () => {
        void payRunListApi.list(org, filters).then((answer) => {
          if (cancelled) return;
          const decision = answer.status === 402 ? decisionFromError(answer.body) : null;
          if (decision) {
            setGated(decision);
            setState("ready");
          } else if (answer.status === 200 && Array.isArray(answer.body?.results)) {
            setGated(null);
            setPage(answer.body);
            setState("ready");
          } else setState("error");
        });
      },
      filters.q.trim() ? SEARCH_DEBOUNCE_MS : 0,
    );
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [org, filters, attempt]);

  const applyView = useCallback((saved: ListView) => {
    setFilters(filtersOf(saved));
    setActiveView(saved.id);
  }, []);

  useEffect(() => {
    void scheduleApi.list(org).then((answer) => {
      if (answer.status === 200 && Array.isArray(answer.body?.results))
        setSchedules(answer.body.results);
    });
    void payRunListApi.views(org).then((answer) => {
      if (answer.status !== 200 || !Array.isArray(answer.body)) return;
      setViews(answer.body);
      const opening = answer.body.find((v) => v.is_default);
      if (opening) applyView(opening);
    });
  }, [org, applyView]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return;
      if (event.key === "/") {
        event.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const change = (next: Partial<PayRunFilters>) => setFilters((all) => ({ ...all, ...next }));
  const toggle = (status: RunStatus) =>
    change({
      statuses: filters.statuses.includes(status)
        ? filters.statuses.filter((s) => s !== status)
        : [...filters.statuses, status],
    });
  const active = views.find((v) => v.id === activeView) ?? null;
  const modified =
    active !== null &&
    JSON.stringify(viewFields(filtersOf(active))) !== JSON.stringify(viewFields(filters));
  const filtered =
    filters.statuses.length > 0 ||
    filters.runType !== null ||
    filters.schedule !== null ||
    filters.q.trim() !== "";
  const chip = (pressed: boolean) =>
    `min-h-11 rounded-full border px-3 py-1 text-sm ${
      pressed
        ? "border-border-strong bg-surface-muted font-semibold text-fg"
        : "border-border text-fg-muted"
    }`;
  const rows: PayRunRow[] = page?.results ?? [];

  return (
    <div className="flex flex-col gap-5" data-pay-runs-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(lsm.title)}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`/o/${org}/payroll/settings`}
            className="rounded-md px-3 py-2 text-sm text-fg-link underline"
          >
            {fm(lsm.settings)}
          </Link>
          <Can org={org} permission="payroll.runs.prepare">
            {/* The one primary button style; the shortcut is a tooltip, not a chip in the label. */}
            <Link
              href={newPayRunUrl(org)}
              className="inline-flex min-h-touch-target items-center rounded-md bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
              aria-keyshortcuts="Alt+P"
              title={fm(lsm.shortcut)}
              data-new-pay-run-link=""
            >
              {fm(lsm.newRun)}
            </Link>
          </Can>
        </div>
      </div>
      {gated ? (
        <GatedPanel decision={gated} />
      ) : (
        <>
          <SavedViewChips
            views={views}
            activeId={activeView}
            modified={modified}
            onApply={applyView}
            onSave={async (name) => {
              const answer = await payRunListApi.createView(org, { name, ...viewFields(filters) });
              if (answer.status !== 201) return fm(lsm.viewNotSaved);
              setViews((all) => [...all, answer.body]);
              setActiveView(answer.body.id);
              return null;
            }}
            onUpdate={() => {
              if (!active) return;
              void payRunListApi.updateView(org, active.id, viewFields(filters)).then((answer) => {
                if (answer.status === 200)
                  setViews((all) => all.map((v) => (v.id === active.id ? answer.body : v)));
              });
            }}
            onDelete={(saved) => {
              void payRunListApi.removeView(org, saved.id).then((answer) => {
                if (answer.status === 204 || answer.status === 200) {
                  setViews((all) => all.filter((v) => v.id !== saved.id));
                  setActiveView(null);
                }
              });
            }}
          />
          <div className="flex flex-wrap items-end gap-3">
            <div role="group" aria-label={fm(lsm.statuses)} className="flex flex-wrap gap-1">
              {RUN_STATUSES.map((status) => (
                <button
                  key={status}
                  type="button"
                  aria-pressed={filters.statuses.includes(status)}
                  onClick={() => toggle(status)}
                  className={chip(filters.statuses.includes(status))}
                  data-status-chip={status}
                >
                  {fm(lsm.statusChip, { status, count: page?.status_counts[status] ?? 0 })}
                </button>
              ))}
            </div>
            <div className="flex flex-col gap-1 text-sm text-fg">
              <label htmlFor={`${id}-type`}>{fm(lsm.runType)}</label>
              <select
                id={`${id}-type`}
                className={FIELD}
                value={filters.runType ?? ""}
                onChange={(e) => change({ runType: (e.target.value || null) as RunType | null })}
              >
                <option value="">{fm(lsm.anyType)}</option>
                {RUN_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {fm(lsm.type, { type })}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1 text-sm text-fg">
              <label htmlFor={`${id}-schedule`}>{fm(lsm.schedule)}</label>
              <select
                id={`${id}-schedule`}
                className={FIELD}
                value={filters.schedule ?? ""}
                onChange={(e) => change({ schedule: e.target.value || null })}
              >
                <option value="">{fm(lsm.anySchedule)}</option>
                {schedules.map((s) => (
                  <option key={s.id} value={s.id ?? ""}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1 text-sm text-fg">
              <label htmlFor={`${id}-search`}>{fm(lsm.search)}</label>
              <input
                id={`${id}-search`}
                ref={searchRef}
                type="search"
                className={FIELD}
                value={filters.q}
                aria-keyshortcuts="/"
                onChange={(e) => change({ q: e.target.value })}
              />
            </div>
            {filtered ? (
              <button
                type="button"
                onClick={() => {
                  setFilters(EMPTY_FILTERS);
                  setActiveView(null);
                }}
                className="min-h-11 rounded-md px-3 text-sm text-fg-link underline"
              >
                {fm(lsm.clear)}
              </button>
            ) : null}
          </div>
          {state === "loading" && !page ? (
            <p role="status" className="text-sm text-fg-muted">
              {fm(lsm.loading)}
            </p>
          ) : null}
          {state === "error" ? (
            <div role="alert" className="flex items-center gap-3 text-sm text-fg-danger">
              {fm(lsm.unavailable)}
              <button
                type="button"
                onClick={() => setAttempt((n) => n + 1)}
                className="min-h-11 rounded-md border border-border px-3 text-fg"
              >
                {fm(lsm.retry)}
              </button>
            </div>
          ) : null}
          {state === "ready" && page && rows.length === 0 ? (
            <p className="text-sm text-fg-muted">{filtered ? fm(lsm.noResults) : fm(lsm.empty)}</p>
          ) : null}
          {page && rows.length > 0 ? (
            <>
              <p role="status" className="text-sm text-fg-muted">
                {fm(lsm.results, { shown: rows.length, total: page.count })}
              </p>
              <div className="relative overflow-x-auto" data-table-scroll="">
                <table className="w-full text-left text-sm" data-pay-runs="">
                  <caption className="sr-only">{fm(lsm.caption)}</caption>
                  <thead>
                    <tr className="border-b border-border text-fg-muted">
                      {[
                        lsm.colNumber,
                        lsm.colType,
                        lsm.colSchedule,
                        lsm.colPeriod,
                        lsm.colPayDate,
                        lsm.colEmployees,
                        lsm.colGross,
                        lsm.colNet,
                        lsm.colStatus,
                      ].map((header, index) => (
                        <th
                          key={header.id}
                          scope="col"
                          className={`py-2 pr-3 font-medium ${index >= 5 && index <= 7 ? "text-right" : ""}`}
                        >
                          {fm(header)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr key={row.id} className="border-b border-border" data-run-row={row.number}>
                        <th scope="row" className="py-2 pr-3">
                          <Link
                            href={`/o/${org}/payroll/runs/${row.id}`}
                            className="font-semibold text-fg underline"
                            aria-label={fm(lsm.openRun, { number: row.number })}
                          >
                            {row.number}
                          </Link>
                        </th>
                        <td className="py-2 pr-3 text-fg">
                          {fm(lsm.type, { type: row.run_type })}
                        </td>
                        <td className="py-2 pr-3 text-fg">{row.schedule?.name ?? ""}</td>
                        <td className="py-2 pr-3 text-fg">
                          {formatPeriod(locale, row.period_start, row.period_end)}
                        </td>
                        <td className="py-2 pr-3 text-fg">{formatDay(locale, row.pay_date)}</td>
                        <td className="py-2 pr-3 text-right tabular-nums text-fg">
                          {row.employees ?? 0}
                        </td>
                        <td className="py-2 pr-3 text-right tabular-nums text-fg">
                          {formatMoney(locale, row.gross)}
                        </td>
                        <td className="py-2 pr-3 text-right tabular-nums text-fg">
                          {formatMoney(locale, row.net)}
                        </td>
                        <td className="py-2">
                          <span className="flex flex-wrap items-center gap-2">
                            <PayRunStatusChip status={row.status} />
                            {row.stale ? (
                              <span className="text-xs font-medium text-fg-warning">
                                {fm(lsm.stale)}
                              </span>
                            ) : null}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : null}
        </>
      )}
    </div>
  );
}
