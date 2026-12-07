import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { home, json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { PortalHome } from "./PortalHome";

/**
 * O-05-T05 — the portal home (wireframes o05-640 / o05-641): the action cards in the feed's order
 * with one primary button each (straight to the action), view-only notes, the KPI tiles, the
 * mini-calendar, the approvals badge in the navigation, and "You're all caught up". Playwright
 * and Lighthouse (LCP < 1.5 s on the fixture) not executed — see the commit.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/home`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;

function renderHome(body = home()) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    [`GET ${BASE}home`]: () => json(body),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
  });
  return renderWithIntl(
    <PortalShell org={ORG}>
      <PortalHome />
    </PortalShell>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("shows the action cards in order, the tiles, the calendar and the badge", async () => {
  const { container } = renderHome();
  await screen.findByRole("heading", { level: 1, name: "Hello, Ana" });
  await screen.findByText("3 things need you");
  const cards = screen.getAllByRole("article");
  expect(cards.map((c) => within(c).getByRole("heading").textContent)).toEqual([
    "Sign the engagement letter: Year-end 2026",
    "Approve the tax payment: GST/HST Q2",
    "2 bills to pay",
  ]);
  expect(within(cards[0]!).getByRole("link", { name: "Sign now" })).toHaveAttribute(
    "href",
    `/portal/${ORG}/documents/sign/l1`,
  );
  expect(within(cards[1]!).getByRole("link", { name: "Review and approve" })).toBeVisible();
  expect(within(cards[1]!).getByText("$4,210.00 · due 31 Jul 2026")).toBeVisible();
  // A card the person can only follow: no button, the reason.
  expect(within(cards[2]!).queryByRole("link")).not.toBeInTheDocument();
  expect(within(cards[2]!).getByText("View only: your role can't act on this.")).toBeVisible();
  expect(within(cards[2]!).getByText("Overdue")).toBeVisible();
  const tiles = container.querySelectorAll("[data-kpi]");
  expect([...tiles].map((t) => t.getAttribute("data-kpi-state"))).toEqual([
    "available",
    "available",
    "forbidden",
    "available",
  ]);
  expect(screen.getByText("$48,210.33")).toBeVisible();
  expect(screen.getByText("$904.00 overdue")).toBeVisible();
  expect(screen.getByText("Not shown for your role")).toBeVisible();
  expect(screen.getByText("GST/HST return · 31 Jul 2026")).toBeVisible();
  expect(screen.getByRole("heading", { name: "Deadlines" })).toBeVisible();
  const nav = screen.getAllByRole("navigation", { name: "Portal" })[0]!;
  expect(within(nav).getByRole("link", { name: "To approve (1)" })).toBeVisible();
  await expectNoAxeViolations(container);
});

it("says you're all caught up when nothing waits", async () => {
  renderHome(home({ feed: { items: [], count: 0, actionable: 0 }, counts: { approvals: 0 } }));
  await screen.findByRole("heading", { name: "You're all caught up" });
  expect(screen.getByText("Nothing needs you right now")).toBeInTheDocument();
});

it("offers a retry when the home can't be loaded", async () => {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    [`GET ${BASE}home`]: () => json({}, 500),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
  });
  renderWithIntl(
    <PortalShell org={ORG}>
      <PortalHome />
    </PortalShell>,
  );
  await screen.findByText("What needs you couldn't be loaded.");
  expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
});
