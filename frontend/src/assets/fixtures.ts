/** Fixtures of the fixed-asset suites (I-01-T16…T20). */
import type {
  Asset,
  AssetListPage,
  AssetRow,
  AssetType,
  CCAClass,
  Overview,
  Reconciliation,
  SchedulePreview,
} from "./api";

export { serveJson } from "@/banking/fixtures";

export const ORG = "acme";
export const DESK = "66666666-0000-4000-8000-000000000001";
export const LAPTOP = "66666666-0000-4000-8000-000000000002";
export const FURNITURE = "77777777-0000-4000-8000-000000000001";
export const COMPUTERS = "77777777-0000-4000-8000-000000000002";

export function assetRow(over: Partial<AssetRow> = {}): AssetRow {
  return {
    id: DESK,
    number: "FA-0001",
    name: "Reception desk",
    asset_type: { id: FURNITURE, name: "Furniture and fixtures" },
    status: "registered",
    serial_number: "RD-2026",
    location: "Front office",
    purchase_date: "2026-07-01",
    in_service_date: "2026-07-01",
    cost: "10000.00",
    book_method: "sl",
    cca_class: { class_no: "8", rate: "20.00" },
    source: {
      kind: "bill",
      bill: "88888888-0000-4000-8000-000000000001",
      bill_number: "BILL-0007",
    },
    updated_at: "2026-11-30T10:00:00Z",
    ...over,
  };
}

export const LAPTOP_ROW = assetRow({
  id: LAPTOP,
  number: "FA-0002",
  name: "Dell Latitude laptop",
  asset_type: { id: COMPUTERS, name: "Computer equipment" },
  status: "draft",
  serial_number: "",
  location: "",
  in_service_date: null,
  cost: "1899.00",
  cca_class: null,
  source: { kind: "" },
});

export function assetPage(rows: AssetRow[] = [assetRow(), LAPTOP_ROW]): AssetListPage {
  return {
    results: rows,
    count: rows.length,
    next_offset: null,
    status_counts: { draft: 1, registered: 1, disposed: 0 },
    total_cost: rows.reduce((sum, r) => sum + Number(r.cost), 0).toFixed(2),
  };
}

export function overview(over: Partial<Overview> = {}): Overview {
  return {
    start_date: "2026-04-01",
    start_source: "conversion",
    setup_required: false,
    status_counts: { draft: 1, registered: 1, disposed: 0 },
    empty: false,
    asset_types: 6,
    ...over,
  };
}

export function reconciliation(over: Partial<Reconciliation> = {}): Reconciliation {
  return {
    as_of: "2026-12-31",
    balanced: true,
    register_cost: "48200.00",
    gl_cost: "48200.00",
    register_accum: "0.00",
    gl_accum: "0.00",
    register_nbv: "48200.00",
    gl_nbv: "48200.00",
    difference: "0.00",
    rows: [
      {
        asset_type_id: FURNITURE,
        asset_type: "Furniture and fixtures",
        cost_account: "1620 · Furniture and fixtures",
        accum_account: "1621 · Accumulated amortization – furniture and fixtures",
        assets: 2,
        register_cost: "48200.00",
        gl_cost: "48200.00",
        cost_difference: "0.00",
        register_accum: "0.00",
        gl_accum: "0.00",
        accum_difference: "0.00",
        balanced: true,
        shared: false,
        offending: [],
        more: false,
      },
    ],
    ...over,
  };
}

export const OUT_OF_BALANCE = reconciliation({
  balanced: false,
  gl_cost: "48950.00",
  gl_nbv: "48950.00",
  difference: "-750.00",
  rows: [
    {
      ...reconciliation().rows[0]!,
      gl_cost: "48950.00",
      cost_difference: "-750.00",
      balanced: false,
      offending: [
        {
          entry: "99999999-0000-4000-8000-000000000001",
          entry_number: 42,
          date: "2026-06-20",
          line_id: 7,
          account: "1620",
          debit: "750.00",
          credit: "0.00",
          description: "Shelving, not registered",
          source_type: "",
        },
      ],
    },
  ],
});

