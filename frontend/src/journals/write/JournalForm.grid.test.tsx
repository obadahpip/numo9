import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { difference, JournalForm } from "./JournalForm";

/**
 * C-04-T09 — journal editor grid: account autocomplete (by code or name), a difference meter
 * ("Out of balance by $12.50"), Post disabled until the difference is $0.00, Tab past the last
 * cell adds a line and moves to its account.
 */
const RENT = "54005400-0000-4000-8000-000000000001";
const BANK = "10001000-0000-4000-8000-000000000002";

const account = (id: string, code: string, name: string, type: string, subtype: string) => ({
  id,
  code,
  name,
  type,
  subtype,
  subtype_label: "",
  system_role: "",
  is_bank: subtype === "bank",
  depth: 1,
  has_children: false,
  require_contact: false,
  require_tracking: false,
  require_attachment: false,
  default_tax_key: "",
});

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.includes("/accounts?"))
          return {
            body: {
              count: 2,
              results: [
                account(RENT, "5400", "Rent", "expense", "operating_expense"),
                account(BANK, "1000", "Chequing", "asset", "bank"),
              ],
            },
          };
        if (url.endsWith("/tax-adjustment-categories"))
          return {
            body: {
              results: [
                {
                  key: "amortization",
                  name: "Amortization add-back",
                  description:
                    "Book amortization of tangible and intangible assets, added back for tax.",
                  schedule1_line: "104",
                  direction: "addition",
                },
                {
                  key: "cca",
                  name: "Capital cost allowance",
                  description: "Capital cost allowance claimed instead of book amortization.",
                  schedule1_line: "403",
                  direction: "deduction",
                },
              ],
            },
          };
        if (url.endsWith("/journals/check"))
          return {
            body: {
              ok: true,
              errors: [],
              shortfalls: [],
              adviser: false,
              needs: { attachment: false, contact_lines: [] },
            },
          };
        return { status: 404, body: {} };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

async function pick(line: number, typed: string, name: RegExp) {
  const box = screen.getByRole("combobox", { name: `Account, line ${line}` });
  await userEvent.click(box);
  await userEvent.type(box, typed);
  await userEvent.click(await screen.findByRole("option", { name }));
}

it("the difference meter and Post follow the balance", async () => {
  renderWithIntl(<JournalForm org="acme" />);
  await screen.findByRole("combobox", { name: "Account, line 1" });
  const post = screen.getByRole("button", { name: "Post journal" });
  const meter = () => document.querySelector("[data-difference]");
  expect(meter()).toHaveTextContent("Enter the debits and credits");
  expect(post).toBeDisabled();

  await pick(1, "5400", /Rent/); // by code
  await userEvent.type(screen.getByLabelText("Debit, line 1"), "1250.00");
  await pick(2, "cheq", /Chequing/); // by name
  await userEvent.type(screen.getByLabelText("Credit, line 2"), "1237.50");
  expect(meter()).toHaveTextContent("Out of balance by $12.50");
  expect(meter()).toHaveAttribute("data-difference", "12.50");
  await waitFor(() => expect(post).toBeDisabled());

  await userEvent.clear(screen.getByLabelText("Credit, line 2"));
  await userEvent.type(screen.getByLabelText("Credit, line 2"), "1250.00");
  expect(meter()).toHaveTextContent("Balanced");
  await waitFor(() => expect(post).toBeEnabled());
});

it("Tab past the last cell adds a line and moves to its account", async () => {
  renderWithIntl(<JournalForm org="acme" />);
  await screen.findByRole("combobox", { name: "Account, line 1" });
  expect(screen.queryByRole("combobox", { name: "Account, line 3" })).toBeNull();
  screen.getByLabelText("Description, line 1").focus();
  await userEvent.tab(); // not the last line: an ordinary Tab
  expect(screen.queryByRole("combobox", { name: "Account, line 3" })).toBeNull();
  screen.getByLabelText("Description, line 2").focus();
  await userEvent.tab();
  const added = await screen.findByRole("combobox", { name: "Account, line 3" });
  await waitFor(() => expect(added).toHaveFocus());
  // Shift+Tab goes back, never adds.
  screen.getByLabelText("Description, line 3").focus();
  await userEvent.tab({ shift: true });
  expect(screen.queryByRole("combobox", { name: "Account, line 4" })).toBeNull();
});

