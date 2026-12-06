/** Fixtures of the onboarding screens (M-04-T11 / T12): Maple & Pine, Maya Chen hired 5 Jan 2026,
 * "today" 11 Jan 2026 (wireframe m04-470), the 2026 TD1 figures of the edition (wireframe m04-471). */
import { WORKER_ID } from "../fixtures";
import type { Checklist, ChecklistItem, TD1Answer, TD1Claim } from "./api";

export { ORG, WORKER_ID } from "../fixtures";
export const CHECKLIST = "00000000-0000-4000-8000-0000000000c1";

export function item(overrides: Partial<ChecklistItem> = {}): ChecklistItem {
  return {
    code: "offer_letter",
    position: 0,
    title: "Signed offer letter on file",
    description: "",
    owner_role: "hr",
    owner_label: "HR",
    due_date: "2026-01-05",
    status: "open",
    status_label: "Open",
    overdue: false,
    overdue_days: 0,
    required: true,
    note: "",
    completed_by: null,
    completed_at: null,
    label: "Signed offer letter on file — HR, due 5 Jan 2026, Open, required",
    ...overrides,
  };
}

export function checklist(overrides: Partial<Checklist> = {}): Checklist {
  const items = overrides.items ?? [
    item(),
    item({
      code: "td1",
      position: 2,
      title: "TD1 and provincial TD1 captured",
      owner_role: "payroll",
      owner_label: "Payroll",
      due_date: "2026-01-09",
      overdue: true,
      overdue_days: 2,
      label: "TD1 and provincial TD1 captured — Payroll, due 9 Jan 2026, Open, required",
    }),
    item({
      code: "first_week",
      position: 7,
      title: "First-week plan shared",
      owner_role: "manager",
      owner_label: "Manager",
      due_date: "2026-01-12",
      required: false,
      label: "First-week plan shared — Manager, due 12 Jan 2026, Open",
    }),
    item({
      code: "sin_address",
      position: 1,
      title: "SIN and home address on file",
      status: "done",
      status_label: "Done",
      completed_by: { id: "u1", name: "Dana Owen" },
      completed_at: "2026-01-05T15:00:00Z",
      note: "Checked the SIN letter",
      label: "SIN and home address on file — HR, due 5 Jan 2026, Done, required",
    }),
  ];
  const done = items.filter((i) => i.status === "done").length;
  const requiredOpen = items.filter((i) => i.required && i.status !== "done").length;
  return {
    id: CHECKLIST,
    worker: { id: WORKER_ID, name: "Maya Chen" },
    kind: "onboarding",
    name: "Standard onboarding",
    anchor_date: "2026-01-05",
    status: requiredOpen ? "open" : "complete",
    completed_at: null,
    progress: {
      done,
      skipped: items.filter((i) => i.status === "skipped").length,
      total: items.length,
      required_open: requiredOpen,
      percent: Math.round((100 * done) / items.length),
      text: `Tasks complete: ${done} of ${items.length}.`,
    },
    template: "Standard onboarding",
    items,
    my_roles: ["hr"],
    today: "2026-01-11",
    ...overrides,
  };
}

export function td1Answer(overrides: Partial<TD1Answer> = {}): TD1Answer {
  return {
    worker: { id: WORKER_ID, name: "Maya Chen" },
    tax_year: 2026,
    province: "ON",
    forms: [
      {
        jurisdiction: "FED",
        form_name: "TD1",
        basic_personal_amount: "16452.00",
        on_file: false,
        lines: [
          {
            key: "basic_personal",
            line: "1",
            label: "Basic personal amount",
            guidance: "Everyone resident in Canada can claim it.",
          },
          { key: "age", line: "3", label: "Age amount", guidance: "For a worker 65 or older." },
          {
            key: "tuition",
            line: "5",
            label: "Tuition (full-time and part-time)",
            guidance: "Eligible tuition fees.",
          },
        ],
      },
      {
        jurisdiction: "ON",
        form_name: "TD1ON",
        basic_personal_amount: "12989.00",
        on_file: false,
        lines: [
          {
            key: "basic_personal",
            line: "1",
            label: "Basic personal amount",
            guidance: "The province's amount is proposed.",
          },
          { key: "other", line: "", label: "Other credits on the form", guidance: "Their total." },
        ],
      },
    ],
    edition: "T4127 January 2026",
    claims: [],
    missing: ["TD1", "TD1ON"],
    missing_message:
      "Maya Chen has no 2026 TD1 or TD1ON. The basic personal amount is used until one is entered.",
    flags_help: {
      multiple_employers: "Already claimed with another employer: the claim is 0.",
      non_resident: "Non-resident: the claim is 0.",
      exempt: "Income below the total claim: no income tax is deducted (claim code E).",
      prescribed_zone: "Lives in a prescribed northern zone (Form TD1-IN).",
      additional_tax: "Extra income tax deducted from every pay.",
    },
    ...overrides,
  };
}

export function td1Claim(overrides: Partial<TD1Claim> = {}): TD1Claim {
  return {
    id: "00000000-0000-4000-8000-0000000000d1",
    worker: WORKER_ID,
    jurisdiction: "FED",
    form_name: "TD1",
    tax_year: 2026,
    effective_from: "2026-01-01",
    total_claim_amount: "16452.00",
    lines: { basic_personal: "16452.00" },
    claim_code: "1",
    claim_code_edition: "T4127 January 2026",
    additional_tax: "0.00",
    multiple_employers: false,
    non_resident: false,
    exempt: false,
    prescribed_zone: false,
    source: "hr",
    signed_on: null,
    signed_forms: [],
    updated_at: "2026-01-06T15:00:00Z",
    ...overrides,
  };
}
