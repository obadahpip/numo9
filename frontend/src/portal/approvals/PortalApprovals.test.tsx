import { fireEvent, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { ApprovalItem } from "../api";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { PortalApprovals } from "./PortalApprovals";

/**
 * O-05-T11 — approvals inbox. Acceptance: "$5,001 over limit refused with message" — the
 * server's limit message is shown on the item; approving within the limit works; send back needs
 * a reason; engagements go to the signature; view-only reasons.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/approvals`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;

function item(overrides: Partial<ApprovalItem> = {}): ApprovalItem {
  return {
    kind: "bill",
    id: "b1",
    title: "Office Depot",
    subtitle: "S-5001",
    amount: "5001.00",
    date: "2026-07-15",
    url: `/o/${ORG}/purchases/bills/b1`,
    submitted_at: "2026-07-15T12:00:00Z",
    can_approve: true,
    blocked: null,
    limit: "100000.00",
    can_reject: true,
    portal: true,
    ...overrides,
  };
}

const LIMIT_MESSAGE =
  "This bill is for $5,001.00, above your approval limit of $5,000.00. Ask Dana Lee to approve it.";

function renderInbox(items: ApprovalItem[], answers: Record<string, () => Response> = {}) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    [`GET ${BASE}approvals`]: () =>
      json({ results: items, counts: { total: items.length, can_approve: items.length } }),
    ...answers,
  });
  return renderWithIntl(
    <PortalShell org={ORG}>
      <PortalApprovals />
    </PortalShell>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("shows the over-limit refusal message in place", async () => {
  const { container } = renderInbox([item()], {
    [`POST ${BASE}approvals/bill/b1/approve`]: () =>
      json({ detail: LIMIT_MESSAGE, code: "approval.limit_exceeded", limit: "5000.00" }, 403),
  });
  await screen.findByRole("heading", { name: "Office Depot" });
  await expectNoAxeViolations(container);
  fireEvent.click(screen.getByRole("button", { name: "Approve" }));
  await screen.findByText(LIMIT_MESSAGE);
});

it("approves within the limit and sends back with a reason", async () => {
  renderInbox([item(), item({ id: "b2", title: "Cedar Supply", amount: "300.00" })], {
    [`POST ${BASE}approvals/bill/b1/approve`]: () => json({ status: "awaiting_payment" }),
    [`POST ${BASE}approvals/bill/b2/reject`]: () => json({ status: "draft" }),
  });
  const first = (await screen.findByRole("article", { name: "Office Depot" })) as HTMLElement;
  fireEvent.click(within(first).getByRole("button", { name: "Approve" }));
  await within(first).findByText("Approved.");
  const second = screen.getByRole("article", { name: "Cedar Supply" });
  fireEvent.click(within(second).getByRole("button", { name: "Send back" }));
  const confirm = within(second).getByRole("button", { name: "Send back with this reason" });
  expect(confirm).toBeDisabled();
  fireEvent.change(within(second).getByLabelText("Why are you sending it back?"), {
    target: { value: "Wrong supplier" },
  });
  fireEvent.click(confirm);
  await within(second).findByText("Sent back.");
});

it("engagements go to the signature; blocked items say why", async () => {
  renderInbox([
    item({
      kind: "engagement",
      id: "l1",
      title: "Year-end 2026",
      amount: "0.00",
      url: `/portal/${ORG}/documents/sign/l1`,
      sign: true,
    }),
    item({ id: "b3", title: "Big bill", can_approve: false, blocked: "limit", limit: "5000.00" }),
    item({ kind: "journal", id: "j1", title: "Accrual", portal: false, can_reject: false }),
  ]);
  const sign = await screen.findByRole("link", { name: "Sign the letter" });
  expect(sign).toHaveAttribute("href", `/portal/${ORG}/documents/sign/l1`);
  const big = screen.getByRole("article", { name: "Big bill" });
  expect(within(big).getByText("Above your approval limit of $5,000.00.")).toBeVisible();
  expect(within(big).queryByRole("button", { name: "Approve" })).toBeNull();
  const journal = screen.getByRole("article", { name: "Accrual" });
  expect(within(journal).getByRole("link", { name: "Open in the app" })).toBeVisible();
});
