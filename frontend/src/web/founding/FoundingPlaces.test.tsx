import { screen } from "@testing-library/react";

import { renderWithIntl } from "@/test/intl";

import { FoundingPlaces, takenPath } from "./FoundingPlaces";

/** Z-03 — the founding offer drawn as its places. */
describe("takenPath", () => {
  it("covers whole rows, then the start of the next one", () => {
    expect(takenPath(0)).toBe("");
    expect(takenPath(3, 10)).toBe("M0 0H3V1H0Z");
    expect(takenPath(20, 10)).toBe("M0 0H10V2H0Z");
    expect(takenPath(23, 10)).toBe("M0 0H10V2H0ZM0 2H3V3H0Z");
  });
});

it("carries the count as a meter, in words", () => {
  renderWithIntl(
    <FoundingPlaces
      total={1000}
      taken={266}
      label="Founding places taken"
      text="734 of 1,000 places left"
      locale="en-CA"
    />,
  );
  const meter = screen.getByRole("meter", { name: "Founding places taken" });
  expect(meter).toHaveAttribute("aria-valuenow", "266");
  expect(meter).toHaveAttribute("aria-valuemax", "1000");
  expect(meter).toHaveAttribute("aria-valuetext", "734 of 1,000 places left");
});
