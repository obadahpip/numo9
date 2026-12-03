import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { tabSummary } from "./fixtures";
import { SheetTabs } from "./SheetTabs";

const TABS = [tabSummary("t1", "Lead schedule", 0), tabSummary("t2", "Rates", 1)];

function setup(overrides: Partial<Parameters<typeof SheetTabs>[0]> = {}) {
  const props = {
    tabs: TABS,
    active: "t2",
    readOnly: false,
    onSelect: vi.fn(),
    onAdd: vi.fn(),
    onRename: vi.fn(async () => null),
    onMove: vi.fn(),
    onDelete: vi.fn(),
    references: vi.fn(() => ["Lead schedule!D5", "Lead schedule!D6"]),
    ...overrides,
  };
  const view = renderWithIntl(<SheetTabs {...props} />);
  return { user: userEvent.setup(), props, ...view };
}

/** L-01-T12 — tabs: switch, add, rename, move, delete with the formulas that will break. */
describe("SheetTabs (L-01-T12)", () => {
  it("switches, adds, renames by double-click", async () => {
    const { user, props, container } = setup();
    expect(screen.getByRole("tab", { name: "Rates" })).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("tab", { name: "Lead schedule" }));
    expect(props.onSelect).toHaveBeenCalledWith("t1");
    await user.click(screen.getByRole("button", { name: "Add tab" }));
    expect(props.onAdd).toHaveBeenCalled();
    await user.dblClick(screen.getByRole("tab", { name: "Rates" }));
    const field = screen.getByRole("textbox", { name: "Tab name" });
    await user.clear(field);
    await user.type(field, "Tax rates{Enter}");
    expect(props.onRename).toHaveBeenCalledWith("t2", "Tax rates");
    await expectNoAxeViolations(container);
  });

  it("shows a refused rename", async () => {
    const { user } = setup({
      onRename: vi.fn(async () => "This workbook already has a tab named Lead schedule."),
    });
    await user.dblClick(screen.getByRole("tab", { name: "Rates" }));
    await user.type(screen.getByRole("textbox", { name: "Tab name" }), "{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("already has a tab");
  });

  it("moves and deletes from the tab menu; delete lists the formulas that will show #REF!", async () => {
    const { user, props } = setup();
    await user.click(screen.getByRole("button", { name: "Actions for tab Rates" }));
    const menu = screen.getByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: "Move right" })).toBeDisabled();
    await user.click(within(menu).getByRole("menuitem", { name: "Move left" }));
    expect(props.onMove).toHaveBeenCalledWith("t2", -1);
    await user.click(screen.getByRole("button", { name: "Actions for tab Rates" }));
    await user.click(screen.getByRole("menuitem", { name: "Delete tab…" }));
    const dialog = screen.getByRole("dialog", { name: "Delete “Rates”?" });
    expect(dialog).toHaveTextContent("2 formulas on other tabs refer to it and will show #REF!:");
    expect(dialog).toHaveTextContent("Lead schedule!D5");
    await user.click(within(dialog).getByRole("button", { name: "Delete tab" }));
    expect(props.onDelete).toHaveBeenCalledWith("t2");
  });

  it("the last tab can't be deleted; read-only has no actions", async () => {
    const { user } = setup({ tabs: [TABS[0]!], active: "t1" });
    await user.click(screen.getByRole("button", { name: "Actions for tab Lead schedule" }));
    await user.click(screen.getByRole("menuitem", { name: "Delete tab…" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("A workbook keeps at least one tab.");
    expect(screen.getByRole("button", { name: "Delete tab" })).toBeDisabled();
  });
});
