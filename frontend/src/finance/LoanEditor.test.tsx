import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { CAR, ORG, PREVIEW, RBC, loan, serveJson } from "./fixtures";
import {
  LoanEditor,
  inlineChecks,
  inputOf,
  paymentCount,
  typeDefaults,
  EMPTY_LOAN,
} from "./LoanEditor";

/**
 * FN-01-T14 — the loan editor: type cards with defaults, the five-field quick form, the account
 * preview card, More terms, the existing-loan toggle, inline validation and server errors on
 * their fields, read-only terms once active.
 */
afterEach(() => vi.unstubAllGlobals());

interface Sent {
  url: string;
  method: string;
  body: Record<string, unknown>;
}

function serve(
  over: (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined = () =>
    undefined,
) {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        if (method !== "GET")
          sent.push({ url: url.pathname, method, body: JSON.parse(String(init?.body ?? "{}")) });
        const custom = over(url, init);
        if (custom) return custom;
        if (url.pathname.endsWith("/contacts"))
          return {
            body: {
              results: [
                {
                  id: RBC,
                  display_name: "RBC Royal Bank",
                  legal_name: "",
                  email: "",
                  roles: ["supplier"],
                },
              ],
              count: 1,
              next_offset: null,
            },
          };
        if (url.pathname.endsWith("/accounts"))
          return {
            body: {
              results: [
                {
                  id: "a-1010",
                  code: "1010",
                  name: "Chequing account",
                  is_bank: true,
                  has_children: false,
                },
                {
                  id: "a-2710",
                  code: "2710",
                  name: "Mortgage payable",
                  is_bank: false,
                  has_children: false,
                },
              ],
              count: 2,
            },
          };
        if (url.pathname.endsWith("/account-preview")) return { body: PREVIEW };
        if (url.pathname.endsWith(`/loans/${CAR}/opening-balance`))
          return { body: loan({ is_existing: true, balance: "36912.40" }) };
        if (url.pathname.endsWith("/finance/loans") && method === "POST")
          return { status: 201, body: loan() };
        if (url.pathname.endsWith(`/loans/${CAR}`)) return { body: loan() };
        return { body: {} };
      }),
    ),
  );
  return sent;
}

it("pure helpers: defaults, payment count, inline checks, input", () => {
  expect(typeDefaults("mortgage").compounding).toBe("semi_annual");
  expect(typeDefaults("line_of_credit")).toMatchObject({
    is_revolving: true,
    daily_balance_basis: true,
    payment_type: "interest_only",
  });
  expect(paymentCount({ ...EMPTY_LOAN, term_months: "60" })).toBe(60);
  expect(paymentCount({ ...EMPTY_LOAN, term_months: "1", payment_frequency: "weekly" })).toBeNull();
  expect(
    inlineChecks({
      ...EMPTY_LOAN,
      principal: "35000",
      balloon_amount: "40000",
      disbursement_date: "2026-12-15",
      first_payment_date: "2026-12-01",
    }),
  ).toEqual({ balloon_amount: "balloon", first_payment_date: "first" });
  expect(inputOf({ ...EMPTY_LOAN, principal: "35,000", rate: "6.99%" })).toMatchObject({
    principal: "35000",
    nominal_annual_rate: "6.99%",
  });
});

