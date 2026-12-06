import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { taxPaymentsBase } from "./api";
import { GST_ID, obligation, obligationList, PAYROLL_ID, REFUND_ID, summary } from "./fixtures";
import { TaxPaymentsScreen } from "./TaxPaymentsScreen";

/**
 * G-09-T28 — Tax payments list (wireframe G-09.1): route chip, tabs with counts, filters and the
 * total owing, cards grouped by due date with the amount-labelled button, "return not marked
 * filed", "refund expected" (never payable), bulk schedule, the `P` shortcut, the payroll gate,
 * positive empty states; axe.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body: unknown = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        return handler(url, method, body);
      }),
    ),
  );
  return calls;
}

const LIST = `${taxPaymentsBase("org-1")}/obligations/`;

it("tabs with counts, route chip, cards grouped by due date, chips and the amount-labelled button", async () => {
  serve(() => ({ body: obligationList() }));
  const { container } = renderWithIntl(<TaxPaymentsScreen org="org-1" />);
  await screen.findByRole("heading", { name: "Tax payments", level: 1 });
  expect(screen.getByText("Sent through Sandbox provider (stub)")).toBeInTheDocument();
  expect(screen.getByText("Sandbox — no money moves")).toBeInTheDocument();
  expect(screen.getByRole("tab", { name: /Owing\s*3/ })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("tab", { name: /Paid\s*1/ })).toBeInTheDocument();
  expect(screen.getByText("Total owing: $2,776.46")).toBeInTheDocument();
  const groups = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
  expect(groups).toEqual(["Due July 31, 2026", "Due October 31, 2026", "Due November 15, 2026"]);
  const gst = container.querySelector(`[data-obligation="${GST_ID}"]`) as HTMLElement;
  expect(within(gst).getByText("Program account 123456782RT0001", { exact: false })).toBeVisible();
  expect(within(gst).getByRole("button", { name: "Pay $1,234.56" })).toBeEnabled();
  expect(within(gst).getByText("Owing")).toBeInTheDocument();
  const refund = container.querySelector(`[data-obligation="${REFUND_ID}"]`) as HTMLElement;
  expect(within(refund).getByText("Refund expected: $310.00")).toBeInTheDocument();
  expect(within(refund).getByText("Return not marked filed")).toBeInTheDocument();
  expect(within(refund).queryByRole("button")).toBeNull();
  expect(within(refund).queryByRole("checkbox")).toBeNull();
  await expectNoAxeViolations(container);
});

it("filters by type and recomputes the counts and total; the paid tab and empty states", async () => {
  serve(() => ({ body: obligationList() }));
  renderWithIntl(<TaxPaymentsScreen org="org-1" />);
  await screen.findByRole("heading", { name: "Tax payments", level: 1 });
  await userEvent.selectOptions(screen.getByLabelText("Type"), "payroll_remittance");
  expect(screen.getByText("Total owing: $1,541.90")).toBeInTheDocument();
  expect(screen.getByRole("tab", { name: /Owing\s*1/ })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab", { name: /Paid/ }));
  expect(screen.getByText("No paid obligations yet.")).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("Type"), "");
  await userEvent.click(screen.getByRole("tab", { name: /Scheduled/ }));
  expect(screen.getByText("No payments scheduled.")).toBeInTheDocument();
});

it("bulk select schedules each payment for its due date; P opens the review of one selection", async () => {
  const calls = serve((url, method) => {
    if (method === "POST") return { status: 201, body: { created: true, payment: summary() } };
    return { body: obligationList() };
  });
  const review = vi.fn(() => <div role="region" aria-label="review" />);
  renderWithIntl(<TaxPaymentsScreen org="org-1" renderReview={review} />);
  await screen.findByRole("heading", { name: "Tax payments", level: 1 });
  await userEvent.click(screen.getByRole("checkbox", { name: /Select GST\/HST — 2026-07-01/ }));
  expect(screen.getByText("1 selected")).toBeInTheDocument();
  await userEvent.keyboard("p");
  expect(review).toHaveBeenLastCalledWith(expect.objectContaining({ obligationId: GST_ID }));
  await userEvent.click(screen.getByRole("checkbox", { name: /Select Source deductions/ }));
  await userEvent.click(screen.getByRole("button", { name: "Schedule for their due dates" }));
  await screen.findByText("2 payments scheduled.");
  const posts = calls.filter((c) => c.method === "POST").map((c) => c.body);
  expect(posts).toEqual([
    { obligation: GST_ID, scheduled_for: "2026-10-31" },
    { obligation: PAYROLL_ID, scheduled_for: "2026-11-15" },
  ]);
  await waitFor(() => expect(calls.filter((c) => c.url === LIST)).toHaveLength(2));
});

it("in-progress card links to its payment; the assisted route names Record; the payroll gate is explicit", async () => {
  serve(() => ({
    body: obligationList({
      results: [
        obligation({ in_flight: summary(), payable: false, tab: "in_progress" }),
        obligation({ id: "o-2", label: "QST — 2026-09", kind: "qst", due_date: "2026-10-31" }),
      ],
      counts: { owing: 1, scheduled: 0, in_progress: 1, paid: 0 },
      route: { route: "assisted_only", provider_key: "", label: "" },
      gated: [
        {
          product: "payroll",
          product_name: "Payroll",
          feature: "payroll.core.read",
          hidden: 2,
          packages: [
            { code: "growth", name: "Growth" },
            { code: "complete", name: "Complete" },
          ],
        },
      ],
    }),
  }));
  renderWithIntl(<TaxPaymentsScreen org="org-1" />);
  await screen.findByRole("heading", { name: "Tax payments", level: 1 });
  expect(screen.getByText("Paid on the CRA or Revenu Québec site")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Record payment of $1,234.56" })).toBeInTheDocument();
  expect(screen.getByRole("note")).toHaveTextContent(
    "2 payroll obligations aren't shown: Payroll isn't in your package. It's included in Growth, Complete.",
  );
  await userEvent.click(screen.getByRole("tab", { name: /In progress/ }));
  expect(screen.getByText(/Payment of \$1,234.56: Submitted/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open payment" })).toHaveAttribute(
    "href",
    "/o/org-1/tax/payments/55555555-5555-4555-8555-555555555555",
  );
});

it("positive empty state names the next due date; load failure offers a retry", async () => {
  let fail = true;
  serve(() =>
    fail
      ? { status: 500, body: {} }
      : {
          body: obligationList({
            results: [
              obligation({
                tab: "scheduled",
                in_flight: summary({ status: "scheduled", scheduled_for: "2026-10-30" }),
                payable: false,
              }),
            ],
            counts: { owing: 0, scheduled: 1, in_progress: 0, paid: 0 },
          }),
        },
  );
  renderWithIntl(<TaxPaymentsScreen org="org-1" />);
  await screen.findByText("Tax payments couldn't be loaded.");
  fail = false;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(
    await screen.findByText("Nothing owing right now. The next amount comes due October 31, 2026."),
  ).toBeInTheDocument();
});
