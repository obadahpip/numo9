"use client";

/**
 * The practice's deadline calendar (O-04-T14, wireframes o04-630 / 631), `/p/:practice/deadlines`:
 * agenda (default), week and month views of every deadline of the clients the person works on
 * (`GET /api/v1/practice/deadlines`, range from the view), a filter bar (client, group, staff,
 * type, status — applied by the server), the legend (colour **and** icon per type) and the
 * keyboard: ← / → previous and next dates, T today, M / W / A month, week, agenda (ignored while
 * typing in a field or with a dialog open). Opening a deadline shows the side panel (O-04-T15).
 */
import { Button, ErrorState, INPUT_BASE, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { groupsApi, type Group } from "@/groups/api";
import { useFormatMessage } from "@/i18n";

import {
  DEADLINE_STATUSES,
  DEADLINE_TYPES,
  deadlinesApi,
  type Deadline,
  type DeadlineList,
  type Filters,
} from "./api";
import { range, step, todayIso, type View } from "./calendar";
import { AgendaView, MonthView, WeekView } from "./CalendarViews";
import { Legend, statusText, typeText } from "./DeadlineBits";
import { m } from "./messages";

const ARROW_LEFT = "\u2190";
const ARROW_RIGHT = "\u2192";

export const VIEW_KEYS: Record<string, View> = { a: "agenda", w: "week", m: "month" };

/** Keys typed into a field, or with a modifier, are not calendar shortcuts. */
export function isTyping(event: KeyboardEvent): boolean {
  const target = event.target as HTMLElement | null;
  if (event.ctrlKey || event.metaKey || event.altKey) return true;
  if (!target) return false;
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "SELECT" ||
    tag === "TEXTAREA" ||
    target.isContentEditable ||
    Boolean(target.closest?.("[role='dialog']"))
  );
}

export interface ScreenProps {
  practice: string;
  /** Today (tests); defaults to the browser's date. */
  today?: string;
  /** Extra header actions ("Add a deadline", O-04-T15) with the screen's reload. */
  renderActions?: (reload: () => void) => ReactNode;
  /** The side panel of an opened deadline (O-04-T15). */
  renderPanel?: (props: {
    deadline: Deadline;
    onClose: () => void;
    onChanged: () => void;
  }) => ReactNode;
}

