import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { AssignmentPanel } from "./AssignmentPanel";
import { GIGI, ORG, POSITIONS, WORKER_ID, worker, workerPage } from "./fixtures";
import type { Assignment } from "./structureApi";

/**
 * M-02-T11 — the assignment panel: current primary (position, department, manager, since) and
 * secondary assignments, the history with effective dates, saving a change (body sent, manager
 * loop error shown under Manager).
 */
afterEach(() => vi.unstubAllGlobals());

const row = (over: Partial<Assignment>): Assignment => ({
  id: "a1",
  worker: { id: WORKER_ID, name: "Maya Chen" },
  position: {
    id: "p1",
    title: "Operations manager",
    department: "OPS",
    department_name: "Operations",
  },
  manager: { id: "dana", name: "Dana Owen" },
  primary: true,
  effective_from: "2026-07-01",
  effective_to: null,
  ...over,
});

const HISTORY = [
  row({}),
  row({
    id: "a2",
    primary: false,
    position: { id: "p2", title: "Project lead", department: "WHS", department_name: "Warehouse" },
    manager: { id: "gigi", name: "Gigi Okafor" },
  }),
  row({
    id: "a3",
    position: {
      id: "p3",
      title: "Warehouse lead",
      department: "WHS",
      department_name: "Warehouse",
    },
    manager: { id: "omar", name: "Omar Haddad" },
    effective_from: "2024-03-04",
    effective_to: "2026-06-30",
  }),
];

function serve(
  handler?: (
    method: string,
    url: string,
    body: unknown,
  ) => { status?: number; body: unknown } | undefined,
) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ method, url, body });
        const answer = handler?.(method, url, body);
        if (answer) return answer;
        if (url.includes("/assignments")) return { body: { results: HISTORY } };
        if (url.includes("/positions")) return { body: { results: POSITIONS } };
        return { body: workerPage([GIGI]) };
      }),
    ),
  );
  return calls;
}

it("shows the current and secondary assignments and the history", async () => {
  serve();
  renderWithIntl(<AssignmentPanel org={ORG} worker={worker()} />);
  expect(await screen.findByText("Operations manager · Operations (OPS)")).toBeInTheDocument();
  expect(screen.getByText(/Reports to Dana Owen · since/)).toBeInTheDocument();
  expect(
    screen.getByText("Secondary: Project lead · WHS — reports to Gigi Okafor"),
  ).toBeInTheDocument();
  const history = screen.getByRole("table");
  expect(within(history).getAllByRole("row")).toHaveLength(4);
  expect(within(history).getByText("Warehouse lead · WHS")).toBeInTheDocument();
  expect(within(history).getAllByText("present")).toHaveLength(2);
  await expectNoAxeViolations();
});

it("saves a change and shows a manager-loop refusal under Manager", async () => {
  let refuse = true;
  const calls = serve((method) =>
    method === "POST"
      ? refuse
        ? {
            status: 400,
            body: {
              manager: [
                "Gigi Okafor reports to Maya Chen — choosing them as manager would make a loop.",
              ],
            },
          }
        : { status: 201, body: HISTORY[0] }
      : undefined,
  );
  renderWithIntl(<AssignmentPanel org={ORG} worker={worker()} />);
  await screen.findByText("Operations manager · Operations (OPS)");
  await userEvent.selectOptions(screen.getByLabelText("Position"), POSITIONS[0]!.id);
  await waitFor(() => expect(screen.getByLabelText("Manager")).toHaveTextContent("Gigi Okafor"));
  await userEvent.selectOptions(screen.getByLabelText("Manager"), GIGI.id);
  await userEvent.type(screen.getByLabelText("Effective from"), "2027-01-01");
  await userEvent.click(screen.getByRole("button", { name: "Save assignment" }));
  expect(await screen.findByText(/would make a loop/)).toBeInTheDocument();
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({
    worker: WORKER_ID,
    position: POSITIONS[0]!.id,
    manager: GIGI.id,
    effective_from: "2027-01-01",
    primary: true,
  });
  refuse = false;
  await userEvent.click(screen.getByRole("button", { name: "Save assignment" }));
  expect(await screen.findByText("Assignment saved.")).toBeInTheDocument();
});
