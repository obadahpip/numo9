/**
 * CCA schedule fixtures for component tests and Playwright (I-03-T20, T21): the deliverable's
 * acceptance fixture — net income for tax before CCA 500.00; Class 8 (10,000.00 added, half-year
 * rule, max 1,000.00) and Class 10 (opening UCC 2,666.67, max 800.00): maximum CCA 1,800.00,
 * claimed in full → NI (1,300.00) and a 1,300.00 non-capital loss carried forward.
 */
import type { CcaRow, CcaSchedule } from "./api";

export const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
export const YEAR = 2026;

export function row(values: Partial<CcaRow> = {}): CcaRow {
  return {
    class_no: "8",
    description: "Furniture, fixtures and equipment not in another class",
    rate: "20.00",
    method: "db",
    half_year_rule: true,
    opening_source: "rolled",
    opening_ucc: "0.00",
    additions: "10000.00",
    dispositions: "0.00",
    adjustments: "-5000.00",
    ucc_before_cca: "10000.00",
    max_cca: "1000.00",
    claim: "1000.00",
    closing_ucc: "9000.00",
    recapture: "0.00",
    terminal_loss: "0.00",
    unclaimed: "0.00",
    ...values,
  };
}

export const ROWS: CcaRow[] = [
  row(),
  row({
    class_no: "10",
    description: "Automotive equipment (vehicles)",
    rate: "30.00",
    opening_source: "entered",
    opening_ucc: "2666.67",
    additions: "0.00",
    adjustments: "0.00",
    ucc_before_cca: "2666.67",
    max_cca: "800.00",
    claim: "800.00",
    closing_ucc: "1866.67",
  }),
];

export function schedule(values: Partial<CcaSchedule> = {}): CcaSchedule {
  return {
    tax_year: YEAR,
    year: { start: "2026-01-01", end: "2026-12-31", days: 365, is_short: false, fraction: "1" },
    status: "draft",
    status_label: "Draft",
    editable: true,
    version: 1,
    claim_max_even_if_loss: false,
    journal: null,
    reversal_journal: null,
    posted_at: null,
    posted_by: null,
    reopened_at: null,
    reopened_by: null,
    reopen_reason: "",
    changed_at: null,
    changed_by: null,
    feed_version: 0,
    rows: ROWS,
    totals: {
      opening_ucc: "2666.67",
      additions: "10000.00",
      dispositions: "0.00",
      adjustments: "-5000.00",
      max_cca: "1800.00",
      claim: "1800.00",
      closing_ucc: "10866.67",
      recapture: "0.00",
      terminal_loss: "0.00",
      ucc_before_cca: "12666.67",
      unclaimed: "0.00",
    },
    impact: {
      net_income: "500.00",
      book_amortization: "0.00",
      ni_before_cca: "500.00",
      max_cca: "1800.00",
      claim: "1800.00",
      ni_after_cca: "-1300.00",
      loss_before: "0.00",
      loss_after: "1300.00",
      loss_created: "1300.00",
      loss_increased: "0.00",
      carry_forward: "1300.00",
      unclaimed: "0.00",
      ucc_carried_forward: "10866.67",
      loss_effect: "creates",
    },
    optimal: { "8": "500.00", "10": "0.00" },
    carry_forward: null,
    ...values,
  };
}

/** The same year with nothing claimed yet (the screen's starting point in the Playwright specs). */
export function unclaimed(): CcaSchedule {
  const rows = ROWS.map((r) => ({ ...r, claim: "0.00", unclaimed: r.max_cca }));
  return schedule({
    rows,
    totals: { ...schedule().totals, claim: "0.00", unclaimed: "1800.00" },
    impact: {
      ...schedule().impact,
      claim: "0.00",
      ni_after_cca: "500.00",
      loss_after: "0.00",
      loss_created: "0.00",
      carry_forward: "0.00",
      unclaimed: "1800.00",
      loss_effect: "none",
    },
  });
}

export const POSTED_JOURNAL = { id: "j-507", number: "JNL-0507", date: "2026-12-31" };

export function posted(): CcaSchedule {
  return schedule({
    status: "posted",
    status_label: "Posted",
    editable: false,
    version: 2,
    journal: POSTED_JOURNAL,
    posted_at: "2026-12-31T18:00:00Z",
    posted_by: { name: "A. Nguyen" },
    carry_forward: { amount_created: "1300.00", applied: "0.00", remaining: "1300.00" },
  });
}

export const LOCKED = {
  code: "tax.cca.locked",
  detail:
    "Sales tax locked to 31 Dec 2026: the CCA claim for the tax year ending 31 Dec 2026 can't be posted or reopened. Ask someone who manages lock dates.",
};

export const CONFLICT = {
  code: "tax.cca.conflict",
  detail:
    "Someone else saved this CCA claim since you opened it (now version 2, by A. Nguyen): nothing was saved. Reload to see their changes.",
};