export function assetType(over: Partial<AssetType> = {}): AssetType {
  return {
    id: FURNITURE,
    name: "Furniture and fixtures",
    cost_account: { id: "a1", code: "1620", name: "Furniture and fixtures" },
    accum_dep_account: { id: "a2", code: "1621", name: "Accumulated amortization" },
    dep_expense_account: { id: "a3", code: "6500", name: "Amortization of tangible assets" },
    default_book_method: "sl",
    default_book_rate: null,
    default_useful_life_months: 120,
    default_cca_class_no: "8",
    template_key: "furniture",
    assets: 1,
    ...over,
  };
}

export const TYPES: AssetType[] = [
  assetType(),
  assetType({
    id: COMPUTERS,
    name: "Computer equipment",
    cost_account: { id: "a4", code: "1630", name: "Computer equipment" },
    default_useful_life_months: 36,
    default_cca_class_no: "50",
    template_key: "computer",
    assets: 1,
  }),
];

export function ccaClass(over: Partial<CCAClass> = {}): CCAClass {
  return {
    id: 3,
    class_no: "8",
    description: "furniture, fixtures, most equipment",
    rate: "20.00",
    method: "db",
    rate_label: "20 % declining balance",
    label: "Class 8 — furniture, fixtures, most equipment · 20 % declining balance",
    half_year_rule: true,
    aii_eligible: true,
    immediate_expensing_eligible: true,
    cost_cap: null,
    effective_from: "1990-01-01",
    effective_to: null,
    ...over,
  };
}

export const CLASSES: CCAClass[] = [
  ccaClass(),
  ccaClass({
    id: 5,
    class_no: "10",
    description: "automotive equipment, vehicles",
    rate: "30.00",
    rate_label: "30 % declining balance",
    label: "Class 10 — automotive equipment, vehicles · 30 % declining balance",
  }),
  ccaClass({
    id: 9,
    class_no: "50",
    description: "computer hardware and systems software",
    rate: "55.00",
    rate_label: "55 % declining balance",
    label: "Class 50 — computer hardware and systems software · 55 % declining balance",
  }),
  ccaClass({
    id: 11,
    class_no: "53",
    description: "manufacturing and processing machinery (2016–2025)",
    rate: "50.00",
    rate_label: "50 % declining balance",
    label: "Class 53 — manufacturing and processing machinery · 50 % declining balance",
    effective_from: "2016-01-01",
    effective_to: "2025-12-31",
  }),
];

export function schedule(over: Partial<SchedulePreview> = {}): SchedulePreview {
  const years = ["2026", "2027", "2028", "2029", "2030"];
  const book = ["500.00", "1000.00", "1000.00", "1000.00", "1000.00"];
  const cca = ["1000.00", "1800.00", "1440.00", "1152.00", "921.60"];
  return {
    rows: years.map((year, index) => ({
      start: `${year}-01-01`,
      end: `${year}-12-31`,
      book_opening_nbv: null,
      book_charge: book[index] ?? null,
      book_closing_nbv: null,
      ucc_opening: null,
      cca: cca[index] ?? null,
      ucc_closing: null,
    })),
    totals: { book_charge: "4500.00", cca: "6313.60" },
    problems: {},
    ...over,
  };
}

export function asset(over: Partial<Asset> = {}): Asset {
  const row = assetRow();
  return {
    ...row,
    residual_value: "0.00",
    book_rate: null,
    useful_life_months: 120,
    convention: "full_month",
    cca_class: ccaClass(),
    half_year_rule: true,
    aii_flag: false,
    immediate_expensing: false,
    opening_accum_dep: "0.00",
    accounts: {
      cost: { id: "a1", code: "1620", name: "Furniture and fixtures" },
      accumulated: { id: "a2", code: "1621", name: "Accumulated amortization" },
      expense: { id: "a3", code: "6500", name: "Amortization of tangible assets" },
    },
    registered_at: "2026-07-02T10:00:00Z",
    registered_by: "Owner",
    bought_before_start: false,
    start_date: "2026-04-01",
    can_edit: true,
    can_register: false,
    can_delete: false,
    created_at: "2026-07-01T10:00:00Z",
    ...over,
  };
}
