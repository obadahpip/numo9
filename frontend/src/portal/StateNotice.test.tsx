import { screen } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { PortalState } from "./api";
import { json, mockFetch, ORG, ORGS, session } from "./fixtures";
import { PortalFrame } from "./PortalFrame";

/**
 * O-05-T15 — state notices: trial (days left), grace (update by date), read-only (what still works
 * and why; owner actions: pay / choose, export). Acceptance "Read-only org can still view and
 * export": the page renders under the banner and the export action is there. Playwright not
 * executed — see the commit.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/home`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

function state(overrides: Partial<PortalState>): PortalState {
  return { ...session().state, ...overrides };
}

function renderWith(stateValue: PortalState, role = "owner") {
  mockFetch({
    [`GET /api/v1/o/${ORG}/portal/session`]: () =>
      json(
        session({
          state: stateValue,
          person: {
            id: "p",
            name: "Ana Ruiz",
            role,
            role_label: role === "owner" ? "Owner" : "Sales",
          },
        }),
      ),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
  });
  return renderWithIntl(
    <PortalFrame org={ORG}>
      <h1>Your invoices</h1>
    </PortalFrame>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("read-only: explains, keeps the page, offers pay and export to the owner", async () => {
  const { container } = renderWith(state({ mode: "read_only", reason: "payment_failed" }));
  await screen.findByRole("heading", { name: "Your invoices" });
  expect(
    screen.getByText(
      "Your organisation is read-only: you can still view and export everything. The payment failed — pay to make changes again.",
    ),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "Update payment" })).toHaveAttribute(
    "href",
    `/o/${ORG}/settings/subscription`,
  );
  expect(screen.getByRole("link", { name: "Export your data" })).toBeVisible();
  await expectNoAxeViolations(container);
});

it("read-only for a non-owner: the explanation, no actions", async () => {
  renderWith(state({ mode: "read_only", reason: "trial_ended" }), "sales");
  await screen.findByText(/The free trial ended — choose a package/);
  expect(screen.queryByRole("link", { name: "Choose a package" })).toBeNull();
});

it("trial and grace banners", async () => {
  const { unmount } = renderWith(state({ reason: "trialing", trial_days_left: 9 }));
  await screen.findByText(/Free trial — 9 days left/);
  expect(screen.getByRole("link", { name: "Choose a package" })).toBeVisible();
  unmount();
  vi.restoreAllMocks();
  renderWith(state({ reason: "past_due", grace_until: "2026-07-27T12:00:00+00:00" }));
  await screen.findByText(
    "Your Numo9 payment failed. Update it by 27 Jul 2026 to keep making changes.",
  );
});

it("an active organisation has no banner", async () => {
  const { container } = renderWith(state({}));
  await screen.findByRole("heading", { name: "Your invoices" });
  expect(container.querySelector("[data-state-notice]")).toBeNull();
});
