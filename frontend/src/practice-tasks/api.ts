/**
 * Client for the staff tasks API (O-06-T07): `/api/v1/practice/tasks…`. Every call resolves (never
 * throws on an HTTP error): screens branch on `status`; refusals carry `{detail, code, field}`
 * (400 `practice.task.assignee_no_access` for an assignee without access to the organisation).
 */
import { apiRequest } from "@/auth/client";

export const TASKS_URL = "/api/v1/practice/tasks";

export type TaskStatus = "todo" | "doing" | "waiting" | "done";
export type TaskPriority = "low" | "normal" | "high" | "urgent";
export type TaskSourceType = "manual" | "engagement" | "deadline" | "document_request";

/** The board's columns, in order. */
export const TASK_STATUSES: TaskStatus[] = ["todo", "doing", "waiting", "done"];
export const TASK_PRIORITIES: TaskPriority[] = ["low", "normal", "high", "urgent"];
export const TASK_SOURCES: TaskSourceType[] = [
  "manual",
  "engagement",
  "deadline",
  "document_request",
];
export const DUE_FILTERS = ["overdue", "today", "week", "none"] as const;
export type DueFilter = (typeof DUE_FILTERS)[number];

/** Work-in-progress limits shown on a column (`n / WIP m`); columns without one show `n`. */
export const WIP_LIMITS: Partial<Record<TaskStatus, number>> = { doing: 5 };

export interface Person {
  id: string;
  name: string;
}

export interface ChecklistItem {
  label: string;
  done: boolean;
}

export interface Task {
  id: string;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  due_date: string | null;
  overdue: boolean;
  organisation: { id: string; name: string; time_zone: string } | null;
  time_zone: string;
  assignee: Person | null;
  needs_reassignment: boolean;
  source: {
    type: TaskSourceType;
    id: string;
    label: string;
    href: string | null;
    exists: boolean;
  };
  checklist: ChecklistItem[];
  progress: { done: number; total: number };
  completed_at: string | null;
  created_at: string;
}

export interface TaskList {
  count: number;
  counts: Record<TaskStatus, number>;
  overdue: number;
  tasks: Task[];
}

export interface Filters {
  /** `me` (the default "My tasks" view), a member's user id, `unassigned`, or "" for everyone. */
  staff?: string;
  organisation?: string;
  group?: string;
  status?: string[];
  due?: DueFilter | "";
  source?: string[];
  needs_reassignment?: "yes" | "";
  q?: string;
}

export interface TaskInput {
  title?: string;
  /** Quick-add: the person adding the task takes it. */
  assign_to_me?: boolean;
  organisation?: string | null;
  assignee?: string | null;
  due_date?: string | null;
  priority?: TaskPriority;
  status?: TaskStatus;
  description?: string;
  checklist?: ChecklistItem[];
}

export interface Assignee extends Person {
  role: string;
}

export type BulkOutcome = "change" | "no_change" | "skipped" | "changed" | "unchanged" | "failed";

export interface BulkLine {
  task: string;
  title: string;
  organisation: string | null;
  outcome: BulkOutcome;
  reason?: string;
  detail?: string;
  before?: Person | null;
  after?: Person | null;
}

export interface BulkAnswer {
  confirmed: boolean;
  totals: Partial<Record<BulkOutcome, number>>;
  lines: BulkLine[];
}

export function listQuery(practice: string, filters: Filters = {}): string {
  const params = new URLSearchParams({ practice });
  for (const [key, value] of Object.entries(filters)) {
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else if (value) params.set(key, value);
  }
  return params.toString();
}

export function refusal(result: { status: number; body: unknown }): string | null {
  const detail = (result.body as { detail?: unknown } | null)?.detail;
  return result.status >= 400 && typeof detail === "string" ? detail : null;
}

const withPractice = (path: string, practice: string) =>
  `${path}?practice=${encodeURIComponent(practice)}`;

export const tasksApi = {
  list: (practice: string, filters: Filters = {}) =>
    apiRequest<TaskList>(`${TASKS_URL}?${listQuery(practice, filters)}`),
  create: (practice: string, body: TaskInput & { title: string }) =>
    apiRequest<Task>(TASKS_URL, { method: "POST", body: { practice, ...body } }),
  update: (practice: string, id: string, body: TaskInput) =>
    apiRequest<Task>(withPractice(`${TASKS_URL}/${id}`, practice), { method: "PATCH", body }),
  remove: (practice: string, id: string) =>
    apiRequest<unknown>(withPractice(`${TASKS_URL}/${id}`, practice), { method: "DELETE" }),
  assignees: (practice: string, organisation?: string | null) =>
    apiRequest<{ assignees: Assignee[] }>(
      `${TASKS_URL}/assignees?${new URLSearchParams(
        organisation ? { practice, organisation } : { practice },
      ).toString()}`,
    ),
  clients: (practice: string) =>
    apiRequest<{ clients: { id: string; name: string; time_zone: string }[] }>(
      withPractice(`${TASKS_URL}/clients`, practice),
    ),
  bulkReassign: (practice: string, tasks: string[], assignee: string | null, confirm: boolean) =>
    apiRequest<BulkAnswer>(`${TASKS_URL}/bulk-reassign`, {
      method: "POST",
      body: { practice, tasks, assignee, confirm },
    }),
};

/** The column after / before `status` (← / → on the board), or null at the ends. */
export function neighbour(status: TaskStatus, step: -1 | 1): TaskStatus | null {
  const index = TASK_STATUSES.indexOf(status) + step;
  return index >= 0 && index < TASK_STATUSES.length ? TASK_STATUSES[index]! : null;
}

/** `x`: done ↔ to do. */
export function toggled(status: TaskStatus): TaskStatus {
  return status === "done" ? "todo" : "done";
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}
