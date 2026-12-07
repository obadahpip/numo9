/** Profile › Language and region (X-01-T12): live preview, saved to the profile. */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { LanguageRegionScreen, previewRows } from "./LanguageRegionScreen";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
const apiRequest = vi.fn();
vi.mock("@/auth/client", () => ({ apiRequest: (...args: unknown[]) => apiRequest(...args) }));

const NB = " ";
const ME = { email: "e@example.ca", name: "Élise", locale: "en-ca", time_format: "12h" };

function preview() {
  const card = screen.getByRole("region", { name: "Preview" });
  return Object.fromEntries(
    within(card)
      .getAllByRole("term")
      .map((term) => [term.textContent, term.nextElementSibling?.textContent]),
  );
}

beforeEach(() => {
  refresh.mockReset();
  apiRequest.mockReset();
});

describe("LanguageRegionScreen", () => {
  it("the preview follows the choice at once, before saving", async () => {
    apiRequest.mockResolvedValueOnce({ status: 200, body: ME });
    const user = userEvent.setup();
    renderWithIntl(<LanguageRegionScreen />);
    await screen.findByRole("heading", { name: "Language and region" });
    expect(preview()).toEqual({
      Amount: "$1,234.56",
      "Negative amount on reports": "($1,234.56)",
      Date: "2026-11-07",
      "Date in letters and emails": "November 7, 2026",
      Time: "4:33 p.m.",
      Rate: "9.975%",
    });
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();

    await user.click(screen.getByRole("radio", { name: "Français (Canada)" }));
    await user.click(screen.getByRole("radio", { name: "24-hour (16:33)" }));
    expect(preview()).toMatchObject({
      Amount: `1${NB}234,56${NB}$`,
      "Negative amount on reports": `(1${NB}234,56${NB}$)`,
      "Date in letters and emails": "7 novembre 2026",
      Time: "16 h 33",
      Rate: `9,975${NB}%`,
    });
    expect(apiRequest).toHaveBeenCalledTimes(1); // nothing saved yet
  });

  it("saving stores the profile (it persists across sessions) and refreshes in place", async () => {
    apiRequest
      .mockResolvedValueOnce({ status: 200, body: ME })
      .mockResolvedValueOnce({ status: 200, body: { ...ME, locale: "fr-ca", time_format: "24h" } });
    const user = userEvent.setup();
    renderWithIntl(<LanguageRegionScreen />);
    await user.click(await screen.findByRole("radio", { name: "Français (Canada)" }));
    await user.click(screen.getByRole("radio", { name: "24-hour (16:33)" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(
        "Saved. Numo9 now uses your choice everywhere you sign in.",
      ),
    );
    expect(apiRequest).toHaveBeenLastCalledWith("/api/v1/me", {
      method: "PATCH",
      body: { locale: "fr-ca", time_format: "24h" },
    });
    expect(refresh).toHaveBeenCalled();
    expect(document.cookie).toContain("numo9_locale=fr-CA");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled(); // nothing left to save
  });

  it("a failed save says so; a failed load offers Try again", async () => {
    apiRequest
      .mockResolvedValueOnce({ status: 0, body: {} })
      .mockResolvedValueOnce({ status: 200, body: ME })
      .mockResolvedValueOnce({ status: 500, body: {} });
    const user = userEvent.setup();
    renderWithIntl(<LanguageRegionScreen />);
    await user.click(await screen.findByRole("button", { name: "Try again" }));
    await user.click(await screen.findByRole("radio", { name: "Français (Canada)" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your choice couldn't be saved. Verify your connection and try again.",
    );
  });

  it("previewRows uses the shared formatters", () => {
    expect(previewRows("fr-CA", "12h").time).toBe("4 h 33 p.m.");
    expect(previewRows("en-CA", "24h").time).toBe("16:33");
  });
});