it("F4 steps 1–4: a car loan with the account preview, saved with provision_accounts", async () => {
  const sent = serve();
  const navigate = vi.fn();
  renderWithIntl(<LoanEditor org={ORG} navigate={navigate} />);
  await userEvent.click(screen.getByRole("radio", { name: /Vehicle loan/ }));
  await userEvent.type(screen.getByLabelText("Amount"), "35000");
  await userEvent.type(screen.getByLabelText("Annual rate"), "6.99");
  await userEvent.type(screen.getByLabelText("Term (months)"), "60");
  await userEvent.type(screen.getByLabelText("First payment"), "2026-12-01");
  expect(await screen.findByText("60 payments · Monthly")).toBeInTheDocument();
  expect(await screen.findByText("2701 Vehicle loan — RBC Royal Bank")).toBeInTheDocument();
  expect(screen.getByText("New · GIFI 3140")).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("Paid from"), "a-1010");
  await expectNoAxeViolations();
  await userEvent.click(screen.getByRole("button", { name: "Save loan" }));
  await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/finance/loans/${CAR}`));
  const created = sent.find((s) => s.url.endsWith("/finance/loans"));
  expect(created?.body).toMatchObject({
    type: "vehicle",
    principal: "35000",
    nominal_annual_rate: "6.99",
    term_months: 60,
    payment_frequency: "monthly",
    first_payment_date: "2026-12-01",
    bank_account: "a-1010",
    provision_accounts: true,
  });
});

it("a line of credit card sets revolving defaults and hides the term", async () => {
  serve();
  renderWithIntl(<LoanEditor org={ORG} />);
  await userEvent.click(screen.getByRole("radio", { name: /Line of credit/ }));
  expect(screen.queryByLabelText("Term (months)")).not.toBeInTheDocument();
  expect(screen.getByLabelText("Credit limit")).toBeInTheDocument();
  expect(
    screen.getByText("Revolving: interest on the daily balance, no fixed payments."),
  ).toBeInTheDocument();
});

it("validates inline and puts server errors on their fields", async () => {
  serve((url, init) =>
    url.pathname.endsWith("/finance/loans") && init?.method === "POST"
      ? {
          status: 400,
          body: {
            term_months: [
              "Weekly payments over 1 months come to 4.33 payments, not a whole number.",
            ],
          },
        }
      : undefined,
  );
  renderWithIntl(<LoanEditor org={ORG} />);
  await userEvent.type(screen.getByLabelText("Amount"), "35000");
  await userEvent.click(screen.getByText("More terms"));
  await userEvent.type(screen.getByLabelText("Balloon or residual"), "40000");
  expect(
    screen.getByText(
      "The balloon must be less than the amount. Lower the balloon or verify the amount.",
    ),
  ).toBeInTheDocument();
  await userEvent.clear(screen.getByLabelText("Balloon or residual"));
  await userEvent.type(screen.getByLabelText("Term (months)"), "1");
  await userEvent.click(screen.getByRole("button", { name: "Save loan" }));
  expect(await screen.findByText(/come to 4.33 payments/)).toBeInTheDocument();
  expect(screen.getByLabelText("Term (months)")).toHaveAttribute("aria-invalid", "true");
});

it("existing-loan mode saves the loan then its opening balance", async () => {
  const sent = serve();
  const navigate = vi.fn();
  renderWithIntl(<LoanEditor org={ORG} existing navigate={navigate} />);
  expect(screen.getByRole("heading", { name: "Add an existing loan" })).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Amount"), "48000");
  await userEvent.type(screen.getByLabelText("Annual rate"), "8.25");
  await userEvent.type(screen.getByLabelText("Term (months)"), "36");
  await userEvent.type(screen.getByLabelText("Balance owed"), "36912.40");
  await userEvent.type(screen.getByLabelText("Balance as at"), "2026-10-31");
  await userEvent.type(screen.getByLabelText("Payments left"), "26");
  await userEvent.selectOptions(
    screen.getByLabelText("Account that holds the balance today"),
    "a-2710",
  );
  await userEvent.click(screen.getByRole("button", { name: "Save loan" }));
  await waitFor(() => expect(navigate).toHaveBeenCalled());
  const opening = sent.find((s) => s.url.endsWith("/opening-balance"));
  expect(opening?.body).toMatchObject({
    balance: "36912.40",
    as_of: "2026-10-31",
    remaining_payments: 26,
    offset_account: "a-2710",
  });
});

it("an active loan shows its terms read-only", async () => {
  serve((url) =>
    url.pathname.endsWith(`/loans/${CAR}`)
      ? { body: loan({ status: "active", terms_locked: true, allowed_statuses: ["paid_off"] }) }
      : undefined,
  );
  renderWithIntl(<LoanEditor org={ORG} id={CAR} />);
  expect(await screen.findByText(/its terms are fixed/)).toBeInTheDocument();
  expect(screen.getByLabelText("Amount")).toBeDisabled();
});
