import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { draftRun, grid, gridLine, importedGrid, RUN_ID } from "./fixtures";
import { HoursStep } from "./HoursStep";
import { runUrl, type PayRunSummary } from "./runApi";

/**
 * N-02-T16 — wizard step 2: the virtualised hours & earnings grid (only rows in view rendered,
 * row count announced), keyboard (arrows, Enter / Esc, Ctrl+Z, Ctrl+Enter, ?), changed cells
 * (dashed + "changed"), approved timesheet hours imported (gap-51), one-off items, the stale
 * banner and the pro-rating arithmetic.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        return handler(url, method, body);
      }),
    ),
  );
  return calls;
}

const BASE = runUrl("org-1", RUN_ID);

function renderStep(
  run: PayRunSummary = draftRun(),
  extra: Partial<Parameters<typeof HoursStep>[0]> = {},
) {
  const onChange = vi.fn();
  const onNext = vi.fn();
  const view = renderWithIntl(
    <HoursStep
      org="org-1"
      run={run}
      onChange={onChange}
      onBack={vi.fn()}
      onNext={onNext}
      {...extra}
    />,
  );
  return { ...view, onChange, onNext };
}

it("approved timesheet hours are imported onto the draft run (gap-51)", async () => {
  const calls = serve((url, method) => {
    if (url === `${BASE}/import-timesheets` && method === "POST") return { body: importedGrid() };
    if (url === `${BASE}/lines`) return { body: grid() };
    return { body: draftRun() };
  });
  const user = userEvent.setup();
  const { container, onChange } = renderStep();
  const table = await screen.findByRole("grid", { name: "Hours and earnings of 3 employees" });
  const liam = within(table).getByRole("row", { name: /Liam Roy/ });
  expect(within(liam).getByText("80.00")).toBeInTheDocument();
  expect(within(liam).queryByText("changed")).not.toBeInTheDocument();
  await expectNoAxeViolations(container);
  await user.click(screen.getByRole("button", { name: "Import approved timesheets" }));
  const updated = await within(table).findByText("76.50");
  const cell = updated.closest("[role=gridcell]") as HTMLElement;
  expect(cell).toHaveAttribute("data-changed");
  expect(within(cell).getByText("changed")).toBeInTheDocument();
  const report = container.querySelector("[data-import-report]") as HTMLElement;
  expect(report).toHaveTextContent("Liam Roy: 76.50 approved hours");
  expect(report).toHaveTextContent("Maya Chen: 4.00 hours recorded (salaried, pay unchanged)");
  expect(screen.getByText("Approved hours imported for 1 employee.")).toBeInTheDocument();
  expect(calls.some((c) => c.url === `${BASE}/import-timesheets` && c.method === "POST")).toBe(
    true,
  );
  expect(onChange).toHaveBeenCalled(); // the rail follows
});

it("keyboard: arrows, Enter edits hours, Esc cancels, Ctrl+Z undoes, save sends set_hours", async () => {
  const calls = serve((url, method) => {
    if (url === `${BASE}/lines` && method === "PATCH") return { body: grid() };
    if (url === `${BASE}/lines`) return { body: grid() };
    return { body: draftRun() };
  });
  const user = userEvent.setup();
  renderStep();
  const table = await screen.findByRole("grid");
  const first = within(table).getAllByRole("gridcell")[0]!;
  first.focus();
  // Liam is row 2 (Chen, Roy, Silva): down once, right five times → his hours.
  await user.keyboard("{ArrowDown}");
  for (let i = 0; i < 5; i += 1) await user.keyboard("{ArrowRight}");
  await waitFor(() => expect(document.activeElement).toHaveTextContent("80.00"));
  await user.keyboard("{Enter}");
  const editor = screen.getByRole("textbox", { name: "Hours for Liam Roy" });
  await user.clear(editor);
  await user.type(editor, "72{Escape}");
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  expect(within(table).getByText("80.00")).toBeInTheDocument();
  await waitFor(() => expect(document.activeElement).toHaveTextContent("80.00"));
  await user.keyboard("{Enter}");
  const again = screen.getByRole("textbox", { name: "Hours for Liam Roy" });
  await user.clear(again);
  await user.type(again, "72.5{Enter}");
  const changed = within(table).getByText("72.50").closest("[role=gridcell]") as HTMLElement;
  expect(within(changed).getByText("changed")).toBeInTheDocument();
  expect(changed.className).toContain("border-dashed");
  expect(screen.getByText("1 change not saved")).toBeInTheDocument();
  await waitFor(() => expect(document.activeElement).toBe(changed));
  await user.keyboard("{Control>}z{/Control}");
  expect(within(table).queryByText("72.50")).not.toBeInTheDocument();
  expect(screen.queryByText("1 change not saved")).not.toBeInTheDocument();
  // Edit again and save.
  changed.focus();
  await user.keyboard("{Enter}");
  const third = screen.getByRole("textbox", { name: "Hours for Liam Roy" });
  await user.clear(third);
  await user.type(third, "70{Enter}");
  await user.click(screen.getByRole("button", { name: "Save changes" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  const patch = calls.find((c) => c.method === "PATCH");
  expect(patch?.body).toEqual({
    changes: [{ op: "set_hours", line: gridLine().id, hours: "70.00" }],
  });
  within(table).getAllByRole("gridcell")[0]!.focus();
  await user.keyboard("?");
  expect(screen.getByText(/Arrows move between cells/)).toBeInTheDocument();
});

it("Ctrl+Enter saves and recalculates; the stale banner is inline", async () => {
  const calls = serve((url, method) => {
    if (url === `${BASE}/calculate` && method === "POST")
      return { body: draftRun({ status: "calculated", status_label: "Calculated", stale: false }) };
    if (url === `${BASE}/lines`) return { body: grid() };
    return { body: draftRun() };
  });
  const { onChange } = renderStep(
    draftRun({ status: "calculated", status_label: "Calculated", stale: true }),
  );
  const banner = await screen.findByText(/This run changed after it was calculated/);
  expect(banner.closest("[data-stale-banner]")).not.toBeNull();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  const table = screen.getByRole("grid");
  fireEvent.keyDown(table, { key: "Enter", ctrlKey: true });
  await waitFor(() => expect(calls.some((c) => c.url === `${BASE}/calculate`)).toBe(true));
  await waitFor(() =>
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ status: "calculated" })),
  );
});

it("is virtualised: 500 employees render only the rows in view", async () => {
  const many = Array.from({ length: 500 }, (_, n) =>
    gridLine({
      id: `line-${n}`,
      worker: {
        id: `w-${n}`,
        name: `Person ${String(n).padStart(3, "0")}`,
        employee_number: `E-${n}`,
      },
    }),
  );
  serve((url) =>
    url === `${BASE}/lines` ? { body: grid({ lines: many }) } : { body: draftRun() },
  );
  renderStep();
  const table = await screen.findByRole("grid", { name: "Hours and earnings of 500 employees" });
  expect(table).toHaveAttribute("aria-rowcount", "502");
  const rows = within(table).getAllByRole("row");
  expect(rows.length).toBeLessThan(40);
  expect(within(table).getByText("Person 000")).toBeInTheDocument();
  expect(within(table).queryByText("Person 400")).not.toBeInTheDocument();
  const viewport = table.querySelector("[style*='overflow-y']") as HTMLElement;
  await act(async () => {
    viewport.scrollTop = 400 * 44;
    fireEvent.scroll(viewport);
  });
  expect(within(table).getByText("Person 400")).toBeInTheDocument();
  expect(within(table).queryByText("Person 000")).not.toBeInTheDocument();
});

it("one-off item, pro-rating arithmetic, and the focused worker from a fix link", async () => {
  const calls = serve((url) => {
    if (url === `${BASE}/lines`) return { body: grid() };
    return { body: draftRun() };
  });
  const user = userEvent.setup();
  renderStep(draftRun(), { focusWorker: "w-ana" });
  await screen.findByRole("grid");
  expect(
    screen.getByText("Ana Silva: $2,346.15 for a full period × 9 of 14 days employed = $1,508.24"),
  ).toBeInTheDocument();
  await waitFor(() =>
    expect(
      within(screen.getByRole("row", { name: /Ana Silva/ })).getAllByRole("gridcell")[0],
    ).toHaveAttribute("tabindex", "0"),
  );
  await user.click(screen.getByRole("button", { name: "Add one-off item" }));
  const form = screen.getByRole("form", { name: "Add one-off item" });
  await user.selectOptions(within(form).getByLabelText("Employee"), gridLine().id);
  await user.type(within(form).getByLabelText("Description"), "Spot bonus");
  await user.type(within(form).getByLabelText("Amount"), "250");
  await user.click(within(form).getByRole("button", { name: "Add item" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
    changes: [
      {
        op: "add_item",
        line: gridLine().id,
        kind: "earning",
        code: "one_off",
        amount: "250.00",
        description: "Spot bonus",
      },
    ],
  });
});
