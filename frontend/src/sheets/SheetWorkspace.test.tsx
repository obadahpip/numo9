import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { COPY_WORKBOOK_ID, FakeSheetsServer, LEAD_TAB, ORG, WORKBOOK_ID } from "./fixtures";
import { presetRange } from "./ledger";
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

/** L-01-T15 — grid ARIA roles and the screen-reader announcement of the active cell. */
describe("SheetWorkspace — accessibility (L-01-T15)", () => {
  const announced = (container: HTMLElement) =>
    container.querySelector("[data-cell-announcement]")?.textContent;

  it("announces the cell's address, value and formula, errors with their reason, and ranges", async () => {
    const server = new FakeSheetsServer({
      ...new FakeSheetsServer().tabs.get(LEAD_TAB)!.cells,
      E1: { f: "=E2" },
      E2: { f: "=E1" },
    });
    const { grid, user, container } = await open(server);
    expect(grid).toHaveAttribute("aria-rowcount");
    expect(within(grid).getAllByRole("row")[0]).toHaveAttribute("aria-rowindex", "1");
    expect(within(grid).getByRole("columnheader", { name: "D" })).toHaveAttribute(
      "aria-colindex",
      "5",
    );
    await waitFor(() => expect(announced(container)).toBe("A1, Account"));
    fireEvent.mouseDown(cellOf(grid, "D4"), { button: 0 });
    await waitFor(() => expect(announced(container)).toBe("D4, 59,950.00, formula =SUM(D2:D3)"));
    expect(grid.getAttribute("aria-activedescendant")).toBe(cellOf(grid, "D4").id);
    grid.focus();
    await user.keyboard("{ArrowRight}{ArrowUp}{ArrowUp}{ArrowUp}");
    await waitFor(() =>
      expect(announced(container)).toBe("E1, #CIRC, formula =E2. Circular reference: E1 → E2 → E1"),
    );
    await user.keyboard("{ArrowDown}{ArrowDown}{ArrowDown}{ArrowDown}");
    await waitFor(() => expect(announced(container)).toBe("E5, empty"));
    await user.keyboard("{Shift>}{ArrowLeft}{ArrowUp}{/Shift}");
    await waitFor(() => expect(announced(container)).toBe("D4:E5 selected, 4 cells"));
    await expectNoAxeViolations(container);
  });
});

