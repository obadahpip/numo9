"use client";

import { TasksScreen, type View } from "./TasksScreen";

/** The practice page (O-06-T08 …): the board (and the list with quick-add, T09). `staff`: `me`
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
  return (
    <TasksScreen
      practice={practice}
      initialFilters={{ staff: staff === "all" ? "" : staff }}
      initialView={view}
    />
  );
}
