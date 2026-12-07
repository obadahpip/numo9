"use client";

/**
 * The organisation's mini-calendar (O-04-T16, wireframe o04-633): a month grid (Monday first)
 * with each day's deadline type icons — colour **and** icon — and under it the next deadlines,
 * or a chosen day's. The rows are the K-05 widget's answer (`dashboard/widgets/deadline_calendar`)
 * for the current month and `GET /api/v1/o/<org>/deadlines` for the others: the widget equals the
 * list. Days with deadlines are buttons (Enter / Space shows that day's rows); ‹ › change month.
 *
 * Exported for the O-05 portal home (O-05-T05 mounts `MiniCalendar` there; the portal does not
 * exist yet on this branch) and mounted on the K-05 dashboard as the "deadline_calendar" widget.
 */
import { Badge, cn, formatDate, type AppLocale } from "@numo9/ui";
import { useEffect, useState } from "react";

import type { FormatMessage } from "@/i18n";

import { orgDeadlinesApi, type Deadline, type MiniCalendarData } from "./api";
import { addMonths, byDay, inMonth, monthGrid, range, startOfMonth, todayIso } from "./calendar";
import { GROUP_OF, GROUP_STYLE, STATUS_TONE, statusText, typeText } from "./DeadlineBits";
import { m } from "./messages";

export interface MiniCalendarProps {
  org: string;
  data: MiniCalendarData;
  locale: AppLocale;
  t: FormatMessage;
  /** Today (the widget's ``as_of``); defaults to the browser's date. */
  today?: string;
}

const LEFT = "‹";
const RIGHT = "›";

function Line({
  t,
  locale,
  deadline,
}: {
  t: FormatMessage;
  locale: AppLocale;
  deadline: Deadline;
}) {
  const target = deadline.actions.source ?? deadline.actions.pay;
  const text = t(m.miniLine, {
    type: typeText(t, deadline.type),
    date: formatDate(deadline.due_date, { locale }),
  });
  return (
    <li className="flex items-center justify-between gap-2" data-mini-row={deadline.id}>
      <span className="flex items-center gap-1">
        <span aria-hidden="true">{GROUP_STYLE[GROUP_OF[deadline.type]].icon}</span>
        {target ? (
          <a href={target} className="hover:underline">
            {text}
          </a>
        ) : (
          text
        )}
      </span>
      <Badge tone={STATUS_TONE[deadline.status]}>{statusText(t, deadline.status)}</Badge>
    </li>
  );
}

export function MiniCalendar({ org, data, locale, t, today }: MiniCalendarProps) {
  const [anchor, setAnchor] = useState(`${data.month}-01`);
  const [items, setItems] = useState<Deadline[]>(data.items);
  const [chosen, setChosen] = useState<string | null>(null);
  const current = today ?? todayIso();

  useEffect(() => {
    setItems(data.items);
    setAnchor(`${data.month}-01`);
  }, [data]);

  const move = async (direction: 1 | -1) => {
    const next = addMonths(startOfMonth(anchor), direction);
    setAnchor(next);
    setChosen(null);
    if (next.slice(0, 7) === data.month) {
      setItems(data.items);
      return;
    }
    const result = await orgDeadlinesApi.list(org, range("month", next));
    if (result.status === 200 && Array.isArray(result.body.deadlines))
      setItems(result.body.deadlines);
  };

  const days = byDay(items);
  const weeks = monthGrid(anchor);
  const month = new Intl.DateTimeFormat(locale, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${anchor}T00:00:00Z`));
  const names = Array.from({ length: 7 }, (_, i) =>
    new Intl.DateTimeFormat(locale, { weekday: "narrow", timeZone: "UTC" }).format(
      new Date(`${weeks[0]![i]}T00:00:00Z`),
    ),
  );
  const shown = chosen ? (days.get(chosen) ?? []) : data.next;

  return (
    <div className="flex flex-col gap-2" data-mini-calendar="">
      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={() => void move(-1)}
          aria-label={t(m.miniPrevious)}
          className="rounded px-2 text-lg text-fg hover:bg-surface-subtle"
        >
          {LEFT}
        </button>
        <span className="text-sm font-semibold text-fg" aria-live="polite">
          {month}
        </span>
        <button
          type="button"
          onClick={() => void move(1)}
          aria-label={t(m.miniNext)}
          className="rounded px-2 text-lg text-fg hover:bg-surface-subtle"
        >
          {RIGHT}
        </button>
      </div>
      <div role="group" aria-label={t(m.miniTitle)} className="grid grid-cols-7 gap-1 text-center">
        {names.map((name, i) => (
          <span key={`${name}${i}`} aria-hidden="true" className="text-xs text-fg-muted">
            {name}
          </span>
        ))}
        {weeks.flat().map((day) => {
          const list = days.get(day) ?? [];
          const date = formatDate(day, { locale });
          const label = t(m.dayLabel, { date, count: list.length });
          const body = (
            <>
              <span>{Number(day.slice(8))}</span>
              <span aria-hidden="true" className="flex justify-center gap-0.5 text-[10px]">
                {[...new Set(list.map((d) => GROUP_OF[d.type]))].map((group) => (
                  <span key={group}>{GROUP_STYLE[group].icon}</span>
                ))}
              </span>
            </>
          );
          const style = cn(
            "flex min-h-10 flex-col items-center rounded border border-border text-xs",
            inMonth(day, anchor) ? "text-fg" : "text-fg-muted",
            day === current && "outline-2 -outline-offset-2 outline-border-focus",
            list.some((d) => d.status === "overdue") && "bg-surface-danger-subtle",
          );
          return list.length ? (
            <button
              key={day}
              type="button"
              data-mini-day={day}
              aria-label={label}
              aria-pressed={chosen === day}
              onClick={() => setChosen(chosen === day ? null : day)}
              className={cn(style, "hover:bg-surface-subtle")}
            >
              {body}
            </button>
          ) : (
            <span key={day} data-mini-day={day} className={style}>
              {body}
            </span>
          );
        })}
      </div>
      <h3 className="text-xs font-semibold text-fg-muted">
        {chosen ? t(m.miniDay, { date: formatDate(chosen, { locale }) }) : t(m.miniNextDue)}
      </h3>
      {shown.length ? (
        <ul className="flex flex-col gap-1 text-sm">
          {shown.map((d) => (
            <Line key={d.id} t={t} locale={locale} deadline={d} />
          ))}
        </ul>
      ) : (
        <p className="text-sm text-fg-muted">{t(m.miniEmpty)}</p>
      )}
    </div>
  );
}