export function DeadlineCalendarScreen({
  practice,
  today: given,
  renderPanel,
  renderActions,
}: ScreenProps) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const today = given ?? todayIso();
  const [view, setView] = useState<View>("agenda");
  const [anchor, setAnchor] = useState(today);
  const [filters, setFilters] = useState<Filters>({});
  const [body, setBody] = useState<DeadlineList | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [open, setOpen] = useState<Deadline | null>(null);
  const [clients, setClients] = useState<{ id: string; name: string }[]>([]);
  const [groups, setGroups] = useState<Group[]>([]);
  const dates = useMemo(() => range(view, anchor), [view, anchor]);

  const load = useCallback(async () => {
    setState("loading");
    const result = await deadlinesApi.list(practice, dates, filters);
    if (result.status === 200 && Array.isArray(result.body.deadlines)) {
      setBody(result.body);
      setState("ready");
      setClients((known) => {
        const all = new Map(known.map((c) => [c.id, c]));
        result.body.deadlines.forEach((d) =>
          all.set(d.organisation.id, { id: d.organisation.id, name: d.organisation.name }),
        );
        return [...all.values()].sort((a, b) => a.name.localeCompare(b.name));
      });
    } else setState("error");
  }, [practice, dates, filters]);
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    void groupsApi.list(practice).then((result) => {
      if (result.status === 200 && Array.isArray(result.body.groups)) setGroups(result.body.groups);
    });
  }, [practice]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isTyping(event) || open) return;
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        setAnchor((current) => step(view, current, event.key === "ArrowLeft" ? -1 : 1));
      } else if (event.key === "t" || event.key === "T") {
        setAnchor(today);
      } else if (VIEW_KEYS[event.key.toLowerCase()]) {
        setView(VIEW_KEYS[event.key.toLowerCase()]!);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [view, today, open]);

  const deadlines = body?.deadlines ?? [];
  const summary = t(m.count, { count: body?.count ?? 0, overdue: body?.counts.overdue ?? 0 });
  const select = (name: keyof Filters, value: string) =>
    setFilters((current) => ({
      ...current,
      [name]: name === "type" || name === "status" ? (value ? [value] : []) : value,
    }));
  const views: [View, string][] = [
    ["agenda", t(m.agenda)],
    ["week", t(m.week)],
    ["month", t(m.month)],
  ];

  return (
    <div className="flex flex-col gap-4" data-deadline-calendar="">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{t(m.title)}</h1>
          <p className="max-w-prose text-sm text-fg-muted">{t(m.intro)}</p>
        </div>
        <div className="flex flex-wrap gap-3">
          {renderActions ? renderActions(() => void load()) : null}
          <div role="group" aria-label={t(m.dates)} className="flex items-center gap-1">
            <Button variant="secondary" onClick={() => setAnchor(step(view, anchor, -1))}>
              <span aria-hidden="true">{ARROW_LEFT}</span> {t(m.previous)}
            </Button>
            <Button variant="secondary" onClick={() => setAnchor(today)}>
              {t(m.today)}
            </Button>
            <Button variant="secondary" onClick={() => setAnchor(step(view, anchor, 1))}>
              {t(m.next)} <span aria-hidden="true">{ARROW_RIGHT}</span>
            </Button>
          </div>
          <div role="group" aria-label={t(m.views)} className="flex gap-1">
            {views.map(([choice, label]) => (
              <Button
                key={choice}
                variant={view === choice ? "primary" : "secondary"}
                aria-pressed={view === choice}
                onClick={() => setView(choice)}
              >
                {label}
              </Button>
            ))}
          </div>
        </div>
      </header>
      <fieldset
        className="flex flex-wrap items-end gap-3 rounded-md border border-border p-3"
        aria-label={t(m.filters)}
      >
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.filterClient)}
          <select
            className={`${INPUT_BASE} border-border`}
            value={filters.organisation ?? ""}
            onChange={(event) => select("organisation", event.target.value)}
          >
            <option value="">{t(m.allClients)}</option>
            {clients.map((client) => (
              <option key={client.id} value={client.id}>
                {client.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.filterGroup)}
          <select
            className={`${INPUT_BASE} border-border`}
            value={filters.group ?? ""}
            onChange={(event) => select("group", event.target.value)}
          >
            <option value="">{t(m.allGroups)}</option>
            {groups.map((group) => (
              <option key={group.id} value={group.id}>
                {" ".repeat(group.depth)}
                {group.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.filterStaff)}
          <select
            className={`${INPUT_BASE} border-border`}
            value={filters.staff ?? ""}
            onChange={(event) => select("staff", event.target.value)}
          >
            <option value="">{t(m.everyone)}</option>
            <option value="me">{t(m.me)}</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.filterType)}
          <select
            className={`${INPUT_BASE} border-border`}
            value={filters.type?.[0] ?? ""}
            onChange={(event) => select("type", event.target.value)}
          >
            <option value="">{t(m.allTypes)}</option>
            {DEADLINE_TYPES.map((type) => (
              <option key={type} value={type}>
                {typeText(t, type)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.filterStatus)}
          <select
            className={`${INPUT_BASE} border-border`}
            value={filters.status?.[0] ?? ""}
            onChange={(event) => select("status", event.target.value)}
          >
            <option value="">{t(m.allStatuses)}</option>
            {DEADLINE_STATUSES.map((status) => (
              <option key={status} value={status}>
                {statusText(t, status)}
              </option>
            ))}
          </select>
        </label>
      </fieldset>
      <p className="flex flex-wrap gap-x-3 text-sm text-fg-muted" aria-live="polite" data-range="">
        <span>
          {t(m.rangeLabel, {
            from: formatDate(dates.from, { locale }),
            to: formatDate(dates.to, { locale }),
          })}
        </span>
        {state === "ready" ? <span>{summary}</span> : null}
      </p>
      {state === "loading" && !body ? (
        <p className="text-sm text-fg-muted">{t(m.loading)}</p>
      ) : null}
      {state === "error" ? (
        <ErrorState
          title={t(m.loadFailed)}
          retryLabel={t(m.retry)}
          onRetry={() => void load()}
          headingLevel={2}
        />
      ) : null}
      {state !== "error" && body && deadlines.length === 0 ? (
        <p className="text-sm text-fg-muted">{t(m.empty)}</p>
      ) : null}
      {state !== "error" && body && deadlines.length > 0 && view === "agenda" ? (
        <AgendaView
          t={t}
          locale={locale}
          anchor={anchor}
          today={today}
          deadlines={deadlines}
          onOpen={setOpen}
        />
      ) : null}
      {state !== "error" && body && view === "week" ? (
        <WeekView
          t={t}
          locale={locale}
          anchor={anchor}
          today={today}
          deadlines={deadlines}
          onOpen={setOpen}
        />
      ) : null}
      {state !== "error" && body && view === "month" ? (
        <MonthView
          t={t}
          locale={locale}
          anchor={anchor}
          today={today}
          deadlines={deadlines}
          onOpen={setOpen}
          onWeek={(day) => {
            setAnchor(day);
            setView("week");
          }}
        />
      ) : null}
      <Legend t={t} />
      <p className="text-xs text-fg-muted">{t(m.keys)}</p>
      {open && renderPanel
        ? renderPanel({
            deadline: open,
            onClose: () => setOpen(null),
            onChanged: () => {
              setOpen(null);
              void load();
            },
          })
        : null}
    </div>
  );
}
