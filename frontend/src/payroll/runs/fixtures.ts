/** Pay-run answers for the step 4–5 tests (same shapes as `GET /payroll/runs/<id>`). */
import type { PayRunSummary, Preflight } from "./runApi";

export const RUN_ID = "5d0b0c7e-2f4c-4b7f-9b1a-0c6f1d2e3a45";

const LINKS_BEFORE: PayRunSummary["links"] = [
  { key: "journal", available: false, available_after: null, href: null },
  { key: "register", available: false, available_after: "N-05", href: null },
  { key: "eft", available: false, available_after: "N-06", href: null },
  { key: "stubs", available: false, available_after: "N-05", href: null },
];

/** Run 2026-25, submitted by Dana Lee: 24,850.12 to approve; seen by Sam Patel (limit 20,000). */
export function submittedRun(overrides: Partial<PayRunSummary> = {}): PayRunSummary {
  return {
    id: RUN_ID,
    number: "2026-25",
    run_type: "regular",
    status: "submitted",
    status_label: "Submitted",
    tax_method: "periodic",
    off_cycle: false,
    stale: false,
    schedule: { id: "s1", name: "Bi-weekly staff" },
    period_start: "2026-11-22",
    period_end: "2026-12-05",
    pay_date: "2026-12-11",
    employees: 12,
    totals: {
      gross: "22940.00",
      benefits: "0.00",
      employee_deductions: "5744.84",
      employer_contributions: "1910.12",
      net: "17195.16",
      approval_amount: "24850.12",
      cash_needed: "24850.12",
    },
    confirmation: "2026-25",
    approval: {
      amount: "24850.12",
      limit: "20000.00",
      within_limit: false,
      is_preparer: false,
      next_approvers: [{ id: "u-omar", name: "Omar Haddad", limit: "50000.00" }],
    },
    history: [
      {
        action: "submitted",
        label: "Submitted for approval",
        by: "Dana Lee",
        at: "2026-12-07T15:48:00+00:00",
        amount: "24850.12",
        limit: null,
        approvers: [{ id: "u-omar", name: "Omar Haddad", limit: "50000.00" }],
        reason: "",
      },
    ],
    approved_by: null,
    posted_by: null,
    posted_at: null,
    journal: null,
    links: LINKS_BEFORE,
    reverses: null,
    reversal: null,
    allowed_actions: ["approve", "send_back"],
    can: { approve: true, post: true },
    ...overrides,
  };
}

export function approvedRun(overrides: Partial<PayRunSummary> = {}): PayRunSummary {
  return submittedRun({
    status: "approved",
    status_label: "Approved",
    approved_by: "Omar Haddad",
    allowed_actions: ["post", "send_back"],
    approval: {
      amount: "24850.12",
      limit: "30000.00",
      within_limit: true,
      is_preparer: true,
      next_approvers: [{ id: "u-omar", name: "Omar Haddad", limit: "50000.00" }],
    },
    ...overrides,
  });
}

export function postedRun(overrides: Partial<PayRunSummary> = {}): PayRunSummary {
  return approvedRun({
    status: "posted",
    status_label: "Posted",
    posted_by: "Dana Lee",
    posted_at: "2026-12-07T16:02:00+00:00",
    journal: { id: "j-1482", number: 1482, date: "2026-12-11" },
    links: [
      {
        key: "journal",
        available: true,
        available_after: null,
        href: "/o/org-1/accounting/journals/j-1482",
      },
      ...LINKS_BEFORE.slice(1),
    ],
    allowed_actions: ["mark_paid", "reverse"],
    created: true,
    ...overrides,
  });
}

/** Run 2026-25 as a draft (step 1–2, N-02-T15 / T16). */
export function draftRun(overrides: Partial<PayRunSummary> = {}): PayRunSummary {
  return submittedRun({
    status: "draft",
    status_label: "Draft",
    totals: {
      gross: "22940.00",
      benefits: "0.00",
      employee_deductions: "0.00",
      employer_contributions: "0.00",
      net: "22940.00",
      approval_amount: "22940.00",
      cash_needed: "22940.00",
    },
    period: {
      number: 25,
      pay_dates_in_year: 26,
      periods_per_year: 26,
      extra: false,
      scheduled_pay_date: "2026-12-11",
    },
    history: [],
    allowed_actions: ["calculate", "discard"],
    can: { approve: true, post: true, prepare: true },
    ...overrides,
  });
}

/** The wireframe's checklist: 2 to fix, 2 worth a look, 2 passed (N-02-T06). */
export function preflight(overrides: Partial<Preflight> = {}): Preflight {
  const run = `%2Fo%2Forg-1%2Fpayroll%2Fruns%2F${RUN_ID}`;
  return {
    ok: false,
    blocking: 2,
    warnings: 2,
    checks: [
      {
        code: "payroll.preflight.td1_missing",
        severity: "fix",
        message:
          "Ryan O'Connor has no TD1 claim amounts. Enter their federal and provincial TD1 before calculating income tax.",
        fix_url: `/o/org-1/people/employees/w-ryan?tab=tax&return=${run}`,
        worker: { id: "w-ryan", name: "Ryan O'Connor" },
        params: {},
      },
      {
        code: "payroll.preflight.gl_mapping",
        severity: "fix",
        message:
          "No account is mapped for “Gross wages expense” (Warehouse). Map it in Payroll settings › GL mapping.",
        fix_url: `/o/org-1/payroll/settings?return=${run}#gl-mapping`,
        worker: null,
        params: { reason: "payroll.glmap.missing" },
      },
      {
        code: "payroll.preflight.bank_missing",
        severity: "check",
        message: "Priya Nair is paid by direct deposit but has no bank details.",
        fix_url: `/o/org-1/people/employees/w-priya?tab=bank&return=${run}`,
        worker: { id: "w-priya", name: "Priya Nair" },
        params: {},
      },
      {
        code: "payroll.preflight.province_change",
        severity: "check",
        message:
          "Julien Tremblay's province of employment changed on 2026-11-30 (ON → QC). This run uses QC, the province on the pay date.",
        fix_url: `/o/org-1/people/employees/w-julien?tab=overview&return=${run}`,
        worker: { id: "w-julien", name: "Julien Tremblay" },
        params: { date: "2026-11-30", before: "ON", after: "QC" },
      },
      {
        code: "payroll.preflight.sin_invalid",
        severity: "passed",
        message: "SINs pass the CRA check digit (12 employees).",
        fix_url: null,
        worker: null,
        params: {},
      },
      {
        code: "payroll.preflight.terminated_with_hours",
        severity: "passed",
        message: "No terminated employee has hours in this period.",
        fix_url: null,
        worker: null,
        params: {},
      },
    ],
    ...overrides,
  };
}

/** Nothing blocks: the two amber items only. */
export function preflightClear(): Preflight {
  const all = preflight();
  return { ...all, ok: true, blocking: 0, checks: all.checks.filter((c) => c.severity !== "fix") };
}
