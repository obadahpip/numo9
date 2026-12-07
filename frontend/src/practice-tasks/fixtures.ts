import type { Task } from "./api";

export const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";
export const MAPLE = "0b1d2c3e-1111-4111-8111-111111111111";

export function task(overrides: Partial<Task> = {}): Task {
  return {
    id: "t1111111-1111-4111-8111-111111111111",
    title: "Prepare GST/HST return Q3",
    description: "",
    status: "todo",
    priority: "normal",
    due_date: "2026-12-11",
    overdue: false,
    organisation: { id: MAPLE, name: "Maple & Pine Supply Co.", time_zone: "America/Toronto" },
    time_zone: "America/Toronto",
    assignee: { id: "u1", name: "Sam Patel" },
    needs_reassignment: false,
    source: { type: "manual", id: "", label: "", href: null, exists: true },
    checklist: [],
    progress: { done: 0, total: 0 },
    completed_at: null,
    created_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

export const TASKS: Task[] = [
  task(),
  task({
    id: "t2",
    title: "Review uploads — REQ-0007",
    organisation: { id: "o2", name: "Birch Dental", time_zone: "America/Toronto" },
    due_date: "2026-12-04",
    overdue: true,
    source: {
      type: "document_request",
      id: "r7",
      label: "REQ-0007 — Year-end",
      href: `/p/${PRACTICE}/document-requests/r7`,
      exists: true,
    },
  }),
  task({
    id: "t3",
    title: "Bank reconciliation Nov",
    status: "doing",
    checklist: [
      { label: "Import lines", done: true },
      { label: "Match", done: false },
    ],
    progress: { done: 1, total: 2 },
  }),
  task({
    id: "t4",
    title: "T2 working papers",
    status: "doing",
    assignee: null,
    needs_reassignment: true,
    source: {
      type: "engagement",
      id: "engagement:e9:s1:t2",
      label: "ENG-0039 — T2",
      href: null,
      exists: false,
    },
  }),
  task({
    id: "t5",
    title: "Missing T4 slips",
    status: "waiting",
    organisation: null,
    due_date: null,
  }),
];

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
