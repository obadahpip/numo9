// Y-02-T12 — the Sales tab's invoices list, driven like the Detox row (gap-06): the filter counts
// are the web list's (`tabs` of GET /o/{org}/invoices), Revised filters to revised invoices with
// the "Revised · 101-1" badge, foreign totals carry their currency code, server search, infinite
// scroll, the empty / error / offline / fr-CA states (RNTL + MSW).
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  INVOICE_IDS,
  invoiceListEndpoint,
  invoiceRow,
  ROWS,
  TABS,
  type ListRequest,
} from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline } from "@/test/net";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

const birch = organisation();
/** The whole app renders on two shared CPU cores: give the first screen time. */
const SLOW = { timeout: 5000 };
// The whole app renders on two shared CPU cores.
jest.setTimeout(30_000);

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

async function openSales(locale: "en-CA" | "fr-CA" = "en-CA") {
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/sales", locale });
  await waitFor(() => expect(app.getPathname()).toBe("/sales"), { timeout: 5000 });
  return app;
}

function filterCount(value: string): string {
  return screen.getByTestId(`invoice-filters-${value}`).props.accessibilityLabel as string;
}

test("filter counts are the web list's tab counts; Revised shows 101-1 with its badge", async () => {
  const requests: ListRequest[] = [];
  server.use(invoiceListEndpoint({ requests }));
  await openSales();

  expect(await screen.findByTestId(`invoice-row-${INVOICE_IDS.revised}`, {}, SLOW)).toBeTruthy();
  // The counts of the web tabs, from the same response (lists.SalesListQuery).
  const counts = Object.fromEntries(TABS.map((t) => [t.key, t.count]));
  expect(filterCount("all")).toBe(`All, ${counts.all}`);
  expect(filterCount("draft")).toBe(`Draft, ${counts.draft}`);
  expect(filterCount("awaiting_payment")).toBe(`Awaiting payment, ${counts.awaiting_payment}`);
  expect(filterCount("overdue")).toBe(`Overdue, ${counts.overdue}`);
  expect(filterCount("paid")).toBe(`Paid, ${counts.paid}`);
  expect(filterCount("revised")).toBe(`Revised, ${counts.revised}`);

  // Rows: number at the current revision, Revised badge, status names of the web.
  const revised = screen.getByTestId(`invoice-row-${INVOICE_IDS.revised}`);
  expect(within(revised).getByText("Revised · 101-1")).toBeTruthy();
  expect(within(revised).getByText("Sent")).toBeTruthy();
  expect(within(revised).getByText("$1,017.00")).toBeTruthy();
  expect(revised.props.accessibilityLabel).toContain(
    "Invoice 101-1, Maple Leaf Supply, Sent, revised",
  );
  // R-02: a foreign total carries its code; an overdue invoice says Overdue (text + icon).
  const usd = screen.getByTestId(`invoice-row-${INVOICE_IDS.usd}`);
  expect(within(usd).getByText("USD 250.00")).toBeTruthy();
  expect(within(usd).getByText("Overdue")).toBeTruthy();
  expect(
    within(screen.getByTestId(`invoice-row-${INVOICE_IDS.paid}`)).getByText("Paid"),
  ).toBeTruthy();

  await fireEvent.press(screen.getByTestId("invoice-filters-revised"));
  await waitFor(() => expect(screen.queryByTestId(`invoice-row-${INVOICE_IDS.usd}`)).toBeNull());
  expect(screen.getByTestId(`invoice-row-${INVOICE_IDS.revised}`)).toBeTruthy();
  expect(requests.map((r) => r.tab)).toEqual(["all", "revised"]);
  expect(filterCount("revised")).toBe("Revised, 1");
});

test("search runs on the server, keeps the counts, and says when nothing matches", async () => {
  const requests: ListRequest[] = [];
  server.use(invoiceListEndpoint({ requests }));
  await openSales();
  await screen.findByTestId(`invoice-row-${INVOICE_IDS.revised}`);

  await fireEvent.changeText(screen.getByTestId("invoice-search"), "101-1");
  await waitFor(() => expect(requests.at(-1)?.q).toBe("101-1"));
  await waitFor(() => expect(screen.queryByTestId(`invoice-row-${INVOICE_IDS.usd}`)).toBeNull());
  expect(screen.getByTestId(`invoice-row-${INVOICE_IDS.revised}`)).toBeTruthy();
  expect(filterCount("all")).toBe("All, 4");

  await fireEvent.changeText(screen.getByTestId("invoice-search"), "zzz");
  expect(await screen.findByTestId("invoices-no-results")).toBeTruthy();
  expect(screen.getByText("No invoice matches “zzz”")).toBeTruthy();
  await fireEvent.press(screen.getByText("Clear search"));
  expect(await screen.findByTestId(`invoice-row-${INVOICE_IDS.usd}`)).toBeTruthy();
});

