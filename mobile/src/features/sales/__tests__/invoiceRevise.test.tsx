// Y-02-T18 — edit → revision (RNTL + MSW; the server's answers in the real revisions API shapes —
// the backend's test_invoice_revisions_api proves the endpoint produces 101-1 with AR −113.00):
// the exit demo — invoice 101 (Sent, 10 h × $100.00 + HST = $1,130.00) edited to 9 h → the
// ConfirmSheet says "Saving creates revision 101-1…", $1,130.00 → $1,017.00, AR −$113.00 →
// saved against If-Match "v3" → the detail; a reason is required; 409 → the latest version is
// loaded with the §3.5 message; a filed GST/HST period shows the period and saves as a late
// adjustment; payments stay allocated (over-payment → customer credit); a draft is saved in place
// (PATCH with its version); online-only.
import { onlineManager } from "@tanstack/react-query";
import { configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  CUSTOMER_IDS,
  HST_ON,
  REVENUE_ID,
  editorEndpoints,
  editorRequests,
} from "@/test/invoiceEditor";
import { INVOICE_IDS, invoiceDetail, invoiceEndpoints } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline } from "@/test/net";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

const birch = organisation();
const ID = INVOICE_IDS.revised;

/** Invoice 101 as first approved: 10 × $100.00 + HST 13 % = $1,130.00, version 3. */
function invoice101(overrides: Parameters<typeof invoiceDetail>[0] = {}) {
  return invoiceDetail({
    id: ID,
    number: "101",
    number_display: "101",
    revision: 0,
    customer: { id: CUSTOMER_IDS.maple, name: "Maple Leaf Supply" },
    subtotal: "1000.00",
    tax_total: "130.00",
    total: "1130.00",
    amount_due: "1130.00",
    version: 3,
    lines: [
      {
        id: "l-1",
        position: 0,
        item: null,
        description: "Brake service",
        quantity: "10.0000",
        unit_price: "100.0000",
        discount_type: "none",
        discount_value: "0.0000",
        tax_code: { id: HST_ON, code: "HST ON" },
        account: { id: REVENUE_ID, code: "4000", name: "Sales" },
        tax_overridden: false,
        net: "1000.00",
        tax_amount: "130.00",
        amount: "1130.00",
      },
    ],
    taxes: [{ key: "hst_on", name: "HST (ON) 13 %", amount: "130.00" }],
    ...overrides,
  });
}

/** POST revisions/preview — revisions_api.preview_revision's answer for 10 h → 9 h. */
const PREVIEW_101_1 = {
  revision: 1,
  number_display: "101-1",
  totals: {
    subtotal: { before: "1000.00", after: "900.00", delta: "-100.00" },
    tax_total: { before: "130.00", after: "117.00", delta: "-13.00" },
    total: { before: "1130.00", after: "1017.00", delta: "-113.00" },
  },
  ar: {
    customer: { id: CUSTOMER_IDS.maple, name: "Maple Leaf Supply" },
    before: "1130.00",
    after: "1017.00",
    delta: "-113.00",
  },
  tax: [{ account: "2200", name: "GST/HST payable", role: "gst_hst_payable", delta: "-13.00" }],
  journals: {
    reverses: { id: "je-1", number: "JE-0007" },
    posts: { number: "JE-0012", lines: [] },
  },
  credit_released: "0.00",
  status_after: "sent",
  late_adjustment: false,
  changes: { "lines[1]": {} },
};

