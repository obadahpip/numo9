/** Fixtures of the self-service tests (M-06): Maya Chen at Maple & Pine (Ontario, bi-weekly). */
import type { Me, StubRow } from "./api";

export const ORG = "maple-pine";
export const MAYA_ID = "00000000-0000-4000-8000-0000000006a1";

export const latestStub: StubRow = {
  id: "00000000-0000-4000-8000-0000000006b1",
  pay_date: "2026-11-27",
  period_start: "2026-11-08",
  period_end: "2026-11-21",
  run_type: "regular",
  run_type_label: "Regular",
  run_number: "2026-24",
  gross: "2307.69",
  benefits: "0.00",
  deductions: "609.27",
  net: "1698.42",
  hours: "80.00",
  pdf_available: false,
};

export function me(over: Partial<Me> = {}): Me {
  return {
    organisation: { id: "00000000-0000-4000-8000-000000000001", name: "Maple & Pine Supply Co." },
    worker: {
      id: MAYA_ID,
      name: "Maya Chen",
      legal_name: "Maya Chen",
      preferred_name: "",
      employee_number: "E-0001",
      type: "employee",
      status: "active",
      language: "en-ca",
      hire_date: "2021-09-01",
      termination_date: null,
    },
    access: "full",
    access_until: null,
    tour_completed: true,
    sections: {
      pay: true,
      leave: true,
      claims: true,
      timesheets: true,
      documents: true,
      profile: true,
    },
    cards: {
      latest_pay: latestStub,
      vacation: {
        policy: { id: "00000000-0000-4000-8000-0000000006c1", name: "Vacation (Ontario)" },
        days: "8.5",
        pending: "1",
        available: "7.5",
      },
      documents: { slips: 2, latest_slip_year: 2025, to_acknowledge: 1 },
      claims: { draft: 1, submitted: 1 },
      timesheet: { from: "2026-11-30", to: "2026-12-06", minutes: 1890, drafts: 4 },
    },
    ...over,
  };
}

/** Maya with French as her language (stubs, slips, letters — and self-service by default). */
export function meFr(over: Partial<Me> = {}): Me {
  return me({ worker: { ...me().worker, language: "fr-ca" }, ...over });
}
