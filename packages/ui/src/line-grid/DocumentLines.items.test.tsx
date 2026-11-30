import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { chartAccounts, sampleTaxCodes } from "../pickers/fixtures";
import type { PickerItem } from "../pickers/ItemPicker";
import { ToastProvider } from "../primitives/Toast";
import { DocumentLines, newDocumentLine, type DocumentGridLine } from "./DocumentLines";
import { documentLabels } from "./fixtures";

const ITEMS: PickerItem[] = [
  { id: "i1", code: "CH-100", name: "Oak chair", type: "tracked", barcode: "0012345678905" },
  { id: "i2", code: "SV-1", name: "Design consultation", type: "service" },
];

function Editor({ onPick }: { onPick: (line: string, item: PickerItem | null) => void }) {
  const [lines, setLines] = useState<DocumentGridLine[]>([{ ...newDocumentLine(), id: "l1" }]);
  return (
    <ToastProvider labels={{ region: "Notifications", close: "Close" }}>
      <DocumentLines
        lines={lines}
        onChange={setLines}
        side="sales"
        date="2026-07-15"
        accounts={chartAccounts}
        taxCodes={sampleTaxCodes}
        labels={{
          ...documentLabels,
          noItems: "No matching items",
          itemTypes: { tracked: "Tracked", untracked: "Goods", service: "Service" },
        }}
        locale="en-CA"
        defaultHiddenColumns={["discount"]}
        items={ITEMS}
        onItemPick={onPick}
        itemHints={lines[0]?.item === "i1" ? { l1: "Stock moves on approval" } : {}}
      />
      <output data-testid="item">{lines[0]?.item}</output>
    </ToastProvider>
  );
}

describe("DocumentLines item picker (H-01-T20)", () => {
  it("picks an item by its barcode and tells the document", async () => {
    const onPick = vi.fn();
    render(<Editor onPick={onPick} />);
    const picker = screen.getByRole("combobox", { name: /Item/ });
    await userEvent.type(picker, "0012345678905");
    await userEvent.click(await screen.findByRole("option", { name: /CH-100 Oak chair/ }));
    expect(screen.getByTestId("item")).toHaveTextContent("i1");
    expect(onPick).toHaveBeenCalledWith("l1", expect.objectContaining({ id: "i1" }));
    expect(screen.getByText("Stock moves on approval")).toBeInTheDocument();
  });

  it("a service shows no stock hint", async () => {
    const onPick = vi.fn();
    render(<Editor onPick={onPick} />);
    await userEvent.type(screen.getByRole("combobox", { name: /Item/ }), "consult");
    await userEvent.click(await screen.findByRole("option", { name: /SV-1/ }));
    expect(onPick).toHaveBeenCalledWith("l1", expect.objectContaining({ type: "service" }));
    expect(screen.queryByText("Stock moves on approval")).not.toBeInTheDocument();
  });
});