let current: ReturnType<typeof invoiceDetail>;
let previews: { body: Record<string, unknown>; ifMatch: string | null }[];
let saves: { body: Record<string, unknown>; ifMatch: string | null }[];
let detailGets: number;

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  current = invoice101();
  previews = [];
  saves = [];
  detailGets = 0;
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    ...editorEndpoints(editorRequests()),
    ...invoiceEndpoints({
      detail: () => {
        detailGets += 1;
        return current;
      },
    }),
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/revisions/preview"), async ({ request }) => {
      previews.push({
        body: (await request.json()) as Record<string, unknown>,
        ifMatch: request.headers.get("If-Match"),
      });
      return HttpResponse.json(PREVIEW_101_1);
    }),
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/revisions"), async ({ request }) => {
      saves.push({
        body: (await request.json()) as Record<string, unknown>,
        ifMatch: request.headers.get("If-Match"),
      });
      current = invoiceDetail({
        ...invoice101(),
        number_display: "101-1",
        revision: 1,
        total: "1017.00",
        version: 4,
      });
      return HttpResponse.json(
        {
          revision: {
            id: "r-1",
            revision: 1,
            number_display: "101-1",
            current: true,
            total: "1017.00",
            tax_total: "117.00",
            reason: "Price correction",
          },
          invoice: current,
        },
        { status: 201, headers: { ETag: '"v4"' } },
      );
    }),
  );
});

afterEach(async () => {
  await goOnline(true);
  onlineManager.setOnline(true);
});

async function openEdit() {
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: `/invoices/${ID}/edit` });
  await screen.findByTestId("invoice-edit");
  return app;
}

async function changeQuantity(quantity: string) {
  await fireEvent.press(screen.getByTestId("invoice-form-line-0"));
  const sheet = await screen.findByTestId("line-editor");
  await fireEvent.changeText(within(sheet).getByTestId("line-quantity"), quantity);
  await fireEvent.press(within(sheet).getByTestId("line-save"));
  await waitFor(() => expect(screen.queryByTestId("line-form")).toBeNull());
}

async function totals(total: string) {
  await waitFor(() =>
    expect(within(screen.getByTestId("invoice-preview-total")).getByText(total)).toBeTruthy(),
  );
}

