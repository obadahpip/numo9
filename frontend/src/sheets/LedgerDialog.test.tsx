import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { LedgerDialog } from "./LedgerDialog";

const ACCOUNTS = [
  { code: "1000", name: "Chequing", type: "asset", subtype: "bank", subtype_label: "Bank" },
  {
    code: "5000",
    name: "Rent",
    type: "expense",
    subtype: "operating_expense",
    subtype_label: "Operating expense",
  },
].map((a, i) => ({
  ...a,
  id: `acc-${i}`,
  depth: 1,
  has_children: false,
  system_role: "",
  is_bank: i === 0,
}));

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/csrf"))
        return new Response(JSON.stringify({ csrfToken: "t" }));
      if (url.includes("/accounts?status=all")) {
        return new Response(JSON.stringify({ results: ACCOUNTS, count: 2 }), {
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response("{}", { status: 404 });
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

/** L-02-T07 — "Insert ledger value": people never type GL syntax. */
describe("LedgerDialog", () => {
  it("builds the formula from an account, a preset and the book, and inserts it", async () => {
    const onInsert = vi.fn();
    const user = userEvent.setup();
    const { baseElement } = renderWithIntl(
      <LedgerDialog
        org="acme"
        open
        cell="B3"
        onClose={() => {}}
        onInsert={onInsert}
        today={new Date(2026, 11, 5)}
      />,
    );
    expect(screen.getByRole("dialog", { name: "Insert ledger value in B3" })).toBeInTheDocument();
    const insert = screen.getByRole("button", { name: "Insert" });
    expect(insert).toBeDisabled();
    const box = screen.getByRole("combobox", { name: "Account" });
    await user.click(box);
    await user.type(box, "rent");
    await user.click(await screen.findByRole("option", { name: /5000 · Rent/ }));
    expect(screen.getByText('=GL("5000","2026-01-01","2026-12-31")')).toBeInTheDocument();
    await user.selectOptions(screen.getByRole("combobox", { name: "Dates" }), "last_month");
    await user.click(screen.getByRole("radio", { name: "Tax book" }));
    const formula = '=GL("5000","2026-11-01","2026-11-30","tax")';
    expect(screen.getByText(formula)).toBeInTheDocument();
    await expectNoAxeViolations(baseElement);
    await user.click(insert);
    expect(onInsert).toHaveBeenCalledWith(formula);
  });

  it("writes a balance and a trial balance of a code range", async () => {
    const onInsert = vi.fn();
    const user = userEvent.setup();
    renderWithIntl(
      <LedgerDialog
        org="acme"
        open
        cell="C9"
        onClose={() => {}}
        onInsert={onInsert}
        today={new Date(2026, 11, 5)}
      />,
    );
    await user.click(screen.getByRole("radio", { name: "Trial balance of a range of codes (TB)" }));
    await user.type(screen.getByRole("textbox", { name: "From code" }), "5000");
    await user.type(screen.getByRole("textbox", { name: "To code" }), "5999");
    await waitFor(() =>
      expect(screen.getByText('=TB("5000:5999","2026-12-31")')).toBeInTheDocument(),
    );
    await user.click(screen.getByRole("radio", { name: "Lines common to both books" }));
    await user.click(screen.getByRole("button", { name: "Insert" }));
    expect(onInsert).toHaveBeenCalledWith('=TB("5000:5999","2026-12-31","both")');
  });
});
