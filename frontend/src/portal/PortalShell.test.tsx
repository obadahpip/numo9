import { screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { BIRCH, json, mockFetch, ORG, ORGS, session } from "./fixtures";
import { PortalPicker } from "./PortalPicker";
import { PortalShell } from "./PortalShell";

/**
 * O-05-T02 — the portal shell: six navigation items, the organisation switcher (portal
 * organisations only), the person and role; a person without portal access sees the not-found
 * state (acceptance "Non-member → 404 page"), never the page. Playwright not executed (commit).
 */

const replace = vi.fn();
const push = vi.fn();
let pathname = `/portal/${ORG}/home`;
vi.mock("next/navigation", () => ({
  usePathname: () => pathname,
  useRouter: () => ({ push, replace }),
}));

const SESSION = `/api/v1/o/${ORG}/portal/session`;
const ORGS_URL = "/api/v1/me/portal-organisations";

afterEach(() => {
  vi.restoreAllMocks();
  replace.mockReset();
  pathname = `/portal/${ORG}/home`;
});

it("renders the shell with six navigation items, the switcher and the person", async () => {
  mockFetch({ [`GET ${SESSION}`]: () => json(session()), [`GET ${ORGS_URL}`]: () => json(ORGS) });
  const { container } = renderWithIntl(
    <PortalShell org={ORG}>
      <h1>Page</h1>
    </PortalShell>,
  );
  await screen.findByRole("heading", { name: "Page" });
  const nav = screen.getAllByRole("navigation", { name: "Portal" })[0]!;
  const links = within(nav).getAllByRole("link");
  expect(links.map((l) => l.textContent)).toEqual([
    "Home",
    "To approve",
    "Money",
    "Documents",
    "Messages",
    "Account",
  ]);
  expect(links[0]).toHaveAttribute("aria-current", "page");
  expect(links[2]).toHaveAttribute("href", `/portal/${ORG}/money`);
  expect(screen.getByText("Ana Ruiz · Owner")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open the full app" })).toHaveAttribute(
    "href",
    `/o/${ORG}/home`,
  );
  expect(screen.getByRole("button", { name: /Switch organisation/ })).toHaveTextContent(
    "Maple & Pine Supply Co.",
  );
  await expectNoAxeViolations(container);
});

it("shows the not-found state to someone without portal access", async () => {
  mockFetch({ [`GET ${SESSION}`]: () => json({ detail: "Not found." }, 404) });
  renderWithIntl(
    <PortalShell org={ORG}>
      <h1>Secret page</h1>
    </PortalShell>,
  );
  await screen.findByRole("heading", { level: 1, name: "We can't find that portal" });
  expect(screen.queryByText("Secret page")).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "See your portals" })).toHaveAttribute("href", "/portal");
});

it("offers a retry when the session request fails", async () => {
  mockFetch({ [`GET ${SESSION}`]: () => json({}, 500) });
  renderWithIntl(<PortalShell org={ORG}>x</PortalShell>);
  await screen.findByRole("button", { name: "Try again" });
});

it("picker: several organisations are listed, one opens directly, none explains", async () => {
  mockFetch({ [`GET ${ORGS_URL}`]: () => json(ORGS) });
  const { unmount } = renderWithIntl(<PortalPicker />);
  const link = await screen.findByRole("link", { name: /Birch Dental/ });
  expect(link).toHaveAttribute("href", `/portal/${BIRCH}/home`);
  expect(screen.getByText("Your role: Admin")).toBeInTheDocument();
  unmount();
  vi.restoreAllMocks();
  mockFetch({ [`GET ${ORGS_URL}`]: () => json([ORGS[1]]) });
  const second = renderWithIntl(<PortalPicker />);
  await waitFor(() => expect(replace).toHaveBeenCalledWith(`/portal/${ORG}/home`));
  second.unmount();
  vi.restoreAllMocks();
  mockFetch({ [`GET ${ORGS_URL}`]: () => json([]) });
  renderWithIntl(<PortalPicker />);
  await screen.findByText(/You don't have a client portal yet/);
});