test("exit demo: 1,130.00 → 1,017.00 shows 101-1 with AR −113.00, saved against the version", async () => {
  const app = await openEdit();
  // Pre-filled from the current revision.
  expect(
    within(screen.getByTestId("invoice-customer")).getByText("Maple Leaf Supply"),
  ).toBeTruthy();
  expect(within(screen.getByTestId("invoice-form-line-0")).getByText("Brake service")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-form-line-0")).getByText(/10 × 100/)).toBeTruthy();
  expect(
    screen.getByText("Invoice 101 is approved: saving your changes creates revision 101-1."),
  ).toBeTruthy();
  await totals("$1,130.00");

  await changeQuantity("9");
  await totals("$1,017.00");
  await fireEvent.press(screen.getByTestId("invoice-review-revision"));
  expect(screen.getByText("Enter why the invoice changes.")).toBeTruthy();
  expect(previews).toHaveLength(0);

  await fireEvent.changeText(screen.getByTestId("invoice-reason"), "Price correction");
  await fireEvent.press(screen.getByTestId("invoice-review-revision"));
  const sheet = await screen.findByTestId("revision-confirm");
  expect(previews[0]!.ifMatch).toBe('"v3"');
  expect(previews[0]!.body).toMatchObject({
    reason: "Price correction",
    late_adjustment: false,
    customer: CUSTOMER_IDS.maple,
    lines: [
      {
        description: "Brake service",
        quantity: "9",
        unit_price: "100",
        tax_code: HST_ON,
        account: REVENUE_ID,
      },
    ],
  });
  expect(within(sheet).getByText("Save revision 101-1?")).toBeTruthy();
  expect(
    within(sheet).getByText(
      /Saving creates revision 101-1\. The original stays viewable and is marked superseded\. The ledger and accounts receivable are re-posted\./,
    ),
  ).toBeTruthy();
  expect(
    within(within(sheet).getByTestId("revision-confirm-row-0")).getByText("$1,130.00"),
  ).toBeTruthy();
  expect(
    within(within(sheet).getByTestId("revision-confirm-row-1")).getByText("$1,017.00"),
  ).toBeTruthy();
  const ar = within(sheet).getByTestId("revision-confirm-row-2");
  expect(within(ar).getByText("Accounts receivable (Maple Leaf Supply)")).toBeTruthy();
  expect(within(ar).getByText("-$113.00")).toBeTruthy();
  expect(
    within(within(sheet).getByTestId("revision-confirm-row-3")).getByText("-$13.00"),
  ).toBeTruthy();

  await fireEvent.press(within(sheet).getByText("Save 101-1"));
  await waitFor(() => expect(saves).toHaveLength(1));
  expect(saves[0]!.ifMatch).toBe('"v3"');
  expect(saves[0]!.body).toEqual(previews[0]!.body);
  expect(await screen.findByText("Saved as 101-1.")).toBeTruthy();
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${ID}`));
  expect(await screen.findByText("Invoice 101-1")).toBeTruthy();
});

test("409: someone saved first → the latest version is loaded with the §3.5 message", async () => {
  server.use(
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/revisions/preview"), () => {
      // The web saved 101 with 8 h meanwhile (version 4).
      current = invoice101({
        version: 4,
        reference: "PO 9001",
        lines: invoice101().lines.map((l) => ({ ...l, quantity: "8.0000" })),
      });
      return HttpResponse.json(
        { code: "sales.revision.conflict", detail: "Someone else saved this invoice.", version: 4 },
        { status: 409, headers: { ETag: '"v4"' } },
      );
    }),
  );
  await openEdit();
  await changeQuantity("9");
  await totals("$1,017.00");
  await fireEvent.changeText(screen.getByTestId("invoice-reason"), "Price correction");
  const before = detailGets;
  await fireEvent.press(screen.getByTestId("invoice-review-revision"));
  expect(await screen.findByTestId("invoice-conflict")).toHaveTextContent(
    "Someone changed this invoice a moment ago. We've loaded the latest version — please review your edit.",
  );
  await waitFor(() => expect(detailGets).toBeGreaterThan(before));
  await waitFor(() =>
    expect(within(screen.getByTestId("invoice-form-line-0")).getByText(/8 × 100/)).toBeTruthy(),
  );
  expect(screen.getByTestId("invoice-reference").props.value).toBe("PO 9001");
  expect(screen.queryByTestId("revision-confirm")).toBeNull();
});

test("filed GST/HST period: the period from the API, then saved as a late adjustment", async () => {
  server.use(
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/revisions/preview"), async ({ request }) => {
      const body = (await request.json()) as { late_adjustment: boolean };
      previews.push({ body, ifMatch: request.headers.get("If-Match") });
      if (!body.late_adjustment)
        return HttpResponse.json(
          {
            code: "sales.invoice.filed_period",
            detail:
              "Invoice 101 can't be revised: it is dated 2 Nov 2026, in the GST/HST period 1 Jul 2026 – 30 Sep 2026, filed.",
            params: { period: { id: "p-1", start: "2026-07-01", end: "2026-09-30" } },
          },
          { status: 400 },
        );
      return HttpResponse.json({ ...PREVIEW_101_1, late_adjustment: true });
    }),
  );
  await openEdit();
  await changeQuantity("9");
  await totals("$1,017.00");
  await fireEvent.changeText(screen.getByTestId("invoice-reason"), "Price correction");
  await fireEvent.press(screen.getByTestId("invoice-review-revision"));
  expect(await screen.findByTestId("invoice-filed-period")).toHaveTextContent(
    "This invoice is dated in a GST/HST period you already filed (1 Jul 2026 – 30 Sep 2026). The tax difference will be adjusted in the next open period.",
  );
  await fireEvent(screen.getByTestId("invoice-late-adjustment"), "valueChange", true);
  await fireEvent.press(screen.getByTestId("invoice-review-revision"));
  const sheet = await screen.findByTestId("revision-confirm");
  expect(previews.at(-1)!.body).toMatchObject({ late_adjustment: true });
  expect(
    within(sheet).getByText(/The tax difference goes on the next open GST\/HST return\./),
  ).toBeTruthy();
  await fireEvent.press(within(sheet).getByTestId("revision-confirm-confirm"));
  await waitFor(() => expect(saves).toHaveLength(1));
  expect(saves[0]!.body).toMatchObject({ late_adjustment: true });
});

test("a paid invoice: payments stay allocated, the over-payment becomes customer credit", async () => {
  current = invoice101({
    status: "paid",
    amount_paid: "1130.00",
    amount_due: "0.00",
    payments: [
      {
        kind: "payment",
        id: "p-1",
        date: "2026-11-10",
        reference: "CHQ 55",
        amount: "1130.00",
        discount: "0.00",
      },
    ],
  });
  server.use(
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/revisions/preview"), () =>
      HttpResponse.json({ ...PREVIEW_101_1, credit_released: "113.00", status_after: "paid" }),
    ),
  );
  await openEdit();
  await changeQuantity("9");
  await totals("$1,017.00");
  await fireEvent.changeText(screen.getByTestId("invoice-reason"), "Price correction");
  await fireEvent.press(screen.getByTestId("invoice-review-revision"));
  const sheet = await screen.findByTestId("revision-confirm");
  expect(
    within(sheet).getByText(
      /Payments stay allocated; \$113\.00 more than the new total becomes customer credit\./,
    ),
  ).toBeTruthy();
  expect(
    within(within(sheet).getByTestId("revision-confirm-row-4")).getByText(
      "Moves to customer credit",
    ),
  ).toBeTruthy();
});

test("offline: Review needs a connection and nothing is sent", async () => {
  await openEdit();
  await fireEvent.changeText(screen.getByTestId("invoice-reason"), "Price correction");
  await goOnline(false);
  await waitFor(() =>
    expect(screen.getByTestId("invoice-review-revision").props.accessibilityHint).toBe(
      "Needs connection",
    ),
  );
  await fireEvent.press(screen.getByTestId("invoice-review-revision"));
  await new Promise((r) => setTimeout(r, 200));
  expect(previews).toHaveLength(0);
});

test("a draft is edited in place: PATCH with its version; 409 reloads with the message", async () => {
  const patches: Record<string, unknown>[] = [];
  let stale = true;
  current = invoiceDetail({
    id: INVOICE_IDS.draft,
    status: "draft",
    number: "",
    number_display: "",
    revision: null,
    version: 2,
  });
  server.use(
    http.patch(apiUrl("/api/v1/o/:org/invoices/:id"), async ({ request }) => {
      patches.push((await request.json()) as Record<string, unknown>);
      if (stale) {
        stale = false;
        current = { ...current, version: 3 };
        return HttpResponse.json(
          { code: "sales.invoice.stale", detail: "Someone else saved this invoice.", version: 3 },
          { status: 409 },
        );
      }
      return HttpResponse.json(current);
    }),
  );
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: `/invoices/${INVOICE_IDS.draft}/edit` });
  await screen.findByTestId("invoice-edit");
  expect(screen.queryByTestId("invoice-reason")).toBeNull(); // a draft needs no reason
  await changeQuantity("5");
  await waitFor(() => expect(screen.queryByTestId("invoice-preview-pending")).toBeNull());
  await fireEvent.press(screen.getByTestId("invoice-save-draft"));
  expect(await screen.findByTestId("invoice-conflict")).toBeTruthy();
  expect(patches[0]).toMatchObject({ version: 2 });
  await changeQuantity("5");
  await waitFor(() => expect(screen.queryByTestId("invoice-preview-pending")).toBeNull());
  await fireEvent.press(screen.getByTestId("invoice-save-draft"));
  await waitFor(() => expect(patches).toHaveLength(2));
  expect(patches[1]).toMatchObject({ version: 3, lines: [{ quantity: "5" }] });
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${INVOICE_IDS.draft}`));
});
