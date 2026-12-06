/** Fixtures of the tax-payment screens (G-09): Maple & Pine Supply Co., Ontario (wireframes 520–523). */
import type {
  Obligation,
  ObligationDetail,
  ObligationList,
  PaymentDetail,
  PaymentSummary,
} from "./api";

export const GST_ID = "11111111-1111-4111-8111-111111111111";
export const PAYROLL_ID = "22222222-2222-4222-8222-222222222222";
export const REFUND_ID = "33333333-3333-4333-8333-333333333333";
export const PAID_ID = "44444444-4444-4444-8444-444444444444";
export const PAY_ID = "55555555-5555-4555-8555-555555555555";
export const BANK_ID = "66666666-6666-4666-8666-666666666666";

export function obligation(overrides: Partial<Obligation> = {}): Obligation {
  return {
    id: GST_ID,
    kind: "gst_hst",
    kind_label: "GST/HST",
    agency: "cra",
    agency_label: "Canada Revenue Agency",
    label: "GST/HST — 2026-07-01 to 2026-09-30",
    registration: "r-1",
    program_account: "123456782RT0001",
    period_start: "2026-07-01",
    period_end: "2026-09-30",
    due_date: "2026-10-31",
    amount_due: "1234.56",
    paid_elsewhere: "0.00",
    amount_paid: "0.00",
    balance: "1234.56",
    status: "owing",
    status_label: "Owing",
    return_filed: true,
    payable: true,
    in_flight: null,
    tab: "owing",
    ...overrides,
  };
}

export function obligationList(overrides: Partial<ObligationList> = {}): ObligationList {
  return {
    results: [
      obligation(),
      obligation({
        id: PAYROLL_ID,
        kind: "payroll_remittance",
        kind_label: "Payroll source deductions",
        label: "Source deductions — October 2026",
        program_account: "123456782RP0001",
        period_start: "2026-10-01",
        period_end: "2026-10-31",
        due_date: "2026-11-15",
        amount_due: "1541.90",
        balance: "1541.90",
      }),
      obligation({
        id: REFUND_ID,
        label: "GST/HST — 2026-04-01 to 2026-06-30",
        period_start: "2026-04-01",
        period_end: "2026-06-30",
        due_date: "2026-07-31",
        amount_due: "-310.00",
        balance: "-310.00",
        status: "refund_expected",
        status_label: "Refund expected",
        payable: false,
        return_filed: false,
      }),
      obligation({
        id: PAID_ID,
        label: "GST/HST — 2026-01-01 to 2026-03-31",
        period_start: "2026-01-01",
        period_end: "2026-03-31",
        due_date: "2026-04-30",
        amount_paid: "980.00",
        amount_due: "980.00",
        balance: "0.00",
        status: "paid",
        status_label: "Paid",
        payable: false,
        tab: "paid",
      }),
    ],
    counts: { owing: 3, scheduled: 0, in_progress: 0, paid: 1 },
    owing_total: "2776.46",
    gated: [],
    route: {
      route: "provider",
      provider_key: "stub",
      label: "Sandbox provider (stub)",
      sandbox: true,
      default_source_account: { id: BANK_ID, name: "RBC Chequing" },
    },
    bank_accounts: [{ id: BANK_ID, name: "RBC Chequing" }],
    kinds: [
      { value: "gst_hst", label: "GST/HST" },
      { value: "qst", label: "QST" },
      { value: "payroll_remittance", label: "Payroll source deductions" },
      { value: "corp_instalment", label: "Corporate tax instalment" },
      { value: "corp_balance", label: "Corporate tax balance due" },
      { value: "prov_payroll", label: "Provincial payroll tax" },
    ],
    can: { initiate: true, approve: true },
    ...overrides,
  };
}

export function summary(overrides: Partial<PaymentSummary> = {}): PaymentSummary {
  return {
    id: PAY_ID,
    status: "submitted",
    status_label: "Submitted",
    amount: "1234.56",
    route: "provider",
    scheduled_for: null,
    initiated_by: { id: "u-1", name: "Omar Haddad" },
    created_at: "2026-10-20T15:00:00Z",
    ...overrides,
  };
}

export function paymentDetail(overrides: Partial<PaymentDetail> = {}): PaymentDetail {
  return {
    ...summary(),
    obligation: {
      id: GST_ID,
      label: "GST/HST — 2026-07-01 to 2026-09-30",
      kind: "gst_hst",
      agency: "cra",
      program_account: "123456782RT0001",
      due_date: "2026-10-31",
    },
    currency: "CAD",
    route_label: "Payment provider",
    provider_key: "stub",
    provider_ref: "STUB-0001",
    attempt_no: 1,
    confirmation_no: "",
    failure_reason: "",
    source_account: { id: BANK_ID, name: "RBC Chequing" },
    payment_date: "2026-10-20",
    journal: null,
    receipt: null,
    approved_by: null,
    submitted_at: "2026-10-20T15:00:01Z",
    confirmed_at: null,
    next_step: null,
    posting_error: "",
    bank_file: null,
    timeline: [
      {
        from: null,
        from_label: null,
        to: "initiated",
        to_label: "Initiated",
        source: "person",
        source_label: "Person",
        actor: { id: "u-1", name: "Omar Haddad" },
        note: "",
        at: "2026-10-20T15:00:00Z",
        data: {},
      },
      {
        from: "initiated",
        from_label: "Initiated",
        to: "submitted",
        to_label: "Submitted",
        source: "provider",
        source_label: "Payment provider",
        actor: null,
        note: "",
        at: "2026-10-20T15:00:01Z",
        data: { provider_ref: "STUB-0001" },
      },
    ],
    can: {
      approve: false,
      cancel: true,
      send: false,
      retry: false,
      download_bank_file: false,
      confirm_bank: false,
    },
    ...overrides,
  };
}

export function obligationDetail(overrides: Partial<ObligationDetail> = {}): ObligationDetail {
  const list = obligationList();
  return {
    ...obligation(),
    details: { return_status: "filed", line: "113C" },
    payments: [],
    preflight: {
      can_pay: true,
      checks: [
        {
          key: "program_account",
          severity: "ok",
          message: "Program account 123456782 RT 0001 is valid for GST/HST.",
          help: "",
        },
        { key: "amount", severity: "ok", message: "Paying $1,234.56 of $1,234.56.", help: "" },
        {
          key: "period_locked",
          severity: "ok",
          message: "October 20, 2026 is in an open Tax period.",
          help: "",
        },
        {
          key: "return_filed",
          severity: "ok",
          message: "The GST/HST return for this period is marked filed.",
          help: "",
        },
        {
          key: "balance",
          severity: "ok",
          message: "RBC Chequing shows $8,200.00 in your books.",
          help: "",
        },
        { key: "provider", severity: "ok", message: "Sandbox — no money moves.", help: "" },
      ],
    },
    assisted: {
      agency: "cra",
      agency_label: "Canada Revenue Agency",
      link: "https://www.canada.ca/en/revenue-agency/services/make-a-payment-canada-revenue-agency.html",
      business_number: "123456782",
      program_account: "123456782RT0001",
      period_end: "2026-09-30",
      amount: "1234.56",
      reference: "123456782RT0001 2026-09-30",
    },
    route: list.route,
    bank_accounts: list.bank_accounts,
    can: { initiate: true },
    ...overrides,
  };
}
