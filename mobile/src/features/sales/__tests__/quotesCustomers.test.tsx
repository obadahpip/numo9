// Y-02-T22 / T23 — the Sales tab's Quotes and Customers (RNTL + MSW, gap-05):
// - quotes, read-only: the web's tabs with the web's counts, status chips with the web catalogue's
//   names (an expired quote reads "Expired" / "Expirée", sales.quote.status.expired — the same
//   message the web shows), the tab filter sent to the server, the read-only detail;
// - customers: search (server `q`, customers only), the contact card with the balance owing and
//   overdue from GET contacts/<id>/receivables (the AR aging row for the contact — the backend's
//   test_mobile_contact_receivables proves it equals the aged receivables report), the aging
//   buckets, the statement PDF saved and shared; error with retry; fr-CA.
import { configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  CUSTOMER_IDS,
  editorEndpoints,
  editorRequests,
  type EditorRequests,
} from "@/test/invoiceEditor";
import { invoiceListEndpoint } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import en from "../../../../locales/en-CA.json";
import fr from "../../../../locales/fr-CA.json";

jest.mock("@/features/sales/invoices/device", () => ({
  copyText: jest.fn(async () => undefined),
  shareLink: jest.fn(async () => undefined),
  savedPdf: jest.fn(() => null),
  savePdf: jest.fn(),
  openPdf: jest.fn(async () => undefined),
  sharePdf: jest.fn(async () => undefined),
  saveStatementPdf: jest.fn(async (id: string, asOf: string, bytes: ArrayBuffer) => ({
    uri: `file:///docs/statements/statement-${id}-${asOf}.pdf`,
    name: `statement-${id}-${asOf}.pdf`,
    savedAt: 1,
    size: bytes.byteLength,
  })),
  PDF_MIME: "application/pdf",
}));

interface DeviceMock {
  saveStatementPdf: jest.Mock;
  sharePdf: jest.Mock;
}
const device = jest.requireMock<DeviceMock>("@/features/sales/invoices/device");

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

const birch = organisation();
const Q = {
  sent: "9a000000-0000-4000-8000-000000000001",
  expired: "9a000000-0000-4000-8000-000000000002",
  accepted: "9a000000-0000-4000-8000-000000000003",
};

function quoteRow(id: string, status: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    number: `QU-000${id.slice(-1)}`,
    status,
    status_label: status,
    title: "Fleet brake service",
    customer: { id: CUSTOMER_IDS.maple, name: "Maple Leaf Supply" },
    reference: "",
    date: "2026-10-01",
    expiry_date: "2026-10-31",
    total: "2260.00",
    url: `/o/x/sales/quotes/${id}`,
    ...overrides,
  };
}

const QUOTES = [
  quoteRow(Q.sent, "viewed", { expiry_date: "2027-01-15" }),
  quoteRow(Q.expired, "expired", {
    customer: { id: CUSTOMER_IDS.lakeside, name: "Lakeside Outfitters" },
  }),
  quoteRow(Q.accepted, "accepted"),
];
const COUNTS = { draft: 2, sent: 0, viewed: 1, accepted: 1, declined: 0, expired: 1, invoiced: 0 };
const TABS = { all: 5, draft: 2, sent: 1, accepted: 1, declined: 0, expired: 1, invoiced: 0 };

let quoteTabs: string[];
let requests: EditorRequests;

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  quoteTabs = [];
  requests = editorRequests();
  device.saveStatementPdf.mockClear();
  device.sharePdf.mockClear();
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    invoiceListEndpoint(),
    ...editorEndpoints(requests),
    http.get(apiUrl("/api/v1/o/:org/quotes"), ({ request }) => {
      const tab = new URL(request.url).searchParams.get("tab") ?? "all";
      quoteTabs.push(tab);
      const wanted: Record<string, string[]> = {
        all: Object.keys(COUNTS),
        sent: ["sent", "viewed"],
        expired: ["expired"],
        accepted: ["accepted"],
      };
      const results = QUOTES.filter((q) => (wanted[tab] ?? [tab]).includes(q.status));
      return HttpResponse.json({
        count: results.length,
        page: 1,
        pages: 1,
        counts: COUNTS,
        tabs: TABS,
        results,
      });
    }),
    http.get(apiUrl("/api/v1/o/:org/quotes/:id"), ({ params }) => {
      const row = QUOTES.find((q) => q.id === params.id) ?? QUOTES[1]!;
      return HttpResponse.json({
        ...row,
        summary: "",
        currency: "CAD",
        subtotal: "2000.00",
        discount_total: "0.00",
        tax_total: "260.00",
        notes: "",
        decline_reason: "",
        acceptance: null,
        invoice: null,
        superseded_by: null,
        lines: [
          {
            id: "ql-1",
            position: 0,
            item: null,
            description: "Brake service",
            quantity: "20.0000",
            unit_price: "100.0000",
            tax_code: { id: "t", code: "HST ON" },
            net: "2000.00",
            amount: "2260.00",
            is_optional: false,
            alternative_group: "",
            selected: null,
            counted: true,
          },
          {
            id: "ql-2",
            position: 1,
            item: null,
            description: "Rotor polish",
            quantity: "1.0000",
            unit_price: "80.0000",
            tax_code: null,
            net: "80.00",
            amount: "80.00",
            is_optional: true,
            alternative_group: "",
            selected: false,
            counted: false,
          },
        ],
      });
    }),
  );
});