/** L-01-T16 — the keyboard shortcuts sheet (Ctrl+/ or the toolbar button). */
describe("SheetWorkspace — keyboard shortcuts (L-01-T16)", () => {
  it("opens the shortcuts sheet with Ctrl+/ and from the toolbar", async () => {
    const { grid, user, container } = await open();
    grid.focus();
    await user.keyboard("{Control>}/{/Control}");
    const dialog = screen.getByRole("dialog", { name: "Keyboard shortcuts" });
    expect(within(dialog).getByRole("rowheader", { name: "Ctrl+Z / Ctrl+Y" })).toBeInTheDocument();
    expect(dialog).toHaveTextContent("Undo / redo (100 steps)");
    await expectNoAxeViolations(container.ownerDocument.body);
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Keyboard shortcuts" }));
    expect(screen.getByRole("dialog", { name: "Keyboard shortcuts" })).toBeInTheDocument();
  });
  it("inserts a ledger value from the dialog into the active cell and saves the formula (L-02-T07)", async () => {
    const { grid, user, server } = await open();
    fireEvent.mouseDown(cellOf(grid, "F2"), { button: 0 });
    await user.click(screen.getByRole("button", { name: "Insert ledger value" }));
    const dialog = await screen.findByRole("dialog", { name: "Insert ledger value in F2" });
    await user.click(
      within(dialog).getByRole("radio", { name: "Trial balance of a range of codes (TB)" }),
    );
    await user.type(within(dialog).getByRole("textbox", { name: "From code" }), "5000");
    await user.type(within(dialog).getByRole("textbox", { name: "To code" }), "5999");
    await user.click(within(dialog).getByRole("radio", { name: "Tax book" }));
    const { to } = presetRange("this_year", new Date())!;
    const formula = `=TB("5000:5999","${to}","tax")`;
    expect(within(dialog).getByText(formula)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Insert" }));
    await waitFor(() => expect(server.patches).toHaveLength(1), { timeout: 3000 });
    expect(server.patches[0]!.changes).toEqual([
      { cell: "F2", set: { f: formula, z: "currency" } },
    ]);
    expect(cellOf(grid, "F2")).toHaveAccessibleDescription(/Ledger value/);
  });
  it("drills from a GL cell to the Account transactions report (L-02-T08)", async () => {
    const server = new FakeSheetsServer();
    server.tabs.get(LEAD_TAB)!.cells.F2 = {
      f: '=GL("5000","2026-01-01","2026-12-31","tax")',
      v: 2400,
      z: "currency",
    };
    server.tabs.get(LEAD_TAB)!.cells.F3 = { f: "=F2*2" };
    const { grid } = await open(server);
    fireEvent.mouseDown(cellOf(grid, "F2"), { button: 0 });
    const link = await screen.findByRole("link", {
      name: "Open the transactions behind F2 (5000)",
    });
    expect(link).toHaveAttribute(
      "href",
      `/o/${ORG}/reports/account-transactions?account=5000&date_to=2026-12-31&date_from=2026-01-01&book=tax`,
    );
    expect(cellOf(grid, "F3")).toHaveTextContent("4800");
    fireEvent.mouseDown(cellOf(grid, "F3"), { button: 0 });
    expect(screen.queryByRole("link", { name: /Open the transactions/ })).toBeNull();
  });
  it("posting a journal marks ledger cells stale; Refresh all brings the new values (L-02-T09)", async () => {
    const server = new FakeSheetsServer();
    const formula = '=GL("5000","2026-01-01","2026-12-31")';
    server.tabs.get(LEAD_TAB)!.cells.F2 = { f: formula, v: 2400, z: "currency" };
    const { grid, user } = await open(server);
    expect(cellOf(grid, "F2")).toHaveTextContent("$2,400.00");
    window.dispatchEvent(new Event("focus"));
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByText(/The ledger changed/)).toBeNull();

    server.post({ [formula]: 2410 });
    window.dispatchEvent(new Event("focus"));
    expect(
      await screen.findByText(
        "The ledger changed since these values were computed: 1 ledger cell is out of date.",
      ),
    ).toBeInTheDocument();
    expect(cellOf(grid, "F2")).toHaveClass("italic");
    expect(cellOf(grid, "F2")).toHaveAccessibleDescription(/Out of date — Refresh all/);

    const banner = document.querySelector<HTMLElement>("[data-ledger-stale]")!;
    await user.click(within(banner).getByRole("button", { name: "Refresh all" }));
    await waitFor(() => expect(cellOf(grid, "F2")).toHaveTextContent("$2,410.00"));
    expect(server.refreshes).toBe(1);
    expect(screen.queryByText(/The ledger changed/)).toBeNull();
    expect(cellOf(grid, "F2")).not.toHaveClass("italic");
  });
  it("a sheet of a locked GL period is read-only with the unlock hint (L-03-T06)", async () => {
    const server = new FakeSheetsServer();
    server.workbook = {
      ...server.workbook,
      read_only: true,
      lock: {
        kind: "lock",
        date: "2026-12-31",
        message:
          "The General ledger lock date is 2026-12-31 (everyone): changes dated on or before it are refused.",
      },
    };
    const { grid, user } = await open(server);
    const banner = document.querySelector<HTMLElement>("[data-period-lock]")!;
    expect(banner).toHaveTextContent("Read-only: this sheet's period is locked.");
    expect(banner).toHaveTextContent("General ledger lock date is 2026-12-31");
    expect(within(banner).getByRole("link", { name: "Open lock dates" })).toHaveAttribute(
      "href",
      `/o/${ORG}/settings/lock-dates`,
    );
    expect(screen.getByText("Read-only")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Insert ledger value" })).toBeDisabled();
    fireEvent.mouseDown(cellOf(grid, "D2"), { button: 0 });
    grid.focus();
    await user.keyboard("999{Enter}");
    expect(cellOf(grid, "D2")).not.toHaveTextContent("999");
    expect(server.patches).toHaveLength(0);
  });
  it("signs off: Prepare, then self-review refused with the reason (L-03-T05 / T08)", async () => {
    const { user } = await open();
    const chips = screen.getByRole("group", { name: "Sign-off" });
    expect(chips).toHaveTextContent("Prepared — not yet");
    await user.click(within(chips).getByRole("button", { name: "Prepare" }));
    expect(
      await within(chips).findByText(/^Prepared by Dana Lee · 2026-12-05 11:02/),
    ).toBeInTheDocument();
    await user.click(within(chips).getByRole("button", { name: "Review" }));
    expect(await within(chips).findByRole("alert")).toHaveTextContent(
      "You prepared this sheet: someone else has to review it.",
    );
  });

  it("versions: a save point with its reason, then restore as a copy (L-03-T08)", async () => {
    const { user, server } = await open();
    await user.click(screen.getByRole("button", { name: "Versions" }));
    const panel = await screen.findByRole("complementary", { name: "Versions" });
    expect(await within(panel).findByText("v1 · Save point — Dana Lee")).toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Save point" }));
    const dialog = await screen.findByRole("dialog", { name: "New save point" });
    await user.type(within(dialog).getByRole("textbox"), "After adjusting entries");
    await user.click(within(dialog).getByRole("button", { name: "Save point" }));
    expect(await within(panel).findByText("v2 · Save point — Dana Lee")).toBeInTheDocument();
    expect(within(panel).getByText("After adjusting entries")).toBeInTheDocument();

    const first = panel.querySelector<HTMLElement>('[data-version="1"]')!;
    await user.click(within(first).getByRole("button", { name: "Restore as a copy" }));
    expect(
      await within(panel).findByText(/Restored as a new sheet: Lead schedule — Dec 2026 \(v1\)/),
    ).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "Open the copy" })).toHaveAttribute(
      "href",
      `/o/${ORG}/accounting/sheets/${COPY_WORKBOOK_ID}`,
    );
    expect(server.restored).toEqual(["c0ffee00-0000-4000-8000-000000000001"]);
  });
  it("offers the sheet as an Excel file (L-04-T05)", async () => {
    await open();
    const link = screen.getByRole("link", { name: "Export to Excel" });
    expect(link).toHaveAttribute("href", `/api/v1/o/${ORG}/sheets/${WORKBOOK_ID}/export`);
    expect(link).toHaveAttribute("download");
  });
});
