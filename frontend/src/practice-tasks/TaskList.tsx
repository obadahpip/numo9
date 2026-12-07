"use client";

import { formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useRef, type KeyboardEvent, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { toggled, type Task, type TaskStatus } from "./api";
import { m } from "./messages";
import { Flags, organisationName, SourceChip, statusText } from "./TaskBits";

export interface TaskListProps {
  tasks: Task[];
  onOpen: (task: Task) => void;
  onMove: (task: Task, to: TaskStatus) => void;
  /** A leading cell per row (selection checkbox, O-06-T10) and its header. */
  renderSelect?: (task: Task, index: number) => ReactNode;
  selectHeader?: ReactNode;
}

/**
 * Task list (O-06-T09, wireframe o06-651): task (opens the panel), client, assignee, due date
 * (overdue flagged), status, source (linked while it exists) and flags, in due-date order. With
 * the keyboard on a row's task button: j / k next / previous row, x toggles done, Enter opens.
 */
export function TaskList({ tasks, onOpen, onMove, renderSelect, selectHeader }: TaskListProps) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const root = useRef<HTMLTableSectionElement>(null);
  const focusRow = (index: number) =>
    root.current?.querySelectorAll<HTMLElement>("[data-row-open]")[index]?.focus();

  const onKey = (event: KeyboardEvent<HTMLElement>, task: Task, index: number) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.key === "j") {
      event.preventDefault();
      focusRow(Math.min(index + 1, tasks.length - 1));
    } else if (event.key === "k") {
      event.preventDefault();
      focusRow(Math.max(index - 1, 0));
    } else if (event.key === "x") {
      event.preventDefault();
      onMove(task, toggled(task.status));
    }
  };

  const th = "px-2 py-2 text-start text-xs font-bold text-fg-muted";
  const td = "px-2 py-2 align-top";
  return (
    <div className="flex flex-col gap-2" data-task-list="">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <caption className="sr-only">{t(m.listCaption)}</caption>
          <thead className="bg-surface-muted">
            <tr>
              {renderSelect ? <th className={th}>{selectHeader}</th> : null}
              <th scope="col" className={th}>
                {t(m.colTask)}
              </th>
              <th scope="col" className={th}>
                {t(m.colClient)}
              </th>
              <th scope="col" className={th}>
                {t(m.colAssignee)}
              </th>
              <th scope="col" className={th}>
                {t(m.colDue)}
              </th>
              <th scope="col" className={th}>
                {t(m.colStatus)}
              </th>
              <th scope="col" className={th}>
                {t(m.colSource)}
              </th>
            </tr>
          </thead>
          <tbody ref={root}>
            {tasks.map((task, index) => (
              <tr key={task.id} className="border-t border-border" data-row={task.id}>
                {renderSelect ? <td className={td}>{renderSelect(task, index)}</td> : null}
                <td className={td}>
                  <button
                    type="button"
                    data-row-open={task.id}
                    className={
                      "text-start font-semibold text-fg underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-border-focus " +
                      (task.status === "done" ? "line-through" : "")
                    }
                    onClick={() => onOpen(task)}
                    onKeyDown={(event) => onKey(event, task, index)}
                  >
                    {task.title}
                  </button>
                  <span className="ms-2 inline-flex gap-1">
                    <Flags task={task} t={t} />
                  </span>
                </td>
                <td className={td}>{organisationName(t, task)}</td>
                <td className={td}>{task.assignee?.name ?? t(m.unassigned)}</td>
                <td className={td + (task.overdue ? " font-semibold text-fg-danger" : "")}>
                  {task.due_date ? formatDate(task.due_date, { locale }) : t(m.noDue)}
                </td>
                <td className={td}>{statusText(t, task.status)}</td>
                <td className={td}>
                  <SourceChip task={task} t={t} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-fg-muted">{t(m.listKeyboard)}</p>
    </div>
  );
}
