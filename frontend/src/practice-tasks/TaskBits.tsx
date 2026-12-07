"use client";

import { formatDate, type AppLocale } from "@numo9/ui";

import { type FormatMessage } from "@/i18n";

import {
  initials,
  type DueFilter,
  type Task,
  type TaskPriority,
  type TaskSourceType,
  type TaskStatus,
} from "./api";
import { m } from "./messages";

export const STATUS_LABELS = {
  todo: m.status_todo,
  doing: m.status_doing,
  waiting: m.status_waiting,
  done: m.status_done,
} as const;

export const PRIORITY_LABELS = {
  low: m.priority_low,
  normal: m.priority_normal,
  high: m.priority_high,
  urgent: m.priority_urgent,
} as const;

export const SOURCE_LABELS = {
  manual: m.source_manual,
  engagement: m.source_engagement,
  deadline: m.source_deadline,
  document_request: m.source_document_request,
} as const;

export const DUE_LABELS = {
  overdue: m.due_overdue,
  today: m.due_today,
  week: m.due_week,
  none: m.due_none,
} as const;

/** Source icons (shape, never colour alone — wireframe o06-650). */
export const SOURCE_ICONS: Record<TaskSourceType, string> = {
  manual: "✎",
  engagement: "★",
  deadline: "●",
  document_request: "▣",
};

export const statusText = (t: FormatMessage, status: TaskStatus) => t(STATUS_LABELS[status]);
export const priorityText = (t: FormatMessage, priority: TaskPriority) =>
  t(PRIORITY_LABELS[priority]);
export const sourceText = (t: FormatMessage, source: TaskSourceType) => t(SOURCE_LABELS[source]);
export const dueText = (t: FormatMessage, due: DueFilter) => t(DUE_LABELS[due]);

export function organisationName(t: FormatMessage, task: Task): string {
  return task.organisation?.name ?? t(m.practiceTask);
}

export function dueLabel(t: FormatMessage, locale: AppLocale, task: Task): string {
  return task.due_date ? t(m.due, { date: formatDate(task.due_date, { locale }) }) : t(m.noDue);
}

/** The source chip: icon + label, a link while the source exists, its snapshot label after. */
export function SourceChip({
  task,
  t,
  link = true,
}: {
  task: Task;
  t: FormatMessage;
  /** False inside an interactive card (no nested controls); the panel and the list link it. */
  link?: boolean;
}) {
  const { source } = task;
  const text =
    source.type === "manual" ? sourceText(t, "manual") : source.label || sourceText(t, source.type);
  const body = (
    <>
      <span aria-hidden="true">{SOURCE_ICONS[source.type]}</span>{" "}
      {source.exists || source.type === "manual" ? text : t(m.panelSourceGone, { label: text })}
    </>
  );
  const className = "rounded-full bg-surface-muted px-2 py-0.5 text-xs font-semibold text-fg";
  return source.href && link ? (
    <a href={source.href} className={`${className} underline`}>
      {body}
    </a>
  ) : (
    <span className={className}>{body}</span>
  );
}

export function Flags({ task, t }: { task: Task; t: FormatMessage }) {
  return (
    <>
      {task.overdue ? (
        <span className="rounded-full bg-surface-danger-subtle px-2 py-0.5 text-xs font-bold text-fg-danger">
          {t(m.overdue)}
        </span>
      ) : null}
      {task.needs_reassignment ? (
        <span className="rounded-full bg-surface-danger-subtle px-2 py-0.5 text-xs font-bold text-fg-danger">
          {t(m.needsReassignment)}
        </span>
      ) : null}
    </>
  );
}

export function AssigneeBadge({ task, t }: { task: Task; t: FormatMessage }) {
  if (!task.assignee) return <span className="text-xs text-fg-muted">{t(m.unassigned)}</span>;
  return (
    <span
      className="rounded-full bg-surface-muted px-2 py-0.5 text-xs font-semibold text-fg"
      title={task.assignee.name}
    >
      <span aria-hidden="true">{initials(task.assignee.name)}</span>
      <span className="sr-only">{task.assignee.name}</span>
    </span>
  );
}
