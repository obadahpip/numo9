/**
 * Test fixtures of the disposal drawer and list (I-05-T10): the wireframe's worked example —
 * Showroom shelving, cost 6,000.00, sold for 2,000.00 → catch-up 150.00, accumulated removed
 * 3,550.00, NBV 2,450.00, loss 450.00; Class 8 disposition 2,000.00 (UCC 9,000.00 → 7,000.00).
 */
import type { Disposal, DisposalPreview } from "./api";

export const ORG = "maple";
export const ASSET = { id: "a-7", number: "FA-0007", name: "Showroom shelving" };

export function preview(overrides: Partial<DisposalPreview> = {}): DisposalPreview {
  return {
    asset: ASSET,
    disposal_date: "2026-06-15",
    kind: "sale",
    cost_pct: "100.00",
    is_full: true,
    proceeds: {
      amount: "2000.00",
      currency: "",
      foreign: null,
      rate: null,
      rate_date: null,
      rate_source: "",
    },
    link: null,
    accounting: {
      catch_up: { amount: "150.00", from: "2026-04-01", to: "2026-06-30", months: 3 },
      cost_before: "6000.00",
      cost_removed: "6000.00",
      accum_before: "3550.00",
      accum_removed: "3550.00",
      nbv: "2450.00",
      proceeds: "2000.00",
      gain_loss: "-450.00",
      result: "loss",
      cost_after: "0.00",
      accum_after: "0.00",
      residual_after: "0.00",
      resume_from: null,
    },
    tax: {
      tax_year: 2026,
      class_no: "8",
      capital_cost: "6000.00",
      proceeds: "2000.00",
      disposition: "2000.00",
      capital_gain: "0.00",
      has_capital_gain: false,
      ucc_before: "9000.00",
      ucc_after: "7000.00",
    },
    journal: {
      date: "2026-06-15",
      lines: [
        line("6500", "Amortization of tangible assets", "150.00", "0.00", "accounting"),
        line("1621", "Accumulated amortization", "0.00", "150.00", "accounting"),
        line("1621", "Accumulated amortization", "3550.00", "0.00", "accounting"),
        line("2320", "Asset disposal proceeds clearing", "2000.00", "0.00", "both"),
        line("1620", "Furniture and fixtures", "0.00", "6000.00", "both"),
        line("4510", "Gain or loss on disposal of assets", "450.00", "0.00", "accounting"),
        line("1790", "Accumulated CCA (tax book)", "4000.00", "0.00", "tax"),
      ],
      totals: {
        accounting: { debit: "6150.00", credit: "6150.00" },
        tax: { debit: "6000.00", credit: "6000.00" },
      },
    },
    ...overrides,
  };
}

function line(
  code: string,
  name: string,
  debit: string,
  credit: string,
  book: "both" | "accounting" | "tax",
) {
  return { account: { id: `acc-${code}`, code, name }, debit, credit, book, description: "" };
}

export function disposal(overrides: Partial<Disposal> = {}): Disposal {
  return {
    id: "d-1",
    asset: ASSET,
    asset_type: "Furniture and fixtures",
    disposal_date: "2026-06-15",
    kind: "sale",
    kind_label: "Sale",
    status: "posted",
    status_label: "Posted",
    cost_pct: "100.00",
    is_full: true,
    proceeds: "2000.00",
    currency: "",
    foreign_proceeds: null,
    exchange_rate: null,
    link: { kind: "invoice", id: "inv-42", label: "Invoice INV-0042" },
    trade_in_for: null,
    notes: "",
    accounting: {
      catch_up: "150.00",
      catch_up_from: "2026-04-01",
      catch_up_months: 3,
      cost_removed: "6000.00",
      accum_removed: "3550.00",
      nbv: "2450.00",
      gain_loss: "-450.00",
      result: "loss",
    },
    tax: {
      tax_year: 2026,
      class_no: "8",
      capital_cost: "6000.00",
      disposition: "2000.00",
      capital_gain: "0.00",
      has_capital_gain: false,
    },
    journal: { id: "j-501", number: "JNL-0501", date: "2026-06-15" },
    reversal_journal: null,
    posted_at: "2026-06-16T14:00:00Z",
    posted_by: { name: "Dana Lee" },
    reversed_at: null,
    reversed_by: null,
    reversal_reason: "",
    can_reverse: true,
    reverse_blocked: "",
    ...overrides,
  };
}
