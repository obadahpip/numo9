"use client";

/**
 * Weekly timesheet (J-02-T08), `/o/:org/projects/timesheets`: one row per project · task ·
 * billable, one cell per day (Monday first), typed freely — "1:30", "1.5", "1h30" and "90m" all
 * store 90 minutes (`parseDuration`). Keyboard: Tab / Shift+Tab across the days (the cells are in
 * reading order), Enter moves down a row, Esc restores the cell. Leaving a changed cell saves it
 * (`PUT time-entries/cell`: the cell's new total; 0 or empty removes its draft time); a refusal —
 * the 24-hour day, a lock date, a closed project — stays on the cell. Submitted and approved time
 * is read-only; a rejected row shows the approver's reason. Totals per row, per day and for the
 * week; Submit week sends the week's draft and rejected time once. People who manage time pick
 * whose timesheet it is (not in self-service: `ownOnly`, M-06-T10). Without the Accounting
 * product the 402 panel, never a redirect.
 */
import { Badge, Button, Checkbox, EmptyState, ErrorState, type FeatureDecision } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";

import {
  EDITABLE,
  refusalMessage,
  timeApi,
  type EntryStatus,
  type Options,
  type TimeEntry,
} from "./api";
import { formatMinutes, parseDuration } from "./duration";
import { statusMessages, tm } from "./messages";
import { TIMER_EVENT } from "./TimerChip";
import { addDays, dateOf, isoDate, mondayOf, weekDays } from "./week";

interface Row {
  key: string;
  project: { id: string; code: string; name: string };
  task: { id: string; name: string } | null;
  billable: boolean;
}

const rowKey = (project: string, task: string | null, billable: boolean) =>
  `${project}|${task ?? ""}|${billable ? 1 : 0}`;
const cellKey = (row: string, day: string) => `${row}@${day}`;
const PREVIOUS_GLYPH = "‹";
const NEXT_GLYPH = "›";

/** ``record`` without ``key`` (a cell's draft or error cleared). */
function without<T>(record: Record<string, T>, key: string): Record<string, T> {
  const copy = { ...record };
  delete copy[key];
  return copy;
}

