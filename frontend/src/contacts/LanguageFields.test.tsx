import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { IntlWrapper, renderWithIntl } from "@/test/intl";

import frCA from "../../messages/fr-CA.json";
import { LanguageFields, quebecSuggestion } from "./LanguageFields";

/**
 * X-02-T23 — contact editor › Language: document language (automatic / English / French /
 * bilingual), email language, and the Quebec auto-suggest hint with "Use French".
 */

describe("quebecSuggestion", () => {
  it("suggests French only for a Quebec address without French documents", () => {
    expect(quebecSuggestion("QC", "")).toBe(true);
    expect(quebecSuggestion("qc", "en-ca")).toBe(true);
    expect(quebecSuggestion("QC", "fr-ca")).toBe(false);
    expect(quebecSuggestion("QC", "bilingual")).toBe(false);
    expect(quebecSuggestion("ON", "")).toBe(false);
  });
});

describe("LanguageFields", () => {
  it("shows what automatic means and applies the Quebec suggestion", () => {
    const onChange = vi.fn();
    renderWithIntl(
      <LanguageFields
        documentLanguage="en-ca"
        emailLanguage=""
        province="QC"
        effective="en-ca"
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("radio", { name: "Automatic (English)" })).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("This contact is in Quebec");
    fireEvent.click(screen.getByRole("button", { name: "Use French" }));
    expect(onChange).toHaveBeenCalledWith({ document_language: "fr-ca" });
    fireEvent.click(screen.getByRole("radio", { name: "Bilingual (English and French)" }));
    expect(onChange).toHaveBeenCalledWith({ document_language: "bilingual" });
    fireEvent.click(screen.getByRole("radio", { name: "Same as documents" }));
    fireEvent.click(screen.getAllByRole("radio", { name: "French" })[1]!);
    expect(onChange).toHaveBeenCalledWith({ email_language: "fr-ca" });
  });

  it("has no hint outside Quebec and reads in French", () => {
    render(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <LanguageFields
          documentLanguage=""
          emailLanguage=""
          province="ON"
          effective="fr-ca"
          onChange={() => {}}
        />
      </IntlWrapper>,
    );
    expect(screen.queryByRole("note")).toBeNull();
    expect(screen.getByRole("radio", { name: "Automatique (français)" })).toBeChecked();
    expect(screen.getByText("Langue des documents")).toBeInTheDocument();
  });
});
