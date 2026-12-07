"use client";

import { Button } from "@numo9/ui";
import { useEffect, useRef, useState, type MouseEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { tasksApi, type Task } from "./api";
import { BulkReassign } from "./BulkReassign";
import { m } from "./messages";
import { QuickAdd, type Client } from "./QuickAdd";
import { TaskList } from "./TaskList";
import { TasksScreen, type View } from "./TasksScreen";

/** The practice page (O-06-T08 … T10): quick-add, the board and the list. `staff`: `me`
 * (default), `all`, `unassigned` or a member's user id; `open`: open tasks only (to do, doing,
 * waiting — the workload widget's drill-down, whose counts equal this list, O-06-T11). */
export function TasksPage({
  practice,
  staff = "me",
  view = "board",
  open = false,
}: {
  practice: string;
  staff?: string;
  view?: View;
  open?: boolean;
}) {
  const t = useFormatMessage();
  const [clients, setClients] = useState<Client[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [bulk, setBulk] = useState(false);
  const last = useRef<number | null>(null);
  const bar = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    void tasksApi.clients(practice).then((result) => {
      if (result.status === 200 && Array.isArray(result.body.clients))
        setClients(result.body.clients);
    });
  }, [practice]);
  return (
    <TasksScreen
      practice={practice}
      initialFilters={{
        staff: staff === "all" ? "" : staff,
        ...(open ? { status: ["todo", "doing", "waiting"] } : {}),
      }}
      initialView={view}
      renderTop={({ reload, announce }) => (
        <QuickAdd
          practice={practice}
          clients={clients}
          onAdded={(title) => {
            announce(t(m.added, { title }));
            reload();
          }}
        />
      )}
      renderList={({ tasks, open, move, reload }) => {
        const shown = new Set(tasks.map((x) => x.id));
        const picked = selected.filter((id) => shown.has(id));
        // Shift-click selects the range from the last row clicked (wireframe o06-651)
        const toggle = (task: Task, index: number, event: MouseEvent<HTMLInputElement>) => {
          const on = !picked.includes(task.id);
          const from = event.shiftKey && last.current !== null ? last.current : index;
          const [a, b] = [Math.min(from, index), Math.max(from, index)];
          const ids = tasks.slice(a, b + 1).map((x) => x.id);
          setSelected((current) =>
            on ? [...new Set([...current, ...ids])] : current.filter((id) => !ids.includes(id)),
          );
          last.current = index;
        };
        return (
          <div className="flex flex-col gap-2">
            {picked.length ? (
              <div
                role="region"
                aria-label={t(m.bulkBar)}
                className="flex flex-wrap items-center gap-3 rounded-md bg-surface-inverse p-2 text-fg-inverse"
              >
                <span className="font-bold">{t(m.selected, { count: picked.length })}</span>
                <Button ref={bar} variant="primary" onClick={() => setBulk(true)}>
                  {t(m.reassign)}
                </Button>
                <Button variant="secondary" onClick={() => setSelected([])}>
                  {t(m.clearSelection)}
                </Button>
              </div>
            ) : null}
            <TaskList
              tasks={tasks}
              onOpen={open}
              onMove={move}
              selectHeader={
                <input
                  type="checkbox"
                  aria-label={t(m.selectAll)}
                  checked={tasks.length > 0 && picked.length === tasks.length}
                  onChange={(event) =>
                    setSelected(event.target.checked ? tasks.map((x) => x.id) : [])
                  }
                />
              }
              renderSelect={(task, index) => (
                <input
                  type="checkbox"
                  aria-label={t(m.select, { title: task.title })}
                  checked={picked.includes(task.id)}
                  onChange={() => undefined}
                  onClick={(event) => toggle(task, index, event)}
                />
              )}
            />
            {bulk ? (
              <BulkReassign
                practice={practice}
                tasks={picked}
                onClose={(changed) => {
                  setBulk(false);
                  if (changed) {
                    setSelected([]);
                    reload();
                  }
                  requestAnimationFrame(() => bar.current?.focus());
                }}
              />
            ) : null}
          </div>
        );
      }}
    />
  );
}
