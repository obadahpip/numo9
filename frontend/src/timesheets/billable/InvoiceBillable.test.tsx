import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { InvoiceEditor } from "@/sales/invoices/InvoiceEditor";
import { INVOICE_ID, ORG, invoice, invoiceHandler, serveJson } from "@/sales/invoices/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { ProjectUnbilled } from "./ProjectUnbilled";
import { RENO, list, unbilled } from "./fixtures";

/**
 * J-03-T08 — the invoice editor keeps a billed line's key when it saves (removing the line is
 * what releases its entries), marks billed lines, saves before opening the picker; the project
 * page's unbilled figures and "Invoice unbilled".
 */
afterEach(() => vi.unstubAllGlobals());

const billed = invoice({
  lines: [
    { ...invoice().lines[0]!, id: "line-1", billable_key: null },
    {
      ...invoice().lines[0]!,
      id: "line-2",
      description: "RENO-24 · Demolition — 7:30 h",
      billable_key: "7f1e2d3c-4b5a-4968-8776-655443322110",
    },
  ],
});

it("sends a billed line's key back and marks billed lines", async () => {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson(
        invoiceHandler(calls, (url, method) =>
          url.endsWith(`/invoices/${INVOICE_ID}`) && method === "GET"
            ? { body: billed }
            : url.includes("/billable-items")
              ? { body: list([]) }
              : undefined,
        ),
      ),
    ),
  );
  const { container } = renderWithIntl(<InvoiceEditor org={ORG} id={INVOICE_ID} />);
  expect(await screen.findByRole("heading", { name: "Draft invoice" })).toBeVisible();
  const note = container.querySelector("[data-billed-lines]") as HTMLElement;
  expect(note).toHaveTextContent("1 line carries billed time or expenses.");
  expect(within(note).getByText("Billed")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Save draft" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  const patch = calls.find((c) => c.method === "PATCH")!.body as {
    lines: { billable_key?: string }[];
  };
  expect(patch.lines.map((l) => l.billable_key)).toEqual([
    undefined,
    "7f1e2d3c-4b5a-4968-8776-655443322110",
  ]);
  // "Add billable items" saves the draft first, then opens the picker.
  await userEvent.click(screen.getByRole("button", { name: "Add billable items" }));
  await waitFor(() => expect(calls.filter((c) => c.method === "PATCH")).toHaveLength(2));
  expect(await screen.findByRole("dialog", { name: /Add billable items/ })).toBeVisible();
});

it("shows the project's unbilled work and links Invoice unbilled", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: unbilled() }))));
  const { container } = renderWithIntl(<ProjectUnbilled org={ORG} project={RENO.id} />);
  expect(await screen.findByRole("heading", { name: "Unbilled work" })).toBeVisible();
  expect(container.querySelector("[data-unbilled-time]")).toHaveTextContent("13:30 h · $1,372.50");
  expect(container.querySelector("[data-unbilled-expenses]")).toHaveTextContent("$172.00");
  expect(screen.getByRole("link", { name: "Invoice unbilled" })).toHaveAttribute(
    "href",
    `/o/${ORG}/sales/invoices/new?customer=c-birch&billable=${RENO.id}`,
  );
  await expectNoAxeViolations(container);
});

it("an internal project says how to invoice it", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: unbilled({ customer: null }) }))));
  renderWithIntl(<ProjectUnbilled org={ORG} project={RENO.id} />);
  expect(
    await screen.findByText("Set the project's customer to invoice its time and expenses."),
  ).toBeVisible();
  expect(screen.queryByRole("link", { name: "Invoice unbilled" })).toBeNull();
});