it("difference() works in cents", () => {
  const line = (debit: string, credit: string) => ({
    account: "a",
    debit,
    credit,
    book: "both" as const,
    contact: null,
    description: "",
  });
  expect(difference([line("0.10", ""), line("0.20", ""), line("", "0.30")])).toBe(0);
  expect(difference([line("1250", ""), line("", "1237.5")])).toBe(1250);
});

it("F-07-T06: a prefill (the Shareholder-loan remedy) starts the journal with its lines", async () => {
  renderWithIntl(
    <JournalForm
      org="acme"
      prefill={{
        date: "2026-06-15",
        narration: "Owner funded Chequing",
        lines: [
          { account: BANK, debit: "994.17" },
          { account: RENT, credit: "994.17" },
        ],
      }}
    />,
  );
  await screen.findByRole("combobox", { name: "Account, line 1" });
  expect(screen.getByLabelText("Date", { exact: true })).toHaveValue("2026-06-15");
  expect(screen.getByLabelText("Narration")).toHaveValue("Owner funded Chequing");
  expect(screen.getByLabelText("Debit, line 1")).toHaveValue("994.17");
  expect(screen.getByLabelText("Credit, line 2")).toHaveValue("994.17");
  await waitFor(() =>
    expect(screen.getByRole("combobox", { name: "Account, line 1" })).toHaveValue(
      "1000 · Chequing",
    ),
  );
  expect(document.querySelector("[data-difference]")).toHaveTextContent("Balanced");
});

it("a tax adjustment's lines are framed as the tax book (K-07-T17)", async () => {
  renderWithIntl(<JournalForm org="acme" />);
  await screen.findByRole("combobox", { name: "Account, line 1" });
  expect(document.querySelector("[data-tax-book]")).toBeNull();
  await userEvent.click(screen.getByRole("radio", { name: "Tax adjustment" }));
  expect(document.querySelector("[data-tax-book]")).not.toBeNull();
  expect(screen.getByText("Tax book")).toBeVisible();
});

it("a tax adjustment asks each revenue or expense line for its Schedule 1 category (K-07-T18)", async () => {
  const sent: { url: string; body: string }[] = [];
  const original = globalThis.fetch;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      sent.push({ url: String(input), body: String(init?.body ?? "") });
      return original(input, init);
    }),
  );
  renderWithIntl(<JournalForm org="acme" />);
  await screen.findByRole("combobox", { name: "Account, line 1" });
  expect(screen.queryByRole("columnheader", { name: "Schedule 1 category" })).toBeNull();
  await userEvent.click(screen.getByRole("radio", { name: "Tax adjustment" }));
  const picker = await screen.findByRole("combobox", { name: "Schedule 1 category, line 1" });
  await pick(1, "5400", /Rent/);
  await waitFor(() => expect(picker).toHaveAttribute("aria-required", "true"));
  expect(screen.getByText(/needs one/)).toBeVisible();
  await userEvent.selectOptions(picker, "cca");
  expect(
    screen.getByText("Capital cost allowance claimed instead of book amortization."),
  ).toBeVisible();
  expect(
    within(picker).getByRole("option", { name: "Capital cost allowance (line 403)" }),
  ).toBeInTheDocument();
  await userEvent.type(screen.getByRole("textbox", { name: "Debit, line 1" }), "100");
  await pick(2, "1000", /Chequing/);
  await userEvent.type(screen.getByRole("textbox", { name: "Credit, line 2" }), "100");
  await waitFor(() => {
    const checks = sent.filter((c) => c.url.endsWith("/journals/check"));
    const body = JSON.parse(checks.at(-1)?.body || "{}") as { lines?: unknown[] };
    expect(body.lines?.[0]).toMatchObject({ book: "tax", tax_category: "cca" });
  });
});
