/** Fixtures of the loans suites (FN-01-T13, T14). */
import type { Loan, LoanAccountPreview, LoanListPage, LoanRow } from "./api";

export { serveJson } from "@/banking/fixtures";

export const ORG = "acme";
export const CAR = "44444444-0000-4000-8000-000000000001";
export const LOC = "44444444-0000-4000-8000-000000000002";
export const RBC = "55555555-0000-4000-8000-000000000001";

export function loanRow(over: Partial<LoanRow> = {}): LoanRow {
  return {
    id: CAR,
    label: "Vehicle loan — RBC Royal Bank",
    name: "",
    type: "vehicle",
    direction: "borrowed",
    contact: { id: RBC, name: "RBC Royal Bank" },
    reference: "VL-2026-0418",
    currency: "CAD",
    principal: "35000.00",
    nominal_annual_rate: "6.9900",
    rate_type: "fixed",
    payment_frequency: "monthly",
    term_months: 60,
    balance: "35000.00",
    next_payment_date: "2026-12-01",
    status: "active",
    is_revolving: false,
    is_existing: false,
    archived: false,
    updated_at: "2026-11-30T10:00:00Z",
    ...over,
  };
}

export const LINE = loanRow({
  id: LOC,
  label: "Line of credit — TD Canada Trust",
  type: "line_of_credit",
  contact: { id: RBC, name: "TD Canada Trust" },
  reference: "LOC-4821",
  nominal_annual_rate: "8.7000",
  term_months: null,
  balance: "12400.00",
  next_payment_date: null,
  is_revolving: true,
});

export function loanPage(results: LoanRow[], over: Partial<LoanListPage> = {}): LoanListPage {
  return {
    results,
    count: results.length,
    next_offset: null,
    status_counts: { draft: 0, active: results.length, paid_off: 0, refinanced: 0, written_off: 0 },
    ...over,
  };
}

export function loan(over: Partial<Loan> = {}): Loan {
  return {
    ...loanRow({ status: "draft", balance: "0.00" }),
    compounding: "monthly",
    amortisation_months: null,
    payment_type: "blended",
    payment_amount: null,
    balloon_amount: null,
    disbursement_date: "2026-11-15",
    first_payment_date: "2026-12-01",
    roll_to_business_day: false,
    rate_change_basis: "next_period",
    security_note: "",
    daily_balance_basis: false,
    loan_account: { id: "a-2701", code: "2701", name: "Vehicle loan — RBC Royal Bank" },
    interest_account: { id: "a-6050", code: "6050", name: "Interest expense" },
    accrued_interest_account: null,
    bank_account: null,
    is_shareholder_loan: false,
    number_of_payments: 60,
    terms_locked: false,
    allowed_statuses: ["active"],
    status_reason: "",
    disbursement: { entry: null, linked: false, account: null },
    opening: {
      balance: null,
      as_of: null,
      next_payment_date: null,
      remaining_payments: null,
      source: "",
      entry: null,
    },
    fees: [],
    financed_asset: null,
    assets_available: false,
    documents_count: 0,
    archived_at: null,
    created_at: "2026-11-30T10:00:00Z",
    ...over,
  };
}

export const PREVIEW: LoanAccountPreview = {
  needs_confirmation: true,
  accounts: [
    {
      role: "loan",
      action: "create",
      code: "2701",
      name: "Vehicle loan — RBC Royal Bank",
      gifi: "3140",
      subtype: "non_current_liability",
      parent_code: "2700",
      account: null,
    },
    {
      role: "interest",
      action: "existing",
      code: "6050",
      name: "Interest expense",
      gifi: "8710",
      subtype: "operating_expense",
      parent_code: "",
      account: "a-6050",
    },
    {
      role: "accrued_interest",
      action: "create",
      code: "2630",
      name: "Accrued interest payable",
      gifi: "2629",
      subtype: "current_liability",
      parent_code: "",
      account: null,
    },
  ],
};
