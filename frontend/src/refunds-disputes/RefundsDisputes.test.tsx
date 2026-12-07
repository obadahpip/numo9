import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { Dispute, DisputeDetailData, Refund, RefundDialogData } from "./api";
import { countdownTone } from "./api";
import { DisputeDetail } from "./DisputeDetail";
import { RefundDialog } from "./RefundDialog";
import { RefundsDisputesScreen } from "./RefundsDisputesScreen";

/** P-05-T08 — list with the countdown, refund dialog with the posting preview, dispute detail
 * with the evidence checklist; axe on each. */
afterEach(() => vi.unstubAllGlobals());

const ORG = "org-1";
const urgent: Dispute = {
  id: "d-1",
  created_at: "2026-12-04T10:00:00Z",
  payment: "p-1",
  invoice: { id: "i-1", number: "INV-0101" },
  customer: "Birch Lane Bakery Ltd.",
  stripe_dispute: "dp_1",
  amount: "1017.00",
  currency: "CAD",
  reason: "fraudulent",
  status: "needs_response",
  status_label: "Needs response",
  needs_response: true,
  evidence_due_by: "2026-12-18T23:59:59Z",
  days_left: 2,
  evidence_submitted_at: null,
  outcome: "",
  fee: "0.00",
  closed_at: null,
  loss_journal: "",
  reinstate_journal: "",
};
const lost: Dispute = {
  ...urgent,
  id: "d-2",
  customer: "Érable Bakery Inc.",
  status: "lost",
  status_label: "Lost",
  needs_response: false,
  days_left: null,
  outcome: "lost",
  fee: "15.00",
  loss_journal: "JE-0190",
};
const refund: Refund = {
  id: "r-1",
  created_at: "2026-12-02T10:00:00Z",
  payment: "p-2",
  invoice: { id: "i-2", number: "INV-0102" },
  customer: "Maple & Pine Supply Co.",
  amount: "200.00",
  currency: "CAD",
  reason: "duplicate",
  reason_label: "Duplicate payment",
  note: "",
  status: "succeeded",
  status_label: "Succeeded",
  source: "dashboard",
  stripe_refund: "re_1",
  journal: "JE-0213",
  posted_on: "2026-12-02",
  reference: "",
  failure_message: "",
};

it("the countdown is red under 3 days, amber under 7", () => {
  expect([countdownTone(2), countdownTone(6), countdownTone(9), countdownTone(null)]).toEqual([
    "danger",
    "warning",
    "neutral",
    "neutral",
  ]);
});

it("lists disputes needing a response first, then disputes and refunds", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.endsWith("/disputes")
          ? { body: { count: 2, needs_response: 1, disputes: [urgent, lost] } }
          : { body: { count: 1, refunds: [refund] } },
      ),
    ),
  );
  const { container } = renderWithIntl(<RefundsDisputesScreen org={ORG} />);
  const card = await screen.findByText(/Dispute · Birch Lane Bakery Ltd\./);
  expect(card.closest("article")).toHaveTextContent("Needs response by 2026-12-18 — 2 days left");
  expect(screen.getByRole("link", { name: "Respond" })).toHaveAttribute(
    "href",
    "/o/org-1/sales/refunds-disputes/disputes/d-1",
  );
  const row = within(screen.getByText("Érable Bakery Inc.").closest("tr")!);
  expect(row.getByText("JE-0190")).toBeInTheDocument();
  const refundRow = within(screen.getByText("Maple & Pine Supply Co.").closest("tr")!);
  expect(refundRow.getByText("Stripe dashboard")).toBeInTheDocument();
  expect(refundRow.getByText("$200.00")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

const dialog: RefundDialogData = {
  payment: {
    id: "p-1",
    invoice: "INV-0101",
    customer: "Birch Lane Bakery Ltd.",
    amount: "1017.00",
    currency: "CAD",
    method: "Visa •••• 4242",
    status: "succeeded",
    succeeded_at: "2026-12-02T10:00:00Z",
    refunded: "200.00",
    refundable: "817.00",
  },
  amount: "817.00",
  preview: {
    date: "2026-12-07",
    lines: [
      {
        account: "1200 Accounts receivable",
        contact: "Birch Lane Bakery Ltd.",
        debit: "817.00",
        credit: "0.00",
      },
      { account: "1060 Stripe Clearing", contact: "", debit: "0.00", credit: "817.00" },
    ],
    invoice_balance_after: "817.00",
    reference: "Refund of Stripe pi_1 paid 2026-11-12 — that period is locked",
    refundable: "817.00",
  },
  can_refund: true,
  refused: "",
  may_refund: true,
};

it("the refund dialog previews the posting and refunds with one request key", async () => {
  const posts: Record<string, string>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.endsWith("/refunds") && init?.method === "POST") {
          posts.push(JSON.parse(String(init.body)));
          return { status: 201, body: { ...refund, amount: "817.00", journal: "JE-0214" } };
        }
        return { body: dialog };
      }),
    ),
  );
  renderWithIntl(<RefundDialog org={ORG} payment="p-1" open onOpenChange={() => undefined} />);
  expect(await screen.findByText("Posting preview — 2026-12-07")).toBeInTheDocument();
  expect(screen.getByText("1200 Accounts receivable — Birch Lane Bakery Ltd.")).toBeInTheDocument();
  expect(screen.getByText("Up to $817.00")).toBeInTheDocument();
  expect(screen.getByText(/that period is locked/)).toBeInTheDocument();
  expect(screen.getByText(/The invoice owes \$817.00 after the refund/)).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("Reason"), "duplicate");
  await userEvent.click(screen.getByRole("button", { name: "Refund $817.00" }));
  expect(await screen.findByText("Refunded $817.00. Journal JE-0214.")).toBeInTheDocument();
  expect(posts).toHaveLength(1);
  expect(posts[0]).toMatchObject({ payment: "p-1", amount: "817.00", reason: "duplicate" });
  expect(posts[0]!.request_key).toBeTruthy();
});

