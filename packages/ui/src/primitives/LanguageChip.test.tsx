import { fireEvent, render, screen } from "@testing-library/react";

import { expectNoAxeViolations } from "../test/axe";
import { LanguageChip, languageChipText } from "./LanguageChip";

/** X-02-T25 — LanguageChip: EN / FR / bilingual pair, static or with a popover. */

describe("languageChipText", () => {
  it("shows language codes, primary first", () => {
    expect(languageChipText({ primary: "en-ca" })).toBe("EN");
    expect(languageChipText({ primary: "fr-ca" })).toBe("FR");
    expect(languageChipText({ primary: "fr-ca", secondary: "en-ca" })).toBe("FR/EN");
  });
});

describe("LanguageChip", () => {
  it("is a static labelled chip without a popover", async () => {
    const { container } = render(
      <LanguageChip language={{ primary: "fr-ca" }} label="Document language: French" />,
    );
    const chip = screen.getByLabelText("Document language: French");
    expect(chip).toHaveTextContent("FR");
    expect(chip.tagName).toBe("SPAN");
    await expectNoAxeViolations(container);
  });

  it("opens its popover from a button", () => {
    render(
      <LanguageChip language={{ primary: "en-ca", secondary: "fr-ca" }} label="Document language">
        <p>Change for this document</p>
      </LanguageChip>,
    );
    const button = screen.getByRole("button", { name: "Document language" });
    expect(button).toHaveTextContent("EN/FR");
    fireEvent.click(button);
    expect(screen.getByText("Change for this document")).toBeInTheDocument();
  });
});
