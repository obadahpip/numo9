import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { CustomerCreditsList } from "./CustomerCreditsList";
import {
  BANK_ID,
  CREDIT_ID,
  CUSTOMER,
  OPEN_INVOICES,
  ORG,
  credit,
  paymentHandler,
  serveJson,
  type Call,
} from "./fixtures";

/**
 * D-05-T11 — customer credits: the list with what each credit has left; **Apply** sends every
 * invoice with an amount in one request and the invoices then owe less (the panel reloads them —
 * acceptance: applying a credit reduces the invoice balance); amounts above an invoice's balance or
 * above what the credit has left are flagged first; **Refund** pays it back from a bank account.
 */
afterEach(() => vi.unstubAllGlobals());

function serve() {
  const calls: Call[] = [];
  let applied = false;
  const handler = paymentHandler(calls, (url, method) => {
    if (url.endsWith(`/credits/${CREDIT_ID}/invoices`))
      return {
        body: {
          remaining: applied ? "37.00" : "150.00",
          results: applied
            ? [{ ...OPEN_INVOICES[1]!, amount_due: "200.00" }, OPEN_INVOICES[2]!].map((row, i) =>
                i === 0 ? row : { ...row, amount_due: "339.00" },
              )
            : OPEN_INVOICES,
        },
      };
    if (url.endsWith("/apply") && method === "POST") {
      applied = true;
      return { body: credit({ applied: "113.00", remaining: "37.00" }) };
    }
    if (url.endsWith("/refund") && method === "POST")
      return { body: credit({ refunded: "150.00", remaining: "0.00" }) };
    if (url.includes("/credits?"))
      return {
        body: {
          count: 1,
          page: 1,
          pages: 1,
          total_remaining: applied ? "37.00" : "150.00",
          results: [credit(applied ? { applied: "113.00", remaining: "37.00" } : {})],
        },
      };
    return undefined;
  });
  vi.stubGlobal("fetch", vi.fn(serveJson(handler)));
  return calls;
}

it("lists the customer's credits with what is left", async () => {
  const calls = serve();
  renderWithIntl(<CustomerCreditsList org={ORG} customer={CUSTOMER} />);
  const row = await waitFor(() => {
    const found = document.querySelector(`[data-credit="${CREDIT_ID}"]`);
    if (!found) throw new Error("not yet");
    return found as HTMLElement;
  });
  expect(within(row).getByRole("link", { name: "Overpayment" })).toBeVisible();
  expect(row.querySelector("[data-left]")).toHaveTextContent("$150.00");
  expect(document.querySelector("[data-total-left]")).toHaveTextContent("Credit left: $150.00");
  expect(calls[0]!.url).toContain(`status=open&customer=${CUSTOMER}`);
});

it("applies a credit to an invoice, which then owes less", async () => {
  const calls = serve();
  renderWithIntl(<CustomerCreditsList org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: "Apply to invoices" }));
  const panel = await screen.findByRole("region", { name: "Apply Maple Dental's credit" });
  const first = await within(panel).findByRole("textbox", { name: "Credit to apply to INV-0101" });
  await userEvent.type(first, "113.01");
  expect(within(panel).getByRole("alert")).toHaveTextContent("INV-0101 owes only $113.00.");
  await userEvent.clear(first);
  await userEvent.type(first, "113");
  await userEvent.type(
    within(panel).getByRole("textbox", { name: "Credit to apply to INV-0102" }),
    "40",
  );
  expect(within(panel).getByRole("alert")).toHaveTextContent("more than the $150.00");
  await userEvent.clear(
    within(panel).getByRole("textbox", { name: "Credit to apply to INV-0102" }),
  );
  expect(panel.querySelector("[data-apply-total]")).toHaveTextContent(
    "To apply: $113.00 of $150.00",
  );
  await userEvent.click(within(panel).getByRole("button", { name: "Apply credit" }));
  expect(
    await within(panel).findByText(
      "Applied $113.00 to 1 invoice: what they owe went down by that much.",
    ),
  ).toBeVisible();
  expect(calls.find((c) => c.url.endsWith("/apply"))!.body).toEqual({
    applications: [{ invoice: OPEN_INVOICES[0]!.id, amount: "113.00" }],
  });
  // the panel reloads the invoices: INV-0101 is paid and gone, the rest owe what they did
  await waitFor(() =>
    expect(
      within(panel).queryByRole("textbox", { name: "Credit to apply to INV-0101" }),
    ).toBeNull(),
  );
  expect(panel.querySelector("[data-apply-total]")).toHaveTextContent("of $37.00");
  const row = document.querySelector(`[data-credit="${CREDIT_ID}"]`) as HTMLElement;
  await waitFor(() => expect(row.querySelector("[data-left]")).toHaveTextContent("$37.00"));
});

it("refunds a credit from a bank account", async () => {
  const calls = serve();
  renderWithIntl(<CustomerCreditsList org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: "Refund" }));
  const form = await screen.findByRole("region", { name: "Refund Maple Dental's credit" });
  const bank = within(form).getByRole("combobox", { name: "Paid from" });
  await waitFor(() => expect(bank).toHaveValue(BANK_ID));
  expect(within(form).getByRole("textbox", { name: "Amount" })).toHaveValue("150.00");
  await userEvent.type(within(form).getByRole("textbox", { name: "Reference" }), "EFT 88");
  await userEvent.click(within(form).getByRole("button", { name: "Record refund" }));
  expect(await within(form).findByText("Refund of $150.00 recorded.")).toBeVisible();
  expect(calls.find((c) => c.url.endsWith("/refund"))!.body).toMatchObject({
    bank_account: BANK_ID,
    amount: "150.00",
    reference: "EFT 88",
  });
});
