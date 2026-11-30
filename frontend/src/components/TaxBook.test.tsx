import { screen } from "@testing-library/react";

import { renderWithIntl } from "@/test/intl";

import { TaxBookFrame, TaxBookLabel } from "./TaxBook";

/** K-07-T17 — the tax book's look: the accent frame and the "Tax book" label, never colour alone. */
it("frames the tax book with the accent border and a label", () => {
  renderWithIntl(
    <TaxBookFrame active>
      <p>Lines</p>
    </TaxBookFrame>,
  );
  const frame = screen.getByText("Lines").parentElement!;
  expect(frame).toHaveAttribute("data-tax-book");
  expect(frame.className).toContain("border-s-border-accent");
  expect(screen.getByText("Tax book").closest("[data-tax-book-label]")).not.toBeNull();
});

it("leaves anything else as it is", () => {
  renderWithIntl(
    <TaxBookFrame active={false}>
      <p>Lines</p>
    </TaxBookFrame>,
  );
  expect(screen.getByText("Lines").parentElement).not.toHaveAttribute("data-tax-book");
  expect(screen.queryByText("Tax book")).toBeNull();
});

it("the label alone", () => {
  renderWithIntl(<TaxBookLabel />);
  expect(screen.getByText("Tax book")).toBeVisible();
});
