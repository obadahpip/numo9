"use client";

import { Button, ErrorState, INPUT_BASE } from "@numo9/ui";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { groupsApi, type Group } from "@/groups/api";
import { useFormatMessage } from "@/i18n";

import {
  DUE_FILTERS,
  refusal,
  tasksApi,
  type Assignee,
  type DueFilter,
  type Filters,
  type Task,
  type TaskStatus,
} from "./api";
import { m } from "./messages";
import { TaskBoard } from "./TaskBoard";
import { dueText, statusText } from "./TaskBits";
import { TaskPanel } from "./TaskPanel";

export type View = "board" | "list";

/** Keys typed into a field, with a modifier or in a dialog are not page shortcuts. */
export function isTyping(event: KeyboardEvent): boolean {
  const target = event.target as HTMLElement | null;
  if (event.ctrlKey || event.metaKey || event.altKey) return true;
  if (!target || typeof target.tagName !== "string") return false;
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "SELECT" ||
    tag === "TEXTAREA" ||
    target.isContentEditable ||
    Boolean(target.closest?.("[role='dialog']"))
  );
}

export interface TasksScreenProps {
  practice: string;
  /** Start filters (the URL's, e.g. `?staff=<id>` from the V-04 workload widget). */
  initialFilters?: Filters;
  initialView?: View;
  /** The list view (O-06-T09), given the rows, the reload, the panel opener and the move. */
  renderList?: (props: {
    tasks: Task[];
    reload: () => void;
    open: (task: Task) => void;
    move: (task: Task, to: TaskStatus) => void;
  }) => ReactNode;
  /** Above the views (quick-add, O-06-T09), with the reload and the announcer. */
  renderTop?: (props: { reload: () => void; announce: (text: string) => void }) => ReactNode;
}

/**
 * The practice's tasks (O-06-T08 …), `/p/:practice/tasks`: "My tasks" by default (staff = me),
 * the filter bar (staff, client, group, due, needs reassignment), the board (and the list); a move
 * is sent at once and announced; `b` / `l` switch the view.
 */
