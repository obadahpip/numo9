// Y-02-T16 — invoice create through the real routes (RNTL + MSW, the Detox row's steps): the
// customer picker (search, create new with name / email / province), the line editor sheet
// (item search fills description and price; quantity, price, discount), the tax preview from the
// server (POST tax/resolve → the G-02 code, POST documents/sales/calculate → the totals): an
// Ontario customer shows HST 13 %; due date chips from the payment terms; Save draft goes
// through the "invoice-draft" send-queue job: one POST with an Idempotency-Key, a dropped
// connection keeps the draft and sends it ONCE when back (same key), a refusal stays in the form.
import { onlineManager } from "@tanstack/react-query";
import { act, configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { dueDateFor } from "@/features/sales/invoices/editorApi";
import { getSendQueue } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  CUSTOMER_IDS,
  HST_ON,
  ITEM_ID,
  NET_30,
  REVENUE_ID,
  editorEndpoints,
  editorRequests,
  type EditorRequests,
} from "@/test/invoiceEditor";
import { invoiceDetail, invoiceEndpoints } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

const birch = organisation();
const NEW_ID = "a1111111-1111-4111-8111-000000000201";
let requests: EditorRequests;
let created: { body: Record<string, unknown>; key: string | null }[];

beforeEach(async () => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  await getSendQueue().clear();
  requests = editorRequests();
  created = [];
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    ...editorEndpoints(requests),
    ...invoiceEndpoints({
      detail: invoiceDetail({ id: NEW_ID, status: "draft", number: "", number_display: "" }),
    }),
    http.post(apiUrl("/api/v1/o/:org/invoices"), async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      created.push({ body, key: request.headers.get("Idempotency-Key") });
      return HttpResponse.json({ id: NEW_ID, status: "draft", total: "1130.00" }, { status: 201 });
    }),
  );
});

afterEach(async () => {
  await goOnline(true);
  onlineManager.setOnline(true);
});

async function openCreate(locale: "en-CA" | "fr-CA" = "en-CA") {
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/invoices/new", locale });
  await screen.findByTestId("invoice-create");
  return app;
}

async function pickMaple() {
  await fireEvent.press(screen.getByTestId("invoice-customer"));
  const picker = await screen.findByTestId("customer-picker");
  await fireEvent.press(await within(picker).findByTestId(`customer-option-${CUSTOMER_IDS.maple}`));
  await waitFor(() =>
    expect(
      within(screen.getByTestId("invoice-customer")).getByText("Maple Leaf Supply"),
    ).toBeTruthy(),
  );
}

async function addLine(description: string, quantity: string, price: string) {
  await fireEvent.press(screen.getByTestId("invoice-add-line"));
  const sheet = await screen.findByTestId("line-editor");
  await fireEvent.changeText(within(sheet).getByTestId("line-description"), description);
  await fireEvent.changeText(within(sheet).getByTestId("line-quantity"), quantity);
  await fireEvent.changeText(within(sheet).getByTestId("line-price"), price);
  await fireEvent.press(within(sheet).getByTestId("line-save"));
  await waitFor(() => expect(screen.queryByTestId("line-form")).toBeNull());
}

async function totalsShown(total: string) {
  await waitFor(() =>
    expect(within(screen.getByTestId("invoice-preview-total")).getByText(total)).toBeTruthy(),
  );
}

