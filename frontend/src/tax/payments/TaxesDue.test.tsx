import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { WidgetBody } from "@/dashboard/org/widgets";
import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { taxPaymentsBase } from "./api";
import { PortalTaxPayments, type PortalTaxData } from "./PortalTaxPayments";

/** G-09-T32 — the "Taxes due" tile (K-05) and the portal variant (O-05-T07 seam); axe. */
afterEach(() => vi.unstubAllGlobals());

const data: PortalTaxData = {
  count: 2,
  amount: "1644.66",
  overdue: { count: 1, amount: "1234.56" },
  items: [
    {
      id: "o-1",
      label: "GST/HST — 2026-07-01 to 2026-09-30",
      kind: "gst_hst",
      due_date: "2026-10-31",
      balance: "1234.56",
      overdue: true,
      href: "/o/org-1/tax/payments?obligation=o-1",
    },
    {
      id: "o-2",
      label: "QST — October",
      kind: "qst",
      due_date: "2026-11-30",
      balance: "410.10",
      overdue: false,
      href: "/o/org-1/tax/payments?obligation=o-2",
    },
  ],
  refunds_expected: { count: 1, amount: "310.00" },
  href: "/o/org-1/tax/payments",
  awaiting_approval: [
    {
      id: "p-1",
      label: "Corporate instalment",
      amount: "2500.00",
      due_date: "2026-12-15",
      initiated_by: "Sara Lavoie",
      can_approve: true,
      href: "/o/org-1/tax/payments/p-1",
    },
    {
      id: "p-2",
      label: "Source deductions",
      amount: "1541.90",
      due_date: "2026-11-15",
      initiated_by: "Omar Haddad",
      can_approve: false,
      href: "/o/org-1/tax/payments/p-2",
    },
  ],
};

it("the dashboard tile shows the Owing total, overdue in words, items and refunds", async () => {
  const { container } = renderWithIntl(
    <WidgetBody
      data={{ widget: "taxes_due", as_of: "2026-11-03", computed_at: "x", ...data } as never}
      locale="en-CA"
      fm={testFormatMessage()}
      org="org-1"
    />,
  );
  expect(screen.getByTestId("taxes-due-total")).toHaveTextContent("2 amounts owing: $1,644.66");
  expect(screen.getByText("1 overdue: $1,234.56")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /QST — October — \$410.10, due/ })).toHaveAttribute(
    "href",
    "/o/org-1/tax/payments?obligation=o-2",
  );
  expect(screen.getByText("1 refund expected: $310.00")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("the portal: approve & pay for who may approve, view-only otherwise", async () => {
  const posts: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        posts.push(url);
        return { body: { send_error: null, payment: {} } };
      }),
    ),
  );
  const { container } = renderWithIntl(<PortalTaxPayments org="org-1" data={data} />);
  expect(screen.getByText("Waiting for your approval")).toBeInTheDocument();
  expect(
    screen.getByText("Someone with approval rights approves this payment."),
  ).toBeInTheDocument();
  expect(screen.getAllByRole("button", { name: "Approve & pay" })).toHaveLength(1);
  await userEvent.click(screen.getByRole("button", { name: "Approve & pay" }));
  await waitFor(() => expect(screen.getByText("Approved and sent.")).toBeInTheDocument());
  expect(posts).toContain(`${taxPaymentsBase("org-1")}/payments/p-1/approve`);
  await expectNoAxeViolations(container);
});
