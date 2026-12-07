/** Console › Translations (X-01-T23): list by status, edit the French, save through the TMS. */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { TranslationsScreen } from "./TranslationsScreen";

const apiRequest = vi.fn();
vi.mock("@/auth/client", () => ({ apiRequest: (...args: unknown[]) => apiRequest(...args) }));

const ROWS = [
  {
    surface: "frontend",
    key: "sales.invoice.title",
    source: "Invoice",
    target: "",
    status: "missing",
    screenshot: "https://translate.test/screenshot/7/",
    hints: [],
  },
  {
    surface: "frontend",
    key: "sales.invoice.email",
    source: "Email the invoice",
    target: "Envoyer la facture par e-mail",
    status: "needs_review",
    screenshot: null,
    hints: ["« e-mail » → courriel (adresse courriel, par courriel)"],
  },
];
const PAGE = {
  surface: "frontend",
  counts: { missing: 4805, needs_review: 1, translated: 8024, approved: 0 },
  count: 2,
  page: 1,
  page_size: 50,
  results: ROWS,
};

beforeEach(() => apiRequest.mockReset());

describe("TranslationsScreen", () => {
  it("lists missing messages with counts, English and French, screenshot and hints", async () => {
    apiRequest.mockResolvedValue({ status: 200, body: PAGE });
    const user = userEvent.setup();
    const { container } = renderWithIntl(<TranslationsScreen />);
    expect(await screen.findByRole("button", { name: "Missing (4,805)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(apiRequest).toHaveBeenCalledWith(
      "/api/v1/platform/translations?surface=frontend&page=1&status=missing",
    );
    const editor = screen.getByRole("region", { name: "Edit the French" });
    expect(within(editor).getByText("Invoice")).toHaveAttribute("lang", "en-CA");
    expect(within(editor).getByLabelText("French (Canada)")).toHaveAttribute("lang", "fr-CA");
    expect(
      within(editor).getByRole("link", { name: "See where it appears (screenshot)" }),
    ).toHaveAttribute("href", "https://translate.test/screenshot/7/");
    await expectNoAxeViolations(container);
    await user.keyboard("j");
    const next = screen.getByRole("region", { name: "Edit the French" });
    expect(
      within(next).getByText("« e-mail » → courriel (adresse courriel, par courriel)"),
    ).toBeInTheDocument();
    await user.keyboard("k");
    expect(
      within(screen.getByRole("region", { name: "Edit the French" })).getByText("Invoice"),
    ).toBeInTheDocument();
  });

  it("saves the French (Ctrl+Enter) through the API and shows the result", async () => {
    apiRequest.mockResolvedValueOnce({ status: 200, body: PAGE }).mockResolvedValueOnce({
      status: 200,
      body: { ...ROWS[0], target: "Facture", status: "approved" },
    });
    const user = userEvent.setup();
    renderWithIntl(<TranslationsScreen />);
    const field = await screen.findByLabelText("French (Canada)");
    await user.type(field, "Facture");
    await user.click(screen.getByRole("checkbox", { name: "Approved by the glossary reviewer" }));
    await user.click(field);
    await user.keyboard("{Control>}{Enter}{/Control}");
    await waitFor(() =>
      expect(apiRequest).toHaveBeenLastCalledWith(
        "/api/v1/platform/translations/frontend/sales.invoice.title",
        { method: "PATCH", body: { fr: "Facture", status: "approved" } },
      ),
    );
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Saved to the translation server. It arrives with the next catalogue update.",
    );
    expect(screen.getByRole("row", { current: true })).toHaveTextContent("Approved");
  });

  it("shows why a save was refused (no translation server configured)", async () => {
    apiRequest.mockResolvedValueOnce({ status: 200, body: PAGE }).mockResolvedValueOnce({
      status: 503,
      body: { code: "i18n.tms.not_configured", detail: "The translation server isn't set up." },
    });
    const user = userEvent.setup();
    renderWithIntl(<TranslationsScreen />);
    await user.type(await screen.findByLabelText("French (Canada)"), "Facture");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The translation server isn't set up.",
    );
  });

  it("a failed load offers Try again", async () => {
    apiRequest
      .mockResolvedValueOnce({ status: 500, body: {} })
      .mockResolvedValue({ status: 200, body: PAGE });
    const user = userEvent.setup();
    renderWithIntl(<TranslationsScreen />);
    await user.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("region", { name: "Edit the French" })).toBeInTheDocument();
  });
});
