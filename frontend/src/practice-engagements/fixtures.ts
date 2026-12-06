import type { Engagement, EngagementDetail } from "./api";

export const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";

export function engagement(overrides: Partial<Engagement> = {}): Engagement {
  return {
    id: "e1111111-1111-4111-8111-111111111111",
    number: "ENG-0001",
    title: "T2 year-end package",
    status: "in_progress",
    status_label: "In progress",
    organisation: { id: "o1", name: "Maple & Pine Supply Co." },
    owner: { id: "u1", name: "Sam Patel" },
    engagement_date: "2026-12-01",
    period_start: "2026-01-01",
    period_end: "2026-12-31",
    due_date: "2027-03-31",
    recurs: false,
    cancelled_reason: "",
    invoice: null,
    total: "1850.00",
    next: ["cancelled", "in_review"],
    services: ["T2 year-end package"],
    ...overrides,
  };
}

export const ENGAGEMENTS: Engagement[] = [
  engagement({
    id: "e0",
    number: "ENG-0003",
    status: "proposed",
    status_label: "Proposed",
    organisation: { id: "o2", name: "Érable Bakery Inc." },
    next: ["cancelled", "engaged"],
    owner: null,
  }),
  engagement(),
  engagement({
    id: "e2",
    number: "ENG-0002",
    status: "in_review",
    status_label: "In review",
    title: "GST/HST return Q4",
    next: ["cancelled", "completed", "in_progress"],
  }),
];

export function detail(overrides: Partial<EngagementDetail> = {}): EngagementDetail {
  return {
    ...engagement(),
    notes: "",
    lines: [
      {
        service: "s1",
        description: "T2 year-end package",
        billing_type: "one_off",
        unit_label: "",
        tax_code: "sales.ON.standard",
        quantity: "1.00",
        unit_price: "1850.00",
        catalogue_price: "1850.00",
        override_reason: "",
        amount: "1850.00",
      },
    ],
    letters: [],
    activity: [],
    deliverables: [],
    ...overrides,
  };
}

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
