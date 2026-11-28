import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { GATED, note } from "../credit-notes/fixtures";
import type { InvoiceListRow } from "./api";
import { ORG, serveJson } from "./fixtures";
import { InvoiceList } from "./InvoiceList";

/**
 * D-06-T10, D-09-T08 — the invoices list: every tab (Overdue and Credit notes included) shows the
 * server's count from the same response as the rows; the Credit notes tab lists exactly that many
 * credit notes and the search goes to them too; the Revised badge on revised rows; "Show voided"
 * asks for voided invoices on All; a header click sorts on the server; a package without credit
 * notes keeps the tab and shows the locked panel inside it (gap-14).
 */
afterEach(() => vi.unstubAllGlobals());

function row(over: Partial<InvoiceListRow> = {}): InvoiceListRow {
  const id = over.id ?? "aaaaaaaa-0000-4000-8000-000000000001";
  return {
    kind: "invoice",
    id,
    number: "INV-0001",
    number_display: "INV-0001",
    revision: 0,
    revised: false,
    overdue: false,
    status: "sent",
    status_label: "Sent",
    is_opening: false,
    customer: { id: "c1", name: "ON Customer Ltd" },
    reference: "",
    date: "2026-09-01",
    due_date: "2026-10-01",
    total: "1130.00",
    amount_paid: "0.00",
    amount_due: "1130.00",
    url: `/o/${ORG}/sales/invoices/${id}`,
    ...over,
  };
}

const NOTES = [
  note(),
  note({ id: "cdcdcdcd-0000-4000-8000-000000000002", number: "CN-0002", url: "/x/2" }),
  note({ id: "cdcdcdcd-0000-4000-8000-000000000003", number: "", status: "draft", url: "/x/3" }),
];

const COUNTS: Record<string, number> = {
  all: 9,
  draft: 2,
  awaiting_approval: 1,
  awaiting_payment: 5,
  overdue: 3,
  paid: 1,
  void: 1,
};

function serve({ gated = false } = {}) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        calls.push(url);
        const params = new URL(url, "http://x").searchParams;
        const tab = params.get("tab") ?? "all";
        const q = params.get("q");
        const notes = q ? NOTES.filter((n) => n.number.includes(q)) : NOTES;
        const tabs = Object.keys(COUNTS).map((key) => ({
          key,
          label: key,
          count: COUNTS[key],
          amount: "0.00",
          gated: false,
        }));
        tabs.splice(6, 0, {
          key: "credit_notes",
          label: "Credit notes",
          count: gated ? (null as unknown as number) : notes.length,
          amount: null as unknown as string,
          gated,
        });
        if (tab === "credit_notes" && gated) return { status: 402, body: GATED };
        const results =
          tab === "credit_notes"
            ? notes.map((n) => ({ kind: "credit_note", ...n }))
            : tab === "overdue"
              ? [
                  row({ overdue: true }),
                  row({ id: "i2", number: "INV-0002", number_display: "INV-0002", overdue: true }),
                ]
              : [
                  row(),
                  row({
                    id: "aaaaaaaa-0000-4000-8000-000000000005",
                    number: "101",
                    number_display: "101-1",
                    revision: 1,
                    revised: true,
                  }),
                ];
        return {
          body: {
            count: results.length,
            page: 1,
            pages: 1,
            page_size: 50,
            tab,
            sort: [params.get("sort") ?? "-date"],
            show_voided: params.get("show_voided") === "1",
            as_of: "2026-09-30",
            counts: {},
            tabs,
            results,
          },
        };
      }),
    ),
  );
  return calls;
}

it("shows every tab with the server's count, Overdue and Credit notes included", async () => {
  serve();
  renderWithIntl(<InvoiceList org={ORG} />);
  const tabs = await screen.findByRole("tablist", { name: "Invoices by status, and credit notes" });
  expect(await within(tabs).findByRole("tab", { name: "All (9)" })).toBeVisible();
  expect(within(tabs).getByRole("tab", { name: "Overdue (3)" })).toBeVisible();
  expect(within(tabs).getByRole("tab", { name: "Awaiting payment (5)" })).toBeVisible();
  expect(within(tabs).getByRole("tab", { name: "Credit notes (3)" })).toBeVisible();
  expect(within(tabs).getByRole("tab", { name: "Void (1)" })).toBeVisible();
  const grid = await screen.findByRole("grid", { name: "Invoices" });
  expect(within(grid).getByRole("link", { name: "INV-0001" })).toBeVisible();
  // the revised invoice shows its current number and the Revised badge
  const revised = within(grid).getByRole("link", { name: "101-1" });
  expect(revised.parentElement).toHaveTextContent("101-1Revised");
});

it("the Overdue tab lists overdue rows with the Overdue badge", async () => {
  const calls = serve();
  renderWithIntl(<InvoiceList org={ORG} initialTab="overdue" />);
  const grid = await screen.findByRole("grid", { name: "Invoices" });
  await within(grid).findByRole("link", { name: "INV-0002" });
  expect(within(grid).getAllByText("Overdue")).toHaveLength(2);
  expect(calls.some((url) => url.includes("tab=overdue"))).toBe(true);
});

it("shows the credit notes tab with the list's count and lists that many", async () => {
  const calls = serve();
  renderWithIntl(<InvoiceList org={ORG} />);
  const tabs = await screen.findByRole("tablist", { name: "Invoices by status, and credit notes" });
  const tab = await within(tabs).findByRole("tab", { name: "Credit notes (3)" });
  await userEvent.click(tab);
  const table = await screen.findByRole("table", { name: "Credit notes" });
  expect(within(table).getAllByRole("row")).toHaveLength(1 + 3); // header + the count
  expect(within(table).getByRole("link", { name: "CN-0002" })).toBeVisible();
  await userEvent.type(screen.getByRole("searchbox"), "0002");
  await waitFor(() =>
    expect(within(tabs).getByRole("tab", { name: "Credit notes (1)" })).toBeVisible(),
  );
  await waitFor(() =>
    expect(
      within(screen.getByRole("table", { name: "Credit notes" })).getAllByRole("row"),
    ).toHaveLength(2),
  );
  expect(calls.some((url) => url.includes("tab=credit_notes") && url.includes("q=0002"))).toBe(
    true,
  );
});

it("opens on the credit notes tab from ?tab=credit_notes", async () => {
  serve();
  renderWithIntl(<InvoiceList org={ORG} initialTab="credit_notes" />);
  expect(await screen.findByRole("table", { name: "Credit notes" })).toBeVisible();
  expect(screen.getByRole("tab", { name: "Credit notes (3)" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
});

it("Show voided asks the All tab for voided invoices; a header click sorts on the server", async () => {
  const calls = serve();
  renderWithIntl(<InvoiceList org={ORG} />);
  await screen.findByRole("grid", { name: "Invoices" });
  await userEvent.click(await screen.findByRole("checkbox", { name: "Show voided" }));
  await waitFor(() => expect(calls.some((url) => url.includes("show_voided=1"))).toBe(true));
  await userEvent.click(screen.getByRole("button", { name: /Amount due/ }));
  await waitFor(() => expect(calls.some((url) => url.includes("sort=amount_due"))).toBe(true));
});

it("keeps the tab and shows the locked panel in it without credit notes (gap-14)", async () => {
  serve({ gated: true });
  renderWithIntl(<InvoiceList org={ORG} />);
  const tab = await screen.findByRole("tab", { name: "Credit notes" });
  await userEvent.click(tab);
  expect(
    await screen.findByRole("heading", { name: "Accounting isn't in this organisation's package" }),
  ).toBeVisible();
});
