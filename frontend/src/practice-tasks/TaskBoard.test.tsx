import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { neighbour, toggled, type Task } from "./api";
import { PRACTICE, TASKS, json, task } from "./fixtures";
import { dropTarget, wipState } from "./TaskBoard";
import { TasksScreen } from "./TasksScreen";

/**
 * O-06-T08 — staff task board (wireframe o06-650). Acceptance: a keyboard-only move works (→ / ←
 * move the focused card to the next / previous column and keep the focus on it; x toggles done;
 * j / k move between cards). Also: four columns with their counts and the Doing WIP limit, "My
 * tasks" by default, source chips and flags, Enter opens the panel, axe clean.
 */

function mockApi(rows: Task[] = TASKS) {
  const patches: { path: string; body: Record<string, unknown> }[] = [];
  const lists: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (init?.method === "PATCH") {
      const body = JSON.parse(String(init.body)) as Record<string, unknown>;
      patches.push({ path: url.pathname, body });
      const id = url.pathname.split("/").pop();
      const row = rows.find((x) => x.id === id)!;
      return json({ ...row, ...body });
    }
    if (url.pathname === "/api/v1/practice/tasks/assignees")
      return json({ assignees: [{ id: "u1", name: "Sam Patel", role: "accountant" }] });
    if (url.pathname === "/api/v1/practice/tasks") {
      lists.push(url.search);
      return json({ count: rows.length, counts: {}, overdue: 1, tasks: rows });
    }
    if (url.pathname.startsWith("/api/v1/practice/groups")) return json({ groups: [] });
    return json({}, 404);
  });
  return { patches, lists };
}

afterEach(() => vi.restoreAllMocks());

it("moves between neighbouring columns, toggles done and drops anywhere else", () => {
  expect(neighbour("todo", 1)).toBe("doing");
  expect(neighbour("todo", -1)).toBeNull();
  expect(neighbour("done", 1)).toBeNull();
  expect(neighbour("waiting", -1)).toBe("doing");
  expect(toggled("waiting")).toBe("done");
  expect(toggled("done")).toBe("todo");
  expect(dropTarget(task(), "waiting")).toBe("waiting");
  expect(dropTarget(task(), "todo")).toBeNull(); // same column
  expect(dropTarget(task(), "nowhere")).toBeNull();
  expect(wipState("doing", 6)).toEqual({ limit: 5, over: true });
  expect(wipState("todo", 60)).toEqual({ limit: undefined, over: false });
});

it("shows the columns with counts and moves a card keyboard-only", async () => {
  const { patches, lists } = mockApi();
  const user = userEvent.setup();
  const { container } = renderWithIntl(<TasksScreen practice={PRACTICE} />);
  const todo = await screen.findByRole("region", { name: "To do, 2 tasks" });
  expect(lists[0]).toContain("staff=me"); // "My tasks" by default
  const doing = screen.getByRole("region", { name: "Doing, 2 tasks" });
  expect(within(doing).getByText("2 / WIP 5")).toBeVisible();
  expect(screen.getByRole("region", { name: "Waiting on client, 1 task" })).toBeVisible();
  expect(screen.getByRole("region", { name: "Done, 0 tasks" })).toBeVisible();
  // flags and source chips (the snapshot label once the source is deleted; the link is in the
  // panel — a card is one control, nothing interactive nested in it)
  expect(within(todo).getByText("Overdue")).toBeVisible();
  expect(within(todo).getByText(/REQ-0007 — Year-end/)).toBeVisible();
  expect(within(doing).getByText("Needs reassignment")).toBeVisible();
  expect(within(doing).getByText(/ENG-0039 — T2 \(deleted\)/)).toBeVisible();
  await expectNoAxeViolations(container);

  const card = within(todo).getByRole("button", { name: /Prepare GST\/HST return Q3/ });
  card.focus();
  await user.keyboard("j");
  expect(screen.getByRole("button", { name: /Review uploads/ })).toHaveFocus();
  await user.keyboard("k");
  expect(card).toHaveFocus();
  await user.keyboard("{ArrowRight}");
  await waitFor(() => expect(patches).toHaveLength(1));
  expect(patches[0]).toEqual({
    path: "/api/v1/practice/tasks/t1111111-1111-4111-8111-111111111111",
    body: { status: "doing" },
  });
  const moved = await screen.findByRole("button", { name: /Prepare GST\/HST return Q3, .*Doing/ });
  await waitFor(() => expect(moved).toHaveFocus());
  expect(screen.getByRole("region", { name: "Doing, 3 tasks" })).toBeVisible();
  expect(
    screen
      .getAllByRole("status")
      .some((node) => node.textContent?.includes("“Prepare GST/HST return Q3” moved to Doing.")),
  ).toBe(true);
  await user.keyboard("x");
  await waitFor(() => expect(patches.at(-1)?.body).toEqual({ status: "done" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: /Prepare GST\/HST return Q3, .*Done/ }),
    ).toHaveFocus(),
  );
  await user.keyboard("{ArrowLeft}");
  await waitFor(() => expect(patches.at(-1)?.body).toEqual({ status: "waiting" }));
});

it("opens the panel with Enter and switches to the list with l", async () => {
  mockApi();
  const user = userEvent.setup();
  renderWithIntl(
    <TasksScreen practice={PRACTICE} renderList={({ tasks }) => <p>list of {tasks.length}</p>} />,
  );
  const card = await screen.findByRole("button", { name: /Bank reconciliation Nov/ });
  card.focus();
  await user.keyboard("{Enter}");
  const panel = await screen.findByRole("dialog", { name: "Bank reconciliation Nov" });
  expect(within(panel).getByText("Checklist (1 / 2)")).toBeVisible();
  expect(within(panel).getByText("Time zone: America/Toronto")).toBeVisible();
  expect(within(panel).getByRole("combobox", { name: /Assignee/ })).toBeVisible();
  await user.click(within(panel).getByRole("button", { name: "Close" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  await user.keyboard("l");
  expect(await screen.findByText("list of 5")).toBeVisible();
});
