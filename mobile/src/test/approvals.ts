// Y-02-T24…T27: MSW fixtures of the approvals endpoints (backend shapes: mobile_home/approvals.py,
// purchases/api.py, purchases/expense_api.py, files/api.py).
//
//   const api = approvalsEndpoints({ bills: [billRow()], claims: [claimRow()] });
//   server.use(...shellEndpoints({ organisations: [organisation()] }), ...api.handlers);
//   expect(api.calls).toContain("POST approve bill b-1");
import { apiUrl, http, HttpResponse } from "./msw";
import { ORG_IDS } from "./shell";

export const BILL_IDS = {
  within: "b0000000-0000-4000-8000-000000000001",
  over: "b0000000-0000-4000-8000-000000000002",
  own: "b0000000-0000-4000-8000-000000000003",
} as const;
export const CLAIM_IDS = {
  theirs: "c0000000-0000-4000-8000-000000000001",
  mine: "c0000000-0000-4000-8000-000000000002",
} as const;
export const DOC_IDS = {
  photo: "d0000000-0000-4000-8000-000000000001",
  pdf: "d0000000-0000-4000-8000-000000000002",
  receipt: "d0000000-0000-4000-8000-000000000003",
} as const;

const person = (id: string, name: string) => ({ id, name });

export function billRow(overrides: Record<string, unknown> = {}) {
  const id = (overrides.id as string | undefined) ?? BILL_IDS.within;
  return {
    id,
    number: "",
    supplier: { id: "s-1", name: "Maple Lumber Ltd." },
    supplier_invoice_no: "ML-4410",
    date: "2026-12-01",
    due_date: "2026-12-31",
    overdue: false,
    amount: "1250.00",
    currency: "CAD",
    submitted_at: "2026-12-02T15:00:00Z",
    submitted_by: person("u-2", "Cleo Clerk"),
    created_by: person("u-2", "Cleo Clerk"),
    mine: false,
    can_approve: true,
    blocked: null,
    limit: "5000.00",
    routing: "",
    duplicates: 0,
    duplicate_message: null,
    match: "none",
    purchase_order: null,
    deep_link: `/org/${ORG_IDS.birch}/bills/${id}`,
    web_href: `/o/${ORG_IDS.birch}/purchases/bills/${id}`,
    ...overrides,
  };
}

export function claimRow(overrides: Record<string, unknown> = {}) {
  const id = (overrides.id as string | undefined) ?? CLAIM_IDS.theirs;
  return {
    id,
    number: "EXP-0007",
    title: "Kingston client visit",
    claimant: person("u-3", "Sam Sales"),
    amount: "56.50",
    currency: "CAD",
    submitted_at: "2026-12-03T14:00:00Z",
    receipts: 1,
    mine: false,
    can_approve: true,
    blocked: null,
    limit: "1000.00",
    deep_link: `/org/${ORG_IDS.birch}/expense-claims/${id}`,
    web_href: `/o/${ORG_IDS.birch}/purchases/expense-claims/${id}`,
    ...overrides,
  };
}

type Section = Record<string, unknown>;

export function section(results: unknown[], extra: Section = {}): Section {
  return { state: "ok", limit: "5000.00", count: results.length, results, ...extra };
}

export function billDetail(overrides: Record<string, unknown> = {}) {
  const id = (overrides.id as string | undefined) ?? BILL_IDS.within;
  return {
    id,
    number: "",
    status: "awaiting_approval",
    status_label: "Awaiting approval",
    supplier: { id: "s-1", name: "Maple Lumber Ltd." },
    supplier_invoice_no: "ML-4410",
    reference: "",
    date: "2026-12-01",
    due_date: "2026-12-31",
    total: "1250.00",
    amount_due: "1250.00",
    currency: "CAD",
    subtotal: "1106.19",
    discount_total: "0.00",
    tax_total: "143.81",
    holdback_amount: "0.00",
    version: 2,
    purchase_order: { id: "po-1", number: "PO-0012" },
    submitted_at: "2026-12-02T15:00:00Z",
    approved_at: null,
    approved_by: "",
    lines: [
      {
        id: "l-1",
        description: "2x4 studs",
        quantity: "100.0000",
        unit_price: "11.0619",
        account: { id: "a-1", code: "5100", name: "Materials" },
        tax_code: { id: "t-1", code: "HST ON" },
        po_line: "pl-1",
        net: "1106.19",
        tax_amount: "143.81",
        amount: "1106.19",
      },
    ],
    ...overrides,
  };
}

