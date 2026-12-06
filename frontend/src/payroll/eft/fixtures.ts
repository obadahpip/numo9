/** EFT answers for the N-06-T10 tests (same shapes as `GET …/payroll/runs/<id>/eft-file`). */
import type { Decoded, EftFile, EftSummary } from "./eftApi";

export const RUN = "5d0b0c7e-2f4c-4b7f-9b1a-0c6f1d2e3a45";

export function eftFile(overrides: Partial<EftFile> = {}): EftFile {
  return {
    id: "f-1",
    file_name: "PAYROLL-2026-25-20261211-0001.txt",
    file_creation_number: 1,
    creation_date: "2026-12-09",
    due_date: "2026-12-11",
    payment_count: 11,
    total: "15705.16",
    sha256: "9f2c".padEnd(64, "0"),
    status: "generated",
    originator: { id: "o-rbc", name: "RBC payroll" },
    created_by: "Dana Lee",
    download_count: 0,
    ...overrides,
  };
}

/** Run 2026-25 posted: 11 deposits, Omar Haddad on cheque, no file yet. */
export function eftSummary(overrides: Partial<EftSummary> = {}): EftSummary {
  return {
    run: { id: RUN, number: "2026-25", status: "posted" },
    posted: true,
    due_date: "2026-12-11",
    count: 11,
    total: "15705.16",
    excluded: [
      {
        worker: "w-omar",
        name: "Omar Haddad",
        net: "1490.00",
        reason: "cheque",
        reason_label: "Paid by cheque",
      },
    ],
    blocking: [],
    originators: [
      {
        id: "o-rbc",
        name: "RBC payroll",
        institution: "003",
        originator_id: "•••• 2345",
        is_default: true,
      },
      {
        id: "o-td",
        name: "TD payroll",
        institution: "004",
        originator_id: "•••• 9876",
        is_default: false,
      },
    ],
    originator: "o-rbc",
    next_file_number: 1,
    file: null,
    ...overrides,
  };
}

/** The decoder's answer for a two-deposit file. */
export function decoded(overrides: Partial<Decoded> = {}): Decoded {
  const field = (name: string, start: number, end: number, value: string, kind: "a" | "n") => ({
    name,
    start,
    end,
    kind,
    value,
  });
  return {
    valid: true,
    records: [
      {
        record: 1,
        type: "A",
        creation_date: "2026-12-09",
        fields: [
          field("record_type", 1, 1, "A", "a"),
          field("originator_id", 11, 20, "MPS0012345", "a"),
          field("currency", 56, 58, "CAD", "a"),
        ],
        segments: [],
      },
      {
        record: 2,
        type: "C",
        fields: [field("record_type", 1, 1, "C", "a")],
        segments: [
          {
            segment: 1,
            amount_cents: 204738,
            due_date: "2026-12-11",
            fields: [
              field("amount", 28, 37, "0000204738", "n"),
              field("payee_name", 105, 134, "Maya Chen".padEnd(30), "a"),
            ],
          },
        ],
      },
      { record: 3, type: "Z", fields: [field("record_type", 1, 1, "Z", "a")], segments: [] },
    ],
    problems: [],
    totals: { credit_value: 204738, credit_count: 1, debit_value: 0, debit_count: 0, records: 3 },
    ...overrides,
  };
}
