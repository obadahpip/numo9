import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { BudgetGrid } from "./BudgetGrid";
import { BUDGET_ID, ORG, grid } from "./fixtures";

/**
 * K-04-T06 — budget grid: the constrained LineGrid takes keyboard entry (type, Enter, Tab), the
 * row total and the net follow, fill helpers preview into selected rows, Save sends the grid and
 * lists refused rows, an approved budget is read-only.
 */
interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(calls: Call[], options: { status?: string; refuse?: boolean } = {}) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = typeof init?.body === "string" ? JSON.parse(init.body) : null;
        calls.push({ url, method, body });
        if (url.endsWith("/fill")) {
          return {
            body: {
              helper: "spread_even",
              rows: [
                {
                  account: "6100",
                  project: "RENO-24",
                  amounts: Array(12).fill("1000.00"),
                  total: "12000.00",
                },
              ],
            },
          };
        }
        if (method === "PUT" && options.refuse) {
          return {
            status: 400,
            body: {
              code: "budgets.grid.invalid",
              problems: [
                { row: 2, field: "amounts", code: "budgets.grid.amount", message: "Row 2: bad" },
              ],
            },
          };
        }
        const approved = options.status === "approved";
        return {
          body: grid(
            approved ? { status: "approved", status_label: "Approved", editable: false } : {},
          ),
        };
      }),
    ),
  );
}

describe("BudgetGrid (K-04-T06)", () => {
  it("keyboard entry: type amounts, Enter moves down, the totals follow; Save sends the grid", async () => {
    const calls: Call[] = [];
    serve(calls);
    const user = userEvent.setup();
    const { container } = renderWithIntl(<BudgetGrid org={ORG} id={BUDGET_ID} />);
    const jan = await screen.findByRole("textbox", { name: "Jan 2026, row 1" });
    expect(screen.queryByRole("button", { name: /Delete line/ })).toBeNull();
    await user.clear(jan);
    await user.type(jan, "12,500{Enter}");
    const next = screen.getByRole("textbox", { name: "Jan 2026, row 2" });
    expect(next).toHaveFocus();
    await user.clear(next);
    await user.type(next, "500{Tab}");
    expect(screen.getByRole("textbox", { name: "Feb 2026, row 2" })).toHaveFocus();
    expect(container.querySelector("[data-save-state]")).toHaveTextContent("Unsaved changes");
    const row1 = container.querySelector('tr[data-line="1"]') as HTMLElement;
    expect(within(row1).getByText("$122,500.00")).toBeInTheDocument();
    const net = container.querySelector("tr[data-net]") as HTMLElement;
    expect(within(net).getByText("$12,000.00")).toBeInTheDocument(); // Jan: 12,500 − 500
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const sent = calls.find((c) => c.method === "PUT")?.body as {
      rows: { account: string; amounts: string[] }[];
    };
    expect(sent.rows[0]?.amounts[0]).toBe("12500.00");
    expect(sent.rows[1]?.amounts[0]).toBe("500.00");
    expect(sent.rows).toHaveLength(3);
    await expectNoAxeViolations(container);
  });

  it("fill helpers preview into the selected rows; nothing is saved", async () => {
    const calls: Call[] = [];
    serve(calls);
    const user = userEvent.setup();
    const { container } = renderWithIntl(<BudgetGrid org={ORG} id={BUDGET_ID} />);
    const even = await screen.findByRole("button", { name: "Spread evenly" });
    expect(even).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: "Select 6100 · Rent" }));
    await user.type(screen.getByRole("textbox", { name: /Annual amount/ }), "12,000");
    await user.click(even);
    const row3 = container.querySelector('tr[data-line="3"]') as HTMLElement;
    await waitFor(() => expect(within(row3).getByText("$12,000.00")).toBeInTheDocument());
    const fill = calls.find((c) => c.url.endsWith("/fill"))?.body as {
      helper: string;
      total: string;
      rows: { account: string; project: string }[];
    };
    expect(fill).toMatchObject({ helper: "spread_even", total: "12000" });
    expect(fill.rows).toEqual([expect.objectContaining({ account: "6100", project: "RENO-24" })]);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
    expect(container.querySelector("[data-save-state]")).toHaveTextContent("Unsaved changes");
  });

  it("lists the rows the server refused", async () => {
    const calls: Call[] = [];
    serve(calls, { refuse: true });
    const user = userEvent.setup();
    renderWithIntl(<BudgetGrid org={ORG} id={BUDGET_ID} />);
    const jan = await screen.findByRole("textbox", { name: "Jan 2026, row 1" });
    await user.clear(jan);
    await user.type(jan, "1{Tab}");
    await user.click(screen.getByRole("button", { name: "Save" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Nothing was saved");
    expect(alert).toHaveTextContent("Row 2: bad");
  });

  it("an approved budget is read-only and can go back to draft", async () => {
    const calls: Call[] = [];
    serve(calls, { status: "approved" });
    renderWithIntl(<BudgetGrid org={ORG} id={BUDGET_ID} />);
    expect(await screen.findByRole("note")).toHaveTextContent("set it back to draft");
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Spread evenly" })).toBeNull();
    expect(screen.getByRole("button", { name: "Back to draft" })).toBeEnabled();
    expect(screen.getByText("Approved")).toBeInTheDocument();
  });
});
