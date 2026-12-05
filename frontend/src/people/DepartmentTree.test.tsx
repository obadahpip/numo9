import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { DEPARTMENTS, ORG, POSITIONS } from "./fixtures";
import { DepartmentTree } from "./DepartmentTree";
import { subtree, treeOrder } from "./structureApi";

/**
 * M-02-T09 — the department tree editor: tree order and levels; drag-and-drop move persists
 * (PATCH parent) and Undo reverts to the previous parent; keyboard Move to… offers only valid
 * parents; a refused archive shows the reason, a successful one offers Undo (restore); edit and
 * positions.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  method: string;
  url: string;
  body: unknown;
}

function serve(handler?: (call: Call) => { status?: number; body: unknown } | undefined) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const call = {
          method: init?.method ?? "GET",
          url,
          body: init?.body ? JSON.parse(String(init.body)) : undefined,
        };
        calls.push(call);
        const answer = handler?.(call);
        if (answer) return answer;
        if (url.includes("/positions")) return { body: { results: POSITIONS } };
        if (call.method === "PATCH")
          return {
            body: {
              ...DEPARTMENTS[3],
              previous_parent: null,
              parent: (call.body as { parent: string | null }).parent,
            },
          };
        return { body: { results: DEPARTMENTS } };
      }),
    ),
  );
  return calls;
}

const OPS = DEPARTMENTS[0]!;
const WHS = DEPARTMENTS[1]!;
const NORTH = DEPARTMENTS[2]!;
const FIN = DEPARTMENTS[3]!;

it("orders the tree and knows each subtree", () => {
  expect(treeOrder(DEPARTMENTS).map((d) => [d.code, d.depth])).toEqual([
    ["FIN", 0],
    ["OPS", 0],
    ["WHS", 1],
    ["WHS-N", 2],
  ]);
  expect([...subtree(DEPARTMENTS, WHS.id)].sort()).toEqual([NORTH.id, WHS.id].sort());
});

it("moves by drag and drop and Undo moves it back", async () => {
  const calls = serve();
  renderWithIntl(<DepartmentTree org={ORG} />);
  const tree = await screen.findByRole("tree", { name: "Departments" });
  const items = within(tree).getAllByRole("treeitem");
  expect(items.map((i) => i.getAttribute("aria-level"))).toEqual(["1", "1", "2", "3"]);
  await expectNoAxeViolations();
  const handle = within(tree).getByRole("button", { name: "Move Finance" });
  const target = items.find((i) => i.dataset.department === "OPS")!;
  fireEvent.dragStart(handle);
  fireEvent.dragOver(target);
  fireEvent.drop(target);
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ parent: OPS.id }),
  );
  expect(await screen.findByText("Finance moved under Operations.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Undo" })); // Radix toast: no pointer capture in jsdom
  await waitFor(() =>
    expect(calls.filter((c) => c.method === "PATCH").at(-1)?.body).toEqual({ parent: null }),
  );
});

it("offers only valid parents in Move to… (never itself or a sub-department)", async () => {
  const calls = serve();
  renderWithIntl(<DepartmentTree org={ORG} />);
  const select = await screen.findByLabelText("Move Warehouse to…");
  const options = within(select)
    .getAllByRole("option")
    .map((o) => o.textContent);
  expect(options).toEqual(["Move to…", "Top level", "FIN · Finance"]);
  await userEvent.selectOptions(select, "");
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.url).toContain(`/departments/${WHS.id}`),
  );
});

it("explains a refused archive and offers Undo after an archive", async () => {
  let refuse = true;
  const calls = serve((call) =>
    call.method === "DELETE"
      ? refuse
        ? {
            status: 409,
            body: {
              code: "people.department.assigned",
              detail: "People are assigned to Warehouse: reassign them first.",
            },
          }
        : { status: 204, body: null }
      : undefined,
  );
  renderWithIntl(<DepartmentTree org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: /^WHS Warehouse/ }));
  expect(screen.getByLabelText("Code")).toHaveValue("WHS");
  expect(await screen.findByText("Warehouse lead")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Archive department" }));
  expect(
    await screen.findByText("Not done: People are assigned to Warehouse: reassign them first."),
  ).toBeInTheDocument();
  refuse = false;
  await userEvent.click(screen.getByRole("button", { name: "Archive department" }));
  expect(await screen.findByText("Warehouse archived.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Undo" })); // Radix toast: no pointer capture in jsdom
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/restore"))).toBe(true));
});

it("saves edits and adds a position", async () => {
  const calls = serve((call) =>
    call.method === "POST" && call.url.endsWith("/positions")
      ? { status: 201, body: POSITIONS[0] }
      : undefined,
  );
  renderWithIntl(<DepartmentTree org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: /^FIN Finance/ }));
  const name = screen.getByLabelText("Name");
  await userEvent.clear(name);
  await userEvent.type(name, "Finance & Admin");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({
      name: "Finance & Admin",
      code: "FIN",
    }),
  );
  await userEvent.type(screen.getByLabelText("Title"), "Controller");
  await userEvent.click(screen.getByRole("button", { name: "Add position" }));
  await waitFor(() =>
    expect(calls.find((c) => c.url.endsWith("/positions") && c.method === "POST")?.body).toEqual({
      title: "Controller",
      department: FIN.id,
      fte: "1.00",
      pay_grade_min: null,
      pay_grade_max: null,
    }),
  );
});
