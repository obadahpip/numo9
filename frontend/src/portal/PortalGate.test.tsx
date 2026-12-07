import { screen } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { json, mockFetch, ORG, ORGS, session } from "./fixtures";
import { MoneySection } from "./money/MoneyTabs";
import { PortalLoans } from "./money/PortalLoans";
import { PortalTaxes } from "./money/PortalTaxes";
import { PortalShell } from "./PortalShell";

/**
 * O-05-T14 — gated sections show the explicit gate panel in place (product, packages, the
 * current package, Compare packages) — never a redirect. Acceptance (gap-06): no portal route
 * redirects; the 402 renders the panel and the URL never changes (no router call). Playwright
 * not executed — see the commit.
 */

const push = vi.fn();
const replace = vi.fn();
vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/money/loans`,
  useRouter: () => ({ push, replace }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;
const GATE = {
  code: "entitlement.feature_not_in_package",
  detail: "Loans are part of Finance.",
  feature: "finance.reports.read",
  product: "finance",
  product_name: "Finance",
  packages: [
    { code: "growth", name: "Growth" },
    { code: "complete", name: "Complete" },
  ],
};

function renderGated(children: React.ReactNode, route: string) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    [`GET ${BASE}${route}`]: () => json(GATE, 402),
  });
  return renderWithIntl(<PortalShell org={ORG}>{children}</PortalShell>);
}

afterEach(() => vi.restoreAllMocks());

it("a gated section shows the panel in place with packages and the compare link", async () => {
  const { container } = renderGated(
    <MoneySection tab="loans">
      <PortalLoans />
    </MoneySection>,
    "loans",
  );
  await screen.findByRole("heading", { name: "Finance isn't in your package" });
  expect(
    screen.getByText(
      "It's part of Finance, included in Growth, Complete. Your package: Essentials.",
    ),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "Compare packages" })).toHaveAttribute(
    "href",
    "/pricing",
  );
  expect(screen.getByRole("link", { name: "See your package" })).toHaveAttribute(
    "href",
    `/portal/${ORG}/account`,
  );
  expect(push).not.toHaveBeenCalled();
  expect(replace).not.toHaveBeenCalled();
  await expectNoAxeViolations(container);
});

it("the same panel for tax payments", async () => {
  renderGated(
    <MoneySection tab="taxes">
      <PortalTaxes />
    </MoneySection>,
    "taxes",
  );
  await screen.findByRole("heading", { name: "Finance isn't in your package" });
  expect(push).not.toHaveBeenCalled();
});
