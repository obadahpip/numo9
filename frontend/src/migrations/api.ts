/** Practice migrations board (T-01-T52): `GET /api/v1/practice/imports/xero/board`. */
import { apiRequest } from "@/auth/client";

export const STAGES = [
  "draft",
  "checked",
  "mapped",
  "dry_run",
  "importing",
  "imported",
  "finalised",
] as const;
export type Stage = (typeof STAGES)[number] | "undone";

export interface BoardRow {
  organisation: { id: string; name: string };
  batch: string;
  stage: Stage;
  conversion_date: string;
  difference: string | null;
  rejects: number;
  readiness: number;
  milestones: Record<string, boolean>;
  link: string;
}

export interface Board {
  practice: { id: string; name: string };
  scope: "mine" | "all";
  scopes: ("mine" | "all")[];
  stage: string;
  counts: Record<string, number>;
  results: BoardRow[];
}

export const migrationsApi = {
  board: (practice: string, params: { scope?: string; stage?: string }) => {
    const query = new URLSearchParams({ practice });
    for (const [key, value] of Object.entries(params)) if (value) query.set(key, value);
    return apiRequest<Board>(`/api/v1/practice/imports/xero/board?${query.toString()}`);
  },
};
