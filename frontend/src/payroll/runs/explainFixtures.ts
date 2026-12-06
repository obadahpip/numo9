/** Explain answers for the tests (same shape as `GET …/lines/<line>/explain`, N-04-T24). */
import type { Explanation, TraceEntry } from "./explainApi";

export const LINE_MAYA = "8a1f0f53-63c4-4bb7-9a4e-2a7d5d0c1001";

const EDITION = "T4127 July 2026";

function entry(
  step: string,
  variable: string,
  value: string | number | null,
  formula: string,
  extra: Partial<TraceEntry> = {},
): TraceEntry {
  return {
    step,
    variable,
    value,
    type: value === null ? "null" : typeof value === "number" ? "int" : "decimal",
    formula,
    edition: EDITION,
    working: "",
    note: "",
    ...extra,
  };
}

/** Maya Chen, Ontario, bi-weekly 2,615.38 on run 2026-25 (pay date Dec 11, 2026). */
export function explanation(overrides: Partial<Explanation> = {}): Explanation {
  return {
    line: LINE_MAYA,
    run: {
      id: "5d0b0c7e-2f4c-4b7f-9b1a-0c6f1d2e3a45",
      number: "2026-25",
      status: "calculated",
      pay_date: "2026-12-11",
      stale: false,
    },
    worker: { id: "w-maya", name: "Maya Chen", employee_number: "E-001" },
    province: "ON",
    status: "calculated",
    reason: null,
    message: null,
    edition: { id: "ed-july", name: EDITION },
    items: [
      { kind: "statutory", code: "cpp", amount: "147.61" },
      { kind: "statutory", code: "ei", amount: "42.63" },
      { kind: "statutory", code: "federal_tax", amount: "264.93" },
      { kind: "statutory", code: "provincial_tax", amount: "117.17" },
      { kind: "employer", code: "cpp_employer", amount: "147.61" },
      { kind: "employer", code: "ei_employer", amount: "59.68" },
    ],
    maxima_reached: [],
    maxima: [],
    warnings: ["people.td1.missing"],
    results: {},
    steps: [
      {
        step: "cpp",
        entries: [
          entry("cpp", "PI", "2615.38", "T4127 Option 1 — PI (pensionable earnings)"),
          entry("cpp", "exemption", "134.61", "T4127 Option 1 — basic exemption ÷ P", {
            working: "3,500.00 ÷ 26",
          }),
          entry(
            "cpp",
            "rate_x_earnings",
            "147.61",
            "T4127 Option 1 — CPP rate × (PI − basic exemption ÷ P)",
            {
              working: "0.0595 × (2,615.38 − 134.61)",
            },
          ),
          entry(
            "cpp",
            "C",
            "147.61",
            "T4127 Option 1 — C (CPP contribution) = lesser of room and rate × earnings",
          ),
        ],
      },
      {
        step: "ei",
        entries: [
          entry("ei", "IE", "2615.38", "T4127 Option 1 — IE (insurable earnings)"),
          entry("ei", "EI", "42.63", "T4127 Option 1 — EI premium"),
        ],
      },
      {
        step: "federal",
        entries: [
          entry("federal", "P", 26, "T4127 Option 1 — P (pay periods in the year)"),
          entry("federal", "R", "0.1450", "T4127 Option 1 — R (federal rate for A)"),
          entry(
            "federal",
            "A",
            "66135.84",
            "T4127 Option 1 — A (annual taxable income) = P × (I − F − F2 − F5A − U1) − HD − F1",
          ),
          entry("federal", "T1", "6888.18", "T4127 Option 1 — T1 (annual federal tax)"),
          entry("federal", "federal_tax", "264.93", "Federal tax of the period"),
        ],
      },
      {
        step: "provincial",
        entries: [
          entry("provincial", "T2", "3046.42", "T4127 — T2 (annual provincial tax)", {
            note: "people.td1.missing",
          }),
        ],
      },
    ],
    inputs: { periods: 26, pay_date: "2026-12-11", province: "ON" },
    ...overrides,
  };
}

/** Maya Chen reaching the 2026 CPP maximum on this run. */
export function explanationAtMaximum(): Explanation {
  return explanation({
    maxima_reached: ["cpp"],
    maxima: [{ code: "cpp", label: "CPP", year: 2026, maximum: "4230.45", deducted: "65.20" }],
  });
}
