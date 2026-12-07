"use client";

import {
  DndContext,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import { useLocale } from "next-intl";
import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { type AppLocale } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import { neighbour, TASK_STATUSES, toggled, WIP_LIMITS, type Task, type TaskStatus } from "./api";
import { m } from "./messages";
import {
  AssigneeBadge,
  dueLabel,
  Flags,
  organisationName,
  SourceChip,
  statusText,
} from "./TaskBits";

/** Where a dropped card lands: any other column (every move is allowed on the task board). */
export function dropTarget(card: Task, over: string): TaskStatus | null {
  return (TASK_STATUSES as string[]).includes(over) && over !== card.status
    ? (over as TaskStatus)
    : null;
}

/** The text of a column's count: `n`, or `n / WIP m` when the column has a limit. */
export function wipState(status: TaskStatus, count: number): { limit?: number; over: boolean } {
  const limit = WIP_LIMITS[status];
  return { limit, over: limit !== undefined && count > limit };
}

function Card({
  task,
  onKey,
  onOpen,
}: {
  task: Task;
  onKey: (event: KeyboardEvent<HTMLElement>, task: Task) => void;
  onOpen: (task: Task) => void;
}) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id: task.id });
  return (
    <li>
      <div
        ref={setNodeRef}
        {...listeners}
        {...attributes}
        role="button"
        tabIndex={0}
        aria-roledescription={undefined}
        aria-label={t(m.card, {
          title: task.title,
          organisation: organisationName(t, task),
          status: statusText(t, task.status),
        })}
        data-card={task.id}
        onKeyDown={(event) => onKey(event, task)}
        onDoubleClick={() => onOpen(task)}
        className={
          "flex cursor-grab flex-col gap-1 rounded-md border border-border bg-surface p-3 text-sm shadow-elevation-1 focus-visible:outline-2 focus-visible:outline-border-focus " +
          (isDragging ? "opacity-50" : "")
        }
      >
        <span className={"font-semibold text-fg " + (task.status === "done" ? "line-through" : "")}>
          {task.title}
        </span>
        <span className="text-fg-muted">{organisationName(t, task)}</span>
        <span className="flex items-center justify-between gap-2 text-xs">
          <span className={task.overdue ? "font-semibold text-fg-danger" : "text-fg-muted"}>
            {dueLabel(t, locale, task)}
          </span>
          <AssigneeBadge task={task} t={t} />
        </span>
        <span className="flex flex-wrap items-center gap-1">
          <SourceChip task={task} t={t} link={false} />
          {task.progress.total ? (
            <span className="text-xs text-fg-muted">
              {t(m.progress, { done: task.progress.done, total: task.progress.total })}
            </span>
          ) : null}
          <Flags task={task} t={t} />
        </span>
      </div>
    </li>
  );
}

function Column({
  status,
  count,
  children,
}: {
  status: TaskStatus;
  count: number;
  children: ReactNode;
}) {
  const t = useFormatMessage();
  const { setNodeRef, isOver } = useDroppable({ id: status });
  const heading = statusText(t, status);
  const { limit, over } = wipState(status, count);
  return (
    <section
      ref={setNodeRef}
      aria-label={t(m.column, { status: heading, count })}
      data-column={status}
      className={
        "flex min-h-64 w-72 shrink-0 flex-col gap-2 rounded-lg border bg-surface-subtle p-2 " +
        (isOver ? "border-border-accent" : "border-border")
      }
    >
      <h2 className="flex items-center justify-between px-1 text-sm font-bold text-fg">
        {heading}
        <span
          className={
            "rounded-full px-2 text-xs " +
            (over ? "bg-surface-danger-subtle text-fg-danger" : "bg-surface-muted")
          }
        >
          {limit !== undefined ? t(m.wip, { count, limit }) : count}
        </span>
      </h2>
      {over ? <p className="px-1 text-xs font-semibold text-fg-danger">{t(m.overLimit)}</p> : null}
      <ol className="flex flex-col gap-2">{children}</ol>
    </section>
  );
}

export interface TaskBoardProps {
  tasks: Task[];
  onMove: (task: Task, to: TaskStatus) => void;
  onOpen: (task: Task) => void;
}

/**
 * Staff task board (O-06-T08, wireframe o06-650): To do / Doing / Waiting on client / Done with
 * their counts (and the Doing WIP limit). Cards move by dragging (dnd-kit, pointer) **or keyboard
 * only**: `j` / `k` focus the next / previous card, `←` / `→` move the
 * focused card to the previous / next column (focus stays on it), `x` toggles done, Enter opens it.
 */
export function TaskBoard({ tasks, onMove, onOpen }: TaskBoardProps) {
  const t = useFormatMessage();
  const root = useRef<HTMLDivElement>(null);
  const [, setDragging] = useState<string | null>(null);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));
  const ordered = TASK_STATUSES.flatMap((status) => tasks.filter((x) => x.status === status));

  const focusCard = (id: string | undefined) => {
    if (id) root.current?.querySelector<HTMLElement>(`[data-card="${id}"]`)?.focus();
  };

  const onKey = (event: KeyboardEvent<HTMLElement>, task: Task) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const index = ordered.findIndex((x) => x.id === task.id);
    if (event.key === "j") {
      event.preventDefault();
      focusCard(ordered[Math.min(index + 1, ordered.length - 1)]?.id);
    } else if (event.key === "k") {
      event.preventDefault();
      focusCard(ordered[Math.max(index - 1, 0)]?.id);
    } else if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      const to = neighbour(task.status, event.key === "ArrowRight" ? 1 : -1);
      if (to) {
        event.preventDefault();
        onMove(task, to);
      }
    } else if (event.key === "x") {
      event.preventDefault();
      onMove(task, toggled(task.status));
    } else if (event.key === "Enter") {
      event.preventDefault();
      onOpen(task);
    }
  };

  const onDragEnd = (event: DragEndEvent) => {
    setDragging(null);
    const card = tasks.find((x) => x.id === event.active.id);
    const to = card && event.over ? dropTarget(card, String(event.over.id)) : null;
    if (card && to) onMove(card, to);
  };

  return (
    <div ref={root} className="flex flex-col gap-2" data-task-board="">
      <DndContext
        sensors={sensors}
        onDragStart={(event) => setDragging(String(event.active.id))}
        onDragCancel={() => setDragging(null)}
        onDragEnd={onDragEnd}
      >
        <div className="flex gap-2 overflow-x-auto pb-2">
          {TASK_STATUSES.map((status) => {
            const cards = tasks.filter((x) => x.status === status);
            return (
              <Column key={status} status={status} count={cards.length}>
                {cards.map((task) => (
                  <Card key={task.id} task={task} onKey={onKey} onOpen={onOpen} />
                ))}
              </Column>
            );
          })}
        </div>
      </DndContext>
      <p className="text-xs text-fg-muted">{t(m.keyboard)}</p>
    </div>
  );
}
