import { render, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { IntlWrapper } from "@/test/intl";

import frCA from "../../messages/fr-CA.json";
import type { PortalInvoiceRow } from "./api";
import { json, mockFetch, ORG, ORGS, session } from "./fixtures";
import { MoneySection } from "./money/MoneyTabs";
import { PortalInvoices } from "./money/PortalInvoices";
import { PortalShell } from "./PortalShell";

/**
 * X-03-T12 — portal content in French beyond the shell and home (O-05-T18 covers those): the
 * money section with a revised invoice — badge « Révisée », « Révisée → 101-1 », French tabs and
 * amounts in fr-CA format, no message id leaking. The backend gate (i18n_report --area portal:
 * 0 missing) is in backend/tests/test_i18n_portal_french.py.
 */
vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/money`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;
const ID = "11111111-2222-4333-8444-555555555555";
const ROW: PortalInvoiceRow = {
  id: ID,
  number: "101-1",
  original_number: "101",
  revision: 1,
  revised: true,
  superseded: [{ revision: 0, number: "101", superseded_at: "2026-07-01T12:00:00Z" }],
  customer: "Boulangerie Laval",
  date: "2026-06-15",
  due_date: "2026-07-15",
  total: "1017.00",
  amount_due: "1017.00",
  currency: "CAD",
  status: "approved",
  status_label: "Approuvée",
  can_share_link: true,
};

const plain = (text: string | null) => (text ?? "").replace(/[  ]/g, " ");

afterEach(() => vi.restoreAllMocks());

it("money section in French: revision badge Révisée, French amounts, no key leak", async () => {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    [`GET ${BASE}invoices`]: () => json({ invoices: [ROW] }),
  });
  const { container } = render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <PortalShell org={ORG}>
        <MoneySection tab="invoices">
          <PortalInvoices />
        </MoneySection>
      </PortalShell>
    </IntlWrapper>,
  );
  await screen.findByRole("link", { name: "Voir 101-1" });
  const row = container.querySelector(`[data-invoice="${ID}"]`) as HTMLElement;
  expect(within(row).getByText("Révisée")).toBeVisible();
  expect(within(row).getByText("Révisée → 101-1")).toBeVisible();
  expect(plain(row.textContent)).toContain("1 017,00 $");
  expect(container.textContent ?? "").not.toMatch(/\b(portal[A-Z]\w*|sales\.revision)\.[a-zA-Z]+/);
});
