import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { catalogueLabels, sampleCatalogue, sampleUnits } from "./fixtures";
import { UnitCatalogue } from "./UnitCatalogue";
import { UnitPicker } from "./UnitPicker";
import * as stories from "./Units.stories";

describe("unit catalogue (H-02-T11)", () => {
  it("groups units by dimension with in-use badges", () => {
    const onDelete = vi.fn();
    render(<UnitCatalogue units={sampleCatalogue} labels={catalogueLabels} onDelete={onDelete} />);
    expect(screen.getAllByRole("table")).toHaveLength(5);
    const count = screen.getByRole("region", { name: "Count" });
    const box = within(count).getByText("box").closest("tr") as HTMLElement;
    expect(within(box).getByText("18 items")).toBeTruthy();
    expect(within(box).getByLabelText("Used by 18 items and 41 document lines")).toBeTruthy();
    expect(within(count).getByText("Custom")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Delete box" }));
    expect(onDelete).toHaveBeenCalledWith(expect.objectContaining({ code: "box" }));
  });

  it("renders every story", () => {
    for (const story of [stories.CatalogueStory, stories.CatalogueReadOnly, stories.PickerStory]) {
      const { unmount } = render((story as { render: () => React.ReactElement }).render());
      unmount();
    }
  });
});

describe("unit picker (H-02-T13)", () => {
  it("lists conversions and disables units without a path", () => {
    const onChange = vi.fn();
    render(
      <UnitPicker
        aria-label="Unit, line 1"
        units={sampleUnits.slice(0, 3)}
        value="u-ea"
        onChange={onChange}
        notes={{ "u-box": "1 box = 12 ea" }}
        unavailable={new Set(["u-case"])}
        unavailableLabel="no conversion"
      />,
    );
    const picker = screen.getByRole("combobox", { name: "Unit, line 1" });
    expect(within(picker).getByRole("option", { name: "box — 1 box = 12 ea" })).toBeTruthy();
    const caseOption = within(picker).getByRole("option", { name: "case — no conversion" });
    expect((caseOption as HTMLOptionElement).disabled).toBe(true);
    fireEvent.change(picker, { target: { value: "u-box" } });
    expect(onChange).toHaveBeenCalledWith("u-box", expect.objectContaining({ code: "box" }));
  });
});
