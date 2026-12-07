import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { PortalTaxes as TaxData } from "../api";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { MoneySection } from "./MoneyTabs";
import { PortalTaxes } from "./PortalTaxes";

/**
 * O-05-T07 — tax payments in the portal. Acceptance: "Unauthorised role sees view-only" — the
 * approve button only for people who may approve; others the view-only sentences; a role
 * without tax payments an explanation. Playwright (RBAC) not executed — see the commit.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/money/taxes`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;

function taxes(overrides: Partial<TaxData> = {}): TaxData {
  return {
    count: 1,
    amount: "410.10",
    overdue: { count: 0, amount: "0.00" },
    items: [
      {
        id: "o-2",
        label: "QST — October",
        kind: "qst",
        due_date: "2026-11-30",
        balance: "410.10",
        overdue: false,
        href: `/o/${ORG}/tax/payments?obligation=o-2`,
      },
    ],
    refunds_expected: { count: 0, amount: "0.00" },
    href: `/o/${ORG}/tax/payments`,
    awaiting_approval: [
      {
        id: "p-1",
        label: "GST/HST Q3",
        amount: "4210.00",
        due_date: "2026-10-31",
        initiated_by: "Dana Buyer",
        can_approve: true,
        href: `/o/${ORG}/tax/payments/p-1`,
      },
    ],
    may_approve: true,
    may_pay: true,
    ...overrides,
  };
}

function renderTaxes(answer: () => Response) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    [`GET ${BASE}taxes`]: answer,
  });
  return renderWithIntl(
    <PortalShell org={ORG}>
      <MoneySection tab="taxes">
        <PortalTaxes />
      </MoneySection>
    </PortalShell>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("an approver gets Approve & pay on the waiting payment", async () => {
  const { container } = renderTaxes(() => json(taxes()));
  const button = await screen.findByRole("button", { name: "Approve & pay" });
  expect(button).toBeEnabled();
  expect(container.querySelector("[data-portal-taxes-view]")).toHaveAttribute(
    "data-portal-taxes-view",
    "approve",
  );
  expect(screen.getByRole("link", { name: "Tax payments" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expectNoAxeViolations(container);
});

it("an unauthorised role sees view-only", async () => {
  const data = taxes({
    may_approve: false,
    awaiting_approval: [{ ...taxes().awaiting_approval[0]!, can_approve: false }],
  });
  const { container } = renderTaxes(() => json(data));
  await screen.findByText(
    "You can follow these payments. Approving them needs the tax payment approval permission.",
  );
  const section = container.querySelector("[data-portal-taxes]") as HTMLElement;
  expect(within(section).queryByRole("button", { name: "Approve & pay" })).toBeNull();
  expect(
    within(section).getByText("Someone with approval rights approves this payment."),
  ).toBeVisible();
});

it("a role without tax payments gets an explanation, not the data", async () => {
  renderTaxes(() => json({ detail: "denied", code: "permission.denied" }, 403));
  await screen.findByRole("heading", { name: "Tax payments aren't part of your role" });
  expect(screen.queryByText("GST/HST Q3")).toBeNull();
});
