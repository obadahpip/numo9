/**
 * Client for the structure API (M-02-T08): departments, positions, assignments, org chart, under
 * `/api/v1/o/<org>/people/`. Every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface Department {
  id: string;
  code: string;
  name: string;
  parent: string | null;
  tracking_option: string;
  archived: boolean;
  people: number;
  positions: number;
  previous_parent?: string | null;
}

export interface Position {
  id: string;
  title: string;
  department: string;
  department_code: string;
  fte: string;
  pay_grade_min: string | null;
  pay_grade_max: string | null;
  archived: boolean;
  people: number;
}

export interface PersonRef {
  id: string;
  name: string;
}

export interface Assignment {
  id: string;
  worker: PersonRef;
  position: { id: string; title: string; department: string; department_name: string };
  manager: PersonRef | null;
  primary: boolean;
  effective_from: string;
  effective_to: string | null;
}

export interface ChartNode {
  id: string;
  name: string;
  title: string;
  department: string;
  department_name: string;
  manager: string | null;
  secondary_managers: string[];
  url: string;
}

export interface OrgChart {
  date: string;
  nodes: ChartNode[];
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/people`;

export const structureApi = {
  departments: (org: string, archived = false): Promise<ApiResult<{ results: Department[] }>> =>
    apiRequest(`${base(org)}/departments${archived ? "?archived=true" : ""}`),
  createDepartment: (
    org: string,
    body: { code: string; name: string; parent: string | null; tracking_option?: string },
  ): Promise<ApiResult<Department>> =>
    apiRequest(`${base(org)}/departments`, { method: "POST", body }),
  updateDepartment: (
    org: string,
    id: string,
    body: Partial<Pick<Department, "code" | "name" | "parent" | "tracking_option">>,
  ): Promise<ApiResult<Department>> =>
    apiRequest(`${base(org)}/departments/${id}`, { method: "PATCH", body }),
  archiveDepartment: (
    org: string,
    id: string,
  ): Promise<ApiResult<{ code?: string; detail?: string }>> =>
    apiRequest(`${base(org)}/departments/${id}`, { method: "DELETE" }),
  restoreDepartment: (org: string, id: string): Promise<ApiResult<Department>> =>
    apiRequest(`${base(org)}/departments/${id}/restore`, { method: "POST" }),
  positions: (org: string, department?: string): Promise<ApiResult<{ results: Position[] }>> =>
    apiRequest(`${base(org)}/positions${department ? `?department=${department}` : ""}`),
  createPosition: (
    org: string,
    body: {
      title: string;
      department: string;
      fte?: string;
      pay_grade_min?: string | null;
      pay_grade_max?: string | null;
    },
  ): Promise<ApiResult<Position>> => apiRequest(`${base(org)}/positions`, { method: "POST", body }),
  archivePosition: (
    org: string,
    id: string,
  ): Promise<ApiResult<{ code?: string; detail?: string }>> =>
    apiRequest(`${base(org)}/positions/${id}`, { method: "DELETE" }),
  assignments: (org: string, worker: string): Promise<ApiResult<{ results: Assignment[] }>> =>
    apiRequest(`${base(org)}/assignments?worker=${worker}`),
  assign: (
    org: string,
    body: {
      worker: string;
      position: string;
      manager: string | null;
      effective_from: string;
      primary: boolean;
    },
  ): Promise<ApiResult<Assignment>> =>
    apiRequest(`${base(org)}/assignments`, { method: "POST", body }),
  orgChart: (org: string, date?: string): Promise<ApiResult<OrgChart>> =>
    apiRequest(`${base(org)}/org-chart${date ? `?date=${date}` : ""}`),
};

/** Departments as a tree: roots first, children under their parent, each with its depth. */
export function treeOrder(rows: Department[]): (Department & { depth: number })[] {
  const byParent = new Map<string | null, Department[]>();
  const ids = new Set(rows.map((r) => r.id));
  for (const row of rows) {
    const key = row.parent && ids.has(row.parent) ? row.parent : null;
    byParent.set(key, [...(byParent.get(key) ?? []), row]);
  }
  const out: (Department & { depth: number })[] = [];
  const walk = (parent: string | null, depth: number) => {
    for (const row of (byParent.get(parent) ?? []).sort((a, b) => a.code.localeCompare(b.code))) {
      out.push({ ...row, depth });
      walk(row.id, depth + 1);
    }
  };
  walk(null, 0);
  return out;
}

/** The department and every department under it (for "can't move under itself"). */
export function subtree(rows: Department[], id: string): Set<string> {
  const found = new Set([id]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const row of rows) {
      if (row.parent && found.has(row.parent) && !found.has(row.id)) {
        found.add(row.id);
        grew = true;
      }
    }
  }
  return found;
}
