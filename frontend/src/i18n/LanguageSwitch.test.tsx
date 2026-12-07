/** Top-bar language switcher (X-01-T11): one click or Alt+L, profile saved, no page load. */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { vi } from "vitest";

import { IntlWrapper } from "@/test/intl";

import { LanguageSwitch, languageOptions, toggled } from "./LanguageSwitch";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const apiRequest = vi.fn();
vi.mock("@/auth/client", () => ({ apiRequest: (...args: unknown[]) => apiRequest(...args) }));

function Draft() {
  // Stands for an unsaved invoice field: client state that must survive the switch.
  const [text, setText] = useState("");
  return (
    <label>
      Reference
      <input value={text} onChange={(event) => setText(event.target.value)} />
    </label>
  );
}

function setup(locale = "en-CA", pseudo = false) {
  return render(
    <IntlWrapper locale={locale}>
      <LanguageSwitch pseudo={pseudo} />
      <Draft />
    </IntlWrapper>,
  );
}

beforeEach(() => {
  refresh.mockReset();
  apiRequest.mockReset();
  document.cookie = "numo9_locale=; max-age=0; path=/";
});

describe("LanguageSwitch", () => {
  it("one click: cookie, profile saved, refreshed in place — the draft is kept", async () => {
    apiRequest.mockResolvedValue({ status: 200, body: { locale: "fr-ca" } });
    const user = userEvent.setup();
    setup();
    await user.type(screen.getByLabelText("Reference"), "PO-4471");
    const french = screen.getByRole("button", { name: "Français (Canada)" });
    expect(french).toHaveAttribute("lang", "fr-CA");
    expect(french).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "English (Canada)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const started = performance.now();
    await user.click(french);
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(performance.now() - started).toBeLessThan(300);
    expect(apiRequest).toHaveBeenCalledWith("/api/v1/me", {
      method: "PATCH",
      body: { locale: "fr-ca" },
    });
    expect(document.cookie).toContain("numo9_locale=fr-CA");
    expect(screen.getByLabelText("Reference")).toHaveValue("PO-4471");
  });

  it("Alt+L toggles English ↔ French", async () => {
    apiRequest.mockResolvedValue({ status: 200, body: {} });
    const user = userEvent.setup();
    setup("fr-CA");
    expect(screen.getByRole("group", { name: "Language" })).toHaveAttribute(
      "title",
      "Language (Alt+L)",
    );
    await user.keyboard("{Alt>}l{/Alt}");
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(apiRequest).toHaveBeenCalledWith("/api/v1/me", {
      method: "PATCH",
      body: { locale: "en-ca" },
    });
    expect(toggled("en-XA")).toBe("en-CA");
  });

  it("signed out: the cookie alone switches (401 is not an error)", async () => {
    apiRequest.mockResolvedValue({ status: 401, body: {} });
    const user = userEvent.setup();
    setup();
    await user.click(screen.getByRole("button", { name: "Français (Canada)" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(document.cookie).toContain("numo9_locale=fr-CA");
  });

  it("a failed save puts the cookie back and says so", async () => {
    apiRequest.mockResolvedValue({ status: 0, body: {} });
    const user = userEvent.setup();
    setup();
    await user.click(screen.getByRole("button", { name: "Français (Canada)" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your language couldn't be saved. Verify your connection and try again.",
    );
    expect(refresh).not.toHaveBeenCalled();
    expect(document.cookie).toContain("numo9_locale=en-CA");
  });

  it("the pseudo-locale is offered only where enabled and never saved to the profile", async () => {
    expect(languageOptions(false).map((o) => o.short)).toEqual(["EN", "FR"]);
    expect(languageOptions(true).map((o) => o.short)).toEqual(["EN", "FR", "XA"]);
    const user = userEvent.setup();
    setup("en-CA", true);
    await user.click(screen.getByRole("button", { name: "[Ƥšéûðö ~~]" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(apiRequest).not.toHaveBeenCalled();
    expect(document.cookie).toContain("numo9_locale=en-XA");
  });
});

describe("pseudo-locale offered by the deployment (X-01-T17)", () => {
  afterEach(() => {
    delete document.documentElement.dataset.pseudoLocale;
  });

  it("XA appears when the server marks <html data-pseudo-locale>, never otherwise", async () => {
    const { unmount } = render(
      <IntlWrapper locale="en-CA">
        <LanguageSwitch />
      </IntlWrapper>,
    );
    expect(screen.queryByRole("button", { name: "[Ƥšéûðö ~~]" })).toBeNull();
    unmount();
    document.documentElement.dataset.pseudoLocale = "1";
    render(
      <IntlWrapper locale="en-CA">
        <LanguageSwitch />
      </IntlWrapper>,
    );
    expect(await screen.findByRole("button", { name: "[Ƥšéûðö ~~]" })).toBeInTheDocument();
  });
});