test("infinite scroll loads the next page at the end of the list", async () => {
  const many = Array.from({ length: 5 }, (_, i) =>
    invoiceRow({
      id: `b0000000-0000-4000-8000-00000000000${i}`,
      number: String(200 + i),
      number_display: String(200 + i),
      revision: 0,
      revised: false,
      customer: { id: `c-${i}`, name: `Customer ${i}` },
    }),
  );
  const requests: ListRequest[] = [];
  server.use(invoiceListEndpoint({ rows: many, pageSize: 2, requests }));
  await openSales();
  await screen.findByText("Customer 0", {}, SLOW);

  // Scrolling to the end (FlashList's onEndReached) loads the next page. FlashList's Jest setup
  // may already report the end of a short list on first layout, so the page can be there before
  // the explicit call — what matters is that each page is fetched once, in order.
  await act(async () => {
    screen.getByTestId("invoices-flashlist").props.onEndReached();
  });
  expect(await screen.findByText("Customer 2")).toBeTruthy();
  // …and so does "Show more invoices" (screen readers, switch control) when a page remains.
  const more = screen.queryByTestId("invoices-more");
  if (more) await fireEvent.press(more);
  expect(await screen.findByText("Customer 4")).toBeTruthy();
  // The last page has nothing after it: no button, no further request.
  await waitFor(() => expect(screen.queryByTestId("invoices-more")).toBeNull());
  await act(async () => {
    screen.getByTestId("invoices-flashlist").props.onEndReached();
  });
  expect(requests.map((r) => r.page)).toEqual([1, 2, 3]);
});

test("empty filter offers New invoice → /invoices/new", async () => {
  server.use(invoiceListEndpoint({ rows: [] }));
  const app = await openSales();
  const empty = await screen.findByTestId("invoices-empty", {}, SLOW);
  expect(within(empty).getByText("No invoices here")).toBeTruthy();
  await fireEvent.press(within(empty).getByText("New invoice"));
  await waitFor(() => expect(app.getPathname()).toBe("/invoices/new"));
});

test("a failed load shows the cause and Try again", async () => {
  let fail = true;
  server.use(
    http.get(apiUrl("/api/v1/o/:org/invoices"), () =>
      fail
        ? HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 503 })
        : HttpResponse.json({
            count: 1,
            page: 1,
            pages: 1,
            page_size: 50,
            tab: "all",
            as_of: "2026-12-16",
            tabs: TABS,
            results: [ROWS[0]],
          }),
    ),
  );
  await openSales();
  const error = await screen.findByTestId("invoices-error", {}, { timeout: 8000 });
  fail = false;
  await fireEvent.press(within(error).getByText("Try again"));
  expect(await screen.findByTestId(`invoice-row-${INVOICE_IDS.revised}`, {}, SLOW)).toBeTruthy();
}, 15_000);

test("a gated list (402) shows the product card, never rows", async () => {
  server.use(
    http.get(apiUrl("/api/v1/o/:org/invoices"), () =>
      HttpResponse.json(
        {
          detail: "Sales invoices aren't in your package.",
          code: "entitlement.feature_not_in_package",
          feature: "accounting.sales_invoices.read",
          product: "accounting",
          product_name: "Accounting",
          packages: [],
        },
        { status: 402 },
      ),
    ),
  );
  await openSales();
  expect(await screen.findByTestId("gated-card", {}, SLOW)).toBeTruthy();
  expect(screen.getByText("Included in Accounting")).toBeTruthy();
  expect(screen.queryByTestId(`invoice-row-${INVOICE_IDS.revised}`)).toBeNull();
});

test("offline: the tab shows You're offline instead of stale actions", async () => {
  server.use(invoiceListEndpoint());
  await openSales();
  await screen.findByTestId(`invoice-row-${INVOICE_IDS.revised}`);
  await goOnline(false);
  expect(await screen.findByTestId("offline-screen")).toBeTruthy();
  await goOnline(true);
  expect(await screen.findByTestId(`invoice-row-${INVOICE_IDS.revised}`, {}, SLOW)).toBeTruthy();
});

test("fr-CA: filters, status and money in Canadian French", async () => {
  server.use(invoiceListEndpoint());
  await openSales("fr-CA");
  const revised = await screen.findByTestId(`invoice-row-${INVOICE_IDS.revised}`, {}, SLOW);
  expect(filterCount("all")).toBe("Toutes, 4");
  expect(filterCount("awaiting_payment")).toBe("En attente de paiement, 2");
  expect(filterCount("revised")).toBe("Révisées, 1");
  expect(within(revised).getByText("Révisée · 101-1")).toBeTruthy();
  expect(within(revised).getByText("Envoyée")).toBeTruthy();
  expect(within(revised).getByText("1 017,00 $")).toBeTruthy();
});
