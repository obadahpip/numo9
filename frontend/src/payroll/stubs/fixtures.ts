/** Stub, tie-out and register answers for the N-05-T09 tests (shapes of the N-05-T08 API). */
import type { RegisterBody, RunStubs, StubDetail, TieOut } from "./stubApi";

export const RUN = "5d0b0c7e-2f4c-4b7f-9b1a-0c6f1d2e3a45";
export const STUB = "a1b2c3d4-0000-4000-8000-000000000001";
export const MAYA = "b1b2c3d4-0000-4000-8000-000000000002";
export const JOURNAL = "c1b2c3d4-0000-4000-8000-000000000003";

export function tieout(status: "ok" | "failed" = "ok"): TieOut {
  return {
    status,
    status_label: status === "ok" ? "Ties to the journal" : "Doesn't tie to the journal",
    checked_at: "2026-12-11T15:00:00+00:00",
    checked_by: null,
    difference: status === "ok" ? "0.00" : "0.01",
    rows: [
      {
        account: 1,
        code: "2210",
        name: "2210 CPP payable",
        register: status === "ok" ? "-295.22" : "-295.23",
        journal: "-295.22",
        difference: status === "ok" ? "0.00" : "-0.01",
      },
    ],
  };
}

export function runStubs(overrides: Partial<RunStubs> = {}): RunStubs {
  return {
    run: {
      id: RUN,
      number: "2026-25",
      status: "posted",
      pay_date: "2026-12-11",
      posted: true,
      journal: { id: JOURNAL, number: 42 },
    },
    batch: {
      id: "batch-1",
      kind: "initial",
      status: "done",
      status_label: "Ready",
      total: 2,
      ready: 2,
      failed: 0,
      chunks: 1,
      job: null,
      created_by: "Dana Lee",
      created_at: "2026-12-11T15:00:00+00:00",
      finished_at: "2026-12-11T15:00:20+00:00",
    },
    stubs: [
      {
        id: STUB,
        worker: { id: MAYA, name: "Maya Chen", employee_number: "E-0007" },
        line: 11,
        version: 2,
        versions: 2,
        is_current: true,
        status: "ready",
        status_label: "Ready",
        error: "",
        language: "en-ca",
        net: "1892.57",
        file_name: "Pay-stub-2026-25-Maya-Chen-v2.pdf",
        generated_at: "2026-12-14T15:02:00+00:00",
        reason: "Overtime added",
      },
      {
        id: "a1b2c3d4-0000-4000-8000-000000000009",
        worker: { id: "w-2", name: "Luc Tremblay", employee_number: "E-0008" },
        line: 12,
        version: 1,
        versions: 1,
        is_current: true,
        status: "ready",
        status_label: "Ready",
        error: "",
        language: "fr-ca",
        net: "1604.18",
        file_name: "Pay-stub-2026-25-Luc-Tremblay-v1.pdf",
        generated_at: "2026-12-11T15:00:10+00:00",
        reason: "",
      },
    ],
    tieout: tieout(),
    can: { generate: true },
    ...overrides,
  };
}

