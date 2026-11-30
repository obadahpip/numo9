import { render, screen } from "@testing-library/react";

import { StatusBadge, STATUS_TONES } from "./StatusBadge";

describe("loan statuses (FN-01-T13)", () => {
  it("map to the shared tones, never colour alone", () => {
    expect([
      STATUS_TONES.draft,
      STATUS_TONES.active,
      STATUS_TONES.paid_off,
      STATUS_TONES.refinanced,
      STATUS_TONES.written_off,
    ]).toEqual(["neutral", "success", "info", "accent", "warning"]);
    render(<StatusBadge status="written_off" label="Written off" />);
    const badge = screen.getByText("Written off");
    expect(badge.closest("[data-status]")).toHaveAttribute("data-status", "written_off");
  });
});
