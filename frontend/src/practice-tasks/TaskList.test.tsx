import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { MAPLE, PRACTICE, TASKS, json } from "./fixtures";
import { QuickAdd } from "./QuickAdd";
import { TasksPage } from "./TasksPage";

/**
 * O-06-T09 — list UI and quick-add with natural dates (chrono-node). Acceptance: "fri" resolves
 * to the coming Friday in the client's time zone (preview, then the POST). Also: the list's
 * columns, source links and flags; j / k / x on rows; `n` focuses quick-add; axe clean.
 */

const CLIENTS = [{ id: MAPLE, name: "Maple & Pine Supply Co.", time_zone: "America/Vancouver" }];

function mockApi() {
  const calls: { method: string; path: string; body: Record<string, unknown> | null }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    const method = init?.method ?? "GET";
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
    calls.push({ method, path: url.pathname + url.search, body });
    if (method === "POST") return json({ ...TASKS[0], title: body?.title }, 201);
    if (method === "PATCH") return json({ ...TASKS[0], ...body });
    if (url.pathname === "/api/v1/practice/tasks/clients") return json({ clients: CLIENTS });
    if (url.pathname === "/api/v1/practice/tasks/assignees") return json({ assignees: [] });
    if (url.pathname === "/api/v1/practice/tasks")
      return json({ count: TASKS.length, counts: {}, overdue: 1, tasks: TASKS });
    if (url.pathname.startsWith("/api/v1/practice/groups")) return json({ groups: [] });
    return json({}, 404);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

it("quick-add reads 'fri' as the coming Friday in the client's time zone", async () => {
  const calls = mockApi();
  const user = userEvent.setup();
  const added = vi.fn();
  // Saturday 12 Dec 2026, 1 a.m. in Toronto (the practice) = Friday 11 Dec, 10 p.m. in Vancouver
  const now = () => new Date("2026-12-12T06:00:00Z");
  renderWithIntl(<QuickAdd practice={PRACTICE} clients={CLIENTS} onAdded={added} now={now} />);
  await user.type(screen.getByLabelText("Add a task"), "Close Maple books fri");
  // a practice task: Toronto's Saturday → the next Friday
  expect(screen.getByText(/Due 18 Dec\.? 2026 \(America\/Toronto\)/)).toBeVisible();
  // for Maple & Pine (Vancouver) it is still Friday there → today
  await user.selectOptions(screen.getByLabelText("For"), MAPLE);
  expect(screen.getByText(/Due 11 Dec\.? 2026 \(America\/Vancouver\)/)).toBeVisible();
  await user.click(screen.getByLabelText("Add a task"));
  await user.keyboard("{Enter}");
  await waitFor(() => expect(added).toHaveBeenCalledWith("Close Maple books"));
  const post = calls.find((c) => c.method === "POST");
  expect(post?.body).toEqual({
    practice: PRACTICE,
    title: "Close Maple books",
    organisation: MAPLE,
    due_date: "2026-12-11",
    assign_to_me: true,
  });
  expect(screen.getByLabelText("Add a task")).toHaveValue("");
});

it("lists the tasks, moves with the keyboard and focuses quick-add with n", async () => {
  const calls = mockApi();
  const user = userEvent.setup();
  const { container } = renderWithIntl(<TasksPage practice={PRACTICE} view="list" />);
  const table = await screen.findByRole("table", { name: "Tasks" });
  const rows = within(table).getAllByRole("row");
  expect(rows).toHaveLength(TASKS.length + 1);
  expect(within(rows[2]!).getByText("Overdue")).toBeVisible();
  expect(within(rows[2]!).getByRole("link", { name: /REQ-0007/ })).toHaveAttribute(
    "href",
    `/p/${PRACTICE}/document-requests/r7`,
  );
  expect(within(rows[4]!).getByText("Unassigned")).toBeVisible();
  expect(within(rows[4]!).getByText(/ENG-0039 — T2 \(deleted\)/)).toBeVisible();
  expect(within(rows[5]!).getByText("Practice")).toBeVisible();
  await expectNoAxeViolations(container);
  const first = within(rows[1]!).getByRole("button", { name: "Prepare GST/HST return Q3" });
  first.focus();
  await user.keyboard("j");
  expect(within(rows[2]!).getByRole("button")).toHaveFocus();
  await user.keyboard("x");
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ status: "done" });
  (document.activeElement as HTMLElement).blur();
  await user.keyboard("n");
  expect(screen.getByLabelText("Add a task")).toHaveFocus();
});
