"use client";

/**
 * The shared parts of the recurring document editors (D-04-T08 recurring invoices, E-03-T08
 * recurring bills): one UX, learnt once. Each editor keeps its own header fields and messages and
 * passes its labels in; the behaviour lives here:
 *
 * - `useScheduleDates` — the next dates of the schedule being edited, asked of the server (the
 *   generator's own engine) after a short pause in typing;
 * - `SchedulePanel` — repeat every N weeks / months / quarterly / years from the first date, an
 *   optional end, the next dates; the mode and the side's own options come in as `children`;
 * - `ModeChoice` — what each occurrence becomes (save as a draft, approve …);
 * - `PlaceholderHint` — the placeholders the generator resolves, and the unknown ones flagged;
 * - `RecurringTabs` — the template / history tabs of a saved template.
 */
import { Input, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState, type ReactNode } from "react";

import type { ApiResult } from "@/auth/client";
import { useDebounced } from "@/directory/useDebounced";
import type { Frequency } from "@/journals/recurring/api";

export const SCHEDULE_DEBOUNCE_MS = 300;
export const NEXT_DATES = 6;
export const FREQUENCIES: readonly Frequency[] = ["weekly", "monthly", "quarterly", "yearly"];
/** What the generator resolves (backend `placeholders.NAMES`) — shown, never translated. */
export const PLACEHOLDERS = ["{{month}}", "{{year}}", "{{period_start}}", "{{period_end}}"];

export interface ScheduleRefusal {
  code?: string;
  detail?: unknown;
  [field: string]: unknown;
}