export function billPreview(overrides: Record<string, unknown> = {}) {
  return {
    journal: { lines: [], complete: true },
    itc: [{ tax: "143.81", claimable: "143.81", cost: "0.00" }],
    routing: { rule: null, role: null, role_name: null, explanation: "" },
    duplicates: [],
    match: [
      {
        line: "l-1",
        po_line: "pl-1",
        po: "PO-0012",
        description: "2x4 studs",
        ordered: "100.0000",
        received: "80.0000",
        billed_elsewhere: "0.0000",
        quantity: "100.0000",
        po_price: "11.0619",
        price: "11.0619",
        quantity_over: "20.0000",
        price_difference_pct: "0.00",
        status: "amber",
      },
    ],
    ...overrides,
  };
}

export function claimDetail(overrides: Record<string, unknown> = {}) {
  const id = (overrides.id as string | undefined) ?? CLAIM_IDS.theirs;
  return {
    id,
    number: "EXP-0007",
    title: "Kingston client visit",
    status: "submitted",
    status_label: "Awaiting approval",
    claimant: person("u-3", "Sam Sales"),
    submitted_at: "2026-12-03T14:00:00Z",
    currency: "CAD",
    total: "56.50",
    url: `/o/${ORG_IDS.birch}/purchases/expense-claims/${id}`,
    submitted_by: person("u-3", "Sam Sales"),
    decided_by: null,
    decided_at: null,
    rejection_reason: "",
    notes: "",
    lines: [
      {
        id: "cl-1",
        kind: "receipt",
        date: "2026-12-02",
        description: "Lunch with client",
        merchant: "Bistro 21",
        account: { id: "a-2", code: "6400", name: "Meals and entertainment" },
        amount: "56.50",
        receipt: { id: DOC_IDS.receipt, name: "bistro.jpg" },
      },
    ],
    warnings: [],
    can_approve: true,
    blocked: null,
    can_edit: false,
    bill: null,
    ...overrides,
  };
}

export interface ApprovalsEndpointsOptions {
  bills?: unknown[];
  claims?: unknown[];
  /** Override a whole section (gated, forbidden, error). */
  billsSection?: Section;
  claimsSection?: Section;
  /** Bill and claim detail bodies by id. */
  billDetails?: Record<string, Record<string, unknown>>;
  claimDetails?: Record<string, Record<string, unknown>>;
  history?: unknown[];
  attachments?: unknown[];
  /** The decision endpoints' answer: default 200 with the record. */
  decide?: (call: { kind: string; action: string; id: string; body: unknown }) => Response | null;
}

export function attachment(id: string, name: string, mime: string) {
  return {
    id: `att-${id}`,
    record_type: "purchases.Bill",
    record_id: BILL_IDS.within,
    document: { id, name, mime, size: 1000, status: "clean" },
    attached_at: "2026-12-02T15:00:00Z",
    attached_by: "Cleo Clerk",
  };
}

