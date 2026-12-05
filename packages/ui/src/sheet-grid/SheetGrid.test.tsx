import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../test/axe";
import { DemoSheet, sampleValues } from "./fixtures";
import { jump } from "./selection";

function setup(props: Parameters<typeof DemoSheet>[0] = {}) {
  const user = userEvent.setup();
  render(<DemoSheet {...props} />);
  const grid = screen.getByRole("grid", { name: "Lead schedule" });
  const active = () => screen.getByTestId("active").textContent;
  return { user, grid, active };
}

describe("SheetGrid (L-01-T06)", () => {
  it("is virtualised: 200 × 50 renders only the visible rows and columns", () => {
    const { grid } = setup();
    expect(grid).toHaveAttribute("aria-rowcount", "201");
    expect(grid).toHaveAttribute("aria-colcount", "51");
    const rows = within(grid).getAllByRole("row");
    expect(rows.length).toBeLessThan(40);
    const cells = within(grid).getAllByRole("gridcell");
    expect(cells.length).toBeLessThan(800);
    expect(within(grid).getByRole("columnheader", { name: "A" })).toHaveAttribute(
      "aria-colindex",
      "2",
    );
    expect(within(grid).getByRole("rowheader", { name: "1" })).toBeInTheDocument();
  });

  it("moves with arrows, Tab, Enter, Home and Ctrl+Home; Shift+arrows extend", async () => {
    const { user, grid, active } = setup();
    grid.focus();
    await user.keyboard("{ArrowRight}{ArrowRight}{ArrowDown}");
    expect(active()).toBe("C2");
    await user.keyboard("{Tab}");
    expect(active()).toBe("D2");
    await user.keyboard("{Shift>}{Tab}{/Shift}{Enter}");
    expect(active()).toBe("C3");
    await user.keyboard("{Shift>}{Enter}{/Shift}{Home}");
    expect(active()).toBe("A2");
    await user.keyboard("{Shift>}{ArrowDown}{ArrowDown}{ArrowRight}{/Shift}");
    expect(active()).toBe("A2");
    const selected = within(grid)
      .getAllByRole("gridcell")
      .filter((c) => c.getAttribute("aria-selected") === "true");
    expect(selected).toHaveLength(6);
    await user.keyboard("{Control>}{Home}{/Control}");
    expect(active()).toBe("A1");
    expect(grid.getAttribute("aria-activedescendant")).toBe(
      within(grid).getByText("Account 1000").id,
    );
  });

  it("Ctrl+arrows jump to the edge of the data", () => {
    const values = new Map([
      ["0:0", "a"],
      ["1:0", "b"],
      ["2:0", "c"],
      ["6:0", "d"],
    ]);
    const filled = (r: number, c: number) => values.has(`${r}:${c}`);
    expect(jump({ row: 0, col: 0 }, "down", filled, 20, 5)).toEqual({ row: 2, col: 0 });
    expect(jump({ row: 2, col: 0 }, "down", filled, 20, 5)).toEqual({ row: 6, col: 0 });
    expect(jump({ row: 6, col: 0 }, "down", filled, 20, 5)).toEqual({ row: 19, col: 0 });
    expect(jump({ row: 0, col: 0 }, "right", filled, 20, 5)).toEqual({ row: 0, col: 4 });
  });

  it("typing replaces the cell, Enter commits and moves down; F2 edits; Esc cancels", async () => {
    const { user, grid, active } = setup({ rows: 10, cols: 4 });
    grid.focus();
    await user.keyboard("{ArrowRight}42{Enter}");
    expect(within(grid).getByText("42")).toBeInTheDocument();
    expect(active()).toBe("B2");
    await user.keyboard("{ArrowUp}{F2}");
    const editor = screen.getByRole("textbox", { name: "Edit B1" });
    expect(editor).toHaveValue("42");
    await user.keyboard("0{Tab}");
    expect(within(grid).getByText("420")).toBeInTheDocument();
    expect(active()).toBe("C1");
    await user.keyboard("x{Escape}");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(grid).toHaveFocus();
  });

  it("an edit started by typing commits on an arrow key", async () => {
    const { user, grid, active } = setup({ rows: 10, cols: 4 });
    grid.focus();
    await user.keyboard("7{ArrowRight}");
    expect(active()).toBe("B1");
    expect(within(grid).getAllByText("7").length).toBeGreaterThan(0);
  });

  it("Delete clears the selection; undo / redo keys reach the caller", async () => {
    const undo = vi.fn();
    const redo = vi.fn();
    const { user, grid } = setup({ rows: 5, cols: 3, onUndo: undo, onRedo: redo });
    grid.focus();
    await user.keyboard("{Shift>}{ArrowDown}{/Shift}{Delete}");
    expect(within(grid).queryByText("Account 1000")).not.toBeInTheDocument();
    expect(within(grid).queryByText("Account 1001")).not.toBeInTheDocument();
    expect(within(grid).getByText("Account 1002")).toBeInTheDocument();
    await user.keyboard(
      "{Control>}z{/Control}{Control>}y{/Control}{Control>}{Shift>}z{/Shift}{/Control}",
    );
    expect(undo).toHaveBeenCalledTimes(1);
    expect(redo).toHaveBeenCalledTimes(2);
  });

  it("selects with the mouse: click, Shift+click, column and row headers", () => {
    const { grid, active } = setup({ rows: 10, cols: 5 });
    const b3 = within(grid)
      .getAllByRole("gridcell")
      .find((c) => c.dataset.cell === "2:1")!;
    fireEvent.mouseDown(b3, { button: 0 });
    expect(active()).toBe("B3");
    const d4 = within(grid)
      .getAllByRole("gridcell")
      .find((c) => c.dataset.cell === "3:3")!;
    fireEvent.mouseDown(d4, { button: 0, shiftKey: true });
    expect(
      within(grid)
        .getAllByRole("gridcell")
        .filter((c) => c.getAttribute("aria-selected") === "true"),
    ).toHaveLength(6);
    fireEvent.mouseDown(within(grid).getByRole("columnheader", { name: "C" }), { button: 0 });
    expect(active()).toBe("C1");
    fireEvent.mouseDown(within(grid).getByRole("rowheader", { name: "4" }), { button: 0 });
    expect(active()).toBe("A4");
  });

  it("copy and paste go through the caller", () => {
    const onCopy = vi.fn(() => ({ text: "1\t2", html: "<table></table>" }));
    const onPaste = vi.fn();
    const { grid } = setup({ rows: 5, cols: 3, onCopy, onPaste });
    const setData = vi.fn();
    fireEvent.copy(grid, { clipboardData: { setData } });
    expect(onCopy).toHaveBeenCalledWith({ top: 0, left: 0, bottom: 0, right: 0 }, false);
    expect(setData).toHaveBeenCalledWith("text/plain", "1\t2");
    fireEvent.paste(grid, {
      clipboardData: { getData: (type: string) => (type === "text/plain" ? "a\tb" : "") },
    });
    expect(onPaste).toHaveBeenCalledWith({ text: "a\tb", html: undefined }, { row: 0, col: 0 });
  });

  it("frozen rows and columns are always rendered; read-only refuses edits", async () => {
    const { user, grid } = setup({
      rows: 50,
      cols: 30,
      frozenRows: 2,
      frozenCols: 1,
      readOnly: true,
    });
    expect(grid).toHaveAttribute("aria-readonly", "true");
    expect(within(grid).getByText("Account 1000")).toBeInTheDocument();
    grid.focus();
    await user.keyboard("5{F2}{Delete}");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(within(grid).getByText("Account 1000")).toBeInTheDocument();
  });

  it("marks ledger values with a link marker and stale ones in muted italics (L-02)", () => {
    render(
      <DemoSheet
        rows={4}
        cols={3}
        getCell={(row, col) =>
          row === 0 && col === 1
            ? { text: "2,400.00", align: "end", linked: true, description: "Ledger value" }
            : row === 1 && col === 1
              ? { text: "315.40", align: "end", linked: true, stale: true }
              : null
        }
      />,
    );
    const fresh = screen.getByText("2,400.00");
    expect(fresh.querySelector("[data-linked]")).not.toBeNull();
    expect(fresh).not.toHaveClass("italic");
    expect(fresh).toHaveAccessibleDescription("Ledger value");
    const stale = screen.getByText("315.40");
    expect(stale).toHaveClass("italic", "text-fg-muted");
  });

  it("has no axe violations", async () => {
    const { container } = render(<DemoSheet rows={8} cols={4} values={sampleValues(8, 4)} />);
    await expectNoAxeViolations(container);
  });
});
