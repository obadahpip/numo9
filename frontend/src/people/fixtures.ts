/**
 * Sample workers for the people (HR) tests and Playwright specs (M-01). SINs are masks of the CRA
 * test number 046 454 286 — the clear value only appears in reveal answers.
 */
import type { Worker, WorkerPage, WorkerRow } from "./api";
import type { Department, Position } from "./structureApi";

export const ORG = "0a6c5a8e-3f7b-4c51-9d0e-1b2c3d4e5f60";
export const WORKER_ID = "5d1f2e3a-4b5c-4d6e-8f70-81a2b3c4d5e6";
export const TEST_SIN = "046454286";

export const workerRow = (over: Partial<WorkerRow> = {}): WorkerRow => ({
  id: WORKER_ID,
  employee_number: "E-0007",
  display_name: "Maya Chen",
  legal_first_name: "Maya",
  legal_last_name: "Chen",
  preferred_name: "",
  type: "employee",
  status: "active",
  province_of_employment: "ON",
  email: "maya.chen@mapleandpine.ca",
  hire_date: "2024-03-04",
  termination_date: null,
  pay_method: "direct_deposit",
  sin: { masked: "*** *** 286", has_value: true },
  url: `/o/${ORG}/people/employees/${WORKER_ID}`,
  ...over,
});

export const GIGI = workerRow({
  id: "6e2a3b4c-5d6e-4f70-8a91-a2b3c4d5e6f7",
  employee_number: "E-0015",
  display_name: "Gigi Okafor",
  legal_first_name: "Grace",
  legal_last_name: "Okafor",
  preferred_name: "Gigi",
  province_of_employment: "BC",
  pay_method: "cheque",
  status: "on_leave",
  sin: { masked: "", has_value: false },
});

export const workerPage = (rows: WorkerRow[], over: Partial<WorkerPage> = {}): WorkerPage => ({
  count: rows.length,
  results: rows,
  next_offset: null,
  counts: { employee: rows.length, contractor: 0 },
  ...over,
});

export const worker = (over: Partial<Worker> = {}): Worker => ({
  id: WORKER_ID,
  type: "employee",
  employee_number: "E-0007",
  legal_first_name: "Maya",
  legal_last_name: "Chen",
  preferred_name: "",
  display_name: "Maya Chen",
  date_of_birth: "1991-08-14",
  language: "en-ca",
  email: "maya.chen@mapleandpine.ca",
  phone: "+14165550142",
  address_line1: "200 King St W",
  address_line2: "Unit 1204",
  city: "Toronto",
  province: "ON",
  postal_code: "M5H 3T4",
  province_of_employment: "ON",
  is_quebec: false,
  hire_date: "2024-03-04",
  termination_date: null,
  status: "active",
  pay_method: "direct_deposit",
  sin_expiry: null,
  contact: null,
  sin: { masked: "*** *** 286", has_value: true, temporary: false },
  bank: { masked: "•••• 4521", has_value: true },
  province_history: [
    { province: "BC", effective_from: "2024-03-04", effective_to: "2026-06-30" },
    { province: "ON", effective_from: "2026-07-01", effective_to: null },
  ],
  employment_periods: [{ start_date: "2024-03-04", end_date: null, termination_reason: "" }],
  allowed_actions: ["start_leave", "terminate"],
  archived: false,
  url: `/o/${ORG}/people/employees/${WORKER_ID}`,
  ...over,
});

export const GATED_HR = {
  code: "entitlement.feature_not_in_package",
  detail: "HR is part of Payroll, which isn't in this organisation's package.",
  feature: "payroll.hr_core.read",
  product: "payroll",
  product_name: "Payroll",
  packages: [{ code: "complete", name: "Complete" }],
};

export const dept = (over: Partial<Department> = {}): Department => ({
  id: "d0000000-0000-4000-8000-000000000001",
  code: "OPS",
  name: "Operations",
  parent: null,
  tracking_option: "OPS",
  archived: false,
  people: 12,
  positions: 4,
  ...over,
});

export const DEPARTMENTS: Department[] = [
  dept(),
  dept({
    id: "d0000000-0000-4000-8000-000000000002",
    code: "WHS",
    name: "Warehouse",
    parent: "d0000000-0000-4000-8000-000000000001",
    people: 7,
    positions: 2,
  }),
  dept({
    id: "d0000000-0000-4000-8000-000000000003",
    code: "WHS-N",
    name: "Warehouse North",
    parent: "d0000000-0000-4000-8000-000000000002",
    people: 3,
    positions: 1,
  }),
  dept({ id: "d0000000-0000-4000-8000-000000000004", code: "FIN", name: "Finance", people: 4 }),
];

export const POSITIONS: Position[] = [
  {
    id: "p0000000-0000-4000-8000-000000000001",
    title: "Warehouse lead",
    department: "d0000000-0000-4000-8000-000000000002",
    department_code: "WHS",
    fte: "1.00",
    pay_grade_min: "52000.00",
    pay_grade_max: "64000.00",
    archived: false,
    people: 1,
  },
];
