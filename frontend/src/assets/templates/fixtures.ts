/** Fixtures of the depreciation template suites (I-04-T09/T10): the client furniture template. */
import type {
  SelfTest,
  TemplateDetail,
  TemplateList,
  TemplateRowData,
  TemplateVersion,
  ValidationReport,
} from "./api";

export { serveJson } from "@/banking/fixtures";

export const ORG = "acme";
export const V1 = "99999999-0000-4000-8000-000000000001";
export const V2 = "99999999-0000-4000-8000-000000000002";
export const PV1 = "99999999-0000-4000-8000-000000000003";

export const FURNITURE_ROW: TemplateRowData = {
  row: 2,
  category: "furniture",
  label: "Office furniture, fixtures and shop fittings",
  book_method: "db",
  rate: "20.00",
  life_months: null,
  convention: "full_month",
  residual_pct: "0.00",
  cca_class_no: "8",
  half_year_rule: true,
};

export const LEASEHOLD_ROW: TemplateRowData = {
  row: 6,
  category: "leasehold",
  label: "Over the five-year lease",
  book_method: "sl",
  rate: null,
  life_months: 60,
  convention: "full_month",
  residual_pct: "0.00",
  cca_class_no: "13",
  half_year_rule: false,
};

export const PASSED: SelfTest = {
  status: "passed",
  ok: true,
  message: "Worked example reproduced to the cent.",
  lines: [],
};

export const FAILED: SelfTest = {
  status: "failed",
  ok: false,
  message: "The worked example doesn't match the computed schedule in 2027.",
  lines: [
    {
      year: 2026,
      period_start: "2026-01-01",
      period_end: "2026-12-31",
      expected_charge: "1000.00",
      computed_charge: "1000.00",
      charge_difference: "0.00",
      expected_nbv: "9000.00",
      computed_nbv: "9000.00",
      nbv_difference: "0.00",
      ok: true,
    },
    {
      year: 2027,
      period_start: "2027-01-01",
      period_end: "2027-12-31",
      expected_charge: "1850.00",
      computed_charge: "1800.00",
      charge_difference: "-50.00",
      expected_nbv: "7150.00",
      computed_nbv: "7200.00",
      nbv_difference: "50.00",
      ok: false,
    },
  ],
};

export function report(over: Partial<ValidationReport> = {}): ValidationReport {
  return {
    ok: true,
    publishable: true,
    tax_year: 2026,
    filename: "client_furniture.xlsx",
    headers: ["Asset category", "Method", "Rate %", "CCA class"],
    columns: {
      "Asset category": "category",
      Method: "book_method",
      "Rate %": "rate",
      "CCA class": "cca_class_no",
    },
    fields: [
      { key: "category", label: "Category", required: true },
      { key: "book_method", label: "Book method", required: true },
      { key: "rate", label: "Rate (%)", required: false },
      { key: "cca_class_no", label: "CCA class", required: true },
    ],
    example_headers: ["Category", "Cost"],
    example_columns: { Category: "category", Cost: "cost" },
    example_fields: [
      { key: "category", label: "Category", required: true },
      { key: "cost", label: "Cost", required: true },
    ],
    row_count: 2,
    rows: [FURNITURE_ROW, LEASEHOLD_ROW],
    errors: [],
    problems: [],
    example: null,
    self_test: PASSED,
    ...over,
  };
}

export function version(over: Partial<TemplateVersion> = {}): TemplateVersion {
  return {
    id: V1,
    number: 1,
    label: "v1 · 2026",
    tax_year: 2026,
    status: "published",
    status_label: "Published",
    level: "organisation",
    level_label: "Organisation",
    owner: "Acme Furniture Ltd.",
    source_filename: "client_furniture.xlsx",
    created_at: "2026-11-30T10:00:00Z",
    created_by: { name: "Dana Lee" },
    published_at: "2026-11-30T10:05:00Z",
    published_by: { name: "Dana Lee" },
    superseded_at: null,
    self_test: { status: "passed", message: "Worked example reproduced to the cent." },
    active: true,
    ...over,
  };
}

export function detail(over: Partial<TemplateDetail> = {}): TemplateDetail {
  return {
    ...version(),
    rows: [FURNITURE_ROW, LEASEHOLD_ROW],
    example: null,
    mapping: {},
    ...over,
  };
}

export function list(over: Partial<TemplateList> = {}): TemplateList {
  return {
    results: [
      version({
        id: V2,
        number: 2,
        label: "v2 · 2027",
        tax_year: 2027,
        status: "draft",
        status_label: "Draft",
        published_at: null,
        published_by: null,
        active: false,
      }),
      version(),
      version({
        id: PV1,
        level: "practice",
        level_label: "Practice",
        owner: "North Star CPA",
        active: false,
      }),
    ],
    active: [
      { tax_year: 2027, organisation: V1, practice: PV1 },
      { tax_year: 2026, organisation: V1, practice: PV1 },
    ],
    practice: null,
    can_manage: true,
    can_manage_practice: false,
    ...over,
  };
}
