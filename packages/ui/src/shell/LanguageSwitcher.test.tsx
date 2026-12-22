import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../test/axe";
import { LanguageSwitcher } from "./LanguageSwitcher";

const OPTIONS = [
  { value: "en-CA", short: "EN", name: "English (Canada)" },
  { value: "fr-CA", short: "FR", name: "Français (Canada)" },
];

describe("LanguageSwitcher (X-01-T11)", () => {
  it("toggle buttons named in their own language, with lang, one pressed", async () => {
    const onChange = vi.fn();
    const { container } = render(
      <LanguageSwitcher label="Language" options={OPTIONS} value="en-CA" onChange={onChange} />,
    );
    const fr = screen.getByRole("button", { name: "Français (Canada)" });
    expect(fr).toHaveAttribute("lang", "fr-CA");
    expect(fr).toHaveAttribute("aria-pressed", "false");
    expect(fr).toHaveTextContent("FR");
    await userEvent.click(screen.getByRole("button", { name: "English (Canada)" }));
    expect(onChange).not.toHaveBeenCalled(); // already active
    await userEvent.click(fr);
    expect(onChange).toHaveBeenCalledWith("fr-CA");
    await expectNoAxeViolations(container);
  });

  it("busy: the group says so and the other option waits", () => {
    render(
      <LanguageSwitcher label="Langue" options={OPTIONS} value="fr-CA" onChange={vi.fn()} busy />,
    );
    expect(screen.getByRole("group", { name: "Langue" })).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("button", { name: "English (Canada)" })).toBeDisabled();
  });
});
