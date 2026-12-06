/** Review-step answers for the tests (N-04-T26, N-02-T17): a calculated run 2026-25 of three. */
import { submittedRun } from "./fixtures";
import type {
  GridItem,
  GridLine,
  LineStatutory,
  PayRunSummary,
  RunGrid,
  RunReview,
} from "./runApi";

let next = 0;
function item(kind: GridItem["kind"], code: string, amount: string): GridItem {
  next += 1;
  return {
    id: `item-${next}`,
    kind,
    code,
    description: code,
    quantity: null,
    rate: null,
    amount,
    manual: false,
  };
}

const CALCULATED: LineStatutory = { status: "calculated", maxima: [], warnings: [] };

function line(
  id: string,
  name: string,
  province: string,
  figures: Pick<GridLine, "gross" | "employee_deductions" | "employer_contributions" | "net">,
  items: GridItem[],
  statutory: LineStatutory = CALCULATED,
): GridLine {
  return {
    id,
    worker: { id: `w-${id}`, name, employee_number: id.toUpperCase() },
    province,
    department: null,
    pay_basis: "salary",
    rate: null,
    hours: "0.00",
    days_paid: 14,
    days_in_period: 14,
    benefits: "0.00",
    items,
    statutory,
    ...figures,
  };
}

/** Maya Chen (ON) reaches the 2026 CPP maximum on this run: 65.20 was the room left. */
export const MAYA = line(
  "line-maya",
  "Maya Chen",
  "ON",
  {
    gross: "2615.38",
    employee_deductions: "509.93",
    employer_contributions: "124.88",
    net: "2105.45",
  },
  [
    item("earning", "salary", "2615.38"),
    item("statutory", "cpp", "65.20"),
    item("statutory", "ei", "42.63"),
    item("statutory", "federal_tax", "264.93"),
    item("statutory", "provincial_tax", "117.17"),
    item("deduction", "union_dues", "20.00"),
    item("employer", "cpp_employer", "65.20"),
    item("employer", "ei_employer", "59.68"),
  ],
  {
    status: "calculated",
    maxima: [{ code: "cpp", label: "CPP", year: 2026, maximum: "4230.45", deducted: "65.20" }],
    warnings: [],
  },
);

export const OMAR = line(
  "line-omar",
  "Omar Haddad",
  "ON",
  {
    gross: "3557.69",
    employee_deductions: "902.32",
    employer_contributions: "284.86",
    net: "2655.37",
  },
  [
    item("earning", "salary", "3557.69"),
    item("statutory", "cpp", "203.67"),
    item("statutory", "ei", "57.99"),
    item("statutory", "federal_tax", "420.15"),
    item("statutory", "provincial_tax", "220.51"),
    item("employer", "cpp_employer", "203.67"),
    item("employer", "ei_employer", "81.19"),
  ],
);

/** Julien Tremblay (QC): QPP + QPP2, EI at the Quebec rate, QPIP, Quebec income tax. */
export const JULIEN = line(
  "line-julien",
  "Julien Tremblay",
  "QC",
  {
    gross: "2846.15",
    employee_deductions: "732.85",
    employer_contributions: "240.08",
    net: "2113.30",
  },
  [
    item("earning", "salary", "2846.15"),
    item("statutory", "qpp", "167.05"),
    item("statutory", "qpp2", "4.10"),
    item("statutory", "ei", "37.00"),
    item("statutory", "qpip", "12.24"),
    item("statutory", "federal_tax", "214.06"),
    item("statutory", "quebec_tax", "298.40"),
    item("employer", "qpp_employer", "167.05"),
    item("employer", "qpp2_employer", "4.10"),
    item("employer", "ei_employer", "51.80"),
    item("employer", "qpip_employer", "17.13"),
  ],
);

/** Against run 2026-24: Omar +21.4 %, Julien new, Ryan terminated Nov 20; Maya within ±15 %. */
export function variance(overrides: Partial<RunReview> = {}): RunReview {
  return {
    threshold: "15",
    previous: {
      id: "run-2026-24",
      number: "2026-24",
      pay_date: "2026-11-27",
      status: "posted",
      totals: {
        gross: "8000.00",
        employee_deductions: "1900.00",
        employer_contributions: "600.00",
        net: "6000.00",
      },
      net_change: "14.6",
      gross_change: "12.7",
    },
    lines: {
      [MAYA.id]: {
        previous: { gross: "2615.38", net: "2080.00" },
        net_change: "1.2",
        gross_change: "0.0",
        flags: [],
      },
      [OMAR.id]: {
        previous: { gross: "2900.00", net: "2187.12" },
        net_change: "21.4",
        gross_change: "22.7",
        flags: ["variance"],
      },
      [JULIEN.id]: { previous: null, net_change: null, gross_change: null, flags: ["new"] },
    },
    departed: [
      {
        worker: { id: "w-ryan", name: "Ryan O'Connor" },
        previous_net: "1402.20",
        terminated: "2026-11-20",
      },
    ],
    flagged: 3,
    ...overrides,
  };
}

export function reviewGrid(overrides: Partial<RunGrid> = {}): RunGrid {
  return {
    run: {
      id: submittedRun().id,
      number: "2026-25",
      status: "calculated",
      stale: false,
      editable: true,
    },
    lines: [MAYA, OMAR, JULIEN],
    review: variance(),
    totals: {
      gross: "9019.22",
      employee_deductions: "2145.10",
      employer_contributions: "649.82",
      net: "6874.12",
    },
    ...overrides,
  };
}

/** The run's summary once calculated (step 3). */
export function calculatedRun(overrides: Partial<PayRunSummary> = {}): PayRunSummary {
  return submittedRun({
    status: "calculated",
    status_label: "Calculated",
    employees: 3,
    totals: {
      gross: "9019.22",
      benefits: "0.00",
      employee_deductions: "2145.10",
      employer_contributions: "649.82",
      net: "6874.12",
      approval_amount: "9669.04",
      cash_needed: "9669.04",
    },
    history: [],
    allowed_actions: ["submit", "calculate"],
    can: { approve: false, post: false, prepare: true },
    computed_with: {
      calculated_at: "2026-12-07T15:42:00+00:00",
      editions: [
        {
          province: "ON",
          id: "ed-july",
          name: "T4127 July 2026",
          effective_from: "2026-07-01",
          employees: 2,
        },
        {
          province: "QC",
          id: "ed-july",
          name: "T4127 July 2026",
          effective_from: "2026-07-01",
          employees: 1,
        },
      ],
      missing: [],
    },
    ...overrides,
  });
}
