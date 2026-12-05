import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { AdjustedTrialBalance } from "./AdjustedTrialBalance";
import { bookForType, filled, lineTotals, postable, typeForBook } from "./api";
import { ACCOUNTS, ADJUSTMENTS, CATEGORIES, IDS, TB } from "./fixtures";

/**
 * K-10-T07 — the adjusted trial balance screen: the TB sorted by code with opening / debits /
 * credits / closing, the adjustment columns with AJE chips, adjusted balances and totals, the
 * check strip, the book switch, the row "+" opening the drawer with the account prefilled, a chip
 * opening its adjustment with its problems, saving a draft, and Post selected with its outcomes.
 */
interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(over: { tb?: typeof TB } = {}) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        if (url.includes("/reports/adjusted-tb")) {
          const book = new URL(url, "http://x").searchParams.get("book") ?? "accounting";
          return { body: { ...(over.tb ?? TB), book } };
        }
        if (url.endsWith("/proposed-adjustments/post"))
          return {
            body: {
              results: [
                {
                  adjustment: {
                    ...ADJUSTMENTS[0],
                    status: "posted",
                    state: "posted",
                    journal: { id: "j1", number: "JE-000015", status: "posted" },
                  },
                  outcome: "posted",
                  problems: [],
                },
              ],
            },
          };
        if (url.endsWith("/proposed-adjustments") && method === "POST")
          return { status: 201, body: { ...ADJUSTMENTS[0], id: "new", number: 3, label: "AJE-3" } };
        if (url.endsWith("/proposed-adjustments")) return { body: { results: ADJUSTMENTS } };
        if (url.includes("/accounts?")) return { body: { count: 6, results: ACCOUNTS } };
        if (url.endsWith("/tax-adjustment-categories")) return { body: { results: CATEGORIES } };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

it("shows the TB sorted by code, the adjustment columns with chips, adjusted and totals", async () => {
  serve();
  renderWithIntl(<AdjustedTrialBalance org="acme" />);
  const table = await screen.findByRole("table", { name: /Adjusted trial balance/ });
  const rows = within(table).getAllByRole("row");
  expect(rows.map((r) => r.getAttribute("data-row")).filter(Boolean)).toEqual([
    "account:1000",
    "account:1400",
    "account:2400",
    "account:5515",
    "account:5590",
    "account:5920",
    "total",
  ]);
  const petty = rows.find((r) => r.getAttribute("data-row") === "account:1000")!;
  expect(petty).toHaveTextContent("1000 · Petty Cash");
  expect(petty).toHaveTextContent("($994.17)"); // closing, a credit balance
  expect(within(petty).getByRole("button", { name: "Open AJE-1" })).toBeInTheDocument();
  const fees = rows.find((r) => r.getAttribute("data-row") === "account:5590")!;
  expect(fees).toHaveTextContent("$180.00");
  const total = rows.find((r) => r.getAttribute("data-row") === "total")!;
  expect(total).toHaveTextContent("$1,114.17");
  expect(document.querySelector("[data-check]")).toHaveAttribute("data-check", "balanced");
  expect(document.querySelector("[data-check]")).toHaveTextContent(
    "Debits $994.17 = credits $994.17",
  );
  expect(screen.getByLabelText("From")).toHaveValue("2026-01-01");
  expect(screen.getByLabelText("To")).toHaveValue("2026-12-31");
});

it("the book switch runs the tax book, framed", async () => {
  const calls = serve();
  renderWithIntl(<AdjustedTrialBalance org="acme" />);
  await screen.findByRole("table", { name: /Adjusted trial balance/ });
  await userEvent.click(screen.getByRole("radio", { name: "Tax" }));
  await waitFor(() =>
    expect(calls.some((c) => c.url.includes("adjusted-tb") && c.url.includes("book=tax"))).toBe(
      true,
    ),
  );
  expect(await screen.findByText("Tax book")).toBeInTheDocument();
});

it("an unbalanced draft turns the check strip red with the difference", async () => {
  serve({ tb: { ...TB, balanced: false, difference: "4.17" } });
  renderWithIntl(<AdjustedTrialBalance org="acme" />);
  await screen.findByRole("table", { name: /Adjusted trial balance/ });
  const strip = document.querySelector("[data-check]");
  expect(strip).toHaveAttribute("data-check", "difference");
  expect(strip).toHaveTextContent("out by $4.17");
});