export function stubDetail(overrides: Partial<StubDetail> = {}): StubDetail {
  const [maya] = runStubs().stubs;
  return {
    ...(maya as StubDetail),
    data: {
      run: {
        id: RUN,
        number: "2026-25",
        period_start: "2026-11-22",
        period_end: "2026-12-05",
        pay_date: "2026-12-11",
      },
      worker: MAYA,
      province: "ON",
      employer: { name: "Maple & Pine Supply Co.", address: ["1200 Bay Street"] },
      employee: {
        name: "Maya Chen",
        address: [],
        number: "E-0007",
        department: "Operations",
        language: "en-ca",
      },
      sections: [
        {
          key: "earnings",
          title: "Earnings",
          current: "2615.38",
          ytd: "65384.50",
          rows: [
            {
              key: "earning:salary:",
              kind: "earning",
              code: "salary",
              label: "Regular salary",
              current: "2615.38",
              ytd: "65384.50",
              quantity: "75.00",
              rate: null,
            },
          ],
        },
        {
          key: "deductions",
          title: "Deductions",
          current: "722.81",
          ytd: "18070.25",
          rows: [
            {
              key: "statutory:cpp:",
              kind: "statutory",
              code: "cpp",
              label: "CPP contributions",
              current: "147.61",
              ytd: "3690.25",
              quantity: null,
              rate: null,
            },
          ],
        },
      ],
      totals: {
        gross: "2615.38",
        gross_ytd: "65384.50",
        deductions: "722.81",
        deductions_ytd: "18070.25",
        net: "1892.57",
        net_ytd: "47314.25",
        benefits: "0.00",
        employer_contributions: "207.29",
        reimbursements: "0.00",
        hours: "75.00",
      },
      deposit: { method: "direct_deposit", account: "•••• 4521" },
      vacation: {
        policy: "Vacation (Ontario)",
        days: "7.00",
        hours: "56.00",
        amount: "1412.37",
        accrued_amount: "104.62",
      },
    },
    run: {
      id: RUN,
      number: "2026-25",
      pay_date: "2026-12-11",
      journal: { id: JOURNAL, number: 42 },
    },
    history: [
      {
        id: STUB,
        version: 2,
        is_current: true,
        status: "ready",
        created_at: "2026-12-14T15:02:00+00:00",
        created_by: "Omar Haddad",
        reason: "Overtime added",
        net: "1892.57",
      },
      {
        id: "old",
        version: 1,
        is_current: false,
        status: "ready",
        created_at: "2026-12-11T15:00:00+00:00",
        created_by: null,
        reason: "",
        net: "1810.00",
      },
    ],
    can: { reissue: true },
    ...overrides,
  };
}

export function registerBody(status: "ok" | "failed" = "ok"): RegisterBody {
  const keys = ["hours", "statutory:cpp", "gross", "deductions", "net", "employer"];
  return {
    report: "payroll_register",
    params: { run: "2026-25" },
    columns: [
      { key: keys[0] as string, label: "Hours" },
      { key: keys[1] as string, label: "CPP contributions" },
      { key: keys[2] as string, label: "Gross pay" },
      { key: keys[3] as string, label: "Employee deductions" },
      { key: keys[4] as string, label: "Net pay" },
      { key: keys[5] as string, label: "Employer contributions" },
    ],
    rows: [
      {
        key: "department:OPS",
        label: "Operations (OPS)",
        kind: "section",
        level: 0,
        values: [],
        drill: null,
      },
      {
        key: `worker:${MAYA}`,
        label: "Maya Chen",
        kind: "row",
        level: 1,
        values: ["75.00", "147.61", "2615.38", "722.81", "1892.57", "207.29"],
        drill: {
          kind: "payroll_lines",
          worker: MAYA,
          employee_number: "E-0007",
          lines: [
            {
              line: 11,
              run: RUN,
              run_number: "2026-25",
              pay_date: "2026-12-11",
              journal: JOURNAL,
              journal_number: 42,
            },
          ],
        },
      },
      {
        key: "subtotal:OPS",
        label: "Total Operations (OPS)",
        kind: "total",
        level: 1,
        values: ["75.00", "147.61", "2615.38", "722.81", "1892.57", "207.29"],
        drill: null,
      },
    ],
    totals: [
      {
        key: "total",
        label: "Total — 1 employees",
        kind: "total",
        level: 0,
        values: ["75.00", "147.61", "2615.38", "722.81", "1892.57", "207.29"],
        drill: null,
      },
    ],
    alerts:
      status === "ok"
        ? []
        : [
            {
              code: "payroll.register.tieout_failed",
              level: "error",
              message:
                "Pay run 2026-25 doesn't tie to its payroll journal: 2210. Fix before continuing.",
            },
          ],
    header: { title: "Payroll register" },
    runs: [
      {
        id: RUN,
        number: "2026-25",
        pay_date: "2026-12-11",
        status: "posted",
        journal: { id: JOURNAL, number: 42 },
        tieout: tieout(status),
      },
    ],
  };
}
