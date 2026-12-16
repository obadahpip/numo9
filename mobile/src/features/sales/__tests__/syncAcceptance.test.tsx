// Y-02-T50 — sync acceptance (app half): the app shows invoice 101; the invoice is revised on the
// web (the server now answers 101-1); within ONE sync the app shows 101-1 — by a pull to refresh,
// or by the `invoice.revised` push (PushRuntime → PUSH_INVALIDATIONS), with no other refresh.
// The list follows: the row reads 101-1 and the Revised filter counts it. The backend half is
// backend/tests/test_mobile_sync_acceptance.py (created in the app, revised on the web).
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { resetHandledPushes } from "@/push";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  INVOICE_IDS,
  ROWS,
  TABS,
  invoiceDetail,
  invoiceEndpoints,
  invoiceRow,
} from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { receivePush } from "@/test/push";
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

const birch = organisation();
const SLOW = { timeout: 8000 };
const ID = INVOICE_IDS.revised;
jest.setTimeout(60_000);

/** The server's invoice 101: before the web revision, then after it (101-1, 1,017.00). */
let revised = false;
let detailCalls = 0;
const ORIGINAL = { number_display: "101", revision: 0, total: "1130.00", amount_due: "1130.00" };
const REVISED = { number_display: "101-1", revision: 1, total: "1017.00", amount_due: "1017.00" };

function serverState() {
  return revised ? REVISED : ORIGINAL;
}

beforeEach(() => {
  resetMockMMKV();
  resetHandledPushes();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  revised = false;
  detailCalls = 0;
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    ...invoiceEndpoints({
      detail: () => {
        detailCalls += 1;
        return invoiceDetail({ ...serverState(), version: revised ? 4 : 3 });
      },
    }),
  );
});

async function openInvoice() {
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: `/invoices/${ID}` });
  const header = await screen.findByTestId("invoice-header", {}, SLOW);
  expect(within(header).getByText("Invoice 101")).toBeTruthy();
  return app;
}

/** The web revision happened: the server answers 101-1 from now on. */
function reviseOnTheWeb() {
  revised = true;
}

test("pull to refresh: 101 → 101-1 in one sync", async () => {
  await openInvoice();
  reviseOnTheWeb();
  const before = detailCalls;
  await act(async () => {
    screen.getByTestId("invoice-detail").props.refreshControl.props.onRefresh();
  });
  const header = screen.getByTestId("invoice-header");
  await waitFor(() => expect(within(header).getByText("Invoice 101-1")).toBeTruthy(), SLOW);
  expect(detailCalls).toBe(before + 1); // one request: one sync
  expect(within(header).getByText("Revised · 101-1")).toBeTruthy();
  expect(within(screen.getByTestId("invoice-total")).getByText("$1,017.00")).toBeTruthy();
});

test("invoice.revised push: 101 → 101-1 in one sync, no manual refresh", async () => {
  await openInvoice();
  reviseOnTheWeb();
  const before = detailCalls;
  await receivePush({
    title: "Invoice 101 revised",
    data: { event: "invoice.revised", organisation: birch.id, tag: "rev-101-1" },
  });
  const header = screen.getByTestId("invoice-header");
  await waitFor(() => expect(within(header).getByText("Invoice 101-1")).toBeTruthy(), SLOW);
  expect(detailCalls).toBe(before + 1);
  expect(within(header).getByText("Revised · 101-1")).toBeTruthy();
});

test("the list: the row reads 101-1 after the push and the Revised filter counts it", async () => {
  let listCalls = 0;
  const tabsSeen: string[] = [];
  server.use(
    // The list endpoint answering the server's state at request time (the real list's shape).
    http.get(apiUrl("/api/v1/o/:org/invoices"), ({ request }) => {
      listCalls += 1;
      const tab = new URL(request.url).searchParams.get("tab") ?? "all";
      tabsSeen.push(tab);
      const all = ROWS.map((row) =>
        row.id === ID ? invoiceRow({ ...serverState(), revised, id: ID }) : row,
      );
      const results = tab === "revised" ? all.filter((r) => r.revised) : all;
      return HttpResponse.json({
        count: results.length,
        page: 1,
        pages: 1,
        page_size: 50,
        tab,
        as_of: "2026-12-16",
        tabs: TABS.map((t) =>
          t.key === "revised" ? { ...t, count: all.filter((r) => r.revised).length } : t,
        ),
        results,
      });
    }),
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: "/sales" });
  const row = await screen.findByTestId(`invoice-row-${ID}`, {}, SLOW);
  expect(within(row).queryByText(/101-1/)).toBeNull();
  reviseOnTheWeb();
  const before = listCalls;
  await receivePush({ data: { event: "invoice.revised", organisation: birch.id, tag: "list" } });
  await waitFor(() => expect(listCalls).toBeGreaterThan(before), SLOW);
  await waitFor(
    () =>
      expect(
        within(screen.getByTestId(`invoice-row-${ID}`)).getAllByText(/101-1/).length,
      ).toBeGreaterThan(0),
    SLOW,
  );
  await fireEvent.press(screen.getByTestId("invoice-filters-revised"));
  await waitFor(() => expect(tabsSeen).toContain("revised"), SLOW);
  expect(await screen.findByTestId(`invoice-row-${ID}`, {}, SLOW)).toBeTruthy();
});
