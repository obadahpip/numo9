import type { Meta, StoryObj } from "@storybook/react";
import { useState } from "react";

import { catalogueLabels, sampleCatalogue, sampleUnits } from "./fixtures";
import { parseQuantity } from "./quantity";
import { UnitCatalogue } from "./UnitCatalogue";
import { UnitPicker } from "./UnitPicker";

/**
 * Units of measure (H-02-T11, T13): the unit catalogue grouped by dimension with in-use badges,
 * and the grid's unit picker with conversions and units without a path disabled.
 */
const meta: Meta = { title: "Inventory/Units" };
export default meta;
type Story = StoryObj;

export const CatalogueStory: Story = {
  name: "Unit catalogue",
  render: () => (
    <UnitCatalogue
      units={sampleCatalogue}
      labels={catalogueLabels}
      onEdit={() => undefined}
      onDelete={() => undefined}
    />
  ),
};

export const CatalogueReadOnly: Story = {
  name: "Unit catalogue — read only",
  render: () => <UnitCatalogue units={sampleCatalogue} labels={catalogueLabels} readOnly />,
};

function PickerDemo() {
  const [unit, setUnit] = useState<string | null>("u-box");
  const [text, setText] = useState("2bx");
  const parsed = parseQuantity(text, sampleUnits);
  return (
    <div className="grid max-w-md gap-3">
      <label className="grid gap-1 text-sm font-medium">
        Quantity
        <input
          className="min-h-10 rounded-md border border-border px-2"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </label>
      <p className="text-sm" role="status">
        {parsed.ok
          ? `${parsed.quantity} ${parsed.unit?.code ?? "(line's unit)"}`
          : `Not understood: ${parsed.typed}`}
      </p>
      <label className="grid gap-1 text-sm font-medium">
        Unit
        <UnitPicker
          units={sampleUnits.filter((u) => u.dimension === "count")}
          value={unit}
          onChange={(id) => setUnit(id)}
          notes={{ "u-ea": "base unit", "u-box": "1 box = 100 ea" }}
          unavailable={new Set(["u-case", "u-dz", "u-pk", "u-pr"])}
          unavailableLabel="no conversion"
        />
      </label>
    </div>
  );
}

export const PickerStory: Story = {
  name: "Unit picker and quantity parsing",
  render: () => <PickerDemo />,
};
