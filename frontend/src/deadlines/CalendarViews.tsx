"use client";

/**
 * The three views of the deadline calendar (O-04-T14, wireframes o04-630 / 631): agenda (default,
 * the densest: overdue first, then one group per day), week (seven day columns) and month (the
 * weeks of the month, Monday first; three chips a day and "+n more", which opens that week).
 */
import { formatDate, formatMoney, type AppLocale, cn } from "@numo9/ui";

import type { FormatMessage } from "@/i18n";

import type { Deadline } from "./api";
import { byDay, inMonth, monthGrid, range, startOfWeek, addDays } from "./calendar";
import {
  Chip,
  RiskBadge,
  StatusBadge,
  TypeIcon,
  typeText,
  GROUP_OF,
  GROUP_STYLE,
} from "./DeadlineBits";
import { m } from "./messages";

export interface ViewProps {
  t: FormatMessage;
  locale: AppLocale;
  anchor: string;
  today: string;
  deadlines: Deadline[];
  onOpen: (deadline: Deadline) => void;
}

const MONTH_CHIPS = 3;

function Row({
  t,
  locale,
  deadline,
  onOpen,
}: Omit<ViewProps, "anchor" | "today" | "deadlines"> & {
  deadline: Deadline;
}) {
  const date = formatDate(deadline.due_date, { locale });
  return (
    <li>
      <button
        type="button"
        data-deadline={deadline.id}
        onClick={() => onOpen(deadline)}
        className={cn(
          "grid w-full grid-cols-[minmax(9rem,auto)_1fr_auto_auto] items-center gap-3 rounded border border-s-4 border-border bg-surface px-3 py-2 text-start text-sm hover:bg-surface-subtle focus-visible:outline-2 focus-visible:outline-border-focus",
          GROUP_STYLE[GROUP_OF[deadline.type]].bar,
        )}
        aria-label={t(m.row, {
          type: typeText(t, deadline.type),
          client: deadline.organisation.name,
          date,
          status: t(m[`status_${deadline.status}`]),
        })}
      >
        <span className="flex items-center gap-1 font-medium text-fg">
          <TypeIcon type={deadline.type} />
          {typeText(t, deadline.type)}
        </span>
        <span className="truncate text-fg">
          {t(m.rowLabel, { client: deadline.organisation.name, label: deadline.label || date })}
        </span>
        <span className="tabular-nums text-fg">
          {deadline.amount !== null ? formatMoney(deadline.amount, { locale }) : ""}
        </span>
        <span className="flex gap-1">
          <StatusBadge t={t} status={deadline.status} />
          <RiskBadge t={t} deadline={deadline} />
        </span>
      </button>
    </li>
  );
}

export function AgendaView(props: ViewProps) {
  const { t, locale, today, deadlines } = props;
  const overdue = deadlines.filter((d) => d.status === "overdue" && d.due_date < today);
  const rest = deadlines.filter((d) => !overdue.includes(d));
  const days = [...byDay(rest).entries()];
  return (
    <div className="flex flex-col gap-4" data-view="agenda">
      {overdue.length ? (
        <section aria-labelledby="agenda-overdue">
          <h2 id="agenda-overdue" className="text-sm font-semibold text-fg-danger">
            {t(m.overdueGroup)}
          </h2>
          <ul className="mt-1 flex flex-col gap-1">
            {overdue.map((d) => (
              <Row key={d.id} {...props} deadline={d} />
            ))}
          </ul>
        </section>
      ) : null}
      {days.map(([day, items]) => {
        const date = formatDate(day, { locale });
        const id = `agenda-${day}`;
        return (
          <section key={day} aria-labelledby={id}>
            <h2 id={id} className="text-sm font-semibold text-fg">
              {day === today ? t(m.todayGroup, { date }) : t(m.dayGroup, { date })}
            </h2>
            <ul className="mt-1 flex flex-col gap-1">
              {items.map((d) => (
                <Row key={d.id} {...props} deadline={d} />
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

function DayCell({
  t,
  locale,
  day,
  items,
  today,
  muted,
  limit,
  onOpen,
  onMore,
}: {
  t: FormatMessage;
  locale: AppLocale;
  day: string;
  items: Deadline[];
  today: string;
  muted: boolean;
  limit?: number;
  onOpen: (deadline: Deadline) => void;
  onMore?: () => void;
}) {
  const date = formatDate(day, { locale });
  const shown = limit ? items.slice(0, limit) : items;
  return (
    <div
      role="group"
      aria-label={t(m.dayLabel, { date, count: items.length })}
      data-day={day}
      className={cn(
        "flex min-h-24 flex-col gap-1 border border-border p-1",
        muted ? "bg-surface-subtle" : "bg-surface",
        day === today && "outline-2 -outline-offset-2 outline-border-focus",
      )}
    >
      <span className={cn("text-xs font-semibold", muted ? "text-fg-muted" : "text-fg")}>
        {Number(day.slice(8))}
      </span>
      {shown.map((d) => (
        <Chip key={d.id} t={t} deadline={d} onOpen={onOpen} dateText={date} />
      ))}
      {limit && items.length > limit ? (
        <button
          type="button"
          onClick={onMore}
          className="text-start text-xs text-fg-link underline"
        >
          {t(m.more, { count: items.length - limit })}
        </button>
      ) : null}
    </div>
  );
}

function weekdayNames(locale: AppLocale, monday: string): string[] {
  const format = new Intl.DateTimeFormat(locale, { weekday: "short", timeZone: "UTC" });
  return Array.from({ length: 7 }, (_, i) =>
    format.format(new Date(`${addDays(monday, i)}T00:00:00Z`)),
  );
}

export function WeekView({ t, locale, anchor, today, deadlines, onOpen }: ViewProps) {
  const { from } = range("week", anchor);
  const days = byDay(deadlines);
  const names = weekdayNames(locale, from);
  return (
    <div className="grid grid-cols-7 gap-0" data-view="week">
      {Array.from({ length: 7 }, (_, i) => addDays(from, i)).map((day, i) => (
        <div key={day} className="flex flex-col">
          <span aria-hidden="true" className="px-1 text-xs text-fg-muted">
            {names[i]}
          </span>
          <DayCell
            t={t}
            locale={locale}
            day={day}
            items={days.get(day) ?? []}
            today={today}
            muted={i >= 5}
            onOpen={onOpen}
          />
        </div>
      ))}
    </div>
  );
}

export function MonthView({
  t,
  locale,
  anchor,
  today,
  deadlines,
  onOpen,
  onWeek,
}: ViewProps & { onWeek: (day: string) => void }) {
  const weeks = monthGrid(anchor);
  const days = byDay(deadlines);
  const names = weekdayNames(locale, startOfWeek(weeks[0]![0]!));
  return (
    <div data-view="month">
      <div aria-hidden="true" className="grid grid-cols-7">
        {names.map((name) => (
          <span key={name} className="px-1 text-xs text-fg-muted">
            {name}
          </span>
        ))}
      </div>
      <div className="grid grid-cols-7">
        {weeks.flat().map((day) => (
          <DayCell
            key={day}
            t={t}
            locale={locale}
            day={day}
            items={days.get(day) ?? []}
            today={today}
            muted={!inMonth(day, anchor)}
            limit={MONTH_CHIPS}
            onOpen={onOpen}
            onMore={() => onWeek(day)}
          />
        ))}
      </div>
    </div>
  );
}
