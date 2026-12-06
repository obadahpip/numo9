import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { BANK_ID, REM_ID, remittanceDetail, remittanceList } from "./fixtures";
import { RemittanceDetailScreen } from "./RemittanceDetailScreen";
import { RemittancesScreen } from "./RemittancesScreen";
import { remittancesUrl } from "./remittanceApi";

/**
 * N-07-T13 — remittances calendar + list + PD7A-style card; the explicit "Pay from Numo9 —
 * available in Tax payments" disabled state; record payment (once per dialog key, the ledger's
 * reason request); the empty state; axe.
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

it("calendar: due marker with amount and status, a period without runs, today; pay disabled and explained", async () => {
  serve(() => ({ body: remittanceList() }));
  const { container } = renderWithIntl(<RemittancesScreen org="org-1" />);
  await screen.findByRole("heading", { name: "Remittances" });
  expect(screen.getByText("RP 123456782 RP 0001")).toBeInTheDocument();
  expect(screen.getByText("Regular (monthly)")).toBeInTheDocument();
  const pay = screen.getByRole("button", { name: "Pay from Numo9" });
  expect(pay).toBeDisabled();
  expect(pay).toHaveAccessibleDescription("Pay from Numo9 — available in Tax payments.");
  expect(screen.getByRole("heading", { name: "January 2027" })).toBeInTheDocument();
  const due = container.querySelector('[data-day="2027-01-15"]') as HTMLElement;
  expect(
    within(due).getByText(/Due: December 1, 2026 – December 31, 2026 remittance/),
  ).toBeInTheDocument();
  expect(within(due).getByText("$1,541.90")).toBeInTheDocument();
  expect(within(due).getByText("Due")).toBeInTheDocument();
  expect(container.querySelector('[data-day="2027-01-12"]')).toHaveAttribute(
    "aria-current",
    "date",
  );
  await userEvent.click(screen.getByRole("button", { name: "Next month" }));
  const february = container.querySelector('[data-day="2027-02-15"]') as HTMLElement;
  expect(within(february).getByText("No pay runs posted yet")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("list: rolled due date, amounts, status chips with words, link to the summary", async () => {
  serve(() => ({ body: remittanceList() }));
  const { container } = renderWithIntl(<RemittancesScreen org="org-1" />);
  await screen.findByRole("heading", { name: "Remittances" });
  await userEvent.click(screen.getByRole("tab", { name: "List" }));
  const rows = within(screen.getByRole("table")).getAllByRole("row");
  const [, dec, oct] = rows as [HTMLElement, HTMLElement, HTMLElement];
  expect(rows).toHaveLength(3);
  expect(within(dec).getByRole("link")).toHaveAttribute(
    "href",
    `/o/org-1/payroll/remittances/${REM_ID}`,
  );
  expect(within(dec).getByText("Due")).toBeInTheDocument();
  expect(within(oct).getByText(/moved from November 15, 2026/)).toBeInTheDocument();
  expect(within(oct).getByText("Paid")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("empty state without a remitter profile: message, help and the remitter type form", async () => {
  const calls = serve((url, method) => {
    if (url === remittancesUrl("org-1", "profiles") && method === "GET") {
      return {
        body: {
          current: null,
          profiles: [],
          rp_accounts: [{ id: "r-1", number: "123456782 RP 0001" }],
          remitter_types: [
            { value: "regular", label: "Regular (monthly)" },
            { value: "quarterly", label: "Quarterly" },
          ],
        },
      };
    }
    if (method === "POST") return { status: 201, body: {} };
    return {
      body: remittanceList({
        profile: null,
        remittances: [],
        calendar: [],
        empty_message: "Set your remitter type to see remittance due dates.",
      }),
    };
  });
  renderWithIntl(<RemittancesScreen org="org-1" />);
  expect(
    await screen.findByText("Set your remitter type to see remittance due dates."),
  ).toBeInTheDocument();
  const form = await screen.findByRole("form", { name: "Set remitter type" });
  await userEvent.selectOptions(within(form).getByLabelText("Remitter type"), "quarterly");
  await userEvent.type(within(form).getByLabelText("Starts on"), "2027-01-01");
  await userEvent.click(within(form).getByRole("button", { name: "Set remitter type" }));
  await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({
    remitter_type: "quarterly",
    effective_from: "2027-01-01",
    registration: "r-1",
  });
});

it("PD7A card, disabled Pay from Numo9 with its reason, record payment once with the ledger's reason", async () => {
  let attempts = 0;
  const calls = serve((url, method, body) => {
    if (method === "POST") {
      attempts += 1;
      const sent = body as { override_reason?: string };
      if (!sent.override_reason) {
        return {
          status: 409,
          body: {
            code: "ledger.journal.override_reason_required",
            detail: "RBC Chequing would go below zero (−1,541.90). Give a reason to post anyway.",
          },
        };
      }
      return {
        status: 201,
        body: remittanceDetail({
          status: "paid",
          status_label: "Paid",
          paid_amount: "1541.90",
          balance: "0.00",
          created: true,
          payments: [
            {
              id: "pay-1",
              method: "manual",
              method_label: "Recorded manually",
              confirmation: "RBC-2027-0112",
              amount: "1541.90",
              paid_on: "2027-01-12",
              bank_account: "RBC Chequing",
              journal: { id: "j-1", number: 41, href: "/o/org-1/accounting/journals/j-1" },
              recorded_by: "Omar Haddad",
            },
          ],
          payment: {
            id: "pay-1",
            method: "manual",
            method_label: "Recorded manually",
            confirmation: "RBC-2027-0112",
            amount: "1541.90",
            paid_on: "2027-01-12",
            bank_account: "RBC Chequing",
            journal: { id: "j-1", number: 41, href: "/o/org-1/accounting/journals/j-1" },
            recorded_by: "Omar Haddad",
          },
        }),
      };
    }
    return { body: remittanceDetail() };
  });
  const { container } = renderWithIntl(<RemittanceDetailScreen org="org-1" id={REM_ID} />);
  const card = await screen.findByRole("region", { name: "Remittance summary (PD7A-style)" });
  expect(within(card).getByText("$6,173.07")).toBeInTheDocument();
  expect(within(card).getByText("2")).toBeInTheDocument();
  const cpp = within(card).getByRole("row", { name: /^CPP \$286\.54/ });
  expect(within(cpp).getByText("$573.08")).toBeInTheDocument();
  expect(card.querySelector("[data-amount]")).toHaveTextContent("$1,541.90");
  const pay = screen.getByRole("button", { name: "Pay from Numo9" });
  expect(pay).toBeDisabled();
  expect(pay).toHaveAccessibleDescription(/Pay from Numo9 — available in Tax payments\./);
  await expectNoAxeViolations(container);

  await userEvent.click(screen.getByRole("button", { name: "Record payment…" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.type(
    within(dialog).getByLabelText("Confirmation or reference number"),
    "RBC-2027-0112",
  );
  await userEvent.type(within(dialog).getByLabelText("Payment date"), "2027-01-12");
  expect(within(dialog).getByLabelText("Amount")).toHaveValue("1541.90");
  await userEvent.click(within(dialog).getByRole("button", { name: "Record payment" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(/would go below zero/);
  await userEvent.type(within(dialog).getByLabelText(/Reason/), "Line of credit");
  await userEvent.click(within(dialog).getByRole("button", { name: "Record payment" }));
  expect(await screen.findByText("Payment recorded and journal 41 posted.")).toBeInTheDocument();
  const posts = calls.filter((c) => c.method === "POST");
  expect(attempts).toBe(2);
  const [first, second] = posts.map((c) => c.body as Record<string, string>) as [
    Record<string, string>,
    Record<string, string>,
  ];
  expect(first.idempotency_key).toBe(second.idempotency_key);
  expect(second).toMatchObject({
    reference: "RBC-2027-0112",
    paid_on: "2027-01-12",
    bank_account: BANK_ID,
    amount: "1541.90",
    override_reason: "Line of credit",
  });
  expect(screen.getByText("Nothing left to remit for this period.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Journal 41" })).toHaveAttribute(
    "href",
    "/o/org-1/accounting/journals/j-1",
  );
});

it("without the permission Record payment is off and says why", async () => {
  serve(() => ({ body: remittanceDetail({ can: { record_payment: false, manage: false } }) }));
  renderWithIntl(<RemittanceDetailScreen org="org-1" id={REM_ID} />);
  const button = await screen.findByRole("button", { name: "Record payment…" });
  expect(button).toBeDisabled();
  expect(button).toHaveAccessibleDescription(
    "You can't record remittance payments. Ask an owner or admin.",
  );
});
