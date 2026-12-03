import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { FormulaBar, type CommitMove } from "./FormulaBar";

function Harness({ onCommit }: { onCommit: (text: string, move: CommitMove) => void }) {
  const [text, setText] = useState("");
  const [editing, setEditing] = useState(false);
  return (
    <FormulaBar
      address="D7"
      value={text}
      editing={editing}
      onStart={() => setEditing(true)}
      onChange={setText}
      onCommit={(move) => {
        onCommit(text, move);
        setEditing(false);
      }}
      onCancel={() => setEditing(false)}
    />
  );
}

/** L-01-T07 — formula bar with function autocomplete and argument hints. */
describe("FormulaBar (L-01-T07)", () => {
  it('typing "=SU" suggests SUM and SUMIF; Enter inserts the chosen one', async () => {
    const user = userEvent.setup();
    const onCommit = vi.fn();
    const { container } = renderWithIntl(<Harness onCommit={onCommit} />);
    const bar = screen.getByRole("combobox", { name: "Formula" });
    await user.click(bar);
    await user.keyboard("=SU");
    const list = screen.getByRole("listbox", { name: "Functions" });
    const options = screen.getAllByRole("option");
    expect(options.map((o) => o.textContent)).toEqual([
      "SUMAdds numbers and ranges",
      "SUMIFAdds the cells that match a condition",
    ]);
    expect(list).toBeVisible();
    expect(bar).toHaveAttribute("aria-expanded", "true");
    await expectNoAxeViolations(container);
    await user.keyboard("{ArrowDown}");
    expect(options[1]).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{Enter}");
    expect(bar).toHaveValue("=SUMIF(");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    // argument hint: SUMIF(range, criteria, [sum_range]) with the current argument marked
    const hint = () => container.querySelector("[data-argument-hint]")!;
    expect(hint().textContent).toContain("SUMIF(range, criteria, [sum_range])");
    expect(hint().querySelector("mark")?.textContent).toBe("range");
    expect(hint().textContent).toContain("range — the cells the condition is tested on");
    await user.keyboard('A1:A9,"Rent"');
    expect(hint().querySelector("mark")?.textContent).toBe("criteria");
    await user.keyboard(",B1:B9)");
    expect(container.querySelector("[data-argument-hint]")).toBeNull();
    await user.keyboard("{Enter}");
    expect(onCommit).toHaveBeenCalledWith('=SUMIF(A1:A9,"Rent",B1:B9)', "down");
  });

  it("Esc closes the list, a second Esc cancels; Tab inserts; repeating arguments stay marked", async () => {
    const user = userEvent.setup();
    const onCommit = vi.fn();
    const { container } = renderWithIntl(<Harness onCommit={onCommit} />);
    const bar = screen.getByRole("combobox", { name: "Formula" });
    await user.click(bar);
    await user.keyboard("=ro");
    expect(screen.getAllByRole("option")).toHaveLength(1);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await user.keyboard("{Backspace}o{Tab}");
    expect(bar).toHaveValue("=ROUND(");
    await user.keyboard("A1,");
    expect(container.querySelector("[data-argument-hint] mark")?.textContent).toBe("digits");
    await user.clear(bar);
    await user.keyboard("=SUM(1,2,3,");
    expect(container.querySelector("[data-argument-hint] mark")?.textContent).toBe("number");
    await user.keyboard("{Escape}");
    expect(onCommit).not.toHaveBeenCalled();
  });

  it("shows the active cell and its content when not editing", () => {
    renderWithIntl(
      <FormulaBar
        address="B2:D5"
        value="=SUM(B1:B9)"
        editing={false}
        onStart={() => undefined}
        onChange={() => undefined}
        onCommit={() => undefined}
        onCancel={() => undefined}
      />,
    );
    expect(screen.getByRole("status", { name: "Cell" })).toHaveTextContent("B2:D5");
    expect(screen.getByRole("combobox", { name: "Formula" })).toHaveValue("=SUM(B1:B9)");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
});