async function openSales(locale: "en-CA" | "fr-CA" = "en-CA") {
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/sales", locale });
  await screen.findByTestId("sales-sections");
  return app;
}

describe("quotes (Y-02-T22)", () => {
  test("the web's tabs, counts and status names; Expired identical to the web", async () => {
    await openSales();
    // The invoices list is still the default section.
    expect(await screen.findByTestId("invoices-list")).toBeTruthy();
    await fireEvent.press(screen.getByTestId("sales-sections-quotes"));
    const expired = await screen.findByTestId(`quote-row-${Q.expired}`);
    const webExpired = en.sales.quote.status.expired;
    expect(webExpired).toBe("Expired");
    expect(within(expired).getByText(webExpired)).toBeTruthy();
    expect(
      within(screen.getByTestId(`quote-row-${Q.sent}`)).getByText(en.sales.quote.status.viewed),
    ).toBeTruthy();
    expect(
      within(screen.getByTestId(`quote-row-${Q.accepted}`)).getByText("Accepted"),
    ).toBeTruthy();
    expect(within(expired).getByText("$2,260.00")).toBeTruthy();
    expect(screen.getByTestId("quote-filters-expired").props.accessibilityLabel).toBe("Expired, 1");
    expect(screen.getByTestId("quote-filters-sent").props.accessibilityLabel).toBe("Sent, 1");
    expect(screen.getByTestId("quote-filters-all").props.accessibilityLabel).toBe("All, 5");

    await fireEvent.press(screen.getByTestId("quote-filters-expired"));
    await waitFor(() => expect(quoteTabs.at(-1)).toBe("expired"));
    await waitFor(() => expect(screen.queryByTestId(`quote-row-${Q.sent}`)).toBeNull());
    expect(screen.getByTestId(`quote-row-${Q.expired}`)).toBeTruthy();
  });

  test("the read-only detail: status, lines (optional, not counted), totals", async () => {
    const app = await openSales();
    await fireEvent.press(screen.getByTestId("sales-sections-quotes"));
    await fireEvent.press(await screen.findByTestId(`quote-row-${Q.expired}`));
    await waitFor(() => expect(app.getPathname()).toBe(`/quotes/${Q.expired}`));
    const header = await screen.findByTestId("quote-header");
    expect(within(header).getByText("Quote QU-0002")).toBeTruthy();
    expect(within(screen.getByTestId("quote-status")).getByText("Expired")).toBeTruthy();
    expect(within(header).getByText("Expired at the end of 31 Oct 2026")).toBeTruthy();
    expect(
      within(screen.getByTestId("quote-line-1")).getByText(/Optional · not in the total/),
    ).toBeTruthy();
    expect(within(screen.getByTestId("quote-total")).getByText("$2,260.00")).toBeTruthy();
    expect(screen.getByText("Quotes are changed and sent on the web.")).toBeTruthy();
    expect(screen.queryByText("Edit")).toBeNull();
  });

  test("fr-CA: Expirée, as on the web", async () => {
    await openSales("fr-CA");
    await fireEvent.press(screen.getByTestId("sales-sections-quotes"));
    const expired = await screen.findByTestId(`quote-row-${Q.expired}`);
    expect(fr.sales.quote.status.expired).toBe("Expirée");
    expect(within(expired).getByText("Expirée")).toBeTruthy();
    expect(within(expired).getByText("2 260,00 $")).toBeTruthy();
    expect(screen.getByTestId("quote-filters-expired").props.accessibilityLabel).toBe(
      "Expirées, 1",
    );
  });
});

const RECEIVABLES = {
  contact: { id: CUSTOMER_IDS.maple, name: "Maple Leaf Supply" },
  as_of: "2026-06-30",
  currency: "CAD",
  basis: "due_date",
  balance: "983.50",
  current: "920.50",
  overdue: "63.00",
  buckets: [
    { key: "current", label: "Current", amount: "920.50" },
    { key: "1_30", label: "1–30 days", amount: "63.00" },
    { key: "31_60", label: "31–60 days", amount: "0.00" },
    { key: "61_90", label: "61–90 days", amount: "0.00" },
    { key: "over_90", label: "Over 90 days", amount: "0.00" },
  ],
  open_documents: 4,
};

