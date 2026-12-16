// Y-03-T06: the pay stub's figures as rows — "this pay" and "year to date" columns — straight from
// GET /api/v1/me/employee/pay-stubs/{id}. Nothing is computed here but the lookup of each item's
// YTD (year_to_date.by_code[kind][code], summed by the server); the tie-out test checks every
// figure on screen equals the API.
import { toCents } from "@/format";

import type { PayStubDetail, PayStubItem } from "./api";

export type StubSectionKey = "earnings" | "benefits" | "deductions" | "reimbursements" | "employer";

export interface StubFigureRow {
  key: string;
  code: string;
  kind: string;
  /** The server's label (item type name / description); the screen may translate known codes. */
  label: string;
  quantity: string | null;
  rate: string | null;
  amount: string | null;
  ytd: string | null;
}

export interface StubSection {
  key: StubSectionKey;
  rows: StubFigureRow[];
}

/** Statutory deduction codes the web names (selfService.pay.code.*). */
export const STATUTORY_LABEL_KEYS: Readonly<Record<string, string>> = {
  cpp: "cpp",
  cpp2: "cpp2",
  qpp: "qpp",
  qpp2: "qpp2",
  ei: "ei",
  qpip: "qpip",
  income_tax: "incomeTax",
  federal_tax: "federalTax",
  provincial_tax: "provincialTax",
  quebec_tax: "quebecTax",
};

/** Employer contribution codes (mobileEmployee.stub.employerCode.*). */
export const EMPLOYER_CODES = [
  "cpp_employer",
  "cpp2_employer",
  "qpp_employer",
  "qpp2_employer",
  "ei_employer",
  "qpip_employer",
  "eht",
  "hsf",
  "workers_comp",
  "vacation_accrual",
  "rrsp_match",
] as const;

function rows(items: readonly PayStubItem[], ytd: PayStubDetail["year_to_date"]["by_code"]) {
  return items.map((item, index) => ({
    key: `${item.kind}-${item.code}-${index}`,
    code: item.code,
    kind: item.kind,
    label: item.label,
    quantity: item.quantity,
    rate: item.rate,
    amount: item.amount,
    ytd: ytd?.[item.kind]?.[item.code] ?? null,
  }));
}

/** The stub's sections in the order of the web stub; empty sections are left out. */
export function stubSections(stub: PayStubDetail): StubSection[] {
  const ytd = stub.year_to_date.by_code ?? {};
  const sections: StubSection[] = [
    { key: "earnings", rows: rows(stub.earnings, ytd) },
    { key: "benefits", rows: rows(stub.benefits, ytd) },
    { key: "deductions", rows: rows(stub.deductions, ytd) },
    { key: "reimbursements", rows: rows(stub.reimbursements, ytd) },
    { key: "employer", rows: rows(stub.employer_contributions ?? [], ytd) },
  ];
  return sections.filter((section) => section.rows.length > 0);
}

/** Sum of a section's "this pay" amounts in cents (integer maths, never floats). */
export function sectionCents(section: StubSection): number {
  return section.rows.reduce((total, row) => total + (row.amount ? toCents(row.amount) : 0), 0);
}
