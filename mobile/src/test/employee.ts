// Y-03: fixtures of the employee self-service (/api/v1/me/employee/*) for the pay, requests and
// home tests — bodies in the backend's shapes (numo9.people.me_api / mobile_me_api, M-03 leave).
//
//   server.use(...employeeEndpoints({ org }));   // shell + every employee endpoint
//   const app = await renderEmployeeApp("/pay");
import { useOrgStore } from "@/state";

import { apiUrl, http, HttpResponse } from "./msw";
import { employeeBody, organisation, renderApp, shellEndpoints, signedInSession } from "./shell";

export const EMPLOYEE_ORG = organisation({ membership: { role: "employee" } });
export const STUB_ID = "5a0b1c2d-0000-4000-8000-000000000001";
export const STUB_2025 = "5a0b1c2d-0000-4000-8000-000000000002";
export const SLIP_ID = "5a0b1c2d-0000-4000-8000-0000000000a1";
export const SLIP_AMENDED = "5a0b1c2d-0000-4000-8000-0000000000a2";
export const VACATION = "7c000000-0000-4000-8000-000000000001";
export const SICK = "7c000000-0000-4000-8000-000000000002";
export const STAT = "7c000000-0000-4000-8000-000000000003";
export const PENDING_ID = "9d000000-0000-4000-8000-000000000001";
export const APPROVED_ID = "9d000000-0000-4000-8000-000000000002";

export function stubRow(id: string, payDate: string, net: string, extra: object = {}) {
  return {
    id,
    pay_date: payDate,
    period_start: "2026-11-30",
    period_end: "2026-12-13",
    run_type: "regular",
    run_type_label: "Regular",
    run_number: "2026-25",
    gross: "2615.38",
    benefits: "0.00",
    deductions: "568.00",
    net,
    hours: null,
    stub: {
      id: "st-1",
      version: 1,
      reissued: false,
      reason: "",
      generated_at: "2026-12-18T10:00:00Z",
      language: "en",
    },
    pdf_available: true,
    ...extra,
  };
}

const item = (kind: string, code: string, label: string, amount: string, extra: object = {}) => ({
  code,
  kind,
  label,
  quantity: null,
  rate: null,
  amount,
  ...extra,
});

/** The stub detail of STUB_ID — every figure distinct so the tie-out finds each one. */
export function stubDetail(overrides: object = {}) {
  return {
    ...stubRow(STUB_ID, "2026-12-18", "2047.38"),
    earnings: [
      item("earning", "salary", "Salary", "2515.38"),
      item("earning", "overtime", "Overtime", "100.00", { quantity: "2.00", rate: "50.0000" }),
    ],
    benefits: [item("benefit", "group_life", "Group life insurance", "12.40")],
    deductions: [
      item("statutory", "cpp", "CPP", "143.27"),
      item("statutory", "cpp2", "CPP2", "8.11"),
      item("statutory", "ei", "EI", "42.63"),
      item("statutory", "federal_tax", "federal_tax", "250.10"),
      item("statutory", "provincial_tax", "provincial_tax", "123.89"),
    ],
    reimbursements: [],
    employer_contributions: [
      item("employer", "cpp_employer", "cpp_employer", "143.27"),
      item("employer", "ei_employer", "ei_employer", "59.68"),
    ],
    totals: { benefits: "12.40", deductions: "568.00" },
    year_to_date: {
      year: 2026,
      gross: "62769.12",
      net: "49137.12",
      deductions: "13632.00",
      statutory: {
        cpp: "3438.48",
        cpp2: "194.64",
        ei: "1023.12",
        federal_tax: "6002.40",
        provincial_tax: "2973.36",
      },
      by_code: {
        earning: { salary: "60369.12", overtime: "2400.00" },
        benefit: { group_life: "297.60" },
        statutory: {
          cpp: "3438.48",
          cpp2: "194.64",
          ei: "1023.12",
          federal_tax: "6002.40",
          provincial_tax: "2973.36",
        },
        employer: { cpp_employer: "3438.48", ei_employer: "1432.32" },
      },
    },
    deposit: "•••521",
    pay_method: "direct_deposit",
    ...overrides,
  };
}