function contactEndpoints(options: { receivables?: () => Response } = {}) {
  return [
    http.get(apiUrl("/api/v1/o/:org/contacts/:id"), () =>
      HttpResponse.json({
        id: CUSTOMER_IDS.maple,
        number: "C-0001",
        display_name: "Maple Leaf Supply",
        legal_name: "Maple Leaf Supply Inc.",
        email: "ap@mapleleaf.ca",
        phone: "416-555-0101",
        person: "Jo Maple",
        province: "ON",
        city: "Toronto",
        currency: "CAD",
        roles: ["customer"],
        credit_hold: false,
        addresses: [
          {
            id: "a-1",
            kind: "billing",
            line1: "100 King St W",
            line2: "",
            city: "Toronto",
            province: "ON",
            postal_code: "M5X 1A9",
            country: "CA",
          },
        ],
      }),
    ),
    http.get(
      apiUrl("/api/v1/o/:org/contacts/:id/receivables"),
      options.receivables ?? (() => HttpResponse.json(RECEIVABLES)),
    ),
  ];
}

describe("customers (Y-02-T23)", () => {
  test("search, then the card: balance owing and overdue = the AR aging row; statement shared", async () => {
    const statements: URLSearchParams[] = [];
    server.use(
      ...contactEndpoints(),
      http.get(apiUrl("/api/v1/o/:org/contacts/:id/statement.pdf"), ({ request }) => {
        statements.push(new URL(request.url).searchParams);
        return new HttpResponse(new Uint8Array([37, 80, 68, 70]).buffer, {
          headers: { "Content-Type": "application/pdf" },
        });
      }),
    );
    const app = await openSales();
    await fireEvent.press(screen.getByTestId("sales-sections-customers"));
    await fireEvent.changeText(await screen.findByTestId("customers-search"), "maple");
    await waitFor(() => expect(requests.contacts.at(-1)?.get("q")).toBe("maple"));
    expect(requests.contacts.at(-1)?.get("role")).toBe("customer");
    await fireEvent.press(await screen.findByTestId(`customer-row-${CUSTOMER_IDS.maple}`));
    await waitFor(() => expect(app.getPathname()).toBe(`/customers/${CUSTOMER_IDS.maple}`));

    const card = await screen.findByTestId("customer-balance");
    expect(within(screen.getByTestId("customer-balance-owing")).getByText("$983.50")).toBeTruthy();
    expect(within(screen.getByTestId("customer-balance-overdue")).getByText("$63.00")).toBeTruthy();
    expect(within(screen.getByTestId("customer-bucket-1_30")).getByText("$63.00")).toBeTruthy();
    expect(within(card).getByText("As of 30 Jun 2026 · 4 open documents")).toBeTruthy();
    expect(screen.getByText("ap@mapleleaf.ca")).toBeTruthy();
    expect(screen.getByText(/100 King St W/)).toBeTruthy();

    await fireEvent.press(screen.getByTestId("customer-statement"));
    await waitFor(() => expect(device.sharePdf).toHaveBeenCalledTimes(1));
    expect(statements[0]?.get("kind")).toBe("outstanding");
    expect(statements[0]?.get("side")).toBe("receivables");
    expect(statements[0]?.get("as_at")).toBe("2026-06-30");
    expect(device.saveStatementPdf).toHaveBeenCalledWith(
      CUSTOMER_IDS.maple,
      "2026-06-30",
      expect.any(ArrayBuffer),
    );
  });

  test("the balance fails to load: the card says why and Try again reloads it", async () => {
    let fail = true;
    server.use(
      ...contactEndpoints({
        receivables: () =>
          fail
            ? HttpResponse.json({ detail: "Server error" }, { status: 500 })
            : HttpResponse.json(RECEIVABLES),
      }),
    );
    const { session } = await signedInSession();
    await renderApp({ session, initialUrl: `/customers/${CUSTOMER_IDS.maple}` });
    const error = await screen.findByTestId("customer-balance-error", {}, { timeout: 15_000 });
    fail = false;
    await fireEvent.press(within(error).getByText("Try again"));
    expect(await screen.findByTestId("customer-balance")).toBeTruthy();
  });

  test("fr-CA: the card in Canadian French", async () => {
    server.use(...contactEndpoints());
    const { session } = await signedInSession();
    await renderApp({ session, initialUrl: `/customers/${CUSTOMER_IDS.maple}`, locale: "fr-CA" });
    await screen.findByTestId("customer-balance");
    expect(within(screen.getByTestId("customer-balance-owing")).getByText("983,50 $")).toBeTruthy();
    expect(screen.getByText("Solde dû")).toBeTruthy();
    expect(screen.getByText("Partager le relevé")).toBeTruthy();
  });
});
