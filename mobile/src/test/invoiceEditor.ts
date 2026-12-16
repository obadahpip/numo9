// Y-02-T16…T18, T22, T23: MSW handlers for the invoice editor, the send sheet, quotes and
// customers, in the backend's shapes (contacts.api summary, items.api, items pricing_api,
// tax.resolve_api, documents.api calculate, sales.revisions_api preview, sales.api email,
// contacts.receivables_api). `calculate` answers like the server for the fixtures: the ON code
// is HST 13 % (Birch Garage's revenue account 4000 and its Ontario customers).
import { apiUrl, http, HttpResponse } from "./msw";

export const CUSTOMER_IDS = {
  maple: "c0000000-0000-4000-8000-000000000001",
  lakeside: "c0000000-0000-4000-8000-000000000002",
  created: "c0000000-0000-4000-8000-0000000000ff",
} as const;

export const REVENUE_ID = "acc00000-0000-4000-8000-000000004000";
export const HST_ON = "tc000000-0000-4000-8000-0000000000on";
export const GST = "tc000000-0000-4000-8000-00000000000g";
export const NET_30 = "pt000000-0000-4000-8000-000000000030";
export const ITEM_ID = "it000000-0000-4000-8000-000000000001";

export function contactSummary(overrides: Record<string, unknown> = {}) {
  return {
    id: CUSTOMER_IDS.maple,
    number: "C-0001",
    display_name: "Maple Leaf Supply",
    legal_name: "Maple Leaf Supply Inc.",
    roles: ["customer"],
    email: "ap@mapleleaf.ca",
    phone: "416-555-0101",
    person: "Jo Maple",
    province: "ON",
    city: "Toronto",
    currency: "CAD",
    bn: "",
    status: "active",
    archived: false,
    ...overrides,
  };
}

export const CUSTOMERS = [
  contactSummary(),
  contactSummary({
    id: CUSTOMER_IDS.lakeside,
    number: "C-0002",
    display_name: "Lakeside Outfitters",
    email: "billing@lakeside.example",
    province: "AB",
    city: "Calgary",
  }),
];

export interface EditorRequests {
  contacts: URLSearchParams[];
  created: Record<string, unknown>[];
  resolve: Record<string, unknown>[];
  calculate: Record<string, unknown>[];
  items: URLSearchParams[];
  prices: URLSearchParams[];
}

export function editorRequests(): EditorRequests {
  return { contacts: [], created: [], resolve: [], calculate: [], items: [], prices: [] };
}

const money = (cents: number) =>
  `${cents < 0 ? "-" : ""}${Math.floor(Math.abs(cents) / 100)}.${String(Math.abs(cents) % 100).padStart(2, "0")}`;
const cents = (text: string) => Math.round(Number(text || "0") * 100);