/** The first message of a 400 body: its `detail`, else the first field's first message. */
export function firstError(body: ScheduleRefusal | null | undefined): string | null {
  if (!body) return null;
  if (typeof body.detail === "string") return body.detail;
  for (const [key, value] of Object.entries(body)) {
    if (key !== "code" && Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}

export type ScheduleFetch = (
  org: string,
  body: {
    rrule: string;
    start_date: string;
    end_date: string | null;
    count: number;
  },
) => Promise<ApiResult<{ dates: string[] } & ScheduleRefusal>>;

/** The next dates of the schedule being edited (debounced); `error` is the server's message.
 * `fetchDates` is the API client's own (module-level, stable) function. */
export function useScheduleDates(
  fetchDates: ScheduleFetch,
  org: string,
  rrule: string,
  start: string,
  end: string,
  fallbackError: string,
): { dates: string[] | null; error: string | null } {
  const [dates, setDates] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = useDebounced(JSON.stringify([rrule, start, end]), SCHEDULE_DEBOUNCE_MS);
  useEffect(() => {
    const [rule, first, last] = JSON.parse(key) as [string, string, string];
    if (!first) return;
    let current = true;
    void fetchDates(org, {
      rrule: rule,
      start_date: first,
      end_date: last || null,
      count: NEXT_DATES,
    })
      .then((r) => {
        if (!current) return;
        if (r.status === 200) {
          setDates(r.body.dates);
          setError(null);
        } else {
          setDates(null);
          setError(firstError(r.body) ?? fallbackError);
        }
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [fetchDates, org, key, fallbackError]);
  return { dates, error };
}

export interface ScheduleLabels {
  schedule: string;
  repeatEvery: string;
  unit: string;
  unitName: (frequency: Frequency) => string;
  start: string;
  end: string;
  dueRule: string;
  nextDates: string;
  noDates: string;
}

const field = "flex flex-col gap-1 text-sm font-medium text-fg";
const hint = "text-xs font-normal text-fg-muted";
const select = "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";

export function SchedulePanel({
  labels,
  frequency,
  every,
  start,
  end,
  onFrequency,
  onEvery,
  onStart,
  onEnd,
  dates,
  error,
  children,
}: Readonly<{
  labels: ScheduleLabels;
  frequency: Frequency;
  every: number;
  start: string;
  end: string;
  onFrequency: (value: Frequency) => void;
  onEvery: (value: number) => void;
  onStart: (value: string) => void;
  onEnd: (value: string) => void;
  dates: string[] | null;
  error: string | null;
  children?: ReactNode;
}>) {
  const locale = useLocale() as AppLocale;
  const ids = useId();
  return (
    <fieldset
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-schedule-panel=""
    >
      <legend className="px-1 text-sm font-semibold text-fg">{labels.schedule}</legend>
      <div className="flex flex-wrap items-end gap-3">
        <label className={field}>
          {labels.repeatEvery}
          <Input
            type="number"
            min={1}
            max={99}
            className="w-20"
            value={String(every)}
            onChange={(e) => onEvery(Number(e.target.value) || 1)}
          />
        </label>
        <label className={field}>
          {labels.unit}
          <select
            value={frequency}
            onChange={(e) => onFrequency(e.target.value as Frequency)}
            className={select}
          >
            {FREQUENCIES.map((f) => (
              <option key={f} value={f}>
                {labels.unitName(f)}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {labels.start}
          <Input type="date" value={start} onChange={(e) => onStart(e.target.value)} />
        </label>
        <label className={field}>
          {labels.end}
          <Input type="date" value={end} onChange={(e) => onEnd(e.target.value)} />
        </label>
      </div>
      <p className={hint}>{labels.dueRule}</p>
      <section aria-labelledby={`${ids}-dates`}>
        <h2 id={`${ids}-dates`} className="text-sm font-semibold text-fg">
          {labels.nextDates}
        </h2>
        {error ? (
          <p role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : dates && dates.length === 0 ? (
          <p className="text-sm text-fg-muted">{labels.noDates}</p>
        ) : (
          <ol className="mt-1 flex flex-wrap gap-2 text-sm" aria-live="polite">
            {(dates ?? []).map((day) => (
              <li
                key={day}
                data-date={day}
                className="rounded-full bg-surface-muted px-3 py-1 tabular-nums"
              >
                {formatDate(day, { locale })}
              </li>
            ))}
          </ol>
        )}
      </section>
      {children}
    </fieldset>
  );
}

export function ModeChoice<M extends string>({
  legend,
  modes,
  value,
  onChange,
  name,
  hint: describe,
}: Readonly<{
  legend: string;
  modes: readonly M[];
  value: M;
  onChange: (mode: M) => void;
  name: (mode: M) => string;
  hint: (mode: M) => string;
}>) {
  const ids = useId();
  return (
    <fieldset className="flex flex-col gap-2" data-mode="">
      <legend className="text-sm font-semibold text-fg">{legend}</legend>
      {modes.map((option) => (
        <label key={option} className="flex items-start gap-2 text-sm text-fg">
          <input
            type="radio"
            name={`${ids}-mode`}
            value={option}
            checked={value === option}
            onChange={() => onChange(option)}
            className="mt-1"
          />
          <span className="flex flex-col">
            <span className="font-medium">{name(option)}</span>
            <span className={hint}>{describe(option)}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

export function PlaceholderHint({
  intro,
  unknown,
}: Readonly<{ intro: string; unknown: string | null }>) {
  return (
    <>
      <p className="flex flex-wrap items-center gap-2 text-sm text-fg-muted" data-placeholders="">
        {intro}
        {PLACEHOLDERS.map((token) => (
          <code key={token} className="rounded bg-surface-muted px-1.5 py-0.5 text-fg">
            {token}
          </code>
        ))}
      </p>
      {unknown ? (
        <p role="alert" className="text-sm text-fg-warning" data-unknown-placeholders="">
          {unknown}
        </p>
      ) : null}
    </>
  );
}

export function RecurringTabs<T extends string>({
  label,
  tabs,
  value,
  onChange,
}: Readonly<{
  label: string;
  tabs: readonly { key: T; label: string }[];
  value: T;
  onChange: (key: T) => void;
}>) {
  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap gap-1">
      {tabs.map((tab) => (
        <button
          key={tab.key}
          type="button"
          role="tab"
          aria-selected={value === tab.key}
          onClick={() => onChange(tab.key)}
          className={`rounded-md px-3 py-1.5 text-sm ${
            value === tab.key ? "bg-surface-muted font-semibold text-fg" : "text-fg-muted"
          }`}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}