export function slip(id: string, year: number, extra: object = {}) {
  return {
    id,
    tax_year: year,
    slip_type: "t4",
    report_type: "original",
    amended: false,
    province: "ON",
    issued_at: `${year + 1}-02-20T15:00:00Z`,
    available_by: `${year + 1}-02-28`,
    pdf_available: true,
    ...extra,
  };
}

export function slipsBody() {
  const issued = slip(SLIP_ID, 2025);
  const amended = slip(SLIP_AMENDED, 2024, { report_type: "amended", amended: true });
  return {
    years: [
      { tax_year: 2026, available_by: "2027-02-28", issued: false, slips: [] },
      { tax_year: 2025, available_by: "2026-02-28", issued: true, slips: [issued] },
      { tax_year: 2024, available_by: "2025-02-28", issued: true, slips: [amended] },
    ],
    results: [issued, amended],
  };
}

export function slipDetail(overrides: object = {}) {
  return {
    ...slip(SLIP_ID, 2025),
    boxes: {
      "14": "68000.00",
      "16": "3754.45",
      "18": "1077.48",
      "22": "10412.55",
      "29": "",
      "54": "123456789RP0001",
    },
    box_labels: {
      "14": "Employment income",
      "16": "Employee's CPP contributions",
      "18": "Employee's EI premiums",
      "22": "Income tax deducted",
      "29": "Employment code",
      "54": "Employer's account number",
    },
    ...overrides,
  };
}

const policyRef = (id: string, name: string, type: string, hasBalance = true) => ({
  id,
  name,
  leave_type: type,
  has_balance: hasBalance,
  hours_per_day: "7.5",
});

export const POLICIES = [
  {
    ...policyRef(VACATION, "Vacation", "vacation"),
    accrual_method: "per_period_pct",
    accrual_rate: "4",
    annual_days: null,
    jurisdiction: "ON",
    allow_negative: false,
    negative_limit_days: null,
    active: true,
  },
  {
    ...policyRef(SICK, "Sick days", "sick"),
    accrual_method: "annual_grant",
    accrual_rate: null,
    annual_days: "3",
    jurisdiction: "ON",
    allow_negative: false,
    negative_limit_days: null,
    active: true,
  },
  {
    ...policyRef(STAT, "Statutory holidays", "statutory", false),
    accrual_method: "none",
    accrual_rate: null,
    annual_days: null,
    jurisdiction: "ON",
    allow_negative: false,
    negative_limit_days: null,
    active: true,
  },
];

export function leaveRequest(id: string, status: string, extra: object = {}) {
  return {
    id,
    worker: { id: "w-1", name: "Ada Birch", province: "ON" },
    policy: policyRef(VACATION, "Vacation", "vacation"),
    start_date: "2027-01-11",
    end_date: "2027-01-13",
    starts_afternoon: false,
    ends_morning: false,
    hours: null,
    days: "3",
    hours_total: "22.5",
    note: "",
    status,
    submitted_at: "2026-12-10T14:00:00Z",
    submitted_by: "Ada Birch",
    decided_at: status === "approved" ? "2026-12-11T14:00:00Z" : null,
    decided_by: status === "approved" ? "Omar Haddad" : null,
    decision_reason: "",
    routed_to: "manager",
    approver: "Omar Haddad",
    allowed_actions: status === "submitted" ? ["approved", "cancelled", "rejected"] : ["cancelled"],
    created_at: "2026-12-10T14:00:00Z",
    holidays: [],
    attachments: [],
    ...extra,
  };
}

export function leaveBody(year = 2026, extra: object = {}) {
  return {
    as_of: year === 2026 ? "2026-12-16" : `${year}-12-31`,
    year,
    years: [2026, 2025, 2024],
    policies: POLICIES,
    balances: [
      {
        worker: { id: "w-1", name: "Ada Birch" },
        policy: policyRef(VACATION, "Vacation", "vacation"),
        days: year === 2026 ? "13" : "6",
        hours: "97.5",
        amount: year === 2026 ? "1356.00" : null,
        pending: year === 2026 ? "3" : "0",
        available: year === 2026 ? "10" : "6",
        entries: 4,
        entitlement: {
          years_of_service: 3,
          pct: "4",
          per_hour: null,
          annual_days: "10",
          weeks: "2",
          rule: null,
          next_step: { on: "2028-03-01", years: 5, pct: "6", weeks: "3", days: "15" },
        },
      },
      {
        worker: { id: "w-1", name: "Ada Birch" },
        policy: policyRef(SICK, "Sick days", "sick"),
        days: "3",
        hours: "22.5",
        amount: null,
        pending: "0",
        available: "3",
        entries: 1,
        entitlement: {
          years_of_service: 3,
          pct: null,
          per_hour: null,
          annual_days: "3",
          weeks: null,
          rule: null,
          next_step: null,
        },
      },
    ],
    requests: [
      leaveRequest(PENDING_ID, "submitted"),
      leaveRequest(APPROVED_ID, "approved", {
        start_date: "2026-08-03",
        end_date: "2026-08-07",
        days: "4",
        policy: policyRef(VACATION, "Vacation", "vacation"),
      }),
    ],
    ...extra,
  };
}

