import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { GATED } from "@/sales/credit-notes/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { LINE, ORG, loanPage, loanRow, serveJson } from "./fixtures";
import { LoanList } from "./LoanList";

/**
 * FN-01-T13 — the loans list, one test per state: rows (balance, next payment, rate, status chip
 * in text), loading, the teaching empty state with the card's copy, no results, error with retry,
 * the locked panel on a 402 (no Finance product), read-only; status chips, type and direction
 * filters and search on the server; `/` and `N`.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(handler?: (url: URL) => { status?: number; body: unknown } | undefined) {
  const calls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        if (url.pathname.endsWith("/views")) return { body: [] };
        calls.push(url);
        return handler?.(url) ?? { body: loanPage([loanRow(), LINE]) };
      }),
    ),
  );
  return calls;
}

it("lists loans with balance, next payment, rate and a status chip", async () => {
  serve();
  renderWithIntl(<LoanList org={ORG} />);
  expect(await screen.findByText("Vehicle loan — RBC Royal Bank")).toBeInTheDocument();
  const grid = screen.getByRole("grid", { name: "Loans" });
  expect(within(grid).getByText("$35,000.00")).toBeInTheDocument();
  expect(within(grid).getByText("6.99 %")).toBeInTheDocument();
  expect(within(grid).getByText("VL-2026-0418")).toBeInTheDocument();
  expect(within(grid).getByText("No fixed payments")).toBeInTheDocument();
  expect(within(grid).getAllByText("Active")[0]?.closest("[data-status]")).toHaveAttribute(
    "data-status",
    "active",
  );
  expect(screen.getByRole("link", { name: "Vehicle loan — RBC Royal Bank" })).toHaveAttribute(
    "href",
    `/o/${ORG}/finance/loans/${loanRow().id}`,
  );
  await expectNoAxeViolations();
});

it("shows the loading state while the first page loads", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => undefined)),
  );
  renderWithIntl(<LoanList org={ORG} />);
  expect(await screen.findByText("Loading loans…")).toBeInTheDocument();
});

it("filters by status, type and direction and searches on the server", async () => {
  const calls = serve();
  renderWithIntl(<LoanList org={ORG} />);
  const chips = await screen.findByRole("group", { name: "Loan status" });
  expect(await within(chips).findByRole("button", { name: "All (2)" })).toBeInTheDocument();
  await userEvent.click(within(chips).getByRole("button", { name: "Active (2)" }));
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("status")).toBe("active"));
  await userEvent.selectOptions(screen.getByLabelText("Type"), "line_of_credit");
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("type")).toBe("line_of_credit"));
  await userEvent.selectOptions(screen.getByLabelText("Direction"), "lent");
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("direction")).toBe("lent"));
  await userEvent.click(screen.getByLabelText("Show archived loans"));
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("archived")).toBe("all"));
  await userEvent.type(screen.getByPlaceholderText("Search lender, reference or type"), "VL-2026");
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("q")).toBe("VL-2026"), {
    timeout: 2000,
  });
});

it("teaches on an empty register with the card's copy", async () => {
  serve(() => ({
    body: loanPage([], {
      status_counts: { draft: 0, active: 0, paid_off: 0, refinanced: 0, written_off: 0 },
    }),
  }));
  renderWithIntl(<LoanList org={ORG} />);
  expect(await screen.findByText("No loans yet")).toBeInTheDocument();
  expect(
    screen.getByText(
      "Record a car, equipment or shareholder loan — Numo9 splits every payment into principal and interest for you.",
    ),
  ).toBeInTheDocument();
  expect(screen.getAllByRole("link", { name: "Add an existing loan" })[0]).toHaveAttribute(
    "href",
    `/o/${ORG}/finance/loans/new?existing=1`,
  );
  await expectNoAxeViolations();
});

it("says when no loan matches the filters", async () => {
  serve((url) => (url.searchParams.get("q") ? { body: loanPage([]) } : undefined));
  renderWithIntl(<LoanList org={ORG} />);
  await screen.findByText("Vehicle loan — RBC Royal Bank");
  await userEvent.type(screen.getByPlaceholderText("Search lender, reference or type"), "zzz");
  expect(
    await screen.findByText("No loans match these filters", {}, { timeout: 2000 }),
  ).toBeInTheDocument();
});

it("shows an error with retry", async () => {
  let failing = true;
  serve(() => (failing ? { status: 500, body: {} } : undefined));
  renderWithIntl(<LoanList org={ORG} />);
  expect(await screen.findByText("The loans couldn't be loaded.")).toBeInTheDocument();
  failing = false;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Vehicle loan — RBC Royal Bank")).toBeInTheDocument();
});

it("shows the locked panel on a 402 (Finance not in the package)", async () => {
  serve(() => ({
    status: 402,
    body: { ...GATED, feature: "finance.loans.read", product: "finance", product_name: "Finance" },
  }));
  renderWithIntl(<LoanList org={ORG} />);
  expect((await screen.findAllByText(/Finance/)).length).toBeGreaterThan(0);
  expect(screen.queryByRole("grid")).not.toBeInTheDocument();
});

it("read-only people get no Add loan", async () => {
  serve();
  renderWithIntl(<LoanList org={ORG} canManage={false} />);
  expect(await screen.findByText("You can see the loans but not change them.")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Add loan" })).not.toBeInTheDocument();
});

it("`/` focuses the search and `N` adds a loan", async () => {
  serve();
  const navigate = vi.fn();
  renderWithIntl(<LoanList org={ORG} navigate={navigate} />);
  const box = await screen.findByPlaceholderText("Search lender, reference or type");
  fireEvent.keyDown(window, { key: "/" });
  expect(box).toHaveFocus();
  box.blur();
  fireEvent.keyDown(window, { key: "n" });
  expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/finance/loans/new`);
});
