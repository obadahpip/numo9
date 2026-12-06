/** Fixtures of the self-service tests (M-06): Maya Chen at Maple & Pine (Ontario, bi-weekly). */
import type { Me, SlipDetail, SlipRow, StubDetailBody, StubRow } from "./api";

export const ORG = "maple-pine";
export const MAYA_ID = "00000000-0000-4000-8000-0000000006a1";

export const latestStub: StubRow = {
  id: "00000000-0000-4000-8000-0000000006b1",
  pay_date: "2026-11-27",
  period_start: "2026-11-08",
  period_end: "2026-11-21",
  run_type: "regular",
  run_type_label: "Regular",
  run_number: "2026-24",
  gross: "2307.69",
  benefits: "0.00",
  deductions: "609.27",
  net: "1698.42",
  hours: "80.00",
  stub: {
    id: "00000000-0000-4000-8000-0000000006d1",
    version: 1,
    reissued: false,
    reason: "",
    generated_at: "2026-11-27T14:00:00Z",
    language: "en-ca",
  },
  pdf_available: true,
};

/** An earlier stub, re-issued after a correction (version 2). */
export const earlierStub: StubRow = {
  ...latestStub,
  id: "00000000-0000-4000-8000-0000000006b2",
  pay_date: "2026-11-13",
  period_start: "2026-10-25",
  period_end: "2026-11-07",
  run_number: "2026-23",
  gross: "2407.69",
  deductions: "640.11",
  net: "1767.58",
  stub: {
    id: "00000000-0000-4000-8000-0000000006d2",
    version: 2,
    reissued: true,
    reason: "Overtime of 6 November was missing",
    generated_at: "2026-11-20T14:00:00Z",
    language: "en-ca",
  },
};

/** The detail of the latest stub: the figures of the posted line (= the payroll register). */
export function stubDetail(over: Partial<StubDetailBody> = {}): StubDetailBody {
  return {
    ...latestStub,
    earnings: [
      {
        code: "salary",
        kind: "earning",
        label: "Salary",
        quantity: "80.00",
        rate: "28.8461",
        amount: "2307.69",
      },
    ],
    benefits: [],
    deductions: [
      {
        code: "cpp",
        kind: "statutory",
        label: "cpp",
        quantity: null,
        rate: null,
        amount: "126.71",
      },
      { code: "ei", kind: "statutory", label: "ei", quantity: null, rate: null, amount: "37.62" },
      {
        code: "income_tax",
        kind: "statutory",
        label: "income_tax",
        quantity: null,
        rate: null,
        amount: "404.94",
      },
      {
        code: "union_dues",
        kind: "deduction",
        label: "Union dues",
        quantity: null,
        rate: null,
        amount: "40.00",
      },
    ],
    reimbursements: [],
    totals: { benefits: "0.00", deductions: "609.27" },
    year_to_date: {
      year: 2026,
      gross: "55384.56",
      net: "40762.08",
      deductions: "14622.48",
      statutory: { cpp: "3041.04", ei: "902.88", income_tax: "9718.56" },
    },
    deposit: "•••• 4521",
    pay_method: "direct_deposit",
    ...over,
  };
}

export function me(over: Partial<Me> = {}): Me {
  return {
    organisation: { id: "00000000-0000-4000-8000-000000000001", name: "Maple & Pine Supply Co." },
    worker: {
      id: MAYA_ID,
      name: "Maya Chen",
      legal_name: "Maya Chen",
      preferred_name: "",
      employee_number: "E-0001",
      type: "employee",
      status: "active",
      language: "en-ca",
      hire_date: "2021-09-01",
      termination_date: null,
    },
    access: "full",
    access_until: null,
    tour_completed: true,
    sections: {
      pay: true,
      leave: true,
      claims: true,
      timesheets: true,
      documents: true,
      profile: true,
    },
    cards: {
      latest_pay: latestStub,
      vacation: {
        policy: { id: "00000000-0000-4000-8000-0000000006c1", name: "Vacation (Ontario)" },
        days: "8.5",
        pending: "1",
        available: "7.5",
      },
      documents: { slips: 2, latest_slip_year: 2025, to_acknowledge: 1 },
      claims: { draft: 1, submitted: 1 },
      timesheet: { from: "2026-11-30", to: "2026-12-06", minutes: 1890, drafts: 4 },
    },
    ...over,
  };
}

/** Maya with French as her language (stubs, slips, letters — and self-service by default). */
export function meFr(over: Partial<Me> = {}): Me {
  return me({ worker: { ...me().worker, language: "fr-ca" }, ...over });
}

/** Maya's slips as issued (N-08-T18): her 2026 T4 (amended) and 2025 T4. */
export const slipT4: SlipRow = {
  id: "00000000-0000-4000-8000-0000000006e1",
  tax_year: 2026,
  slip_type: "t4",
  report_type: "amended",
  province: "ON",
  issued_at: "2027-02-20T15:00:00Z",
  pdf_available: true,
};

export const slipT4Earlier: SlipRow = {
  ...slipT4,
  id: "00000000-0000-4000-8000-0000000006e2",
  tax_year: 2025,
  report_type: "original",
  issued_at: "2026-02-18T15:00:00Z",
};

/** Luc's RL-1 (Québec) — boxes only, no PDF. */
export const slipRl1: SlipRow = {
  id: "00000000-0000-4000-8000-0000000006e3",
  tax_year: 2026,
  slip_type: "rl1",
  report_type: "original",
  province: "QC",
  issued_at: "2027-02-20T15:00:00Z",
  pdf_available: false,
};

export function slipDetail(row: SlipRow = slipT4): SlipDetail {
  if (row.slip_type === "rl1")
    return {
      ...row,
      boxes: { A: "96000.00", B: "4479.30", E: "11250.40" },
      box_labels: {
        A: "Employment income",
        B: "QPP contributions",
        E: "Québec income tax withheld",
      },
    };
  return {
    ...row,
    boxes: { "14": "68100.00", "16": "3803.18", "18": "1077.40", "22": "11420.55" },
    box_labels: {
      "14": "Employment income",
      "16": "Employee's CPP contributions",
      "18": "Employee's EI premiums",
      "22": "Income tax deducted",
    },
  };
}