// ---- Y-03-T14…T22: claims, timesheets, profile -------------------------------------------------

export const CLAIM_DRAFT = "c1a10000-0000-4000-8000-000000000001";
export const CLAIM_REJECTED = "c1a10000-0000-4000-8000-000000000002";
export const CLAIM_PAID = "c1a10000-0000-4000-8000-000000000003";
export const CLAIM_APPROVED = "c1a10000-0000-4000-8000-000000000004";
export const OFFICE = "acc00000-0000-4000-8000-000000006080";
export const MEALS = "acc00000-0000-4000-8000-000000006100";
export const HST_ON = "7a000000-0000-4000-8000-0000000000aa";
export const GST = "7a000000-0000-4000-8000-0000000000bb";
export const PROJECT = "9e000000-0000-4000-8000-000000000001";
export const TASK = "9e000000-0000-4000-8000-000000000011";
export const ENTRY_1 = "e0000000-0000-4000-8000-000000000001";
export const ENTRY_2 = "e0000000-0000-4000-8000-000000000002";

export function claimRow(id: string, status: string, extra: object = {}) {
  return {
    id,
    number: status === "draft" ? "" : `EXP-00${id.slice(-1)}`,
    title: "Client visit Kingston",
    status,
    status_label: status,
    claimant: { id: "u-1", name: "Ada Birch" },
    submitted_at: status === "draft" ? null : "2026-12-01T15:00:00Z",
    currency: "CAD",
    total: "56.50",
    url: "",
    reimbursed_on: null,
    reimbursement_due: null,
    ...extra,
  };
}

export function claimsBody() {
  return {
    counts: { draft: 1, submitted: 0, approved: 1, rejected: 1, paid: 0 },
    results: [
      claimRow(CLAIM_DRAFT, "draft"),
      claimRow(CLAIM_REJECTED, "rejected", { total: "113.00" }),
      claimRow(CLAIM_PAID, "approved", { total: "86.40", reimbursed_on: "2026-12-11" }),
      claimRow(CLAIM_APPROVED, "approved", { total: "20.00", reimbursement_due: "2027-01-05" }),
    ],
  };
}

export function receiptLine(extra: object = {}) {
  return {
    id: "l-1",
    kind: "receipt",
    date: "2026-12-01",
    description: "",
    account: { id: OFFICE, code: "6080", name: "Office supplies" },
    amount: "56.50",
    tracking: {},
    project: null,
    merchant: "Staples",
    tax_code: { id: HST_ON, code: "purchase.ON.standard" },
    receipt: { id: "d0c00000-0000-4000-8000-0000000000r1", name: "receipt.jpg" },
    ...extra,
  };
}

export function claimDetail(id: string, status: string, extra: object = {}) {
  const row = claimsBody().results.find((r) => r.id === id) ?? claimRow(id, status);
  return {
    ...row,
    status,
    submitted_by: null,
    decided_by: status === "rejected" ? { id: "u-2", name: "Omar Haddad" } : null,
    decided_at: status === "rejected" ? "2026-12-03T15:00:00Z" : null,
    rejection_reason: status === "rejected" ? "Missing the receipt for the lunch." : "",
    notes: "",
    lines: [receiptLine()],
    warnings: [],
    can_approve: false,
    blocked: "self",
    can_edit: status === "draft" || status === "rejected",
    bill: null,
    ...extra,
  };
}

export function mileageRate(extra: object = {}) {
  return {
    date: "2026-12-16",
    region: "provinces",
    first_tier_rate: "0.72",
    second_tier_rate: "0.66",
    tier_threshold_km: 5000,
    year_to_date_km: "0",
    ...extra,
  };
}

