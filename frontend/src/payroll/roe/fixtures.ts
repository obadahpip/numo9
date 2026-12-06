/** Fixtures of the ROE screens (N-09-T09): Maya Chen's bi-weekly ROE (shortage of work). */
import type { Prefill, Reference, RoeDetail, RoeList, Validation } from "./roeApi";

export const ROE_ID = "3f2a1b0c-9d8e-4f7a-8b6c-5d4e3f2a1b0c";
export const WORKER_ID = "7a6b5c4d-3e2f-4a1b-9c8d-7e6f5a4b3c2d";

const BLOCKS = ["1", "2", "3", "4", "5", "7", "8", "9", "13", "20", "6", "10", "11", "12"];
const ALL = [...BLOCKS, "15A", "15B", "15C", "14", "16", "18", "17A", "17B", "17C", "19"];
const SECTIONS: [string, string[]][] = [
  ["identification", ["1", "2", "3"]],
  ["employer", ["4", "5", "7"]],
  ["employee", ["8", "9", "13", "20"]],
  ["period", ["6", "10", "11", "12"]],
  ["insurable", ["15A", "15B", "15C"]],
  ["reason", ["14", "16", "18"]],
  ["final_pay", ["17A", "17B", "17C", "19"]],
];

export function validation(problems: Validation["blocks"] = {}): Validation {
  const blocks: Validation["blocks"] = {};
  for (const block of ALL) blocks[block] = problems[block] ?? { status: "ok", issues: [] };
  const worst = (keys: string[]) => {
    const seen = keys.map((k) => blocks[k]?.status);
    return seen.includes("error") ? "error" : seen.includes("warning") ? "warning" : "ok";
  };
  const issues = Object.values(blocks).flatMap((b) => b.issues);
  return {
    valid: !issues.some((i) => i.severity === "error"),
    errors: issues.filter((i) => i.severity === "error").length,
    warnings: issues.filter((i) => i.severity === "warning").length,
    blocks,
    sections: SECTIONS.map(([key, keys]) => ({ key, blocks: keys, status: worst(keys) })),
  };
}

export const MISSING_15C = validation({
  "15C": {
    status: "error",
    issues: [
      {
        block: "15C",
        field: "pay_periods",
        code: "roe.v.no_final_period",
        message: "Enter the insurable earnings of pay period 1 (the final pay period), even 0.00.",
        severity: "error",
      },
    ],
  },
  "13": {
    status: "warning",
    issues: [
      {
        block: "13",
        field: "occupation",
        code: "roe.v.no_occupation",
        message: "Add the employee's occupation (job title).",
        severity: "warning",
      },
    ],
  },
});

export function roeDetail(overrides: Partial<RoeDetail> = {}): RoeDetail {
  return {
    id: ROE_ID,
    worker: {
      id: WORKER_ID,
      name: "Maya Chen",
      employee_number: "E-0042",
      termination_date: "2026-11-13",
    },
    status: "draft",
    status_label: "Draft",
    serial_number: "",
    amends: null,
    amendment: null,
    reason: "A00",
    last_day_paid: "2026-11-13",
    final_pay_period_end: "2026-11-20",
    due_on: "2026-11-25",
    errors: 1,
    warnings: 1,
    fields: {
      payroll_reference: "E-0042",
      pay_period_type: "B",
      first_day_worked: "2026-05-11",
      last_day_paid: "2026-11-13",
      final_pay_period_end: "2026-11-20",
      occupation: "",
      recall_code: "U",
      recall_date: null,
      insurable_hours: "1050.00",
      insurable_earnings: null,
      reason: "A00",
      contact_name: "Dana Lee",
      contact_phone: "416 555 0142",
      comments: "",
      language: "E",
    },
    rule: { hours_periods: 27, earnings_periods: 27, total_earnings_periods: 14 },
    pay_periods: [],
    payments: [],
    employer: {
      name: "Maple & Pine Supply Co. Ltd.",
      address: "120 King Street West, Toronto",
      province: "ON",
      postal_code: "M5H 1J9",
      rp_number: "123456782 RP 0001",
    },
    employee: {
      first_name: "Maya",
      last_name: "Chen",
      address: "45 Queen Street East, Toronto",
      province: "ON",
      postal_code: "M5C 1R6",
      sin: "*** *** 286",
    },
    submitted_at: null,
    validation: MISSING_15C,
    can: {
      edit: true,
      ready: true,
      draft: false,
      submit: false,
      amend: false,
      delete: true,
      export: true,
    },
    ...overrides,
  };
}

