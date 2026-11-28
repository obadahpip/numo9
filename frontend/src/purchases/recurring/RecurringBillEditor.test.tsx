import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { PLACEHOLDERS } from "@/documents/recurring/RecurringParts";
import { renderWithIntl } from "@/test/intl";

import {
  EXPENSE,
  ORG,
  SUPPLIER,
  TEMPLATE_ID,
  recurringBillHandler,
  serveJson,
  template,
} from "./fixtures";
import { RecurringBillEditor } from "./RecurringBillEditor";
import { RecurringBillScreen } from "./RecurringBillScreen";

/**
 * E-03-T08 — the recurring bill template editor, built from the recurring invoice editor's shared
 * parts (the same schedule panel, mode choice, placeholder hint, tabs and history): a monthly rent
 * is a name, a supplier, a supplier invoice number pattern, a line and Save; a saved template opens
 * with its schedule, mode and lines and pauses; the preview shows the supplier invoice number the
 * next bill will get; the history lists generated bills and skipped dates.
 */
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn(), push: vi.fn() }) }));
afterEach(() => vi.unstubAllGlobals());

function serve(extra?: Parameters<typeof recurringBillHandler>[1]) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(serveJson(recurringBillHandler(calls, extra))));
  return calls;
}

it("creates a monthly rent bill with a supplier invoice number pattern", async () => {
  const calls = serve();
  const navigate = vi.fn();
  renderWithIntl(<RecurringBillEditor org={ORG} navigate={navigate} />);
  const form = await screen.findByRole("form", { name: "New recurring bill" });
  const supplier = within(form).getByRole("combobox", { name: "Supplier" });
  await waitFor(() => expect(within(supplier).getAllByRole("option")).toHaveLength(2));
  await userEvent.type(within(form).getByRole("textbox", { name: /^Name/ }), "Rent");
  await userEvent.selectOptions(supplier, SUPPLIER);
  await userEvent.type(
    within(form).getByRole("textbox", { name: /^Supplier invoice number/ }),
    "RENT-{{{{month}}-{{{{year}}",
  );
  await userEvent.type(
    screen.getByRole("textbox", { name: "Description, line 1" }),
    "Rent {{{{month}}",
  );
  await userEvent.type(screen.getByRole("textbox", { name: "Unit cost, line 1" }), "2500");
  await userEvent.click(screen.getByRole("radio", { name: /^Approve/ }));
  expect(await screen.findByText("Next 6 bill dates")).toBeVisible();
  await waitFor(() => expect(form.querySelectorAll("[data-date]")).toHaveLength(6));
  for (const token of PLACEHOLDERS) expect(screen.getByText(token)).toBeVisible();
  await userEvent.click(within(form).getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/purchases/recurring-bills/${TEMPLATE_ID}`),
  );
  const created = calls.find((c) => c.method === "POST" && c.url.endsWith("/recurring-bills"))!;
  expect(created.body).toMatchObject({
    name: "Rent",
    supplier: SUPPLIER,
    supplier_invoice_no: "RENT-{{month}}-{{year}}",
    rrule: "FREQ=MONTHLY;INTERVAL=1",
    mode: "approve",
    end_date: null,
    lines: [{ description: "Rent {{month}}", unit_price: "2500.00", account: EXPENSE }],
  });
  expect((created.body as { lines: object[] }).lines[0]).not.toHaveProperty("po_line");
  const schedule = calls.find((c) => c.url.endsWith("/recurring-bills/schedule"))!;
  expect(schedule.body).toMatchObject({ rrule: "FREQ=MONTHLY;INTERVAL=1", count: 6 });
  expect(await screen.findByText(/Changes apply to the next bills only/)).toBeVisible();
}, 20_000);

it("opens a saved template, pauses it and flags an unknown placeholder", async () => {
  const calls = serve((url, method) =>
    url.endsWith(`/recurring-bills/${TEMPLATE_ID}`) && method === "GET"
      ? { body: template({ unknown_placeholders: ["mnth"] }) }
      : undefined,
  );
  renderWithIntl(<RecurringBillEditor org={ORG} id={TEMPLATE_ID} />);
  expect(await screen.findByRole("heading", { name: "Recurring bill Office rent" })).toBeVisible();
  expect(screen.getByRole("textbox", { name: "Description, line 1" })).toHaveValue(
    "Rent — {{month}} {{year}}",
  );
  expect(screen.getByRole("radio", { name: /^Save as a draft/ })).toBeChecked();
  expect(screen.getByText("Not a placeholder, left as typed: mnth")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Pause" }));
  expect(await screen.findByRole("button", { name: "Resume" })).toBeVisible();
  expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/pause"))).toBe(true);
});

it("previews the next bill and lists the history", async () => {
  serve();
  renderWithIntl(<RecurringBillScreen org={ORG} id={TEMPLATE_ID} />);
  const preview = await screen.findByRole("region", { name: "Preview next bill" });
  await waitFor(() =>
    expect(preview.querySelector("[data-preview-invoice-no]")).toHaveTextContent("RENT-July-2026"),
  );
  await userEvent.click(screen.getByRole("tab", { name: "Generated bills" }));
  const history = await screen.findByRole("region", { name: "Generated bills and skipped dates" });
  expect(within(history).getByText("1 bill, 1 skipped")).toBeVisible();
  expect(within(history).getByRole("link", { name: "Draft" })).toBeVisible();
  expect(within(history).getByText("The AP lock date is 31 May 2026.")).toBeVisible();
});
