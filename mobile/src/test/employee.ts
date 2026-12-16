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
    ...shellEndpoints({ organisations: [org], employees: { [org.id]: true } }),
  ];
}

/** Sign in as the employee of EMPLOYEE_ORG and open `url`. */
export async function renderEmployeeApp(url: string, locale: "en-CA" | "fr-CA" = "en-CA") {
  useOrgStore.getState().setActiveOrg(EMPLOYEE_ORG.id, "employee");
  const { session } = await signedInSession("ada@birch.ca");
  return renderApp({ session, initialUrl: url, locale });
}