export function reference(): Reference {
  return {
    reasons: [
      {
        code: "A00",
        group: "A",
        name: "Shortage of work / end of contract or season",
        recall_allowed: true,
        needs_comment: false,
      },
      { code: "E00", group: "E", name: "Quit", recall_allowed: false, needs_comment: false },
      { code: "K00", group: "K", name: "Other", recall_allowed: true, needs_comment: true },
    ],
    pay_period_types: [
      {
        code: "W",
        name: "Weekly",
        periods_per_year: 52,
        hours_periods: 53,
        earnings_periods: 53,
        total_earnings_periods: 27,
      },
      {
        code: "B",
        name: "Bi-weekly",
        periods_per_year: 26,
        hours_periods: 27,
        earnings_periods: 27,
        total_earnings_periods: 14,
      },
    ],
    money_codes: [
      { block: "17A", code: "2", name: "Paid because no longer working" },
      { block: "17C", code: "Y00", name: "Pay in lieu of notice" },
      { block: "19", code: "PSL01", name: "Paid sick leave" },
    ],
    blocks: [
      { value: "17A", label: "Vacation pay (17A)" },
      { value: "17B", label: "Statutory holiday pay (17B)" },
      { value: "17C", label: "Other monies (17C)" },
      { value: "19", label: "Special payments (19)" },
    ],
    recall_codes: [
      { value: "U", label: "Unknown" },
      { value: "N", label: "Not returning" },
      { value: "Y", label: "Expected date of recall" },
    ],
    languages: [
      { value: "E", label: "English" },
      { value: "F", label: "French" },
    ],
    periods: [
      { value: "day", label: "Per day" },
      { value: "week", label: "Per week" },
    ],
    statuses: [
      { value: "draft", label: "Draft" },
      { value: "ready", label: "Ready to submit" },
    ],
    sections: SECTIONS.map(([key, blocks]) => ({ key, blocks })),
  };
}

export function roeList(): RoeList {
  return {
    roes: [
      {
        id: ROE_ID,
        worker: {
          id: WORKER_ID,
          name: "Maya Chen",
          employee_number: "E-0042",
          termination_date: "2026-11-13",
        },
        status: "draft",
        status_label: "Draft",
        serial_number: "",
        amends: null,
        reason: "A00",
        last_day_paid: "2026-11-13",
        final_pay_period_end: "2026-11-20",
        due_on: "2026-11-25",
        errors: 1,
        warnings: 0,
      },
      {
        id: "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
        worker: {
          id: "w-2",
          name: "Omar Haddad",
          employee_number: "E-0043",
          termination_date: "2026-10-30",
        },
        status: "submitted",
        status_label: "Submitted",
        serial_number: "W12345678",
        amends: null,
        reason: "E00",
        last_day_paid: "2026-10-30",
        final_pay_period_end: "2026-11-06",
        due_on: "2026-11-11",
        errors: 0,
        warnings: 0,
      },
    ],
    can: { manage: true, export: true },
  };
}

export function prefill(): Prefill {
  return {
    worker: {
      id: WORKER_ID,
      name: "Maya Chen",
      employee_number: "E-0042",
      termination_date: "2026-11-13",
    },
    values: {
      payroll_reference: "E-0042",
      first_day_worked: "2026-01-05",
      last_day_paid: "2026-11-13",
      final_pay_period_end: "2026-11-13",
      occupation: "Warehouse associate",
      pay_period_type: "B",
      language: "E",
      contact_name: "Dana Lee",
      contact_phone: "416 555 0100",
    },
    sources: {
      payroll_reference: "worker",
      first_day_worked: "worker",
      last_day_paid: "worker",
      final_pay_period_end: "worker",
      occupation: "position",
      pay_period_type: "pay_schedule",
      language: "worker",
      contact_name: "user",
      contact_phone: "organisation",
    },
    payroll_history: false,
  };
}
