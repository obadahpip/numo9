import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { IntlWrapper, renderWithIntl } from "@/test/intl";

import frCA from "../../messages/fr-CA.json";
import { json, mockFetch, ORG } from "./fixtures";
import { LanguageButton } from "./PortalShell";

/**
 * X-03-T11 — the portal language switcher: one click saves the person's language
 * (`PUT o/<org>/portal/language`, User.locale — the portal, its emails and documents follow),
 * then writes the web app's cookie and reloads in it; a refused change (e.g. "view as client")
 * changes nothing.
 */
const URL_ = `/api/v1/o/${ORG}/portal/language`;

beforeEach(() => {
  document.cookie = "numo9_locale=; path=/; max-age=0";
});
afterEach(() => vi.restoreAllMocks());

it("switches an English portal user to French", async () => {
  const fetch = mockFetch({ [`PUT ${URL_}`]: () => json({ locale: "fr-ca" }) });
  const reload = vi.fn();
  renderWithIntl(<LanguageButton org={ORG} reload={reload} />);
  fireEvent.click(screen.getByRole("button", { name: "Switch to French" }));
  await waitFor(() => expect(reload).toHaveBeenCalledTimes(1));
  const put = fetch.mock.calls.find(([url]) => String(url).endsWith("/portal/language"));
  expect(JSON.parse(String(put?.[1]?.body))).toEqual({ locale: "fr-ca" });
  expect(document.cookie).toContain("numo9_locale=fr-CA");
});

it("a French portal user switches back to English", async () => {
  mockFetch({ [`PUT ${URL_}`]: () => json({ locale: "en-ca" }) });
  const reload = vi.fn();
  render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <LanguageButton org={ORG} reload={reload} />
    </IntlWrapper>,
  );
  const button = screen.getByRole("button", { name: "Passer à l’anglais" });
  expect(button).toHaveAttribute("lang", "en-CA");
  fireEvent.click(button);
  await waitFor(() => expect(reload).toHaveBeenCalled());
  expect(document.cookie).toContain("numo9_locale=en-CA");
});

it("a refused change neither writes the cookie nor reloads", async () => {
  mockFetch({ [`PUT ${URL_}`]: () => json({ detail: "read only" }, 403) });
  const reload = vi.fn();
  renderWithIntl(<LanguageButton org={ORG} reload={reload} />);
  fireEvent.click(screen.getByRole("button", { name: "Switch to French" }));
  await new Promise((r) => setTimeout(r, 20));
  expect(reload).not.toHaveBeenCalled();
  expect(document.cookie).not.toContain("numo9_locale=fr-CA");
});
