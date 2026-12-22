"use client";

/**
 * Leave calendar (M-03-T11, wireframe m03-320), `/o/:org/people/leave`: who is away, from
 * `GET …/leave/calendar` (submitted and approved leave of the employees shown).
 *
 * - **Month** view: a grid of weeks (Monday first); each day lists its absences as bars with the
 *   leave type's icon **and** name — a pending request has a dashed border and the word
 *   "pending"; weekends and the statutory holidays of the chosen province calendar are shaded and
 *   named (never counted in a request);
 * - **Team** view (`T`): one row per employee for the week of the focused day;
 * - filters: department (M-02) and the province calendar whose holidays shade the grid;
 * - legend with icons and words; team overlap warnings (half or more of a department away on a
 *   working day) — flagged, never blocked;
 * - **keyboard**: both grids are ARIA grids with one tab stop — arrows move the focused day
 *   (↑ ↓ a week in Month, an employee in Team), Home / End the start / end of the week, Page Up /
 *   Page Down the previous / next month (week in Team), Enter opens the day's panel (who is away),
 *   `T` switches the view and `?` lists the shortcuts.
 */
import { Button } from "@numo9/ui";
import { useLocale } from "next-intl";
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import { useFormatMessage } from "@/i18n";
import { pm } from "@/people/messages";
import { structureApi, type Department } from "@/people/structureApi";

import { LEAVE_TYPES, leaveApi, type CalendarAnswer, type CalendarEntry } from "./api";
import {
  TYPE_ICON,
  TYPE_TONE,
  entriesOn,
  holidayMap,
  overlaps,
  provinceOptions,
} from "./calendarModel";
import {
  addDays,
  addMonths,
  isWeekend,
  longDate,
  monthGrid,
  monthLabel,
  sameMonth,
  shortDate,
  startOfWeek,
  today,
  weekOf,
  weekday,
  weekdayNames,
  type Iso,
} from "./dates";
import { lcm, lm } from "./messages";

type View = "month" | "team";
/** Decorative glyphs (aria-hidden; the controls carry translated names). */
const GLYPH = { previous: "‹", next: "›", warning: "⚠ ", space: " " } as const;
const SHOWN_PER_DAY = 3;

export interface LeaveCalendarProps {
  org: string;
  /** The day focused first (today by default). */
  initialDate?: Iso;
  /** Buttons shown next to the heading (M-03-T12: Request leave). */
  actions?: ReactNode;
  /** `N` on the calendar (M-03-T12 opens the request modal). */
  onNewRequest?: () => void;
  /** Changing it reloads the calendar (after a request is filed or decided). */
  reloadKey?: number;
}

function typing(target: EventTarget): boolean {
  const element = target as HTMLElement;
  return ["INPUT", "SELECT", "TEXTAREA"].includes(element.tagName) || element.isContentEditable;
}

