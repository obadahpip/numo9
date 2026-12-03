import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { FakeSheetsServer, LEAD_TAB, ORG, WORKBOOK_ID } from "./fixtures";
import { SheetWorkspace } from "./SheetWorkspace";

function serve(server: FakeSheetsServer) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/csrf")) {
        return new Response(JSON.stringify({ csrfToken: "t" }), { status: 200 });
      }
      const answer = server.handle(
        init?.method ?? "GET",
        url,
        init?.body ? JSON.parse(String(init.body)) : undefined,
      );
      return new Response(JSON.stringify(answer.body), {
        status: answer.status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}

const cellOf = (grid: HTMLElement, where: string) => {
  const [, letters, row] = /^([A-Z]+)(\d+)$/.exec(where)!;
  const col = letters!.charCodeAt(0) - 65;
  return within(grid)
    .getAllByRole("gridcell")
    .find((c) => c.dataset.cell === `${Number(row) - 1}:${col}`)!;
};

async function open(server = new FakeSheetsServer()) {
  serve(server);
  const user = userEvent.setup();
  const view = renderWithIntl(<SheetWorkspace org={ORG} id={WORKBOOK_ID} />);
  const grid = await screen.findByRole("grid", { name: "Lead schedule" });
  return { user, grid, server, ...view };
}

/** L-01 workspace — formulas, formats, autosave, conflicts, undo, paste (T09 … T11). */
describe("SheetWorkspace", () => {
  it("shows values computed across tabs in the locale's formats; the status bar sums the selection", async () => {
    const { grid, user, container } = await open();
    expect(cellOf(grid, "D4")).toHaveTextContent("59,950.00");
    expect(cellOf(grid, "D5")).toHaveTextContent("7793.5");
    expect(cellOf(grid, "C3")).toHaveAccessibleDescription("Agrees to the Dec 2025 audited FS");
    fireEvent.mouseDown(cellOf(grid, "D2"), { button: 0 });
    fireEvent.mouseDown(cellOf(grid, "D3"), { button: 0, shiftKey: true });
    expect(screen.getByRole("status", { name: "Selection summary" })).toHaveTextContent(
      "Sum 59,950.00 · Average 29,975.00 · Count 2",
    );
    expect(screen.getByRole("status", { name: "Cell" })).toHaveTextContent("D2:D3");
    await user.click(screen.getByRole("tab", { name: "Rates" }));
    expect(await screen.findByRole("grid", { name: "Rates" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("autosaves a typed value as a debounced patch; formulas follow; undo restores the formula", async () => {
    const { grid, user, server } = await open();
    fireEvent.mouseDown(cellOf(grid, "D2"), { button: 0 });
    grid.focus();
    await user.keyboard("25000{Enter}");
    expect(cellOf(grid, "D2")).toHaveTextContent("25,000.00");
    expect(cellOf(grid, "D4")).toHaveTextContent("63,900.00");
    await waitFor(() => expect(server.patches).toHaveLength(1), { timeout: 3000 });
    expect(server.patches[0]).toEqual({
      tab: LEAD_TAB,
      base: 3,
      changes: [{ cell: "D2", set: { v: 25000, z: "number" } }],
    });
    await screen.findByText(/^Saved · /);
    fireEvent.mouseDown(cellOf(grid, "D4"), { button: 0 });
    grid.focus();
    await user.keyboard("1{Enter}");
    expect(cellOf(grid, "D4")).toHaveTextContent("1.00");
    await user.keyboard("{Control>}z{/Control}");
    expect(cellOf(grid, "D4")).toHaveTextContent("63,900.00");
    expect(screen.getByRole("combobox", { name: "Formula" })).toHaveValue("=SUM(D2:D3)");
  });

  it("a cell someone else saved first is outlined; Keep mine re-sends it with force", async () => {
    const server = new FakeSheetsServer();
    const { grid, user } = await open(server);
    server.saveAs(LEAD_TAB, "C2", 18500, "Ana Nguyen");
    server.saveAs(LEAD_TAB, "A9", "Note from Ana", "Ana Nguyen");
    fireEvent.mouseDown(cellOf(grid, "C2"), { button: 0 });
    grid.focus();
    await user.keyboard("19000{Enter}");
    expect(
      await screen.findByText("1 conflict — review the outlined cells", {}, { timeout: 3000 }),
    ).toBeInTheDocument();
    expect(cellOf(grid, "A9")).toHaveTextContent("Note from Ana"); // merged
    expect(cellOf(grid, "C2")).toHaveAccessibleDescription(
      "Conflict: Ana Nguyen saved this cell first",
    );
    fireEvent.mouseDown(cellOf(grid, "C2"), { button: 0 });
    const panel = screen.getByRole("region", { name: "Ana Nguyen changed C2 first" });
    expect(panel).toHaveTextContent("Theirs: 18500");
    expect(panel).toHaveTextContent("Yours (not saved): 19000");
    await user.click(within(panel).getByRole("button", { name: "Keep mine" }));
    await waitFor(
      () =>
        expect(server.patches.at(-1)?.changes).toEqual([{ cell: "C2", set: 19000, force: true }]),
      { timeout: 3000 },
    );
    expect(server.tabs.get(LEAD_TAB)!.cells.C2).toBe(19000);
  });

  it("pastes TSV from Excel as one step and one patch", async () => {
    const { grid, server } = await open();
    fireEvent.mouseDown(cellOf(grid, "F1"), { button: 0 });
    grid.focus();
    fireEvent.paste(grid, {
      clipboardData: {
        getData: (type: string) => (type === "text/plain" ? "1,000.50\t=F1*2\nRent\t12%" : ""),
      },
    });
    expect(cellOf(grid, "F1")).toHaveTextContent("1000.5");
    expect(cellOf(grid, "G1")).toHaveTextContent("2001");
    expect(cellOf(grid, "G2")).toHaveTextContent("12%");
    expect(screen.getByRole("status", { name: "Cell" })).toHaveTextContent("F1:G2");
    await waitFor(() => expect(server.patches).toHaveLength(1), { timeout: 3000 });
    expect(server.patches[0]!.changes).toHaveLength(4);
  });
});

/** L-01-T12 — freeze panes, comments and tabs persist (saved on the server, back after a reload). */
describe("SheetWorkspace — tabs, freeze panes, comments (L-01-T12)", () => {
  it("freezes panes, comments a cell, adds a tab — all back after a reload", async () => {
    const server = new FakeSheetsServer();
    const { grid, user, unmount } = await open(server);
    await user.selectOptions(screen.getByRole("combobox", { name: "Freeze" }), "row");
    expect(await screen.findByText("1 row frozen")).toBeInTheDocument();
    fireEvent.mouseDown(cellOf(grid, "D2"), { button: 0 });
    grid.focus();
    await user.keyboard("{Shift>}{F2}{/Shift}");
    const dialog = screen.getByRole("dialog", { name: "Comment on D2" });
    await user.type(
      within(dialog).getByRole("textbox", { name: "Comment" }),
      "Ties to the bank rec",
    );
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(cellOf(grid, "D2")).toHaveAccessibleDescription("Ties to the bank rec");
    await user.click(screen.getByRole("button", { name: "Add tab" }));
    expect(await screen.findByRole("tab", { name: "Sheet3" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await waitFor(
      () =>
        expect(server.tabs.get(LEAD_TAB)!.cells.D2).toMatchObject({
          c: { text: "Ties to the bank rec" },
        }),
      { timeout: 3000 },
    );
    unmount();
    const again = await open(server);
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "Lead schedule",
      "Rates",
      "Sheet3",
    ]);
    expect(screen.getByText("1 row frozen")).toBeInTheDocument();
    expect(cellOf(again.grid, "D2")).toHaveAccessibleDescription("Ties to the bank rec");
  });
});