it("a refusal is said in the dialog", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson(() => ({
        body: {
          ...dialog,
          can_refund: false,
          refused: "This pre-authorized debit is still processing, so it can't be refunded yet.",
        },
      })),
    ),
  );
  renderWithIntl(<RefundDialog org={ORG} payment="p-1" open onOpenChange={() => undefined} />);
  expect(await screen.findByText(/still processing, so it can't be refunded yet/)).toHaveAttribute(
    "role",
    "alert",
  );
});

it("the dispute detail: checklist, add a file, submit", async () => {
  const detail: DisputeDetailData = {
    ...urgent,
    checklist: [
      {
        key: "invoice",
        label: "Invoice PDF — current revision INV-0101-1",
        available: true,
        detail: "",
      },
      { key: "receipt", label: "Receipt", available: false, detail: "No receipt was issued" },
    ],
    added: [],
    submitted_fields: [],
    can_respond: true,
  };
  const seen: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        seen.push(`${init?.method ?? "GET"} ${url}`);
        if (url.endsWith("/submit"))
          return { body: { ...urgent, evidence_submitted_at: "2026-12-08T10:00:00Z" } };
        if (url.endsWith("/files"))
          return { status: 201, body: { name: "proof.pdf", file: "file_1", size: 10 } };
        return { body: detail };
      }),
    ),
  );
  const { container } = renderWithIntl(<DisputeDetail org={ORG} dispute="d-1" />);
  expect(
    await screen.findByRole("heading", { name: "Dispute — INV-0101 · $1,017.00" }),
  ).toBeVisible();
  expect(screen.getByText("Needs response by 2026-12-18 — 2 days left")).toBeInTheDocument();
  expect(screen.getByText("No receipt was issued")).toBeInTheDocument();
  await expectNoAxeViolations(container);
  const file = new File(["%PDF"], "proof.pdf", { type: "application/pdf" });
  await userEvent.upload(screen.getByLabelText("Add a file (PDF, PNG, JPG ≤ 5 MB)"), file);
  await waitFor(() =>
    expect(seen.some((s) => s.startsWith("POST") && s.endsWith("/files"))).toBe(true),
  );
  await userEvent.type(screen.getByLabelText(/Note for Stripe/), "Delivered");
  await userEvent.click(screen.getByRole("button", { name: "Submit evidence to Stripe" }));
  await waitFor(() =>
    expect(seen.some((s) => s.startsWith("POST") && s.endsWith("/submit"))).toBe(true),
  );
});

it("the dashboard tile lists the disputes needing a response", async () => {
  const { WidgetBody } = await import("@/dashboard/org/widgets");
  const { testFormatMessage } = await import("@/test/intl");
  const { container } = renderWithIntl(
    <WidgetBody
      data={
        {
          widget: "disputes",
          as_of: "2026-12-07",
          computed_at: "x",
          count: 1,
          items: [
            {
              id: "d-1",
              customer: "Birch Lane Bakery Ltd.",
              invoice: "INV-0101",
              amount: "1017.00",
              currency: "CAD",
              due_date: "2026-12-18",
              days_left: 2,
              href: "/o/org-1/sales/refunds-disputes/disputes/d-1",
            },
          ],
          href: "/o/org-1/sales/refunds-disputes",
        } as never
      }
      locale="en-CA"
      fm={testFormatMessage()}
      org="org-1"
    />,
  );
  expect(screen.getByTestId("disputes-count")).toHaveTextContent("1 dispute needs a response");
  expect(
    screen.getByRole("link", { name: /Birch Lane Bakery Ltd\. — \$1,017.00/ }),
  ).toHaveAttribute("href", "/o/org-1/sales/refunds-disputes/disputes/d-1");
  await expectNoAxeViolations(container);
});
