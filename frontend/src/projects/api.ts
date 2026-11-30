/**
 * Client for the projects API (J-01-T07), under `/api/v1/o/<org>/projects…`. Every call
 * resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type ProjectStatus = "active" | "on_hold" | "completed" | "archived";
export type MarginHealth = "good" | "warning" | "danger" | "none";
export type FigureKind = "revenue" | "cost";

export const PROJECT_STATUSES: readonly ProjectStatus[] = [
  "active",
  "on_hold",
  "completed",
  "archived",
];

/** Revenue, costs and margin of a range (numo9.projects.pnl): money as 2-decimal strings. */
export interface ProjectFigures {
  revenue: string;
  direct_cost: string;
  time_cost: string;
  cost: string;
  margin: string;
  /** One decimal; null without revenue. */
  margin_pct: string | null;
  health: MarginHealth;
}

export interface ProjectTask {
  id: string;
  name: string;
  estimate_hours: string | null;
  rate: string | null;
  estimate_value: string | null;
  position: number;
}

export interface Project {
  id: string;
  code: string;
  name: string;
  description: string;
  customer: { id: string; name: string } | null;
  status: ProjectStatus;
  status_label: string;
  start_date: string | null;
  end_date: string | null;
  budget_revenue: string;
  budget_cost: string;
  target_margin_pct: string | null;
  url: string;
  updated_at: string;
  /** Whole-life figures. */
  actual: ProjectFigures;
  tasks?: ProjectTask[];
}

export interface ProjectList {
  results: Project[];
  count: number;
  counts: Record<ProjectStatus, number>;
}

export interface ProjectPnl {
  project: { id: string; code: string };
  from: string | null;
  to: string | null;
  pnl: ProjectFigures;
  life: ProjectFigures;
  budget: {
    revenue: string;
    cost: string;
    margin: string;
    remaining_cost: string;
    remaining_revenue: string;
  };
  target_margin_pct: string | null;
  time_cost_available: boolean;
}

export interface ProjectLine {
  date: string;
  journal: string;
  narration: string;
  description: string;
  account: { code: string; name: string };
  contact: string;
  amount: string;
  source: { type: string; url: string; journal_url: string };
}

export interface ProjectLines {
  kind: FigureKind;
  total: string;
  count: number;
  page: number;
  pages: number;
  page_size: number;
  lines: ProjectLine[];
}

export interface ProjectInput {
  code?: string;
  name?: string;
  description?: string;
  customer?: string | null;
  status?: ProjectStatus;
  start_date?: string | null;
  end_date?: string | null;
  budget_revenue?: string;
  budget_cost?: string;
  target_margin_pct?: string | null;
}

export interface TaskInput {
  name?: string;
  estimate_hours?: string | null;
  rate?: string | null;
}

/** A refusal: `{field: [messages]}` or `{code, detail}`. */
export type Refusal = Record<string, string[] | string>;

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/projects`;

function query(params: Record<string, string | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value);
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const projectsApi = {
  list: (
    org: string,
    filters: { status?: string; q?: string } = {},
  ): Promise<ApiResult<ProjectList>> => apiRequest(`${base(org)}${query(filters)}`),
  get: (org: string, id: string): Promise<ApiResult<Project>> =>
    apiRequest(`${base(org)}/${enc(id)}`),
  create: (org: string, body: ProjectInput): Promise<ApiResult<Project & Refusal>> =>
    apiRequest(base(org), { method: "POST", body }),
  update: (org: string, id: string, body: ProjectInput): Promise<ApiResult<Project & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "DELETE" }),
  pnl: (
    org: string,
    id: string,
    range: { from?: string; to?: string } = {},
  ): Promise<ApiResult<ProjectPnl>> => apiRequest(`${base(org)}/${enc(id)}/pnl${query(range)}`),
  lines: (
    org: string,
    id: string,
    params: { kind: FigureKind; from?: string; to?: string; page?: number },
  ): Promise<ApiResult<ProjectLines>> =>
    apiRequest(
      `${base(org)}/${enc(id)}/lines${query({
        kind: params.kind,
        from: params.from,
        to: params.to,
        page: params.page ? String(params.page) : undefined,
      })}`,
    ),
  addTask: (org: string, id: string, body: TaskInput): Promise<ApiResult<ProjectTask & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/tasks`, { method: "POST", body }),
  updateTask: (
    org: string,
    id: string,
    task: string,
    body: TaskInput,
  ): Promise<ApiResult<ProjectTask & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/tasks/${enc(task)}`, { method: "PATCH", body }),
  removeTask: (org: string, id: string, task: string): Promise<ApiResult<Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/tasks/${enc(task)}`, { method: "DELETE" }),
};

/** The first message of a refusal, for a banner. */
export function refusalMessage(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const record = body as Record<string, unknown>;
  if (typeof record.detail === "string") return record.detail;
  for (const value of Object.values(record)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}
