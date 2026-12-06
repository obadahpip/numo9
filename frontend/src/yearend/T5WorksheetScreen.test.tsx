import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { RecipientRef, Worksheet } from "./t5Api";
import { T5WorksheetScreen } from "./T5WorksheetScreen";

/**
 * N-08-T11 — T5 worksheet screen: lists the payments with their recipients, totals and blocking
 * problems; choosing a recipient PATCHes the payment; a new recipient sends the SIN once and is
 * shown masked; refresh reports what came from the ledger; a refused payment shows its field error.
 */
afterEach(() => vi.unstubAllGlobals());

const MAYA: RecipientRef = {
  id: "r-maya",
  name: "Chen, Maya",
  recipient_type: "1",
  recipient_type_label: "Individual",
  identifier: "*** *** 286",
  has_identifier: true,
};

function sheet(overrides: Partial<Worksheet> = {}): Worksheet {
  return {
    tax_year: 2026,
    payments: [
      {
        id: "p-1",
        date: "2026-03-31",
        kind: "eligible_dividend",
        kind_label: "Eligible dividends",
        amount: "5000.00",
        source: "ledger",
        journal: { id: "j-1", number: 41 },
        description: "Dividend paid",
        recipient: MAYA,
      },
      {
        id: "p-2",
        date: "2026-12-15",
        kind: "interest",
        kind_label: "Interest from Canadian sources",
        amount: "420.00",
        source: "ledger",
        journal: { id: "j-2", number: 57 },
        description: "",
        recipient: null,
      },
    ],
    totals: { eligible_dividend: "5000.00", interest: "420.00" },
    recipients: [{ recipient: MAYA, totals: { eligible_dividend: "5000.00" } }],
    problems: [
      {
        level: "fix",
        code: "yearend.t5.no_recipient",
        payment: "p-2",
        message: "Choose who received the 420.00 paid on 2026-12-15: a T5 needs a recipient.",
      },
    ],
    accounts: [
      {
        id: "f-1",
        kind: "eligible_dividend",
        kind_label: "Eligible dividends",
        account: { id: "a-3100", code: "3100", name: "Dividends paid" },
      },
    ],
    ...overrides,
  };
}

function serve(
  handler?: (
    url: string,
    method: string,
    body: unknown,
  ) => { status?: number; body: unknown } | null,
) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? (JSON.parse(String(init.body)) as unknown) : null;
        calls.push({ url, method, body });
        const special = handler?.(url, method, body);
        if (special) return special;
        if (url.includes("/accounts?"))
          return { body: { results: [{ id: "a-5800", code: "5800", name: "Interest expense" }] } };
        if (url.endsWith("/t5/recipients") && method === "GET")
          return { body: { results: [MAYA] } };
        if (url.endsWith("/t5/worksheet")) return { body: sheet() };
        return { body: {} };
      }),
    ),
  );
  return calls;
}

it("lists the payments, totals and problems and sets a recipient", async () => {
  const calls = serve((url, method) => (method === "PATCH" ? { body: { id: "p-2" } } : null));
  const { container } = renderWithIntl(<T5WorksheetScreen org="acme" year={2026} />);
  expect(await screen.findByRole("heading", { name: "T5 worksheet · 2026" })).toBeInTheDocument();
  const rows = container.querySelectorAll("tr[data-payment]");
  expect(rows).toHaveLength(2);
  expect(within(rows[0] as HTMLElement).getByText("Journal 41")).toBeInTheDocument();
  expect(screen.getByText(/a T5 needs a recipient/)).toBeInTheDocument();
  expect(container.querySelector("[data-t5-totals]")).toHaveTextContent(
    "Interest from Canadian sources",
  );
  expect(container.querySelector("[data-t5-recipients]")).toHaveTextContent("*** *** 286");
  const select = screen.getByLabelText(/Recipient of the payment of .*420\.00/);
  await userEvent.selectOptions(select, "r-maya");
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")).toMatchObject({
      url: "/api/v1/o/acme/payroll/year-end/2026/t5/payments/p-2",
      body: { recipient: "r-maya" },
    }),
  );
  await expectNoAxeViolations(container);
});

it("adds a recipient with the SIN once and refreshes from the ledger", async () => {
  const calls = serve((url, method) => {
    if (url.endsWith("/t5/recipients") && method === "POST")
      return { status: 201, body: { ...MAYA, id: "r-new", name: "Nair, Priya" } };
    if (url.endsWith("/refresh"))
      return { body: { ...sheet(), refreshed: { added: 2, removed: 1, matched: 1 } } };
    return null;
  });
  renderWithIntl(<T5WorksheetScreen org="acme" year={2026} />);
  await userEvent.type(await screen.findByLabelText("Last name"), "Nair");
  await userEvent.type(screen.getByLabelText("First name"), "Priya");
  await userEvent.type(screen.getByLabelText("SIN"), "046 454 286");
  await userEvent.click(screen.getAllByRole("button", { name: "Add" })[1]!);
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Saved."));
  expect(calls.find((c) => c.method === "POST" && c.url.endsWith("/t5/recipients"))?.body).toEqual({
    recipient_type: "1",
    last_name: "Nair",
    first_name: "Priya",
    second_holder: "",
    sin: "046 454 286",
  });
  expect(screen.getByLabelText("SIN")).toHaveValue("");
  await userEvent.click(screen.getByRole("button", { name: "Refresh from the ledger" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      "2 new payments from the ledger; 1 removed (reversed).",
    ),
  );
});

it("shows a refused manual payment under its field", async () => {
  serve((url, method) =>
    url.endsWith("/t5/payments") && method === "POST"
      ? {
          status: 400,
          body: {
            code: "yearend.t5_payment.invalid",
            errors: { date: ["The payment date must be in the tax year 2026."] },
          },
        }
      : null,
  );
  renderWithIntl(<T5WorksheetScreen org="acme" year={2026} />);
  const date = await screen.findByLabelText("Date");
  await userEvent.type(date, "2025-12-31");
  await userEvent.type(screen.getByLabelText("Amount"), "80");
  await userEvent.click(screen.getAllByRole("button", { name: "Add" })[0]!);
  expect(
    await screen.findByText("The payment date must be in the tax year 2026."),
  ).toBeInTheDocument();
  expect(date).toHaveAttribute("aria-invalid", "true");
});