export function approvalsEndpoints(options: ApprovalsEndpointsOptions = {}) {
  const calls: string[] = [];
  const bodies: unknown[] = [];
  const bills = options.bills ?? [billRow()];
  const claims = options.claims ?? [claimRow()];
  const decided = async (kind: string, action: string, id: string, request: Request) => {
    const body: unknown = await request.json().catch(() => null);
    calls.push(`POST ${action} ${kind} ${id}`);
    bodies.push(body);
    const custom = options.decide?.({ kind, action, id, body });
    if (custom) return custom;
    return HttpResponse.json(kind === "bill" ? billDetail({ id }) : claimDetail({ id }));
  };
  const handlers = [
    http.get(apiUrl("/api/v1/mobile/approvals"), ({ request }) => {
      calls.push(`GET approvals ${request.headers.get("X-Numo9-Org")}`);
      return HttpResponse.json({
        as_of: "2026-12-16",
        bills: options.billsSection ?? section(bills),
        expense_claims: options.claimsSection ?? section(claims, { limit: "1000.00" }),
      });
    }),
    http.get(apiUrl("/api/v1/mobile/approvals/bills/:id"), ({ params }) => {
      const id = String(params.id);
      calls.push(`GET bill-approval ${id}`);
      const row = bills.find((item) => (item as { id: string }).id === id) ?? null;
      return HttpResponse.json({ id, approval: row, history: options.history ?? [] });
    }),
    http.get(apiUrl("/api/v1/o/:org/bills/:id"), ({ params }) => {
      const id = String(params.id);
      calls.push(`GET bill ${id}`);
      return HttpResponse.json(options.billDetails?.[id] ?? billDetail({ id }));
    }),
    http.get(apiUrl("/api/v1/o/:org/bills/:id/preview"), ({ params }) => {
      calls.push(`GET preview ${String(params.id)}`);
      return HttpResponse.json(billPreview());
    }),
    http.get(apiUrl("/api/v1/o/:org/files/attachments"), ({ request }) => {
      const url = new URL(request.url);
      calls.push(
        `GET attachments ${url.searchParams.get("record_type")} ${url.searchParams.get("record_id")}`,
      );
      return HttpResponse.json({ results: options.attachments ?? [] });
    }),
    http.get(apiUrl("/api/v1/o/:org/files/:id/url"), ({ params, request }) => {
      const download = new URL(request.url).searchParams.get("download");
      calls.push(`GET url ${String(params.id)} download=${download}`);
      return HttpResponse.json({
        url: `https://files.numo9.test/${String(params.id)}?sig=abc`,
        expires_at: "2026-12-16T15:05:00Z",
      });
    }),
    http.get(apiUrl("/api/v1/o/:org/expense-claims/:id"), ({ params }) => {
      const id = String(params.id);
      calls.push(`GET claim ${id}`);
      return HttpResponse.json(options.claimDetails?.[id] ?? claimDetail({ id }));
    }),
    http.post(apiUrl("/api/v1/o/:org/bills/:id/approve"), ({ params, request }) =>
      decided("bill", "approve", String(params.id), request),
    ),
    http.post(apiUrl("/api/v1/o/:org/bills/:id/reject"), ({ params, request }) =>
      decided("bill", "reject", String(params.id), request),
    ),
    http.post(apiUrl("/api/v1/o/:org/expense-claims/:id/approve"), ({ params, request }) =>
      decided("claim", "approve", String(params.id), request),
    ),
    http.post(apiUrl("/api/v1/o/:org/expense-claims/:id/reject"), ({ params, request }) =>
      decided("claim", "reject", String(params.id), request),
    ),
  ];
  return { handlers, calls, bodies };
}

/** The backend's refusal bodies (codes of purchases/*, rbac/approvals.py). */
export const REFUSALS = {
  limit: () =>
    HttpResponse.json(
      {
        code: "approval.limit_exceeded",
        detail:
          "This bill is for $5,001.00, above your approval limit of $5,000.00. Ask Avery Owner.",
        doc_type: "bill",
        amount: "5001.00",
        limit: "5000.00",
        approvers: [{ id: "u-1", name: "Avery Owner", limit: "50000.00" }],
      },
      { status: 403 },
    ),
  selfBill: () =>
    HttpResponse.json(
      {
        code: "purchases.bill.self_approval",
        detail: "You wrote or submitted this bill: someone else must approve it.",
      },
      { status: 400 },
    ),
  selfClaim: () =>
    HttpResponse.json(
      {
        code: "purchases.expense.self_approval",
        detail: "This is your own expense claim: someone else must approve or reject it.",
      },
      { status: 400 },
    ),
  alreadyDecided: () =>
    HttpResponse.json(
      { code: "purchases.bill.not_draft", detail: "BILL-0004 is already awaiting payment." },
      { status: 400 },
    ),
  conflict: () =>
    HttpResponse.json({ code: "conflict", detail: "Changed.", version: 3 }, { status: 409 }),
};