export function categoriesBody() {
  return {
    categories: [
      { id: OFFICE, code: "6080", name: "Office supplies", used: 2, itc_restriction_pct: null },
      {
        id: MEALS,
        code: "6100",
        name: "Meals and entertainment",
        used: 0,
        itc_restriction_pct: "50",
      },
    ],
    tax_codes: [
      { id: HST_ON, code: "purchase.ON.standard", name: "HST 13 % (ON)" },
      { id: GST, code: "purchase.gst", name: "GST 5 %" },
    ],
    default_tax_code: HST_ON,
  };
}

export function timeOptions() {
  return {
    projects: [
      {
        id: PROJECT,
        code: "RENO-24",
        name: "Kitchen renovation",
        status: "active",
        customer: "Lee Family",
        tasks: [{ id: TASK, name: "Demolition" }],
      },
    ],
    people: [],
    me: { id: "u-1", name: "Ada Birch" },
  };
}

export function timeEntry(
  id: string,
  date: string,
  minutes: number,
  status = "draft",
  extra: object = {},
) {
  return {
    id,
    user: { id: "u-1", name: "Ada Birch" },
    project: { id: PROJECT, code: "RENO-24", name: "Kitchen renovation" },
    task: null,
    date,
    minutes,
    duration: `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`,
    billable: true,
    notes: "",
    status,
    status_label: status,
    running: false,
    rejection_reason: "",
    can_edit: status === "draft" || status === "rejected",
    ...extra,
  };
}

/** The week of Monday `from` with the given entries (totals computed like the server). */
export function weekBody(from: string, entries: ReturnType<typeof timeEntry>[]) {
  const days: Record<string, number> = {};
  const counts: Record<string, number> = {};
  for (const e of entries) {
    days[e.date] = (days[e.date] ?? 0) + e.minutes;
    counts[e.status] = (counts[e.status] ?? 0) + 1;
  }
  const to = new Date(`${from}T12:00:00Z`);
  to.setUTCDate(to.getUTCDate() + 6);
  return {
    from,
    to: to.toISOString().slice(0, 10),
    minutes: entries.reduce((sum, e) => sum + e.minutes, 0),
    days,
    counts,
    results: entries,
  };
}

export function profileBody(extra: object = {}) {
  return {
    id: "w-1",
    name: "Ada Birch",
    legal_name: "Ada Birch",
    preferred_name: "",
    legal_first_name: "Ada",
    legal_last_name: "Birch",
    employee_number: "E-104",
    type: "employee",
    status: "active",
    language: "en-ca",
    hire_date: "2023-03-01",
    termination_date: null,
    position: "Site lead",
    department: "Renovations",
    manager: "Omar Haddad",
    email: "ada@birch.ca",
    phone: "416-555-0100",
    address: {
      line1: "1 King St",
      line2: "",
      city: "Toronto",
      province: "ON",
      postal_code: "M5H 1A1",
    },
    emergency_contact: { name: "Sam Birch", relationship: "Spouse", phone: "416-555-0199" },
    province_of_employment: "ON",
    pay_method: "direct_deposit",
    direct_deposit: { account: "•••521", status: "verified", pending: null },
    td1: {
      tax_year: 2026,
      forms: [
        { id: "td-1", jurisdiction: "FED", tax_year: 2026, total_claim_amount: "16129.00" },
        { id: "td-2", jurisdiction: "ON", tax_year: 2026, total_claim_amount: "12399.00" },
      ],
    },
    approvals: { bank: true, td1: false },
    next_effective: null,
    changes: [],
    ...extra,
  };
}