export function WeekGrid({
  org,
  initialWeek,
  ownOnly = false,
}: {
  org: string;
  initialWeek?: string;
  /** Employee self-service (M-06-T10): your own timesheet only — no person picker. */
  ownOnly?: boolean;
}) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const [monday, setMonday] = useState(() => mondayOf(initialWeek ?? isoDate(new Date())));
  const [person, setPerson] = useState<string>("me");
  const [entries, setEntries] = useState<TimeEntry[]>([]);
  const [canManage, setCanManage] = useState(false);
  const [canApprove, setCanApprove] = useState(false);
  const [canViewAll, setCanViewAll] = useState(false);
  const [options, setOptions] = useState<Options | null>(null);
  const [added, setAdded] = useState<Row[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [adding, setAdding] = useState(false);
  const [newProject, setNewProject] = useState("");
  const [newTask, setNewTask] = useState("");
  const [newBillable, setNewBillable] = useState(true);
  const cells = useRef(new Map<string, HTMLInputElement>());
  /** The text last tried per cell: leaving the cell again doesn't send it twice. */
  const tried = useRef(new Map<string, string>());

  const days = useMemo(() => weekDays(monday), [monday]);
  const sunday = days[6]!;

  const load = useCallback(async () => {
    const result = await timeApi.list(org, {
      from: monday,
      to: sunday,
      user: person,
      page_size: 500,
    });
    const decision = result.status === 402 ? decisionFromError(result.body) : null;
    if (decision) {
      setGated(decision);
      setState("ready");
      return;
    }
    if (result.status === 200 && Array.isArray(result.body?.results)) {
      setEntries(result.body.results);
      setCanManage(result.body.can_manage);
      setCanApprove(result.body.can_approve);
      setCanViewAll(result.body.can_view_all);
      setState("ready");
    } else {
      setState("error");
    }
  }, [org, monday, sunday, person]);

  useEffect(() => {
    void load();
  }, [load, attempt]);

  // The timer chip stopped or started a timer: its time joins the grid (J-02-T09).
  useEffect(() => {
    const refresh = () => void load();
    window.addEventListener(TIMER_EVENT, refresh);
    return () => window.removeEventListener(TIMER_EVENT, refresh);
  }, [load]);

  useEffect(() => {
    void timeApi.options(org).then((result) => {
      if (result.status === 200 && Array.isArray(result.body?.projects)) setOptions(result.body);
    });
  }, [org]);

  if (gated) return <GatedPanel decision={gated} />;

  const recorded = entries.filter((e) => !e.running && e.minutes !== null);
  const running = entries.find((e) => e.running);
  const rows: Row[] = [];
  const seen = new Set<string>();
  for (const entry of recorded) {
    const key = rowKey(entry.project.id, entry.task?.id ?? null, entry.billable);
    if (seen.has(key)) continue;
    seen.add(key);
    rows.push({ key, project: entry.project, task: entry.task, billable: entry.billable });
  }
  for (const row of added) if (!seen.has(row.key)) rows.push(row);

  const inCell = (row: Row, day: string) =>
    recorded.filter(
      (e) => rowKey(e.project.id, e.task?.id ?? null, e.billable) === row.key && e.date === day,
    );
  const sum = (list: TimeEntry[]) => list.reduce((n, e) => n + (e.minutes ?? 0), 0);
  const label = (row: Row) =>
    `${row.project.code} · ${row.task?.name ?? fm(tm.noTask)}${row.billable ? "" : ` (${fm(tm.no)})`}`;
  const dayName = (day: string, style: "short" | "long" = "short") =>
    new Intl.DateTimeFormat(locale, {
      weekday: style,
      month: style === "long" ? "short" : undefined,
      day: "numeric",
    }).format(dateOf(day));
  const rangeText = fm(tm.range, {
    from: new Intl.DateTimeFormat(locale, { month: "short", day: "numeric" }).format(
      dateOf(monday),
    ),
    to: new Intl.DateTimeFormat(locale, { month: "short", day: "numeric", year: "numeric" }).format(
      dateOf(sunday),
    ),
  });

  const byStatus = (status: EntryStatus) => sum(recorded.filter((e) => e.status === status));
  const toSubmit = sum(recorded.filter((e) => EDITABLE.includes(e.status)));

  const focusCell = (rowIndex: number, day: string) => {
    const row = rows[rowIndex];
    if (row) cells.current.get(cellKey(row.key, day))?.focus();
  };

  const commit = async (row: Row, day: string) => {
    const key = cellKey(row.key, day);
    const text = drafts[key];
    if (text === undefined || tried.current.get(key) === text) return;
    tried.current.set(key, text);
    const current = sum(inCell(row, day));
    const minutes = text.trim() === "" ? 0 : parseDuration(text);
    if (minutes === null) {
      setErrors((all) => ({ ...all, [key]: fm(tm.badDuration) }));
      return;
    }
    if (minutes === current) {
      tried.current.delete(key);
      setDrafts((all) => without(all, key));
      setErrors((all) => without(all, key));
      return;
    }
    setSaving(key);
    const result = await timeApi.setCell(org, {
      project: row.project.id,
      task: row.task?.id ?? null,
      date: day,
      billable: row.billable,
      minutes,
      ...(person !== "me" ? { user: person } : {}),
    });
    setSaving(null);
    if (result.status === 200) {
      tried.current.delete(key);
      setDrafts((all) => without(all, key));
      setErrors((all) => without(all, key));
      await load();
    } else {
      setErrors((all) => ({
        ...all,
        [key]: refusalMessage(result.body) ?? fm(tm.badDuration),
      }));
    }
  };

  const onKey = (event: KeyboardEvent<HTMLInputElement>, rowIndex: number, day: string) => {
    const key = cellKey(rows[rowIndex]!.key, day);
    if (event.key === "Escape") {
      tried.current.delete(key);
      setDrafts((all) => without(all, key));
      setErrors((all) => without(all, key));
    } else if (event.key === "Enter") {
      event.preventDefault();
      void commit(rows[rowIndex]!, day);
      focusCell(rowIndex + 1, day);
    }
  };

  const submitWeek = async () => {
    const result = await timeApi.submit(org, { date_from: monday, date_to: sunday });
    if (result.status === 200) {
      setNotice(fm(tm.submitted, { hours: formatMinutes(result.body.minutes) }));
    } else {
      setNotice(refusalMessage(result.body) ?? fm(tm.nothingToSubmit));
    }
    await load();
  };

  const project = options?.projects.find((p) => p.id === newProject);
  const addRow = () => {
    if (!project) return;
    const task = project.tasks.find((t) => t.id === newTask) ?? null;
    const row: Row = {
      key: rowKey(project.id, task?.id ?? null, newBillable),
      project: { id: project.id, code: project.code, name: project.name },
      task,
      billable: newBillable,
    };
    setAdded((all) => [...all.filter((r) => r.key !== row.key), row]);
    setAdding(false);
    setNewProject("");
    setNewTask("");
    setNewBillable(true);
  };

  const heading =
    person === "me"
      ? fm(tm.title)
      : fm(tm.titleFor, {
          name: options?.people.find((p) => p.id === person)?.name ?? "",
        });

  return (
    <section className="flex flex-col gap-4" aria-labelledby="timesheet-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="timesheet-title" className="text-2xl font-semibold tracking-tight text-fg">
          {heading}
        </h1>
        <nav aria-label={fm(tm.weekNav)} className="flex items-center gap-2">
          <Button size="sm" onClick={() => setMonday(addDays(monday, -7))}>
            <span aria-hidden="true">{PREVIOUS_GLYPH}</span>
            <span className="sr-only">{fm(tm.previous)}</span>
          </Button>
          <span className="min-w-48 text-center font-semibold" aria-live="polite">
            {rangeText}
          </span>
          <Button size="sm" onClick={() => setMonday(addDays(monday, 7))}>
            <span aria-hidden="true">{NEXT_GLYPH}</span>
            <span className="sr-only">{fm(tm.next)}</span>
          </Button>
          <Button size="sm" onClick={() => setMonday(mondayOf(isoDate(new Date())))}>
            {fm(tm.thisWeek)}
          </Button>
        </nav>
        <div className="flex flex-wrap items-center gap-2">
          {!ownOnly && canManage && options && options.people.length > 0 ? (
            <label className="flex items-center gap-2 text-sm">
              {fm(tm.person)}
              <select
                className="min-h-touch-target rounded-md border bg-surface px-2"
                value={person}
                onChange={(event) => setPerson(event.target.value)}
              >
                <option value="me">{options.me.name}</option>
                {options.people
                  .filter((p) => p.id !== options.me.id)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </select>
            </label>
          ) : null}
          {canViewAll ? (
            <Link
              className="text-sm font-semibold underline"
              href={`/o/${org}/reports/timesheet?date_from=${monday}&date_to=${sunday}`}
            >
              {fm(tm.report)}
            </Link>
          ) : null}
          {canApprove ? (
            <Link
              className="text-sm font-semibold underline"
              href={`/o/${org}/projects/time-approvals`}
            >
              {fm(tm.approvals)}
            </Link>
          ) : null}
          {(["draft", "rejected", "submitted", "approved"] as const).map((status) =>
            byStatus(status) > 0 ? (
              <Badge
                key={status}
                tone={status === "rejected" ? "danger" : status === "draft" ? "neutral" : "info"}
              >
                {fm(tm.statusSummary, {
                  status: fm(statusMessages[status]),
                  hours: formatMinutes(byStatus(status)),
                })}
              </Badge>
            ) : null,
          )}
          <Button variant="primary" disabled={toSubmit === 0} onClick={() => void submitWeek()}>
            {fm(tm.submitWeek, { hours: formatMinutes(toSubmit) })}
          </Button>
        </div>
      </div>

      {notice ? (
        <p role="status" className="rounded-md border bg-surface-subtle p-3 text-sm">
          {notice}
        </p>
      ) : null}
      {running ? (
        <p className="text-sm text-fg-subtle">
          {fm(tm.running, { project: running.project.code })}
        </p>
      ) : null}

      {state === "error" ? (
        <ErrorState
          title={fm(tm.failed)}
          retryLabel={fm(tm.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
        />
      ) : state === "loading" ? null : rows.length === 0 && !adding ? (
        <EmptyState
          title={fm(tm.empty)}
          body={fm(tm.emptyBody)}
          actions={[
            <Button key="add" variant="primary" onClick={() => setAdding(true)}>
              {fm(tm.addRow)}
            </Button>,
          ]}
        />
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <table className="w-full border-collapse text-sm">
            <thead className="bg-surface-subtle">
              <tr>
                <th scope="col" className="p-2 text-start">
                  {fm(tm.projectTask)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(tm.billable)}
                </th>
                {days.map((day) => (
                  <th key={day} scope="col" className="p-2 text-end">
                    {dayName(day)}
                  </th>
                ))}
                <th scope="col" className="p-2 text-end">
                  {fm(tm.total)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rowIndex) => {
                const rowEntries = recorded.filter(
                  (e) => rowKey(e.project.id, e.task?.id ?? null, e.billable) === row.key,
                );
                const rejected = rowEntries.find(
                  (e) => e.status === "rejected" && e.rejection_reason,
                );
                return (
                  <tr key={row.key} className="border-t align-top">
                    <th scope="row" className="p-2 text-start font-normal">
                      <span className="font-semibold">
                        {fm(tm.projectLabel, { code: row.project.code, name: row.project.name })}
                      </span>
                      <br />
                      <span className="text-fg-subtle">{row.task?.name ?? fm(tm.noTask)}</span>
                      {rejected ? (
                        <p className="mt-1 text-fg-danger">
                          {fm(tm.rejectedBy, {
                            name: rejected.decided_by?.name ?? "",
                            reason: rejected.rejection_reason,
                          })}
                        </p>
                      ) : null}
                    </th>
                    <td className="p-2">
                      <Badge tone={row.billable ? "success" : "neutral"}>
                        {fm(row.billable ? tm.yes : tm.no)}
                      </Badge>
                    </td>
                    {days.map((day) => {
                      const key = cellKey(row.key, day);
                      const here = inCell(row, day);
                      const total = sum(here);
                      const fixed = here.some((e) => !EDITABLE.includes(e.status) || !e.can_edit);
                      const error = errors[key];
                      const value = drafts[key] ?? (total ? formatMinutes(total) : "");
                      return (
                        <td key={day} className="p-1">
                          <input
                            ref={(node) => {
                              if (node) cells.current.set(key, node);
                              else cells.current.delete(key);
                            }}
                            className="min-h-touch-target w-20 rounded-md border bg-surface px-2 text-end tabular-nums read-only:bg-surface-muted aria-[invalid=true]:border-fg-danger"
                            aria-label={fm(tm.cell, { row: label(row), day: dayName(day, "long") })}
                            aria-invalid={error ? true : undefined}
                            aria-describedby={error ? `${key}-error` : undefined}
                            aria-busy={saving === key ? true : undefined}
                            inputMode="decimal"
                            readOnly={fixed}
                            value={value}
                            onChange={(event) => {
                              tried.current.delete(key);
                              setDrafts((all) => ({ ...all, [key]: event.target.value }));
                            }}
                            onBlur={() => void commit(row, day)}
                            onKeyDown={(event) => onKey(event, rowIndex, day)}
                          />
                          {error ? (
                            <span
                              id={`${key}-error`}
                              className="block max-w-40 text-xs text-fg-danger"
                            >
                              {error}
                            </span>
                          ) : null}
                        </td>
                      );
                    })}
                    <td className="p-2 text-end font-semibold tabular-nums">
                      {formatMinutes(sum(rowEntries))}
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="border-t-2 font-semibold">
                <th scope="row" className="p-2 text-start" colSpan={2}>
                  {fm(tm.dayTotal)}
                </th>
                {days.map((day) => (
                  <td key={day} className="p-2 text-end tabular-nums">
                    {formatMinutes(sum(recorded.filter((e) => e.date === day)))}
                  </td>
                ))}
                <td className="p-2 text-end tabular-nums">{formatMinutes(sum(recorded))}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}

      <p className="text-sm text-fg-subtle">{fm(tm.cellHelp)}</p>

      {adding ? (
        <div className="flex flex-wrap items-end gap-3 rounded-md border p-3">
          <label className="flex flex-col gap-1 text-sm">
            {fm(tm.project)}
            <select
              className="min-h-touch-target rounded-md border bg-surface px-2"
              value={newProject}
              onChange={(event) => {
                setNewProject(event.target.value);
                setNewTask("");
              }}
            >
              <option value="">{fm(tm.chooseProject)}</option>
              {(options?.projects ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {fm(tm.projectLabel, { code: p.code, name: p.name })}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            {fm(tm.task)}
            <select
              className="min-h-touch-target rounded-md border bg-surface px-2"
              value={newTask}
              disabled={!project}
              onChange={(event) => setNewTask(event.target.value)}
            >
              <option value="">{fm(tm.noTask)}</option>
              {(project?.tasks ?? []).map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <Checkbox
            label={fm(tm.billable)}
            checked={newBillable}
            onCheckedChange={(checked) => setNewBillable(checked === true)}
          />
          <Button variant="primary" disabled={!project} onClick={addRow}>
            {fm(tm.add)}
          </Button>
          <Button onClick={() => setAdding(false)}>{fm(tm.cancel)}</Button>
        </div>
      ) : rows.length > 0 || state !== "ready" ? (
        <div className="flex items-center gap-3">
          <Button onClick={() => setAdding(true)}>{fm(tm.addRow)}</Button>
          <span className="text-sm text-fg-subtle">{fm(tm.addRowHelp)}</span>
        </div>
      ) : null}
    </section>
  );
}
