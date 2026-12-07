import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { PortalInvoiceRow, PortalInvoiceVersion } from "../api";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { InvoiceVersion } from "./InvoiceVersion";
import { MoneySection } from "./MoneyTabs";
import { PortalInvoices } from "./PortalInvoices";

/**
 * O-05-T06 — invoices in the portal (wireframe o05-642). Acceptance: invoice 101 shows
 * "Revised → 101-1" with the Revised badge; its superseded version opens read-only with the
 * watermark. Also: copy pay link (P-02 link created, copied). Playwright not executed (commit).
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
  customer: "Cedar Homes",
  date: "2026-06-15",
  due_date: "2026-07-15",
  total: "1017.00",
  amount_due: "1017.00",
  currency: "CAD",
  status: "approved",
  status_label: "Approved",
  can_share_link: true,
};

function version(overrides: Partial<PortalInvoiceVersion> = {}): PortalInvoiceVersion {
  return {
    id: ID,
    revision: 0,
    number: "101",
    current: false,
    superseded: true,
    current_number: "101-1",
    replaced_by: "101-1",
    superseded_at: "2026-07-01T12:00:00Z",
    reason: "",
    issued_on: "2026-06-15",
    customer: "Cedar Homes",
    due_date: "2026-07-15",
    currency: "CAD",
    lines: [
      {
        description: "Design hours",
        quantity: "10",
        unit: "100.00",
        tax_code: "HST",
        amount: "1000.00",
      },
    ],
    subtotal: "1000.00",
    taxes: [{ name: "HST (ON) 13 %", amount: "130.00" }],
    total: "1130.00",
    tax_total: "130.00",
    revisions: [
      { revision: 0, number: "101", current: false },
      { revision: 1, number: "101-1", current: true },
    ],
    note: "",
    ...overrides,
  };
}

function shell(children: React.ReactNode, answers: Record<string, () => Response>) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    ...answers,
  });
  return renderWithIntl(
    <PortalShell org={ORG}>
      <MoneySection tab="invoices">{children}</MoneySection>
    </PortalShell>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("lists 101 as Revised → 101-1 with the badge and the earlier version", async () => {
  const { container } = shell(<PortalInvoices />, {
    [`GET ${BASE}invoices`]: () => json({ invoices: [ROW] }),
  });
  const link = await screen.findByRole("link", { name: "View 101-1" });
  expect(link).toHaveAttribute("href", `/portal/${ORG}/money/invoices/${ID}`);
  const row = container.querySelector(`[data-invoice="${ID}"]`) as HTMLElement;
  expect(within(row).getByText("Revised")).toBeVisible(); // RevisedBadge
  expect(within(row).getByText("Revised → 101-1")).toBeVisible();
  expect(within(row).getByRole("link", { name: "Earlier version 101" })).toHaveAttribute(
    "href",
    `/portal/${ORG}/money/invoices/${ID}?revision=0`,
  );
  expect(within(row).getAllByText("$1,017.00", { selector: "td" })).toHaveLength(2); // total, owed
  expect(screen.getByRole("link", { name: "Invoices" })).toHaveAttribute("aria-current", "page");
  await expectNoAxeViolations(container);
});

it("copies a new pay link", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.assign(navigator, { clipboard: { writeText } });
  shell(<PortalInvoices />, {
    [`GET ${BASE}invoices`]: () => json({ invoices: [ROW] }),
    [`POST /api/v1/o/${ORG}/invoices/${ID}/online-payments/links`]: () =>
      json({ url: "https://app.numo9.ca/pay/tok" }, 201),
  });
  fireEvent.click(await screen.findByRole("button", { name: "Copy pay link" }));
  await screen.findByText(/Pay link for 101-1 copied/);
  expect(writeText).toHaveBeenCalledWith("https://app.numo9.ca/pay/tok");
});

it("opens a superseded version read-only with the watermark and a link to the current one", async () => {
  const { container } = shell(<InvoiceVersion id={ID} revision={0} />, {
    [`GET ${BASE}invoices/${ID}?revision=0`]: () => json(version()),
  });
  await screen.findByRole("heading", { level: 2, name: "101" });
  expect(container.querySelector("[data-watermark]")).toHaveTextContent("Superseded");
  expect(screen.getByRole("note")).toHaveTextContent(
    "This version was replaced by 101-1. It is read-only.",
  );
  expect(screen.getByRole("link", { name: "Open the current version (101-1)" })).toHaveAttribute(
    "href",
    `/portal/${ORG}/money/invoices/${ID}`,
  );
  expect(screen.getByText("$1,130.00", { selector: "td" })).toBeVisible();
  const sheet = container.querySelector("article") as HTMLElement;
  expect(sheet).toHaveAttribute("data-readonly");
  expect(within(sheet).queryByRole("button")).toBeNull(); // nothing to act on: read-only
  expect(screen.getByRole("link", { name: "101-1 (current)" })).toBeVisible();
  await expectNoAxeViolations(container);
});

it("the current version has no watermark", async () => {
  const { container } = shell(<InvoiceVersion id={ID} />, {
    [`GET ${BASE}invoices/${ID}`]: () =>
      json(
        version({
          revision: 1,
          number: "101-1",
          current: true,
          superseded: false,
          replaced_by: null,
          total: "1017.00",
        }),
      ),
  });
  await screen.findByRole("heading", { level: 2, name: /101-1/ });
  await waitFor(() => expect(container.querySelector("[data-watermark]")).toBeNull());
  expect(screen.queryByRole("note")).toBeNull();
});