export function TasksScreen({
  practice,
  initialFilters,
  initialView = "board",
  renderList,
  renderTop,
}: TasksScreenProps) {
  const t = useFormatMessage();
  const [view, setView] = useState<View>(initialView);
  const [filters, setFilters] = useState<Filters>(initialFilters ?? { staff: "me" });
  const [rows, setRows] = useState<Task[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const [open, setOpen] = useState<Task | null>(null);
  const [clients, setClients] = useState<{ id: string; name: string }[]>([]);
  const [groups, setGroups] = useState<Group[]>([]);
  const [staff, setStaff] = useState<Assignee[]>([]);

  const load = useCallback(async () => {
    const result = await tasksApi.list(practice, filters);
    if (result.status === 200 && Array.isArray(result.body.tasks)) {
      setRows(result.body.tasks);
      setState("ready");
      setClients((known) => {
        const all = new Map(known.map((c) => [c.id, c]));
        result.body.tasks.forEach((x) => {
          if (x.organisation)
            all.set(x.organisation.id, { id: x.organisation.id, name: x.organisation.name });
        });
        return [...all.values()].sort((a, b) => a.name.localeCompare(b.name));
      });
    } else setState("error");
  }, [practice, filters]);
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    void groupsApi.list(practice).then((result) => {
      if (result.status === 200 && Array.isArray(result.body.groups)) setGroups(result.body.groups);
    });
    void tasksApi.assignees(practice).then((result) => {
      if (result.status === 200 && Array.isArray(result.body.assignees))
        setStaff(result.body.assignees);
    });
  }, [practice]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isTyping(event) || open) return;
      if (event.key === "b") setView("board");
      else if (event.key === "l") setView("list");
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const move = async (task: Task, to: TaskStatus) => {
    setError("");
    // optimistic: the card moves at once, the server's answer confirms it
    setRows((current) => current.map((x) => (x.id === task.id ? { ...x, status: to } : x)));
    const result = await tasksApi.update(practice, task.id, { status: to });
    if (result.status === 200) {
      setAnnouncement(t(m.moved, { title: task.title, status: statusText(t, to) }));
      setRows((current) => current.map((x) => (x.id === task.id ? result.body : x)));
      requestAnimationFrame(() =>
        document.querySelector<HTMLElement>(`[data-card="${task.id}"]`)?.focus(),
      );
    } else {
      setError(refusal(result) ?? t(m.failed));
      await load();
    }
  };

  const set = (name: keyof Filters, value: string | boolean) =>
    setFilters((current) => ({
      ...current,
      [name]: name === "needs_reassignment" ? (value ? "yes" : "") : value,
    }));
  const reload = () => void load();
  const select = `${INPUT_BASE} border-border`;
  const label = "flex flex-col gap-1 text-sm font-semibold text-fg";

  return (
    <div className="flex flex-col gap-4" data-tasks-screen="">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{t(m.title)}</h1>
          <p className="max-w-prose text-sm text-fg-muted">{t(m.intro)}</p>
        </div>
        <div role="group" aria-label={t(m.views)} className="flex gap-1">
          {(["board", "list"] as const).map((choice) => (
            <Button
              key={choice}
              variant={view === choice ? "primary" : "secondary"}
              aria-pressed={view === choice}
              onClick={() => setView(choice)}
            >
              {t(choice === "board" ? m.board : m.list)}
            </Button>
          ))}
        </div>
      </header>
      <fieldset
        className="flex flex-wrap items-end gap-3 rounded-md border border-border p-3"
        aria-label={t(m.filters)}
      >
        <label className={label}>
          {t(m.filterStaff)}
          <select
            className={select}
            value={filters.staff ?? ""}
            onChange={(event) => set("staff", event.target.value)}
          >
            <option value="me">{t(m.staffMe)}</option>
            <option value="">{t(m.staffAll)}</option>
            <option value="unassigned">{t(m.unassigned)}</option>
            {staff.map((person) => (
              <option key={person.id} value={person.id}>
                {person.name}
              </option>
            ))}
          </select>
        </label>
        <label className={label}>
          {t(m.filterOrganisation)}
          <select
            className={select}
            value={filters.organisation ?? ""}
            onChange={(event) => set("organisation", event.target.value)}
          >
            <option value="">{t(m.allClients)}</option>
            {clients.map((client) => (
              <option key={client.id} value={client.id}>
                {client.name}
              </option>
            ))}
          </select>
        </label>
        <label className={label}>
          {t(m.filterGroup)}
          <select
            className={select}
            value={filters.group ?? ""}
            onChange={(event) => set("group", event.target.value)}
          >
            <option value="">{t(m.allGroups)}</option>
            {groups.map((group) => (
              <option key={group.id} value={group.id}>
                {"  ".repeat(group.depth)}
                {group.name}
              </option>
            ))}
          </select>
        </label>
        <label className={label}>
          {t(m.filterDue)}
          <select
            className={select}
            value={filters.due ?? ""}
            onChange={(event) => set("due", event.target.value as DueFilter | "")}
          >
            <option value="">{t(m.anyDue)}</option>
            {DUE_FILTERS.map((due) => (
              <option key={due} value={due}>
                {dueText(t, due)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm text-fg">
          <input
            type="checkbox"
            checked={filters.needs_reassignment === "yes"}
            onChange={(event) => set("needs_reassignment", event.target.checked)}
          />
          {t(m.filterReassign)}
        </label>
      </fieldset>
      {renderTop ? renderTop({ reload, announce: setAnnouncement }) : null}
      {error ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="sr-only">
        {announcement}
      </p>
      {state === "loading" ? <p className="text-sm text-fg-muted">{t(m.loading)}</p> : null}
      {state === "error" ? (
        <ErrorState
          title={t(m.loadFailed)}
          retryLabel={t(m.retry)}
          onRetry={reload}
          headingLevel={2}
        />
      ) : null}
      {state === "ready" && rows.length === 0 ? (
        <p className="text-sm text-fg-muted">{t(m.empty)}</p>
      ) : null}
      {state === "ready" && view === "board" ? (
        <TaskBoard tasks={rows} onMove={(task, to) => void move(task, to)} onOpen={setOpen} />
      ) : null}
      {state === "ready" && view === "list" && renderList
        ? renderList({
            tasks: rows,
            reload,
            open: setOpen,
            move: (task, to) => void move(task, to),
          })
        : null}
      {open ? (
        <TaskPanel
          practice={practice}
          task={open}
          onClose={() => setOpen(null)}
          onChanged={reload}
        />
      ) : null}
    </div>
  );
}