export function LeaveCalendar({
  org,
  initialDate,
  actions,
  onNewRequest,
  reloadKey = 0,
}: Readonly<LeaveCalendarProps>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = { department: useId(), province: useId(), details: useId() };
  const [view, setView] = useState<View>("month");
  const [focus, setFocus] = useState<Iso>(initialDate ?? today());
  const [row, setRow] = useState(0);
  const [selected, setSelected] = useState<Iso | null>(null);
  const [department, setDepartment] = useState("");
  const [province, setProvince] = useState("");
  const [departments, setDepartments] = useState<Department[]>([]);
  const [answer, setAnswer] = useState<CalendarAnswer | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [help, setHelp] = useState(false);
  const cells = useRef(new Map<string, HTMLElement>());
  const keyboard = useRef(false);

  const weeks = useMemo(() => monthGrid(focus), [focus]);
  const week = useMemo(() => weekOf(focus), [focus]);
  const days = view === "month" ? weeks.flat() : week;
  const from = days[0]!;
  const to = days[days.length - 1]!;

  useEffect(() => {
    void structureApi
      .departments(org)
      .then((r) => r.status === 200 && setDepartments(r.body.results));
  }, [org]);

  useEffect(() => {
    let cancelled = false;
    setState((current) => (current === "ready" ? current : "loading"));
    void leaveApi.calendar(org, { from, to, department: department || undefined }).then((r) => {
      if (cancelled) return;
      if (r.status === 200) {
        setAnswer(r.body);
        setState("ready");
      } else setState("error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, from, to, department, attempt, reloadKey]);

  const provinces = useMemo(() => (answer ? provinceOptions(answer) : []), [answer]);
  const shownProvince = province || provinces[0] || "";
  const off = useMemo(
    () => holidayMap(answer?.holidays ?? [], shownProvince),
    [answer, shownProvince],
  );
  const warnings = useMemo(
    () => (answer ? overlaps(answer, days, new Set(off.keys())) : []),
    [answer, days, off],
  );
  const workers = answer?.workers ?? [];
  const safeRow = Math.min(row, Math.max(0, workers.length - 1));

  const key = (day: Iso, r?: number) => (view === "team" ? `${r ?? safeRow}:${day}` : day);

  // Move the keyboard focus to the focused cell once it is drawn (also after a month change).
  useEffect(() => {
    if (!keyboard.current) return;
    cells.current.get(key(focus))?.focus();
  });

  const move = (next: Iso, nextRow = safeRow) => {
    keyboard.current = true;
    setFocus(next);
    setRow(nextRow);
  };

  const onGridKey = (event: KeyboardEvent<HTMLElement>) => {
    const step: Record<string, () => void> = {
      ArrowLeft: () => move(addDays(focus, -1)),
      ArrowRight: () => move(addDays(focus, 1)),
      ArrowUp: () =>
        view === "month" ? move(addDays(focus, -7)) : move(focus, Math.max(0, safeRow - 1)),
      ArrowDown: () =>
        view === "month"
          ? move(addDays(focus, 7))
          : move(focus, Math.min(workers.length - 1, safeRow + 1)),
      Home: () => move(startOfWeek(focus)),
      End: () => move(addDays(startOfWeek(focus), 6)),
      PageUp: () => move(view === "month" ? addMonths(focus, -1) : addDays(focus, -7)),
      PageDown: () => move(view === "month" ? addMonths(focus, 1) : addDays(focus, 7)),
      Enter: () => setSelected(focus),
      " ": () => setSelected(focus),
    };
    const action = step[event.key];
    if (!action) return;
    event.preventDefault();
    action();
  };

  const onPageKey = (event: KeyboardEvent<HTMLElement>) => {
    if (typing(event.target) || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.key === "t" || event.key === "T") {
      event.preventDefault();
      setView((v) => (v === "month" ? "team" : "month"));
    } else if (event.key === "?") {
      event.preventDefault();
      setHelp((h) => !h);
    } else if ((event.key === "n" || event.key === "N") && onNewRequest) {
      event.preventDefault();
      onNewRequest();
    }
  };

  const typeName = (entry: CalendarEntry) => fm(lm.type, { type: entry.policy.leave_type });
  const bar = (entry: CalendarEntry, label: string) => {
    const pending = entry.status === "submitted";
    return (
      <div
        key={entry.id}
        data-entry={entry.id}
        data-status={entry.status}
        className={`truncate rounded border px-1 text-xs ${TYPE_TONE[entry.policy.leave_type]} ${
          pending ? "border-dashed border-border-strong" : "border-border-strong"
        }`}
      >
        <span aria-hidden="true">{TYPE_ICON[entry.policy.leave_type]} </span>
        {label}
      </div>
    );
  };

  const dayLabel = (day: Iso) => {
    const holiday = off.get(day);
    return fm(lcm.dayLabel, {
      date: longDate(day, locale),
      holiday: holiday ? (locale.startsWith("fr") && holiday.name_fr) || holiday.name : "none",
      weekend: isWeekend(day) ? "yes" : "no",
      count: answer ? entriesOn(answer, day, { off }).length : 0,
    });
  };

  const register = (k: string) => (node: HTMLElement | null) => {
    if (node) cells.current.set(k, node);
    else cells.current.delete(k);
  };

  const monthView = (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table
        role="grid"
        aria-label={fm(lcm.grid, { month: monthLabel(focus, locale) })}
        className="w-full table-fixed border-collapse text-sm"
        onKeyDown={onGridKey}
        data-leave-grid="month"
      >
        <thead>
          <tr>
            {weekdayNames(locale).map((name, n) => (
              <th
                key={name}
                scope="col"
                className="border border-border bg-surface-muted px-2 py-1 text-start text-xs font-medium"
              >
                <abbr title={weekdayNames(locale, "long")[n]} className="no-underline">
                  {name}
                </abbr>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {weeks.map((days7) => (
            <tr key={days7[0]}>
              {days7.map((day) => {
                const holiday = off.get(day);
                const list = answer ? entriesOn(answer, day, { off }) : [];
                const shaded = isWeekend(day) || holiday !== undefined;
                return (
                  <td
                    key={day}
                    ref={register(day)}
                    role="gridcell"
                    tabIndex={day === focus ? 0 : -1}
                    aria-selected={selected === day}
                    aria-label={dayLabel(day)}
                    data-day={day}
                    data-off={shaded ? "" : undefined}
                    onClick={() => {
                      setFocus(day);
                      setSelected(day);
                    }}
                    onFocus={() => {
                      if (day !== focus) setFocus(day);
                    }}
                    className={`h-28 border border-border p-1 align-top outline-offset-[-2px] ${
                      shaded ? "bg-surface-muted" : "bg-surface"
                    } ${sameMonth(day, focus) ? "" : "text-fg-subtle"} ${
                      selected === day ? "ring-2 ring-inset ring-border-focus" : ""
                    }`}
                  >
                    <div aria-hidden="true" className="flex flex-col gap-0.5">
                      <span className="text-xs font-medium">{Number(day.slice(8, 10))}</span>
                      {holiday ? (
                        <span className="text-xs text-fg-muted" data-holiday={holiday.code}>
                          <span className="block">{fm(lcm.holiday)}</span>
                          <span className="block">
                            {(locale.startsWith("fr") && holiday.name_fr) || holiday.name}
                          </span>
                        </span>
                      ) : null}
                      {list.slice(0, SHOWN_PER_DAY).map((entry) =>
                        bar(
                          entry,
                          fm(lcm.entry, {
                            name: entry.worker_name,
                            type: typeName(entry),
                            pending: entry.status === "submitted" ? "yes" : "no",
                          }),
                        ),
                      )}
                      {list.length > SHOWN_PER_DAY ? (
                        <span className="text-xs text-fg-muted">
                          {fm(lcm.more, { count: list.length - SHOWN_PER_DAY })}
                        </span>
                      ) : null}
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  const teamView = (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table
        role="grid"
        aria-label={fm(lcm.teamGrid, { date: shortDate(week[0]!, locale) })}
        className="w-full table-fixed border-collapse text-sm"
        onKeyDown={onGridKey}
        data-leave-grid="team"
      >
        <thead>
          <tr>
            <th
              scope="col"
              className="w-48 border border-border bg-surface-muted px-2 py-1 text-start"
            >
              {fm(lcm.employee)}
            </th>
            {week.map((day) => {
              const holiday = off.get(day);
              return (
                <th
                  key={day}
                  scope="col"
                  className={`border border-border px-2 py-1 text-start text-xs font-medium ${
                    isWeekend(day) || holiday ? "bg-surface-muted" : "bg-surface"
                  }`}
                >
                  {weekdayNames(locale)[weekday(day)]} {shortDate(day, locale)}
                  {holiday ? (
                    <span className="block font-normal text-fg-muted">
                      {(locale.startsWith("fr") && holiday.name_fr) || holiday.name}
                    </span>
                  ) : null}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {workers.map((person, r) => (
            <tr key={person.id}>
              <th scope="row" className="border border-border px-2 py-1 text-start font-medium">
                {person.name}
                <span className="block text-xs font-normal text-fg-muted">
                  {person.department?.name ?? ""}
                </span>
              </th>
              {week.map((day) => {
                const list = answer ? entriesOn(answer, day, { worker: person.id, off }) : [];
                const holiday = off.get(day);
                const what = list.length
                  ? list
                      .map((e) =>
                        fm(lcm.entry, {
                          name: e.worker_name,
                          type: typeName(e),
                          pending: e.status === "submitted" ? "yes" : "no",
                        }),
                      )
                      .join("; ")
                  : fm(lcm.atWork);
                const k = `${r}:${day}`;
                return (
                  <td
                    key={day}
                    ref={register(k)}
                    role="gridcell"
                    tabIndex={day === focus && r === safeRow ? 0 : -1}
                    aria-selected={selected === day && r === safeRow}
                    aria-label={fm(lcm.teamCell, {
                      name: person.name,
                      date: longDate(day, locale),
                      what,
                    })}
                    data-cell={k}
                    onClick={() => {
                      setFocus(day);
                      setRow(r);
                      setSelected(day);
                    }}
                    className={`h-12 border border-border p-1 align-top outline-offset-[-2px] ${
                      isWeekend(day) || holiday ? "bg-surface-muted" : "bg-surface"
                    }`}
                  >
                    <div aria-hidden="true" className="flex flex-col gap-0.5">
                      {list.map((entry) =>
                        bar(
                          entry,
                          `${typeName(entry)}${
                            entry.status === "submitted"
                              ? ` — ${fm(lm.status, { status: "submitted" }).toLowerCase()}`
                              : ""
                          }`,
                        ),
                      )}
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  const selectedEntries = selected && answer ? entriesOn(answer, selected, { off }) : [];
  const detailsPanel = (
    <section
      aria-labelledby={ids.details}
      aria-live="polite"
      className="rounded-lg border border-border bg-surface p-4"
      data-day-details={selected ?? ""}
    >
      <h2 id={ids.details} className="text-sm font-semibold">
        {selected ? fm(lcm.details, { date: longDate(selected, locale) }) : fm(lcm.pick)}
      </h2>
      {selected ? (
        selectedEntries.length ? (
          <ul className="mt-2 flex flex-col gap-1 text-sm">
            {selectedEntries.map((e) => (
              <li key={e.id}>
                <span aria-hidden="true">{TYPE_ICON[e.policy.leave_type]} </span>
                {fm(lcm.detailEntry, {
                  name: e.worker_name,
                  type: typeName(e),
                  start: shortDate(e.start_date, locale),
                  end: shortDate(e.end_date, locale),
                  days: fm(lm.days, { days: e.days, count: Number(e.days) }),
                  pending: e.status === "submitted" ? "yes" : "no",
                })}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-fg-muted">{fm(lcm.nobody)}</p>
        )
      ) : null}
    </section>
  );

  const legend = (
    <section
      aria-label={fm(lcm.legend)}
      className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm"
    >
      <h2 className="font-semibold">{fm(lcm.legend)}</h2>
      <ul className="flex flex-wrap gap-x-6 gap-y-2" data-legend="">
        {LEAVE_TYPES.filter((t) => t !== "statutory").map((t) => (
          <li key={t} className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className={`inline-flex h-5 w-5 items-center justify-center rounded border border-border-strong ${TYPE_TONE[t]}`}
            >
              {TYPE_ICON[t]}
            </span>
            {fm(lm.type, { type: t })}
          </li>
        ))}
        <li className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="h-5 w-5 rounded border border-dashed border-border-strong"
          />
          {fm(lcm.legendPending)}
        </li>
        <li className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="h-5 w-5 rounded border border-border bg-surface-muted"
          />
          {fm(lcm.legendOff)}
        </li>
      </ul>
    </section>
  );

  let body: ReactNode;
  if (state === "loading" && !answer) body = <p role="status">{fm(lcm.loading)}</p>;
  else if (state === "error")
    body = (
      <div role="alert" className="flex flex-col gap-2">
        <p>{fm(lcm.failed)}</p>
        <div>
          <Button size="sm" onClick={() => setAttempt((n) => n + 1)}>
            {fm(lcm.retry)}
          </Button>
        </div>
      </div>
    );
  else if (answer && !workers.length)
    body = <p className="text-sm text-fg-muted">{fm(lcm.empty)}</p>;
  else body = view === "month" ? monthView : teamView;

  const label =
    view === "month"
      ? monthLabel(focus, locale)
      : fm(lcm.weekOf, { date: shortDate(week[0]!, locale) });
  const shift = (direction: 1 | -1) =>
    setFocus((f) => (view === "month" ? addMonths(f, direction) : addDays(f, 7 * direction)));

  return (
    <div className="flex flex-col gap-4" data-leave-calendar="" onKeyDown={onPageKey}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(lcm.title)}</h1>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <div role="group" aria-label={fm(lcm.views)} className="flex">
          {(["month", "team"] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => setView(v)}
              className={`min-h-11 border border-border px-4 text-sm ${
                view === v ? "bg-surface-inverse font-semibold text-fg-inverse" : "bg-surface"
              }`}
            >
              {fm(v === "month" ? lcm.month : lcm.team)}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => shift(-1)}
            aria-label={fm(lcm.previous, { view })}
          >
            <span aria-hidden="true">{GLYPH.previous}</span>
          </Button>
          <h2
            className="min-w-44 text-center text-lg font-semibold"
            aria-live="polite"
            data-period=""
          >
            {label}
          </h2>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => shift(1)}
            aria-label={fm(lcm.next, { view })}
          >
            <span aria-hidden="true">{GLYPH.next}</span>
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setFocus(today())}>
            {fm(lcm.todayButton)}
          </Button>
        </div>
        <label htmlFor={ids.department} className="grid gap-1 text-sm font-medium">
          {fm(lcm.department)}
          <select
            id={ids.department}
            value={department}
            onChange={(event) => setDepartment(event.target.value)}
            className="min-h-11 rounded-md border border-border-strong bg-surface px-3 font-normal"
          >
            <option value="">{fm(lcm.allDepartments)}</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
        <label htmlFor={ids.province} className="grid gap-1 text-sm font-medium">
          {fm(lcm.province)}
          <select
            id={ids.province}
            value={shownProvince}
            onChange={(event) => setProvince(event.target.value)}
            className="min-h-11 rounded-md border border-border-strong bg-surface px-3 font-normal"
          >
            {provinces.map((p) => (
              <option key={p} value={p}>
                {p === "FED" ? fm(lcm.federal) : fm(pm.province, { code: p })}
              </option>
            ))}
          </select>
        </label>
      </div>
      {answer?.missing_calendars.length ? (
        <p role="status" className="rounded-md border border-border-danger p-3 text-sm">
          {fm(lcm.missing, { list: answer.missing_calendars.join(", ") })}
        </p>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-[1fr_18rem]">
        <div className="min-w-0">{body}</div>
        <div className="flex flex-col gap-4">
          {detailsPanel}
          <section className="rounded-lg border border-border bg-surface p-4" data-overlaps="">
            <h2 className="text-sm font-semibold">{fm(lcm.overlaps)}</h2>
            {warnings.length ? (
              <ul className="mt-2 flex flex-col gap-2">
                {warnings.map((w) => (
                  <li
                    key={`${w.department}-${w.from}`}
                    className="rounded-md border border-border-strong bg-surface-warning-subtle p-2 text-sm text-fg-warning"
                  >
                    <span aria-hidden="true">{GLYPH.warning}</span>
                    {fm(lcm.overlap, {
                      away: w.away,
                      size: w.size,
                      department: w.department,
                      from: shortDate(w.from, locale),
                      to: shortDate(w.to, locale),
                    })}
                    {GLYPH.space}
                    {fm(lcm.overlapRule)}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm text-fg-muted">{fm(lcm.noOverlaps)}</p>
            )}
          </section>
        </div>
      </div>
      {legend}
      <p className="text-xs text-fg-muted">{fm(lcm.keyboard)}</p>
      {help ? (
        <section
          aria-label={fm(lcm.shortcuts)}
          className="rounded-md border border-border p-3 text-sm"
          data-shortcuts=""
        >
          <h2 className="font-semibold">{fm(lcm.shortcuts)}</h2>
          <p>{fm(lcm.shortcutList)}</p>
        </section>
      ) : null}
    </div>
  );
}
