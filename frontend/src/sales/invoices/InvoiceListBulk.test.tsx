import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { BulkJob, InvoiceListRow } from "./api";
import { ORG, serveJson } from "./fixtures";
import { InvoiceList } from "./InvoiceList";
import type { ListView } from "./savedViews";

/**
 * D-09-T09 — column chooser, saved view chips, the bulk action bar and keyboard selection:
 * X selects, J/K move, Shift+X selects a range; Send runs the bulk job for exactly the selected
 * invoices and the panel reports every row that didn't succeed; a saved view chip restores its
 * tab, search and columns; "Save view" stores the current tab, search, columns and sort.
 */
afterEach(() => vi.unstubAllGlobals());

const rows: InvoiceListRow[] = Array.from({ length: 6 }, (_, n) => ({
  kind: "invoice",
  id: `aaaaaaaa-0000-4000-8000-00000000000${n + 1}`,
  number: `INV-000${n + 1}`,
  number_display: `INV-000${n + 1}`,
  revision: 0,
  revised: false,
  overdue: false,
  status: "approved",
  status_label: "Approved",
  is_opening: false,
  customer: { id: "c1", name: "ON Customer Ltd" },
  reference: `PO-${n + 1}`,
  date: "2026-09-01",
  due_date: "2026-10-01",
  total: "113.00",
  amount_paid: "0.00",
  amount_due: "113.00",
  url: `/o/${ORG}/sales/invoices/aaaaaaaa-0000-4000-8000-00000000000${n + 1}`,
}));

const VIEW: ListView = {
  id: "v1",
  list: "sales.invoices",
  name: "Overdue, no reference",
  filters: { tab: "overdue", q: "maple" },
  columns: ["number", "customer", "date", "due_date", "total", "amount_due", "status"],
  sort: ["-amount_due"],
  density: "comfortable",
  is_default: false,
};

function job(status: BulkJob["status"], ids: string[]): BulkJob {
  const done = status === "completed";
  return {
    id: "j1",
    action: "send",
    action_label: "Send",
    status,
    total: ids.length,
    counts: {
      pending: done ? 0 : ids.length,
      succeeded: done ? ids.length - 1 : 0,
      skipped: done ? 1 : 0,
      failed: 0,
      cancelled: 0,
    },
    created_at: "2026-09-30T12:00:00Z",
    finished_at: done ? "2026-09-30T12:00:05Z" : null,
    file: null,
    results: `/api/v1/o/${ORG}/invoices/bulk/j1/results`,
    rows: ids.map((id, position) => ({
      position,
      label: `INV-000${position + 1}`,
      invoice: { id, url: "/x" },
      customer: null,
      outcome: done ? (position === 0 ? "skipped" : "succeeded") : "pending",
      reason: done && position === 0 ? "no_recipient" : "",
      message:
        done && position === 0 ? "Nobody at this customer receives emails: add an address." : "",
    })),
  };
}

function serve() {
  const calls: { url: string; method: string; body: unknown }[] = [];
  let sent: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : null;
        calls.push({ url, method, body });
        if (url.includes("/views") && method === "GET") return { body: [VIEW] };
        if (url.includes("/views") && method === "POST")
          return { status: 201, body: { ...VIEW, id: "v2", ...body } };
        if (url.includes("/invoices/bulk/j1")) return { body: job("completed", sent) };
        if (url.includes("/invoices/bulk")) {
          sent = body.invoices;
          return { status: 202, body: job("queued", sent) };
        }
        const tab = new URL(url, "http://x").searchParams.get("tab") ?? "all";
        return {
          body: {
            count: rows.length,
            page: 1,
            pages: 1,
            page_size: 50,
            tab,
            sort: ["-date"],
            show_voided: false,
            as_of: "2026-09-30",
            counts: {},
            tabs: [{ key: "all", label: "All", count: 6, amount: "678.00", gated: false }],
            results: rows,
          },
        };
      }),
    ),
  );
  return calls;
}

const bodyRows = (grid: HTMLElement) =>
  within(grid)
    .getAllByRole("row")
    .filter((r) => r.hasAttribute("data-row-index"));

