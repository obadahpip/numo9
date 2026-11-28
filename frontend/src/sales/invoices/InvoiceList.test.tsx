import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { GATED, note } from "../credit-notes/fixtures";
import { ORG, invoice, serveJson } from "./fixtures";
import { InvoiceList } from "./InvoiceList";

/**
 * D-06-T10 — the invoices list's Credit notes tab: its count is the credit notes list's count, and
 * opening it lists exactly that many credit notes; the search goes to the credit notes too; the
 * status tabs show the server's counts; a package without credit notes keeps the tab and shows the
 * locked panel inside it (gap-14).
 */
afterEach(() => vi.unstubAllGlobals());

const NOTES = [
  note(),
  note({ id: "cdcdcdcd-0000-4000-8000-000000000002", number: "CN-0002", url: "/x/2" }),
  note({ id: "cdcdcdcd-0000-4000-8000-000000000003", number: "", status: "draft", url: "/x/3" }),
];

function serve(gated = false) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        calls.push(url);
        if (url.includes("/credit-notes")) {
          if (gated) return { status: 402, body: GATED };
          const q = new URL(url, "http://x").searchParams.get("q");
          const rows = q ? NOTES.filter((n) => n.number.includes(q)) : NOTES;
          return {
            body: { count: rows.length, page: 1, pages: 1, counts: {}, results: rows },
          };
        }
        if (url.includes("/invoices"))
          return {
            body: {
              count: 1,
              page: 1,
              pages: 1,
              counts: {
                draft: 2,
                awaiting_approval: 0,
                approved: 1,
                sent: 1,
                partially_paid: 1,
                paid: 4,
                void: 0,
              },
              results: [invoice({ number: "INV-0001", status: "sent", status_label: "Sent" })],
            },
          };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

it("shows the credit notes tab with the list's count and lists that many", async () => {
  const calls = serve();
  renderWithIntl(<InvoiceList org={ORG} />);
  const tabs = await screen.findByRole("tablist", { name: "Invoices by status, and credit notes" });
  const tab = await within(tabs).findByRole("tab", { name: "Credit notes (3)" });
  expect(within(tabs).getByRole("tab", { name: "Awaiting payment (3)" })).toBeVisible();
  expect(within(tabs).getByRole("tab", { name: "All (9)" })).toBeVisible();
  expect(await screen.findByRole("link", { name: "INV-0001" })).toBeVisible();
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
  expect(calls.some((url) => url.includes("/credit-notes?q=0002"))).toBe(true);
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

it("keeps the tab and shows the locked panel in it without credit notes (gap-14)", async () => {
  serve(true);
  renderWithIntl(<InvoiceList org={ORG} />);
  const tab = await screen.findByRole("tab", { name: "Credit notes" });
  await userEvent.click(tab);
  expect(
    await screen.findByRole("heading", { name: "Accounting isn't in this organisation's package" }),
  ).toBeVisible();
});