test("Ontario customer → the server's preview shows HST 13 %", async () => {
  await openCreate();
  await pickMaple();
  await addLine("Brake service", "10", "100.00");
  await totalsShown("$1,130.00");
  const tax = screen.getByTestId("invoice-preview-tax-hst_on");
  expect(within(tax).getByText("HST (ON) 13 %")).toBeTruthy();
  expect(within(tax).getByText("$130.00")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-form-line-0")).getByText(/Tax HST ON/)).toBeTruthy();
  // The tax code came from the place-of-supply resolver for this customer and line …
  expect(requests.resolve.at(-1)).toMatchObject({
    side: "sales",
    contact: CUSTOMER_IDS.maple,
    lines: [{ account: REVENUE_ID }],
  });
  // … and the totals from the server's calculator with that code.
  expect(requests.calculate.at(-1)).toMatchObject({
    kind: "invoice",
    contact: CUSTOMER_IDS.maple,
    lines: [{ quantity: "10", unit_price: "100.00", tax_code: HST_ON, account: REVENUE_ID }],
  });
});

test("customer picker: search, then create a new customer with name, email and province", async () => {
  await openCreate();
  await fireEvent.press(screen.getByTestId("invoice-customer"));
  const picker = await screen.findByTestId("customer-picker");
  await fireEvent.changeText(within(picker).getByTestId("customer-search"), "lake");
  await waitFor(() => expect(requests.contacts.at(-1)?.get("q")).toBe("lake"));
  expect(requests.contacts.at(-1)?.get("role")).toBe("customer");
  expect(await within(picker).findByText("Lakeside Outfitters")).toBeTruthy();

  await fireEvent.press(within(picker).getByTestId("customer-new"));
  await fireEvent.press(within(picker).getByTestId("customer-new-save"));
  expect(within(picker).getByText("Enter the customer's name.")).toBeTruthy();
  expect(
    within(picker).getByText("Choose the customer's province: it sets the GST/HST."),
  ).toBeTruthy();
  expect(requests.created).toHaveLength(0);

  await fireEvent.changeText(within(picker).getByTestId("customer-new-name"), "Cedar Cafe");
  await fireEvent.changeText(within(picker).getByTestId("customer-new-email"), "owner@cedar.ca");
  await fireEvent.press(within(picker).getByTestId("customer-new-province"));
  await fireEvent.press(await screen.findByText("Ontario"));
  await fireEvent.press(within(picker).getByTestId("customer-new-save"));
  await waitFor(() => expect(requests.created).toHaveLength(1));
  expect(requests.created[0]).toEqual({
    display_name: "Cedar Cafe",
    roles: ["customer"],
    people: [{ email: "owner@cedar.ca", is_primary: true, include_in_emails: true }],
    addresses: [{ kind: "billing", country: "CA", province: "ON" }],
  });
  await waitFor(() =>
    expect(within(screen.getByTestId("invoice-customer")).getByText("Cedar Cafe")).toBeTruthy(),
  );
  await addLine("Catering", "1", "200.00");
  await totalsShown("$226.00"); // the new Ontario customer: HST 13 %
});

test("line editor: item search fills description and price; discount; edit and remove", async () => {
  await openCreate();
  await pickMaple();
  await fireEvent.press(screen.getByTestId("invoice-add-line"));
  const sheet = await screen.findByTestId("line-editor");
  await fireEvent.press(within(sheet).getByTestId("line-item"));
  await fireEvent.changeText(within(sheet).getByTestId("line-item-search"), "brake");
  await fireEvent.press(await within(sheet).findByTestId(`line-item-${ITEM_ID}`));
  await waitFor(() =>
    expect(within(sheet).getByTestId("line-description").props.value).toBe(
      "Brake service (per hour)",
    ),
  );
  expect(within(sheet).getByTestId("line-price").props.value).toBe("100.00");
  expect(requests.items.at(-1)?.get("sold")).toBe("true");
  expect(requests.prices.at(-1)?.get("item")).toBe(ITEM_ID);
  expect(requests.prices.at(-1)?.get("contact")).toBe(CUSTOMER_IDS.maple);

  await fireEvent.changeText(within(sheet).getByTestId("line-quantity"), "0");
  await fireEvent.press(within(sheet).getByTestId("line-save"));
  expect(within(sheet).getByText("Enter a quantity above 0.")).toBeTruthy();
  await fireEvent.changeText(within(sheet).getByTestId("line-quantity"), "2,5");
  await fireEvent.press(within(sheet).getByTestId("line-discount-type-percent"));
  await fireEvent.changeText(within(sheet).getByTestId("line-discount"), "10");
  await fireEvent.press(within(sheet).getByTestId("line-save"));
  await waitFor(() => expect(requests.calculate.at(-1)).toBeTruthy());
  await waitFor(() =>
    expect(requests.calculate.at(-1)).toMatchObject({
      lines: [{ quantity: "2.5", discount_type: "percent", discount_value: "10" }],
    }),
  );

  await fireEvent.press(screen.getByTestId("invoice-form-line-0"));
  await fireEvent.press(await screen.findByTestId("line-remove"));
  expect(await screen.findByTestId("invoice-no-lines")).toBeTruthy();
});

test("due date chips: Net 30 shows and sends the date 30 days after the invoice date", async () => {
  await openCreate();
  await pickMaple();
  await addLine("Brake service", "10", "100.00");
  expect(screen.getByTestId("invoice-due-date")).toHaveTextContent(
    "The due date follows the customer's payment terms.",
  );
  await fireEvent.press(await screen.findByTestId(`due-chip-${NET_30}`));
  await totalsShown("$1,130.00");
  await fireEvent.press(screen.getByTestId("invoice-save-draft"));
  await waitFor(() => expect(created).toHaveLength(1));
  const body = created[0]!.body as { date: string; due_date: string; terms: string };
  expect(body.terms).toBe(NET_30);
  expect(body.due_date).toBe(dueDateFor(body.date, "days_after_document", 30));
});

test("due dates follow the server's four rules", () => {
  expect(dueDateFor("2026-06-15", "days_after_document", 30)).toBe("2026-07-15");
  expect(dueDateFor("2026-06-15", "days_after_document", 0)).toBe("2026-06-15");
  expect(dueDateFor("2026-01-20", "days_after_month_end", 0)).toBe("2026-01-31");
  expect(dueDateFor("2026-01-20", "days_after_month_end", 15)).toBe("2026-02-15");
  expect(dueDateFor("2026-01-20", "day_of_following_month", 31)).toBe("2026-02-28");
  expect(dueDateFor("2026-12-05", "day_of_following_month", 10)).toBe("2027-01-10");
  expect(dueDateFor("2026-03-05", "day_of_current_month", 20)).toBe("2026-03-20");
  expect(dueDateFor("2026-03-25", "day_of_current_month", 20)).toBe("2026-04-20");
});

test("save draft online: one POST with an Idempotency-Key, the server's codes, then the detail", async () => {
  const app = await openCreate();
  await fireEvent.press(screen.getByTestId("invoice-save-draft"));
  expect(screen.getByText("Choose the customer first.")).toBeTruthy();
  expect(screen.getByText("Add at least one line.")).toBeTruthy();
  await pickMaple();
  await addLine("Brake service", "10", "100.00");
  await totalsShown("$1,130.00");
  await fireEvent.press(screen.getByTestId("invoice-save-draft"));
  await waitFor(() => expect(created).toHaveLength(1));
  expect(created[0]!.key).toBeTruthy();
  expect(created[0]!.body).toMatchObject({
    customer: CUSTOMER_IDS.maple,
    tax_mode: "exclusive",
    lines: [
      {
        description: "Brake service",
        quantity: "10",
        unit_price: "100.00",
        account: REVENUE_ID,
        tax_code: HST_ON,
        discount_type: "none",
      },
    ],
  });
  expect(await screen.findByText("Draft saved.")).toBeTruthy();
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${NEW_ID}`));
  expect(getSendQueue().getJobs()[0]).toMatchObject({ type: "invoice-draft", status: "done" });
});

test("connection drops while saving: kept on the phone, sent ONCE when back online", async () => {
  let attempts = 0;
  const keys: (string | null)[] = [];
  server.use(
    http.post(apiUrl("/api/v1/o/:org/invoices"), async ({ request }) => {
      attempts += 1;
      keys.push(request.headers.get("Idempotency-Key"));
      if (attempts === 1) return HttpResponse.error(); // the connection drops
      return HttpResponse.json({ id: NEW_ID, status: "draft" }, { status: 201 });
    }),
  );
  const app = await openCreate();
  await pickMaple();
  await addLine("Brake service", "10", "100.00");
  await totalsShown("$1,130.00");
  await fireEvent.press(screen.getByTestId("invoice-save-draft"));
  expect(
    await screen.findByText(
      "No connection: the draft is saved on this phone and is sent when you're back online.",
    ),
  ).toBeTruthy();
  await waitFor(() => expect(app.getPathname()).not.toBe("/invoices/new"));
  const [job] = getSendQueue().getJobs();
  expect(job).toMatchObject({ type: "invoice-draft", status: "pending" });
  expect(job!.payload).toMatchObject({ customer: CUSTOMER_IDS.maple });

  setNetworkOnline(true);
  await act(async () => {
    await getSendQueue().flush({ resetBackoff: true });
  });
  expect(attempts).toBe(2);
  expect(keys[1]).toBe(keys[0]); // the same Idempotency-Key: the server makes one draft
  expect(getSendQueue().getJobs()[0]).toMatchObject({ status: "done" });
  await act(async () => {
    await getSendQueue().flush({ resetBackoff: true });
  });
  expect(attempts).toBe(2); // never sent twice
});

test("the server refuses: the draft stays in the form with its message, nothing queued", async () => {
  server.use(
    http.post(apiUrl("/api/v1/o/:org/invoices"), () =>
      HttpResponse.json(
        { due_date: ["The due date is before the invoice date."] },
        { status: 400 },
      ),
    ),
  );
  await openCreate();
  await pickMaple();
  await addLine("Brake service", "10", "100.00");
  await totalsShown("$1,130.00");
  await fireEvent.press(screen.getByTestId("invoice-save-draft"));
  expect(await screen.findByTestId("invoice-form-error")).toHaveTextContent(
    /The due date is before the invoice date/,
  );
  expect(screen.getByTestId("invoice-create")).toBeTruthy();
  expect(getSendQueue().getJobs()).toHaveLength(0);
});

test("fr-CA: the form and the tax preview in Canadian French", async () => {
  await openCreate("fr-CA");
  expect(screen.getByText("Choisir un client")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("invoice-customer"));
  const picker = await screen.findByTestId("customer-picker");
  await fireEvent.press(await within(picker).findByTestId(`customer-option-${CUSTOMER_IDS.maple}`));
  await addLine("Freins", "10", "100,00");
  await totalsShown("1 130,00 $");
  expect(
    within(screen.getByTestId("invoice-preview-tax-hst_on")).getByText("130,00 $"),
  ).toBeTruthy();
  expect(screen.getByText("Enregistrer le brouillon")).toBeTruthy();
});
