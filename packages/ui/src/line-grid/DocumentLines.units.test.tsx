import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { chartAccounts, sampleTaxCodes } from "../pickers/fixtures";
import { ToastProvider } from "../primitives/Toast";
import { sampleUnits } from "../units/fixtures";
import { DocumentLines, newDocumentLine, type DocumentGridLine } from "./DocumentLines";
import { documentLabels } from "./fixtures";

/** H-02-T13: the unit picker next to the quantity, and "2 box" typed in the quantity. */
function Editor() {
  const [lines, setLines] = useState<DocumentGridLine[]>([
    { ...newDocumentLine(), id: "l1", item: "i1", unit: "u-ea" },
  ]);
  const unit = lines[0]?.unit;
  const qty = Number(lines[0]?.quantity ?? 0);
  const factor = unit === "u-box" ? 12 : 1;
  return (
    <ToastProvider labels={{ region: "Notifications", close: "Close" }}>
      <DocumentLines
        lines={lines}
        onChange={setLines}
        side="purchase"
        date="2026-07-15"
        accounts={chartAccounts}
        taxCodes={sampleTaxCodes}
        labels={{
          ...documentLabels,
          unit: "Unit",
          baseQty: "Base qty",
          noConversion: "no conversion",
          unknownUnit: (u) => `Numo9 doesn't know the unit “${u}”.`,
        }}
        locale="en-CA"
        defaultHiddenColumns={["discount"]}
        units={sampleUnits.filter((u) => u.dimension === "count")}
        lineUnits={{
          l1: {
            notes: { "u-ea": "base unit", "u-box": "1 box = 12 ea" },
            unavailable: ["u-case", "u-dz", "u-pk", "u-pr"],
            baseQty: Number.isFinite(qty) ? `${qty * factor} ea` : "",
          },
        }}
      />
      <output data-testid="line">{`${lines[0]?.quantity}|${lines[0]?.unit}`}</output>
    </ToastProvider>
  );
}

describe("DocumentLines units (H-02-T13)", () => {
  it("typing 2 box sets the unit and the quantity", async () => {
    render(<Editor />);
    const qty = screen.getByRole("textbox", { name: /Qty/ });
    await userEvent.clear(qty);
    await userEvent.type(qty, "2 box");
    fireEvent.blur(qty);
    expect(screen.getByTestId("line")).toHaveTextContent("2|u-box");
    expect(screen.getByText("24 ea")).toBeInTheDocument();
    const picker = screen.getByRole("combobox", { name: /Unit/ });
    expect((picker as HTMLSelectElement).value).toBe("u-box");
  });

  it("2bx works too, and a bare number keeps the unit", async () => {
    render(<Editor />);
    const qty = screen.getByRole("textbox", { name: /Qty/ });
    await userEvent.clear(qty);
    await userEvent.type(qty, "3bx");
    fireEvent.blur(qty);
    expect(screen.getByTestId("line")).toHaveTextContent("3|u-box");
    await userEvent.clear(qty);
    await userEvent.type(qty, "24");
    fireEvent.blur(qty);
    expect(screen.getByTestId("line")).toHaveTextContent("24|u-box");
  });

  it("an unknown unit stays in the cell and is flagged", async () => {
    render(<Editor />);
    const qty = screen.getByRole("textbox", { name: /Qty/ });
    await userEvent.clear(qty);
    await userEvent.type(qty, "2 crate");
    fireEvent.blur(qty);
    expect(screen.getByTestId("line")).toHaveTextContent("2 crate|u-ea");
    expect(qty).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Numo9 doesn't know the unit “crate”.")).toBeInTheDocument();
  });

  it("the picker shows conversions and disables units without a path", async () => {
    render(<Editor />);
    const picker = screen.getByRole("combobox", { name: /Unit/ });
    expect(within(picker).getByRole("option", { name: "box — 1 box = 12 ea" })).toBeEnabled();
    expect(within(picker).getByRole("option", { name: "case — no conversion" })).toBeDisabled();
    await userEvent.selectOptions(picker, "u-box");
    expect(screen.getByTestId("line")).toHaveTextContent("1|u-box");
    expect(screen.getByText("12 ea")).toBeInTheDocument();
  });
});
