/** Fixtures of the adjusted trial balance tests (K-10-T07): the teardown books with AJE-1/AJE-2. */
import type { AdjustedTrialBalance, Adjustment } from "./api";

export const IDS = {
  petty: "10001000-0000-4000-8000-000000000001",
  prepaid: "14001400-0000-4000-8000-000000000002",
  shareholder: "24002400-0000-4000-8000-000000000003",
  advertising: "55155515-0000-4000-8000-000000000004",
  fees: "55905590-0000-4000-8000-000000000005",
  travel: "59205920-0000-4000-8000-000000000006",
  aje1: "a1a1a1a1-0000-4000-8000-000000000001",
  aje2: "a2a2a2a2-0000-4000-8000-000000000002",
};

const pickerRow = (id: string, code: string, name: string, type: string, subtype: string) => ({
  id,
  code,
  name,
  description: "",
  type,
  type_label: type,
  subtype,
  subtype_label: "",
  parent: null,
  depth: 1,
  has_children: false,
  system_role: "",
  is_bank: subtype === "bank",
});

export const ACCOUNTS = [
  pickerRow(IDS.petty, "1000", "Petty Cash", "asset", "bank"),
  pickerRow(IDS.prepaid, "1400", "Prepaid expenses", "asset", "current_asset"),
  pickerRow(IDS.shareholder, "2400", "Due to shareholder", "liability", "current_liability"),
  pickerRow(IDS.advertising, "5515", "Advertising & Promotions", "expense", "operating_expense"),
  pickerRow(IDS.fees, "5590", "Business Fees & Licenses", "expense", "operating_expense"),
  pickerRow(IDS.travel, "5920", "Travel", "expense", "operating_expense"),
];

const AJE1 = { id: IDS.aje1, number: 1, label: "AJE-1" };
const AJE2 = { id: IDS.aje2, number: 2, label: "AJE-2" };

const row = (
  id: string,
  code: string,
  name: string,
  type: string,
  values: string[],
  amounts: Partial<Record<string, string>>,
  adjustments: { id: string; number: number; label: string }[] = [],
) => ({
  key: `account:${code}`,
  account: { id, code, name, type },
  opening: "0.00",
  debit: "0.00",
  credit: "0.00",
  closing: "0.00",
  adjustment_debit: "0.00",
  adjustment_credit: "0.00",
  adjusted: "0.00",
  ...amounts,
  values,
  adjustments,
});

const z = "0.00";

export const TB: AdjustedTrialBalance = {
  book: "accounting",
  date_from: "2026-01-01",
  date_to: "2026-12-31",
  rows: [
    row(
      IDS.petty,
      "1000",
      "Petty Cash",
      "asset",
      [z, z, z, "994.17", z, "994.17", "994.17", z, z, z],
      { credit: "994.17", closing: "-994.17", adjustment_debit: "994.17" },
      [AJE1],
    ),
    row(
      IDS.prepaid,
      "1400",
      "Prepaid expenses",
      "asset",
      [z, z, z, z, z, z, "120.00", z, "120.00", z],
      { adjustment_debit: "120.00", adjusted: "120.00" },
      [AJE2],
    ),
    row(
      IDS.shareholder,
      "2400",
      "Due to shareholder",
      "liability",
      [z, z, z, z, z, z, z, "994.17", z, "994.17"],
      { adjustment_credit: "994.17", adjusted: "-994.17" },
      [AJE1],
    ),
    row(
      IDS.advertising,
      "5515",
      "Advertising & Promotions",
      "expense",
      [z, z, "117.22", z, "117.22", z, z, z, "117.22", z],
      { debit: "117.22", closing: "117.22", adjusted: "117.22" },
    ),
    row(
      IDS.fees,
      "5590",
      "Business Fees & Licenses",
      "expense",
      [z, z, "300.00", z, "300.00", z, z, "120.00", "180.00", z],
      { debit: "300.00", closing: "300.00", adjustment_credit: "120.00", adjusted: "180.00" },
      [AJE2],
    ),
    row(
      IDS.travel,
      "5920",
      "Travel",
      "expense",
      [z, z, "576.95", z, "576.95", z, z, z, "576.95", z],
      { debit: "576.95", closing: "576.95", adjusted: "576.95" },
    ),
  ],
  totals: [z, z, "994.17", "994.17", "994.17", "994.17", "1114.17", "1114.17", "994.17", "994.17"],
  balanced: true,
  difference: z,
  adjustments: [AJE1, AJE2],
  export_report: "adjusted-trial-balance",
  working_paper: { available: false },
};

const line = (
  no: number,
  id: string,
  code: string,
  name: string,
  debit: string,
  credit: string,
) => ({
  line_no: no,
  account: { id, code, name, type: "asset" },
  debit,
  credit,
  description: "",
  tax_category: null,
});

export const ADJUSTMENTS: Adjustment[] = [
  {
    id: IDS.aje2,
    number: 2,
    label: "AJE-2",
    date: "2026-12-31",
    description: "Prepaid portion of 2027 business licence",
    book: "both",
    journal_type: "adjusting",
    status: "draft",
    state: "draft",
    journal: null,
    lines: [
      line(1, IDS.prepaid, "1400", "Prepaid expenses", "120.00", z),
      line(2, IDS.fees, "5590", "Business Fees & Licenses", z, "120.00"),
    ],
    total_debit: "120.00",
    total_credit: "120.00",
    problems: [],
    created_at: "2026-12-05T10:00:00Z",
    posted_at: null,
  },
  {
    id: IDS.aje1,
    number: 1,
    label: "AJE-1",
    date: "2026-12-31",
    description: "Reclass petty cash overdraft to shareholder",
    book: "both",
    journal_type: "reclass",
    status: "draft",
    state: "draft",
    journal: null,
    lines: [
      line(1, IDS.petty, "1000", "Petty Cash", "994.17", z),
      line(2, IDS.shareholder, "2400", "Due to shareholder", z, "990.00"),
    ],
    total_debit: "994.17",
    total_credit: "990.00",
    problems: [
      {
        code: "ledger.journal.unbalanced",
        message: "Debits 994.17 ≠ credits 990.00 in the accounting book (difference 4.17).",
      },
    ],
    created_at: "2026-12-05T09:00:00Z",
    posted_at: null,
  },
];

export const CATEGORIES = [
  {
    key: "meals_entertainment",
    name: "50 % of meals and entertainment",
    description: "",
    schedule1_line: "121",
    direction: "addition",
  },
];