it("+ on a row opens the drawer with the row's account and saves a draft", async () => {
  const calls = serve();
  renderWithIntl(<AdjustedTrialBalance org="acme" />);
  await screen.findByRole("table", { name: /Adjusted trial balance/ });
  await userEvent.click(
    screen.getByRole("button", { name: "Add an adjustment to 5590 · Business Fees & Licenses" }),
  );
  const drawer = await screen.findByRole("dialog", { name: "New adjustment" });
  expect(within(drawer).getByRole("combobox", { name: "Account, line 2" })).toHaveValue(
    "5590 · Business Fees & Licenses",
  );
  const first = within(drawer).getByRole("combobox", { name: "Account, line 1" });
  await userEvent.click(first);
  await userEvent.type(first, "1400");
  await userEvent.click(await screen.findByRole("option", { name: /Prepaid expenses/ }));
  await userEvent.type(within(drawer).getByLabelText("Debit, line 1"), "120.00");
  await userEvent.type(within(drawer).getByLabelText("Credit, line 2"), "120.00");
  expect(within(drawer).getByRole("status")).toHaveTextContent("Debits $120.00 = credits $120.00");
  await userEvent.type(within(drawer).getByLabelText("Description"), "Prepaid licence");
  await userEvent.click(within(drawer).getByRole("button", { name: "Save draft" }));
  await waitFor(() =>
    expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/proposed-adjustments"))).toBe(
      true,
    ),
  );
  const created = calls.find((c) => c.method === "POST" && c.url.endsWith("/proposed-adjustments"));
  expect(created?.body).toEqual({
    date: "2026-12-31",
    description: "Prepaid licence",
    book: "both",
    journal_type: "adjusting",
    lines: [
      { account: IDS.prepaid, debit: "120.00", credit: "0", description: "", tax_category: null },
      { account: IDS.fees, debit: "0", credit: "120.00", description: "", tax_category: null },
    ],
  });
});

it("a chip opens its adjustment with the problems that stop it posting", async () => {
  serve();
  renderWithIntl(<AdjustedTrialBalance org="acme" />);
  await screen.findByRole("table", { name: /Adjusted trial balance/ });
  const petty = document.querySelector('[data-row="account:1000"]') as HTMLElement;
  await userEvent.click(within(petty).getByRole("button", { name: "Open AJE-1" }));
  const drawer = await screen.findByRole("dialog", { name: "AJE-1 · Draft" });
  expect(within(drawer).getByText(/Debits 994.17 ≠ credits 990.00/)).toBeInTheDocument();
  expect(within(drawer).getByRole("status")).toHaveTextContent("Out of balance by $4.17");
});

it("Post selected posts the chosen balanced drafts and lists the outcomes", async () => {
  const calls = serve();
  renderWithIntl(<AdjustedTrialBalance org="acme" />);
  await screen.findByRole("table", { name: /Adjusted trial balance/ });
  const list =
    screen.getByRole("table", { name: "" }) ?? document.querySelector("[data-adjustments]");
  expect(list).toBeTruthy();
  expect(document.querySelector('[data-adjustment="AJE-1"]')).toHaveTextContent("1 problem");
  await userEvent.click(screen.getByRole("checkbox", { name: "Select AJE-2" }));
  await userEvent.click(screen.getByRole("button", { name: "Post selected (1)" }));
  const dialog = await screen.findByRole("dialog", { name: "Post 1 adjustment?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Post" }));
  await waitFor(() =>
    expect(calls.some((c) => c.url.endsWith("/proposed-adjustments/post"))).toBe(true),
  );
  expect(calls.find((c) => c.url.endsWith("/post"))?.body).toEqual({ adjustments: [IDS.aje2] });
  expect(await screen.findByText("AJE-2 posted as JE-000015.")).toBeInTheDocument();
});

it("helpers: book ↔ type, totals in cents, filled lines, postable", () => {
  expect(typeForBook("tax", "adjusting")).toBe("tax_adjustment");
  expect(typeForBook("both", "tax_adjustment")).toBe("adjusting");
  expect(typeForBook("accounting", "reclass")).toBe("reclass");
  expect(bookForType("tax_adjustment", "both")).toBe("tax");
  expect(bookForType("reclass", "tax")).toBe("both");
  expect(
    lineTotals([
      { debit: "0.10", credit: "" },
      { debit: "0.20", credit: "0.30" },
    ]),
  ).toEqual({
    debit: 30,
    credit: 30,
  });
  const blank = { account: "", debit: "", credit: "", description: "", tax_category: null };
  expect(filled([blank, { ...blank, account: "a", debit: "5" }])).toEqual([
    { ...blank, account: "a", debit: "5", credit: "0" },
  ]);
  expect(postable(ADJUSTMENTS[0]!)).toBe(true);
  expect(postable(ADJUSTMENTS[1]!)).toBe(false);
});
