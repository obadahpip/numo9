import type { Deadline, DeadlineList } from "./api";

export const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";
export const MAPLE = "7d1f6a2e-1c1a-4c55-9f61-2d8a8f2c1a11";
export const TODAY = "2026-07-20";

export function deadline(overrides: Partial<Deadline> = {}): Deadline {
  return {
    id: "d1111111-1111-4111-8111-111111111111",
    type: "gst_hst_return",
    type_label: "GST/HST return",
    label: "123456782 RT 0001 · 2026-04-01 – 2026-06-30",
    organisation: { id: MAPLE, name: "Maple & Pine Supply Co.", time_zone: "America/Toronto" },
    registration: "123456782 RT 0001",
    period_start: "2026-04-01",
    period_end: "2026-06-30",
    due_date: "2026-07-31",
    due_at: "2026-07-31T23:59:59-04:00",
    nominal_due_date: "2026-07-31",
    rolled: false,
    skipped: [],
    holidays_checked: true,
    status: "due_soon",
    amount: null,
    currency: "CAD",
    derived: true,
    editable: false,
    note: "",
    source_type: "tax.filingperiod",
    risk: { level: "none", reasons: [] },
    actions: {
      open_return: `/o/${MAPLE}/tax/returns`,
      pay: null,
      open_engagement: null,
      source: `/o/${MAPLE}/tax/returns`,
    },
    filed_at: null,
    paid_at: null,
    ...overrides,
  };
}

export const DEADLINES: Deadline[] = [
  deadline({
    id: "d0",
    type: "payroll_remittance",
    label: "123456782 RP 0001 · 2026-06-01 – 2026-06-30",
    due_date: "2026-07-15",
    due_at: "2026-07-15T23:59:59-04:00",
    status: "overdue",
    amount: "4218.30",
    risk: { level: "high", reasons: ["overdue"] },
    actions: {
      open_return: null,
      pay: `/o/${MAPLE}/tax/payments`,
      open_engagement: null,
      source: `/o/${MAPLE}/payroll/remittances`,
    },
  }),
  deadline({ id: "d1" }),
  deadline({
    id: "d2",
    type: "gst_hst_payment",
    amount: "12904.00",
    nominal_due_date: "2026-08-01",
    due_date: "2026-08-03",
    due_at: "2026-08-03T23:59:59-04:00",
    rolled: true,
    skipped: [
      { day: "2026-08-01", reason: "weekend" },
      { day: "2026-08-02", reason: "weekend" },
    ],
    status: "upcoming",
    risk: { level: "medium", reasons: ["due_within_7_days", "not_started"] },
    actions: {
      open_return: `/o/${MAPLE}/tax/returns`,
      pay: `/o/${MAPLE}/tax/payments?obligation=o1`,
      open_engagement: null,
      source: `/o/${MAPLE}/tax/returns`,
    },
  }),
  deadline({
    id: "d3",
    type: "custom",
    label: "Call Ana about T2 records",
    organisation: { id: "o2", name: "Érable Bakery Inc.", time_zone: "America/Toronto" },
    due_date: "2026-08-10",
    due_at: "2026-08-10T23:59:59-04:00",
    status: "upcoming",
    derived: false,
    editable: true,
    note: "Bring the GIFI",
    source_type: "",
    actions: { open_return: null, pay: null, open_engagement: null, source: null },
  }),
];

export function list(deadlines: Deadline[] = DEADLINES): DeadlineList {
  return {
    as_of: "2026-07-20T15:00:00Z",
    range: { from: "2026-07-13", to: "2026-09-18" },
    count: deadlines.length,
    counts: {
      overdue: deadlines.filter((d) => d.status === "overdue").length,
      due_soon: deadlines.filter((d) => d.status === "due_soon").length,
      upcoming: deadlines.filter((d) => d.status === "upcoming").length,
      filed: 0,
      paid: 0,
    },
    deadlines,
  };
}

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
