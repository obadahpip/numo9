import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { PortalLoans as LoanData } from "../api";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { MoneySection } from "./MoneyTabs";
import { PortalLoans } from "./PortalLoans";

/** O-05-T08 — loans in the portal: the FN-05 figures as the API answers them; 403 explained. */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/money/loans`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;
const DATA: LoanData = {
  as_of: "2027-03-31",
  year_start: "2027-01-01",
  report_href: `/o/${ORG}/reports/loan-schedule-summary`,
  loans: [
    {
      id: "l1",
      label: "Equipment loan",
      direction: "borrowed",
      currency: "CAD",
      balance: "82400.00",
      rate: "6.2500",
      next_date: "2027-04-15",
      next_payment: "1950.00",
      maturity: "2030-12-15",
      interest_ytd: "3120.44",
      interest_paid_ytd: "2900.00",
      href: `/o/${ORG}/finance/loans/l1`,
    },
  ],
};

function renderLoans(answer: () => Response) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    [`GET ${BASE}loans`]: answer,
  });
  return renderWithIntl(
    <PortalShell org={ORG}>
      <MoneySection tab="loans">
        <PortalLoans />
      </MoneySection>
    </PortalShell>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("shows balance, next payment and interest this year as the API answers them", async () => {
  const { container } = renderLoans(() => json(DATA));
  const card = (await screen.findByRole("article", { name: "Open Equipment loan" })) as HTMLElement;
  expect(within(card).getByText("$82,400.00")).toBeVisible();
  expect(within(card).getByText("$1,950.00 on 15 Apr 2027")).toBeVisible();
  expect(within(card).getByText("$3,120.44")).toBeVisible();
  expect(within(card).getByText("Borrowed")).toBeVisible();
  expect(within(card).getByText("6.25 % a year")).toBeVisible();
  expect(screen.getByText(/interest since 1 Jan 2027/)).toBeVisible();
  await expectNoAxeViolations(container);
});

it("explains when the role doesn't include loans", async () => {
  renderLoans(() => json({ code: "permission.denied" }, 403));
  await screen.findByRole("heading", { name: "Loans aren't part of your role" });
});
