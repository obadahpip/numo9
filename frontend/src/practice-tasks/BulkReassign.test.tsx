import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { BulkAnswer } from "./api";
import { PRACTICE, TASKS, json } from "./fixtures";
import { TasksPage } from "./TasksPage";

/**
 * O-06-T10 — bulk select + reassign with preview and per-row result (V-03 pattern). Acceptance:
 * the preview lists every selected task before anything is written, the confirm answers one
 * result line per task. Also: Shift-click selects a range, select-all, the bulk bar, close
 * reloads the list and clears the selection; axe clean.
 */

const ANA = { id: "u2", name: "Ana Kowalski" };
const SAM = { id: "u1", name: "Sam Patel" };

const PREVIEW: BulkAnswer = {
  confirmed: false,
  totals: { change: 2, skipped: 1 },
  lines: [
    {
      task: TASKS[0]!.id,
      title: TASKS[0]!.title,
      organisation: null,
      outcome: "change",
      before: SAM,
      after: ANA,
    },
    {
      task: "t2",
      title: TASKS[1]!.title,
      organisation: null,
      outcome: "change",
      before: SAM,
      after: ANA,
    },
    {
      task: "t3",
      title: TASKS[2]!.title,
      organisation: null,
      outcome: "skipped",
      reason: "no_access",
      detail: "The new assignee can't access this task's organisation.",
    },
  ],
};
const RESULT: BulkAnswer = {
  confirmed: true,
  totals: { changed: 2, skipped: 1 },
  lines: PREVIEW.lines.map((line) => ({
    ...line,
    outcome: line.outcome === "change" ? "changed" : line.outcome,
  })),
};

function mockApi() {
  const bulk: Record<string, unknown>[] = [];
  let lists = 0;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (url.pathname === "/api/v1/practice/tasks/bulk-reassign") {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
      bulk.push(body);
      return json(body.confirm ? RESULT : PREVIEW);
    }
    if (url.pathname === "/api/v1/practice/tasks/clients") return json({ clients: [] });
    if (url.pathname === "/api/v1/practice/tasks/assignees")
      return json({
        assignees: [
          { ...SAM, role: "accountant" },
          { ...ANA, role: "accountant" },
        ],
      });
    if (url.pathname === "/api/v1/practice/tasks") {
      lists += 1;
      return json({ count: TASKS.length, counts: {}, overdue: 1, tasks: TASKS });
    }
    if (url.pathname.startsWith("/api/v1/practice/groups")) return json({ groups: [] });
    return json({}, 404);
  });
  return { bulk, lists: () => lists };
}

afterEach(() => vi.restoreAllMocks());

it("previews then reassigns the selected tasks with one result per task", async () => {
  const { bulk, lists } = mockApi();
  const user = userEvent.setup();
  const { container } = renderWithIntl(<TasksPage practice={PRACTICE} view="list" />);
  const first = await screen.findByRole("checkbox", { name: "Select “Prepare GST/HST return Q3”" });
  await user.click(first);
  await user.keyboard("{Shift>}");
  await user.click(screen.getByRole("checkbox", { name: "Select “Bank reconciliation Nov”" }));
  await user.keyboard("{/Shift}");
  const bar = screen.getByRole("region", { name: "Selected tasks" });
  expect(within(bar).getByText("3 selected")).toBeVisible();
  await expectNoAxeViolations(container);
  await user.click(within(bar).getByRole("button", { name: "Reassign…" }));

  const dialog = await screen.findByRole("dialog", { name: "Reassign 3 tasks" });
  expect(within(dialog).getByText("Step 1 — Preview: nothing is changed yet.")).toBeVisible();
  await user.selectOptions(await within(dialog).findByLabelText("New assignee"), "u2");
  await user.click(within(dialog).getByRole("button", { name: "Preview" }));
  expect(
    await within(dialog).findByText("2 will change · 0 already assigned · 1 skipped"),
  ).toBeVisible();
  expect(bulk[0]).toEqual({
    practice: PRACTICE,
    tasks: [TASKS[0]!.id, "t2", "t3"],
    assignee: "u2",
    confirm: false,
  });
  const lines = within(dialog).getAllByRole("row");
  expect(within(lines[1]!).getByText("Sam Patel → Ana Kowalski")).toBeVisible();
  expect(
    within(lines[3]!).getByText("The new assignee can't access this task's organisation."),
  ).toBeVisible();
  expect(within(lines[3]!).getByText("Skipped")).toBeVisible();

  await user.click(within(dialog).getByRole("button", { name: "Reassign 2 tasks" }));
  expect(
    await within(dialog).findByText("Done: 2 reassigned · 0 unchanged · 1 skipped · 0 failed"),
  ).toBeVisible();
  expect(bulk[1]).toMatchObject({ confirm: true, assignee: "u2" });
  expect(within(dialog).getAllByText("Reassigned")).toHaveLength(2);
  const before = lists();
  const closers = within(dialog).getAllByRole("button", { name: "Close" });
  await user.click(closers.at(-1)!); // the footer's Close (the other is the dialog's ×)
  await waitFor(() => expect(lists()).toBeGreaterThan(before)); // the list is reloaded
  expect(screen.queryByRole("region", { name: "Selected tasks" })).toBeNull();
});

it("selects every task shown with the header checkbox", async () => {
  mockApi();
  const user = userEvent.setup();
  renderWithIntl(<TasksPage practice={PRACTICE} view="list" />);
  await user.click(await screen.findByRole("checkbox", { name: "Select every task shown" }));
  expect(screen.getByText(`${TASKS.length} selected`)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Clear selection" }));
  expect(screen.queryByText(/selected$/)).toBeNull();
});
