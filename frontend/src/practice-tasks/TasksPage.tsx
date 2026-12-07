"use client";

import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { tasksApi } from "./api";
import { m } from "./messages";
import { QuickAdd, type Client } from "./QuickAdd";
import { TaskList } from "./TaskList";
import { TasksScreen, type View } from "./TasksScreen";

/** The practice page (O-06-T08 … T10): quick-add, the board and the list. `staff`: `me`
 * (default), `all`, `unassigned` or a member's user id. */
export function TasksPage({
  practice,
  staff = "me",
  view = "board",
}: {
  practice: string;
  staff?: string;
  view?: View;
}) {
  const t = useFormatMessage();
  const [clients, setClients] = useState<Client[]>([]);
  useEffect(() => {
    void tasksApi.clients(practice).then((result) => {
      if (result.status === 200 && Array.isArray(result.body.clients))
        setClients(result.body.clients);
    });
  }, [practice]);
  return (
    <TasksScreen
      practice={practice}
      initialFilters={{ staff: staff === "all" ? "" : staff }}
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
      renderList={({ tasks, open, move }) => <TaskList tasks={tasks} onOpen={open} onMove={move} />}
    />
  );
}