/** The editor's endpoints (customers, items, accounts, terms, tax resolve, calculate). */
export function editorEndpoints(requests: EditorRequests = editorRequests()) {
  const provinceOf = new Map<string, string>(CUSTOMERS.map((c) => [c.id, c.province]));
  return [
    http.get(apiUrl("/api/v1/o/:org/contacts"), ({ request }) => {
      const params = new URL(request.url).searchParams;
      requests.contacts.push(params);
      const q = (params.get("q") ?? "").toLowerCase();
      const results = CUSTOMERS.filter(
        (c) => !q || c.display_name.toLowerCase().includes(q) || c.email.includes(q),
      );
      return HttpResponse.json({ results, count: results.length, next_offset: null });
    }),
    http.post(apiUrl("/api/v1/o/:org/contacts"), async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      requests.created.push(body);
      const people = (body.people as { email?: string }[] | undefined) ?? [];
      const addresses = (body.addresses as { province?: string }[] | undefined) ?? [];
      const province = addresses[0]?.province ?? "";
      provinceOf.set(CUSTOMER_IDS.created, province);
      return HttpResponse.json(
        contactSummary({
          id: CUSTOMER_IDS.created,
          number: "C-0003",
          display_name: body.display_name,
          email: people[0]?.email ?? "",
          province,
        }),
        { status: 201 },
      );
    }),
    http.get(apiUrl("/api/v1/o/:org/accounts"), () =>
      HttpResponse.json({
        results: [
          { id: REVENUE_ID, code: "4000", name: "Sales", type: "revenue", has_children: false },
        ],
      }),
    ),
    http.get(apiUrl("/api/v1/o/:org/payment-terms"), () =>
      HttpResponse.json({
        results: [
          {
            id: NET_30,
            code: "NET30",
            name: "Net 30",
            name_i18n: { "en-ca": "Net 30", "fr-ca": "Net 30 jours" },
            terms_type: "days_after_document",
            days: 30,
            status: "active",
          },
        ],
      }),
    ),
    http.get(apiUrl("/api/v1/o/:org/inventory/items"), ({ request }) => {
      requests.items.push(new URL(request.url).searchParams);
      return HttpResponse.json({
        results: [
          {
            id: ITEM_ID,
            code: "BRK-1",
            name: "Brake service",
            type: "service",
            sales_price: "100.00",
          },
        ],
        count: 1,
      });
    }),
    http.get(apiUrl("/api/v1/o/:org/inventory/prices/resolve"), ({ request }) => {
      requests.prices.push(new URL(request.url).searchParams);
      return HttpResponse.json({
        item: { id: ITEM_ID, code: "BRK-1", name: "Brake service", type: "service" },
        description: "Brake service (per hour)",
        account: { id: REVENUE_ID, code: "4000", name: "Sales" },
        tax_code: null,
        tax_key: "",
        price: {
          price: "100.00",
          currency: "CAD",
          source: "base",
          label: "Base price",
          tax_inclusive: false,
        },
      });
    }),
    http.post(apiUrl("/api/v1/o/:org/tax/resolve"), async ({ request }) => {
      const body = (await request.json()) as { contact: string | null; lines: unknown[] };
      requests.resolve.push(body);
      const province = body.contact ? (provinceOf.get(body.contact) ?? "") : "";
      const code =
        province === "ON"
          ? { id: HST_ON, code: "HST ON", name: "HST (ON) 13 %", version: 1 }
          : province
            ? { id: GST, code: "GST", name: "GST 5 %", version: 1 }
            : null;
      return HttpResponse.json({
        lines: body.lines.map(() => ({
          key: code ? "sales.standard" : "",
          tax_code: code,
          source: "place_of_supply",
          auto: true,
          explanation: "",
          params: {},
          province,
          flags: [],
          warnings: [],
        })),
      });
    }),
    http.post(apiUrl("/api/v1/o/:org/documents/sales/calculate"), async ({ request }) => {
      const body = (await request.json()) as {
        lines: { quantity: string; unit_price: string; tax_code: string | null }[];
      };
      requests.calculate.push(body);
      const lines = body.lines.map((line) => {
        const net = Math.round(Number(line.quantity) * cents(line.unit_price));
        const rate = line.tax_code === HST_ON ? 0.13 : line.tax_code === GST ? 0.05 : 0;
        return { net, tax: Math.round(net * rate), code: line.tax_code };
      });
      const subtotal = lines.reduce((sum, l) => sum + l.net, 0);
      const tax = lines.reduce((sum, l) => sum + l.tax, 0);
      const components: { key: string; name: string; amount: string }[] = [];
      const hst = lines.filter((l) => l.code === HST_ON).reduce((s, l) => s + l.tax, 0);
      const gst = lines.filter((l) => l.code === GST).reduce((s, l) => s + l.tax, 0);
      if (hst) components.push({ key: "hst_on", name: "HST (ON) 13 %", amount: money(hst) });
      if (gst) components.push({ key: "gst", name: "GST 5 %", amount: money(gst) });
      return HttpResponse.json({
        kind: "invoice",
        tax_mode: "exclusive",
        lines: lines.map((l) => ({ net: money(l.net), tax: money(l.tax), taxes: [] })),
        subtotal: money(subtotal),
        discount_total: "0.00",
        tax_total: money(tax),
        total: money(subtotal + tax),
        net_total: money(subtotal),
        tax_included: false,
        tax_by_component: components,
        problems: [],
        warnings: [],
      });
    }),
  ];
}

/** GET …/invoices/{id}/email — the composer's defaults (sales.api InvoiceEmailView). */
export function emailDefaultsEndpoint(
  requests: URLSearchParams[] = [],
  overrides: Record<string, unknown> = {},
) {
  return http.get(apiUrl("/api/v1/o/:org/invoices/:id/email"), ({ request }) => {
    const params = new URL(request.url).searchParams;
    requests.push(params);
    const language = params.get("language") ?? "en-ca";
    return HttpResponse.json({
      to: ["ap@mapleleaf.ca"],
      subject:
        language === "fr-ca" ? "Facture 101 de Birch Garage" : "Invoice 101 from Birch Garage",
      message: "Hello,\n\nHere is invoice 101.",
      language,
      language_default: "en-ca",
      warnings: [],
      languages: ["en-ca", "fr-ca"],
      file_name: "invoice-101.pdf",
      sendable: true,
      sent_at: null,
      viewed_at: null,
      sends: [],
      ...overrides,
    });
  });
}