it("keyboard range selection and bulk send with a result per row", async () => {
  const calls = serve();
  const user = userEvent.setup();
  renderWithIntl(<InvoiceList org={ORG} />);
  const grid = await screen.findByRole("grid", { name: "Invoices" });
  await within(grid).findByRole("link", { name: "INV-0001" });
  bodyRows(grid)[0]!.focus();
  await user.keyboard("x"); // X selects the first row
  await user.keyboard("jj"); // J moves down twice
  await waitFor(() => expect(bodyRows(grid)[2]).toHaveFocus());
  await user.keyboard("{Shift>}X{/Shift}"); // Shift+X: rows 1 to 3
  expect(screen.getByText("3 selected")).toBeInTheDocument();
  await user.keyboard("k"); // K moves up
  await waitFor(() => expect(bodyRows(grid)[1]).toHaveFocus());

  await user.click(screen.getByRole("button", { name: "Send 3 selected invoices" }));
  const started = calls.find((c) => c.url.endsWith("/invoices/bulk") && c.method === "POST");
  expect(started?.body).toEqual({ action: "send", invoices: rows.slice(0, 3).map((r) => r.id) });
  const panel = await screen.findByRole("region", { name: "Bulk action" });
  expect(
    await within(panel).findByText("Send finished: 2 done, 1 skipped, 0 failed.", undefined, {
      timeout: 4000,
    }),
  ).toBeVisible();
  expect(panel).toHaveTextContent("INV-0001: Nobody at this customer receives emails");
  expect(
    within(panel).getByRole("link", { name: "Download every row's result (CSV)" }),
  ).toBeVisible();
  await waitFor(() => expect(screen.queryByText("3 selected")).toBeNull()); // list reloaded
});

it("a saved view chip restores its tab, search and columns; Save view stores the state", async () => {
  const calls = serve();
  const user = userEvent.setup();
  renderWithIntl(<InvoiceList org={ORG} />);
  const chips = await screen.findByRole("group", { name: "Saved views" });
  const chip = await within(chips).findByRole("button", { name: "Overdue, no reference" });
  expect(chip).toHaveAttribute("aria-pressed", "false");
  await user.click(chip);
  expect(chip).toHaveAttribute("aria-pressed", "true");
  await waitFor(() =>
    expect(
      calls.some(
        (c) =>
          c.url.includes("tab=overdue") &&
          c.url.includes("q=maple") &&
          c.url.includes("sort=-amount_due"),
      ),
    ).toBe(true),
  );
  expect(screen.getByRole("tab", { name: /Overdue/ })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("searchbox")).toHaveValue("maple");

  // Column chooser: show the reference column again — the view is now modified.
  await user.click(screen.getByRole("button", { name: "Columns" }));
  await user.click(await screen.findByRole("checkbox", { name: "Reference" }));
  await user.keyboard("{Escape}");
  expect(await screen.findByRole("button", { name: "Update Overdue, no reference" })).toBeVisible();

  await user.click(screen.getByRole("button", { name: "Save view" }));
  await user.type(screen.getByRole("textbox", { name: "View name" }), "Maple overdue");
  await user.click(screen.getByRole("button", { name: "Save" }));
  const saved = calls.find((c) => c.url.includes("/views") && c.method === "POST");
  expect(saved?.body).toMatchObject({
    list: "sales.invoices",
    name: "Maple overdue",
    filters: { tab: "overdue", q: "maple" },
    sort: ["-amount_due"],
  });
  expect((saved?.body as { columns: string[] }).columns).toContain("reference");
  expect(await within(chips).findByRole("button", { name: "Maple overdue" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

it("has no axe violations with rows selected", async () => {
  serve();
  const user = userEvent.setup();
  renderWithIntl(<InvoiceList org={ORG} />);
  const grid = await screen.findByRole("grid", { name: "Invoices" });
  await within(grid).findByRole("link", { name: "INV-0001" });
  await user.click(within(bodyRows(grid)[0]!).getByRole("checkbox"));
  await screen.findByRole("button", { name: "Send 1 selected invoice" });
  await expectNoAxeViolations();
});
