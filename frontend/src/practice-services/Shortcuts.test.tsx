import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { GoToOrganisation } from "@/directory/GoToOrganisation";
import { matchPracticePages } from "@/search/practicePages";
import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { json, PRACTICE, SERVICES } from "./fixtures";
import { ServicesScreen } from "./ServicesScreen";

/**
 * O-01-T15 — shortcuts and global search. Acceptance: global search "services" opens the list
 * (the practice "Go to…" dialog, Ctrl/⌘+K, lists the Services page first; Enter navigates to
 * /p/:practice/services); on the list N opens a new service and / focuses the search box, never
 * while typing.
 */

function serve() {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname === "/api/v1/practice/services")
      return json({ practice: PRACTICE, count: 2, archived_count: 1, services: SERVICES });
    if (url.pathname === "/api/v1/practice/orgs")
      return json({ practice: { id: PRACTICE }, count: 0, results: [] });
    if (url.pathname.endsWith("/tax-codes"))
      return json({ registered: true, billing_organisation: null, codes: [] });
    if (url.pathname.endsWith("/service-categories")) return json({ categories: [] });
    return json({}, 404);
  });
}

afterEach(() => vi.restoreAllMocks());

it("matches the Services page in English and French words, accents ignored", () => {
  const t = testFormatMessage();
  const hits = (q: string) => matchPracticePages(t, PRACTICE, q).map((p) => p.href);
  expect(hits("services")).toEqual([`/p/${PRACTICE}/services`]);
  expect(hits("Serv")).toEqual([`/p/${PRACTICE}/services`]);
  expect(hits("tarifs")).toEqual([`/p/${PRACTICE}/services`]);
  expect(hits("PRIX")).toEqual([`/p/${PRACTICE}/services`]);
  expect(hits("maple")).toEqual([]);
  expect(hits("  ")).toEqual([]);
});

it('global search "services" opens the list', async () => {
  serve();
  const navigate = vi.fn();
  const user = userEvent.setup();
  renderWithIntl(<GoToOrganisation practice={PRACTICE} open navigate={navigate} />);
  await user.type(screen.getByRole("combobox"), "services");
  const option = await screen.findByRole("option", { name: /Services/ });
  expect(option).toHaveAttribute("aria-selected", "true");
  await user.keyboard("{Enter}");
  expect(navigate).toHaveBeenCalledWith(`/p/${PRACTICE}/services`);
}, 30_000);

it("N opens a new service and / focuses the search box", async () => {
  serve();
  const user = userEvent.setup();
  renderWithIntl(<ServicesScreen practice={PRACTICE} />);
  await screen.findByRole("grid", { name: "Services" });
  expect(screen.getAllByRole("button", { name: "New service" })[0]).toHaveAttribute(
    "aria-keyshortcuts",
    "N",
  );
  await user.keyboard("/");
  const search = screen.getByPlaceholderText("Search services");
  expect(search).toHaveFocus();
  await user.keyboard("n"); // typing in the search box: no shortcut
  expect(search).toHaveValue("n");
  expect(screen.queryByRole("dialog")).toBeNull();
  search.blur();
  await user.keyboard("n");
  const drawer = await screen.findByRole("dialog", { name: "New service" });
  expect(within(drawer).getByLabelText("Name")).toBeVisible();
  await user.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
}, 30_000);
