import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import {
  BANK_ID,
  CREDIT_ID,
  EXPENSE,
  OPEN_BILLS,
  ORG,
  SUPPLIER,
  creditHandler,
  serveJson,
} from "./fixtures";
import { SupplierCreditEditor } from "./SupplierCreditEditor";
import { SupplierCreditList } from "./SupplierCreditList";

/**
 * E-03-T09 — the supplier credit editor and its apply panel: a credit is entered on the bill's grid
 * and approved (saved, then approved, in one click); an approved credit is applied to **two bills
 * in one flow** (one request with both amounts); an amount above a bill's balance or a total above
 * what is left is flagged before anything is sent; a refund is recorded into a bank account.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(extra?: Parameters<typeof creditHandler>[1]) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(serveJson(creditHandler(calls, extra))));
  return calls;
}

it("enters a credit on the bill grid and approves it", async () => {
  const calls = serve();
  const navigate = vi.fn();
  renderWithIntl(<SupplierCreditEditor org={ORG} navigate={navigate} />);
  const form = await screen.findByRole("form", { name: "New supplier credit" });
  const supplier = within(form).getByRole("combobox", { name: "Supplier" });
  await waitFor(() => expect(within(supplier).getAllByRole("option")).toHaveLength(2));
  await userEvent.selectOptions(supplier, SUPPLIER);
  await userEvent.type(
    within(form).getByRole("textbox", { name: "Supplier's credit note number" }),
    "CN-77",
  );
  await userEvent.type(screen.getByRole("textbox", { name: "Description, line 1" }), "Returned");
  await userEvent.type(screen.getByRole("textbox", { name: "Unit cost, line 1" }), "400");
  await userEvent.click(within(form).getByRole("button", { name: "Approve" }));
  await waitFor(() =>
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/purchases/supplier-credits/${CREDIT_ID}`),
  );
  const created = calls.find((c) => c.method === "POST" && c.url.endsWith("/supplier-credits"))!;
  expect(created.body).toMatchObject({
    supplier: SUPPLIER,
    supplier_reference: "CN-77",
    lines: [{ description: "Returned", unit_price: "400.00", account: EXPENSE }],
  });
  expect(calls.some((c) => c.url.endsWith(`/${CREDIT_ID}/approve`))).toBe(true);
  expect(await screen.findByText(/input tax credits are reversed/)).toBeVisible();
  expect(await screen.findByRole("region", { name: "Apply to bills" })).toBeVisible();
});

it("applies the credit to two bills in one flow", async () => {
  const calls = serve();
  renderWithIntl(<SupplierCreditEditor org={ORG} id={CREDIT_ID} />);
  const panel = await screen.findByRole("region", { name: "Apply to bills" });
  const first = await within(panel).findByRole("textbox", {
    name: "Amount to apply to BILL-0011",
  });
  const second = within(panel).getByRole("textbox", { name: "Amount to apply to BILL-0012" });
  await userEvent.type(first, "300.01");
  expect(within(panel).getByRole("alert")).toHaveTextContent("BILL-0011 owes only");
  expect(within(panel).getByRole("button", { name: "Apply" })).toBeDisabled();
  await userEvent.clear(first);
  await userEvent.type(first, "300");
  await userEvent.type(second, "150");
  expect(within(panel).getByRole("alert")).toHaveTextContent("more than the");
  await userEvent.clear(second);
  await userEvent.type(second, "50");
  expect(panel.querySelector("[data-apply-total]")).toHaveTextContent("350.00");
  await userEvent.click(within(panel).getByRole("button", { name: "Apply" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/apply"))).toBe(true));
  const applied = calls.filter((c) => c.url.endsWith("/apply"));
  expect(applied).toHaveLength(1);
  expect(applied[0]!.body).toEqual({
    applications: [
      { bill: OPEN_BILLS[0]!.id, amount: "300.00" },
      { bill: OPEN_BILLS[1]!.id, amount: "50.00" },
    ],
  });
  expect(await screen.findByText("Applied to 2 bills.")).toBeVisible();
  const list = document.querySelector("[data-applications]") as HTMLElement;
  expect(within(list).getByRole("link", { name: "BILL-0011" })).toBeVisible();
  expect(within(list).getByRole("link", { name: "BILL-0012" })).toBeVisible();
});

it("records a refund into a bank account", async () => {
  const calls = serve();
  renderWithIntl(<SupplierCreditEditor org={ORG} id={CREDIT_ID} />);
  const form = await screen.findByRole("region", { name: "Record a refund" });
  const bank = within(form).getByRole("combobox", { name: "Received into" });
  await waitFor(() => expect(within(bank).getAllByRole("option")).toHaveLength(2));
  await userEvent.selectOptions(bank, BANK_ID);
  await userEvent.type(within(form).getByRole("textbox", { name: "Reference" }), "EFT 123");
  await userEvent.click(within(form).getByRole("button", { name: "Record refund" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/refund"))).toBe(true));
  expect(calls.find((c) => c.url.endsWith("/refund"))!.body).toMatchObject({
    bank_account: BANK_ID,
    amount: "400.00",
    reference: "EFT 123",
  });
});

it("lists supplier credits", async () => {
  serve();
  renderWithIntl(<SupplierCreditList org={ORG} />);
  expect(await screen.findByRole("link", { name: "CN-77" })).toBeVisible();
  expect(screen.getByText("Approved")).toBeVisible();
});