/** The default handlers of the claims, timesheets and profile endpoints. */
export function claimsAndTimeEndpoints() {
  return [
    http.get(apiUrl("/api/v1/me/employee/claims"), () => HttpResponse.json(claimsBody())),
    http.get(apiUrl("/api/v1/me/employee/claims/mileage-rate"), () =>
      HttpResponse.json(mileageRate()),
    ),
    http.get(apiUrl("/api/v1/me/employee/claims/:id"), ({ params }) => {
      const row = claimsBody().results.find((r) => r.id === params.id);
      return row
        ? HttpResponse.json(claimDetail(row.id, row.status))
        : HttpResponse.json(
            { detail: "This document isn't in your self-service.", code: "self_service.not_found" },
            { status: 404 },
          );
    }),
    http.get(apiUrl("/api/v1/o/:org/expense-claims/categories"), () =>
      HttpResponse.json(categoriesBody()),
    ),
    http.get(apiUrl("/api/v1/o/:org/time-entries/options"), () => HttpResponse.json(timeOptions())),
    http.get(apiUrl("/api/v1/me/employee/timesheets"), ({ request }) => {
      const from = new URL(request.url).searchParams.get("from") ?? "2026-12-14";
      return HttpResponse.json(weekBody(from, []));
    }),
    http.get(apiUrl("/api/v1/me/employee/profile"), () => HttpResponse.json(profileBody())),
  ];
}

export interface EmployeeEndpointsOptions {
  me?: object;
  leave?: (year: number) => object;
}

/** The shell (employee organisation) and every employee endpoint, with the default bodies. */
export function employeeEndpoints({ me, leave = leaveBody }: EmployeeEndpointsOptions = {}) {
  const org = EMPLOYEE_ORG;
  return [
    // before the shell's own /me/employee handler (MSW answers with the first match)
    http.get(apiUrl("/api/v1/me/employee"), () =>
      HttpResponse.json(
        me ??
          employeeBody(org.id, {
            latest_pay: stubRow(STUB_ID, "2026-12-18", "2047.38"),
            next_pay: {
              pay_date: "2027-01-01",
              period_start: "2026-12-14",
              period_end: "2026-12-27",
              schedule: "Bi-weekly staff",
              frequency: "biweekly",
            },
          }),
      ),
    ),
    http.get(apiUrl("/api/v1/me/employee/pay-stubs"), () =>
      HttpResponse.json({
        years: [2026, 2025],
        results: [
          stubRow(STUB_ID, "2026-12-18", "2047.38"),
          stubRow("5a0b1c2d-0000-4000-8000-000000000003", "2026-12-04", "2050.12", {
            stub: {
              id: "st-0",
              version: 2,
              reissued: true,
              reason: "Bonus",
              generated_at: null,
              language: "en",
            },
          }),
          stubRow(STUB_2025, "2025-12-19", "1980.00"),
        ],
      }),
    ),
    http.get(apiUrl("/api/v1/me/employee/pay-stubs/:id"), ({ params }) =>
      params.id === STUB_ID
        ? HttpResponse.json(stubDetail())
        : HttpResponse.json(
            { detail: "This document isn't in your self-service.", code: "self_service.not_found" },
            { status: 404 },
          ),
    ),
    http.get(apiUrl("/api/v1/me/employee/pay-stubs/:id/pdf"), ({ params }) =>
      HttpResponse.json({
        url: `https://files.numo9.test/stub-${String(params.id)}.pdf?sig=1`,
        expires_at: "2026-12-16T15:05:00Z",
        name: "pay-stub.pdf",
        version: 1,
      }),
    ),
    http.get(apiUrl("/api/v1/me/employee/slips"), () => HttpResponse.json(slipsBody())),
    http.get(apiUrl("/api/v1/me/employee/slips/:id"), () => HttpResponse.json(slipDetail())),
    http.get(apiUrl("/api/v1/me/employee/slips/:id/pdf"), ({ params }) =>
      HttpResponse.json({
        url: `https://files.numo9.test/slip-${String(params.id)}.pdf?sig=1`,
        expires_at: "2026-12-16T15:05:00Z",
        name: "t4-2025.pdf",
      }),
    ),
    http.get(apiUrl("/api/v1/me/employee/leave"), ({ request }) => {
      const year = Number(new URL(request.url).searchParams.get("year") ?? 2026);
      return HttpResponse.json(leave(year));
    }),
    ...claimsAndTimeEndpoints(),
    ...shellEndpoints({ organisations: [org], employees: { [org.id]: true } }),
  ];
}

/** Sign in as the employee of EMPLOYEE_ORG and open `url`. */
export async function renderEmployeeApp(url: string, locale: "en-CA" | "fr-CA" = "en-CA") {
  useOrgStore.getState().setActiveOrg(EMPLOYEE_ORG.id, "employee");
  const { session } = await signedInSession("ada@birch.ca");
  return renderApp({ session, initialUrl: url, locale });
}
