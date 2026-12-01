import { screen } from "@testing-library/react";

import { renderWithIntl, testFormatMessage } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { WidgetBody } from "@/dashboard/org/widgets";

/**
 * FN-03-T17 — the dashboard tile "Loan payments" (K-05 widget `loan_payments`): the counts and
 * totals of payments due this week and overdue, the first ones linking to the loan's Postings tab,
 * and the one-sentence 0 state.
 */
const fm = testFormatMessage();

function data(body: Record<string, unknown>) {
  return { widget: "loan_payments", as_of: "2027-01-28", computed_at: "", ...body };
}

const due = {
  count: 2,
  amount: "2105.43",
  items: [
    {
      loan: { id: "l1", label: "Equipment loan — BDC" },
      n: 7,
      date: "2027-02-01",
      payment: "1412.55",
      href: "/o/acme/finance/loans/l1?tab=postings",
    },
    {
      loan: { id: "l2", label: "Vehicle loan — RBC Royal Bank" },
      n: 3,
      date: "2027-02-01",
      payment: "692.88",
      href: "/o/acme/finance/loans/l2?tab=postings",
    },
  ],
};
const overdue = {
  count: 1,
  amount: "692.88",
  items: [
    {
      loan: { id: "l2", label: "Vehicle loan — RBC Royal Bank" },
      n: 2,
      date: "2027-01-01",
      payment: "692.88",
      href: "/o/acme/finance/loans/l2?tab=postings",
    },
  ],
};

test("shows the counts, totals and links", async () => {
  const { container } = renderWithIntl(
    <WidgetBody
      org="acme"
      locale="en-CA"
      fm={fm}
      data={data({ due_this_week: due, overdue, href: "/o/acme/finance/loans" })}
    />,
  );
  expect(screen.getByTestId("loan-due-week")).toHaveTextContent("2 due this week · $2,105.43");
  expect(screen.getByTestId("loan-overdue")).toHaveTextContent("1 overdue · $692.88");
  const late = screen.getByRole("list", { name: "Overdue" });
  expect(late).toHaveTextContent(
    "Vehicle loan — RBC Royal Bank · payment 2 · 1 Jan 2027 · $692.88",
  );
  expect(screen.getByRole("link", { name: /payment 2/ })).toHaveAttribute(
    "href",
    "/o/acme/finance/loans/l2?tab=postings",
  );
  expect(screen.getByRole("link", { name: "Open loans" })).toHaveAttribute(
    "href",
    "/o/acme/finance/loans",
  );
  await expectNoAxeViolations(container);
});

test("the 0 state says so in one sentence", () => {
  renderWithIntl(
    <WidgetBody
      org="acme"
      locale="en-CA"
      fm={fm}
      data={data({
        due_this_week: { count: 0, amount: "0.00", items: [] },
        overdue: { count: 0, amount: "0.00", items: [] },
      })}
    />,
  );
  expect(screen.getByText("No loan payments due this week and none overdue.")).toBeInTheDocument();
  expect(screen.queryByTestId("loan-overdue")).not.toBeInTheDocument();
});
