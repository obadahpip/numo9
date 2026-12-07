import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { PortalAccount } from "../api";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { AccountSection } from "./AccountTabs";
import { PortalPackage } from "./PortalPackage";

/**
 * O-05-T09 — the package panel (gap 41): package, founding badge, trial days, renewal, products
 * included or not with the packages that include them, features, Numo9 invoices, compare link.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/account`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;

const ACCOUNT: PortalAccount = {
  entitlements: {
    mode: "full",
    reason: "trialing",
    since: null,
    package: "essentials",
    package_name: "Essentials",
    status: "trialing",
    founding: true,
    products: ["accounting", "tax", "practice", "portal"],
    read_products: [],
    trial_ends_at: "2026-07-29T12:00:00+00:00",
    trial_days_left: 9,
    grace_until: null,
  },
  product_names: { accounting: "Accounting", payroll: "Payroll" },
  subscription: {
    status: "trialing",
    package: { code: "essentials", name: "Essentials" },
    interval: "month",
    amount_cents: 4900,
    current_period_end: "2026-07-29T12:00:00+00:00",
    cancel_at_period_end: false,
    payment_method_type: "",
    grace_until: null,
    paying: false,
  },
  pending_change: null,
  invoices: [
    {
      id: "i1",
      number: "N9-0001",
      status: "paid",
      issued_at: "2026-07-01T12:00:00+00:00",
      total_cents: 4900,
      currency: "CAD",
      pdf_url: "https://files.example/n9-0001.pdf",
      hosted_url: "",
    },
  ],
  billing_available: true,
  founding: { slot: 427 },
  matrix: [
    {
      code: "accounting",
      name: "Accounting",
      kind: "main",
      included: true,
      read_only: false,
      packages: [{ code: "essentials", name: "Essentials" }],
      features: [{ key: "accounting.contacts.read", description: "See contacts", included: true }],
    },
    {
      code: "payroll",
      name: "Payroll",
      kind: "main",
      included: false,
      read_only: false,
      packages: [{ code: "complete", name: "Complete" }],
      features: [{ key: "payroll.core.read", description: "See pay runs", included: false }],
    },
  ],
  compare_href: "/pricing",
};

function renderPanel(answer: () => Response) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    [`GET ${BASE}account`]: answer,
  });
  return renderWithIntl(
    <PortalShell org={ORG}>
      <AccountSection tab="package">
        <PortalPackage />
      </AccountSection>
    </PortalShell>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("shows the package, founding badge, trial, products, invoices and the compare link", async () => {
  const { container } = renderPanel(() => json(ACCOUNT));
  await screen.findByText("Free trial — 9 days left");
  expect(screen.getByText("Essentials")).toBeVisible();
  expect(screen.getByText("Founding organisation #0427")).toBeVisible();
  expect(screen.getByText(/Trial ends on 29 Jul 2026 · \$49\.00 a month/)).toBeVisible();
  const payroll = container.querySelector('[data-product="payroll"]') as HTMLElement;
  expect(payroll).toHaveAttribute("data-included", "false");
  expect(within(payroll).getByText("Not included")).toBeVisible();
  expect(within(payroll).getByText("In Complete")).toBeVisible();
  const accounting = container.querySelector('[data-product="accounting"]') as HTMLElement;
  expect(within(accounting).getByText("Included")).toBeVisible();
  expect(screen.getByText(/N9-0001 · 1 Jul 2026 · \$49\.00/)).toBeVisible();
  expect(screen.getByRole("link", { name: "PDF of N9-0001" })).toHaveAttribute(
    "href",
    "https://files.example/n9-0001.pdf",
  );
  expect(screen.getByRole("link", { name: "Compare packages" })).toHaveAttribute(
    "href",
    "/pricing",
  );
  await expectNoAxeViolations(container);
});

it("explains to non-owners", async () => {
  renderPanel(() => json({ code: "permission.denied" }, 403));
  await screen.findByRole("heading", { name: "Only an owner sees the Numo9 package" });
});
