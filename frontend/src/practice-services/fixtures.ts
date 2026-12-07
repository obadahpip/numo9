import type { Service } from "./api";

/** Sample services of Lakeview CPA (wireframes o01-600…602). */
export const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";

export function service(overrides: Partial<Service> = {}): Service {
  return {
    id: "11111111-1111-4111-8111-111111111111",
    name: "Monthly bookkeeping",
    code: "SVC-001",
    description: "Bank and card transactions coded and reconciled every month.",
    category: { id: "c1", name: "Bookkeeping" },
    billing_type: "monthly",
    billing_type_label: "Monthly",
    unit_label: "",
    default_tax_code: "sales.ON.standard",
    portal_visible: true,
    deliverables: [{ key: "reconcile", label: "Reconcile", kind: "task", due_offset_days: 5 }],
    archived: false,
    archived_at: null,
    price_today: {
      id: "p1",
      amount: "350.00",
      currency: "CAD",
      effective_from: "2026-01-01",
      effective_to: "2026-12-31",
    },
    next_price: {
      id: "p2",
      amount: "375.00",
      currency: "CAD",
      effective_from: "2027-01-01",
      effective_to: null,
    },
    created_at: "2026-01-01T12:00:00Z",
    updated_at: "2026-01-01T12:00:00Z",
    ...overrides,
  };
}

export const SERVICES: Service[] = [
  service(),
  service({
    id: "22222222-2222-4222-8222-222222222222",
    name: "Payroll run",
    code: "SVC-004",
    category: { id: "c2", name: "Payroll" },
    billing_type: "per_unit",
    billing_type_label: "Per unit",
    unit_label: "employee",
    portal_visible: false,
    price_today: {
      id: "p3",
      amount: "12.00",
      currency: "CAD",
      effective_from: "2026-01-01",
      effective_to: null,
    },
    next_price: null,
  }),
  service({
    id: "33333333-3333-4333-8333-333333333333",
    name: "Old review",
    code: "SVC-009",
    category: null,
    archived: true,
    archived_at: "2026-06-01T12:00:00Z",
    next_price: null,
  }),
];

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
