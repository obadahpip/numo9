// Y-02-T13 — the invoice detail at its current revision, driven like the Detox row: a revised
// invoice shows "Invoice 101-1" and the Revised badge, its lines, tax per component, totals,
// payments and activity; long press copies the number; the action bar follows the person's
// permissions and opens the navigation targets of the next screens (RNTL + MSW).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { editorEndpoints, emailDefaultsEndpoint } from "@/test/invoiceEditor";
import { INVOICE_IDS, invoiceDetail, invoiceEndpoints, invoiceListEndpoint } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

jest.mock("@/features/sales/invoices/device", () => ({
  copyText: jest.fn(async () => undefined),
  shareLink: jest.fn(async () => undefined),
  savedPdf: jest.fn(() => null),
  savePdf: jest.fn(),
  openPdf: jest.fn(async () => undefined),
  sharePdf: jest.fn(async () => undefined),
  pdfFileName: (id: string, revision: number | null) => `${id}-r${revision ?? 0}.pdf`,
  PDF_MIME: "application/pdf",
}));

const device = jest.requireMock<{ copyText: jest.Mock }>("@/features/sales/invoices/device");
const birch = organisation();
const SLOW = { timeout: 5000 };
// The whole app renders on two shared CPU cores.
jest.setTimeout(30_000);

beforeEach(() => {
  resetMockMMKV();
  jest.clearAllMocks();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

async function openInvoice(id: string = INVOICE_IDS.revised, locale: "en-CA" | "fr-CA" = "en-CA") {
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: `/invoices/${id}`, locale });
  await screen.findByTestId("invoice-detail", {}, SLOW);
  return app;
}

test("a revised invoice shows 101-1, the Revised badge, lines, tax, totals and activity", async () => {
  server.use(...invoiceEndpoints());
  await openInvoice();
  const header = screen.getByTestId("invoice-header");
  expect(within(header).getByText("Invoice 101-1")).toBeTruthy();
  expect(within(header).getByText("Revised · 101-1")).toBeTruthy();
  expect(within(header).getByText("Sent")).toBeTruthy();
  expect(within(header).getByText("Maple Leaf Supply")).toBeTruthy();
  const line = screen.getByTestId("invoice-line-1");
  expect(within(line).getByText("Brake service")).toBeTruthy();
  expect(within(line).getByText("9 × $100.00 · Tax HST-ON")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-tax-hst_on")).getByText("HST (ON) 13 %")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-tax-hst_on")).getByText("$117.00")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-total")).getByText("$1,017.00")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-amount-due")).getByText("$1,017.00")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-payments")).getByText("No payments yet.")).toBeTruthy();
  const activity = await screen.findByTestId("activity-revised-1");
  expect(within(activity).getByText("Revised to 101-1 by Ada Birch")).toBeTruthy();
  expect(within(activity).getByText("Reason: Price correction")).toBeTruthy();
  expect(screen.getByTestId("activity-approved")).toBeTruthy();
});

test("long press on the number copies it", async () => {
  server.use(...invoiceEndpoints());
  await openInvoice();
  await fireEvent(screen.getByTestId("invoice-number"), "longPress");
  await waitFor(() => expect(device.copyText).toHaveBeenCalledWith("101-1"));
  expect(await screen.findByText("Invoice number 101-1 copied")).toBeTruthy();
});

test("Edit opens the edit / revise form (Y-02-T18)", async () => {
  server.use(...invoiceEndpoints(), ...editorEndpoints());
  const app = await openInvoice();
  await fireEvent.press(await screen.findByTestId("action-edit"));
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${INVOICE_IDS.revised}/edit`));
  expect(await screen.findByTestId("invoice-edit", {}, SLOW)).toBeTruthy();
});

test("Send opens the approve-and-send sheet (Y-02-T17)", async () => {
  server.use(...invoiceEndpoints(), emailDefaultsEndpoint());
  await openInvoice();
  await fireEvent.press(await screen.findByTestId("action-send"));
  expect(await screen.findByTestId("invoice-send", {}, SLOW)).toBeTruthy();
});

test("the action bar follows permissions: view only → no Send, no Edit", async () => {
  server.use(...invoiceEndpoints({ permissions: ["sales.invoices.view"] }));
  await openInvoice();
  await waitFor(() => expect(screen.getByTestId("invoice-actions")).toBeTruthy());
  // permissions loaded (the request resolved) and nothing appears
  await new Promise((r) => setTimeout(r, 200));
  expect(screen.queryByTestId("action-send")).toBeNull();
  expect(screen.queryByTestId("action-edit")).toBeNull();
});

test("a paid invoice lists its payments and has no Send", async () => {
  server.use(
    ...invoiceEndpoints({
      detail: invoiceDetail({
        id: INVOICE_IDS.paid,
        number: "103",
        number_display: "103",
        revision: 0,
        status: "paid",
        amount_paid: "1017.00",
        amount_due: "0.00",
        payments: [
          {
            kind: "payment",
            id: "p-1",
            date: "2026-12-01",
            reference: "CHQ 1042",
            amount: "1017.00",
            discount: "0.00",
          },
        ],
      }),
    }),
  );
  await openInvoice(INVOICE_IDS.paid);
  const payments = screen.getByTestId("invoice-payments");
  expect(within(payments).getByText("Payment")).toBeTruthy();
  expect(within(payments).getByText("1 Dec 2026 · CHQ 1042")).toBeTruthy();
  expect(screen.queryByTestId("invoice-revised")).toBeNull();
  expect(await screen.findByTestId("action-edit")).toBeTruthy();
  expect(screen.queryByTestId("action-send")).toBeNull();
  expect(within(screen.getByTestId("invoice-header")).getByText("Paid")).toBeTruthy();
});

test("a list row opens the detail", async () => {
  server.use(invoiceListEndpoint(), ...invoiceEndpoints());
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/sales" });
  await fireEvent.press(await screen.findByTestId(`invoice-row-${INVOICE_IDS.revised}`, {}, SLOW));
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${INVOICE_IDS.revised}`));
  expect(await screen.findByText("Invoice 101-1", {}, SLOW)).toBeTruthy();
});

test("an invoice of another organisation (404) says so and shows no data", async () => {
  server.use(
    http.get(apiUrl("/api/v1/o/:org/invoices/:id"), () =>
      HttpResponse.json(
        { detail: "There's no invoice with this id.", code: "not_found" },
        { status: 404 },
      ),
    ),
    ...invoiceEndpoints(),
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${INVOICE_IDS.revised}` });
  expect(await screen.findByTestId("not-found-screen", {}, SLOW)).toBeTruthy();
  expect(screen.queryByTestId("invoice-detail")).toBeNull();
});

test("fr-CA: header, status and totals in Canadian French", async () => {
  server.use(...invoiceEndpoints());
  await openInvoice(INVOICE_IDS.revised, "fr-CA");
  const header = screen.getByTestId("invoice-header");
  expect(within(header).getByText("Facture 101-1")).toBeTruthy();
  expect(within(header).getByText("Révisée · 101-1")).toBeTruthy();
  expect(within(header).getByText("Envoyée")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-total")).getByText("1 017,00 $")).toBeTruthy();
  expect(await screen.findByText("Modifier")).toBeTruthy();
});
