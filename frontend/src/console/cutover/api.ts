/** Cut-over checklist (T-05-T02): `/api/v1/platform/cutover`. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type StepStatus = "pending" | "running" | "done" | "rolled_back" | "skipped";
export type StepAction = "start" | "finish" | "roll-back" | "skip" | "reopen";

export interface CutoverStep {
  key: string;
  phase: string;
  title: string;
  owner_role: string;
  owner_name: string;
  planned_minutes: number;
  actual_minutes: number | null;
  check: string;
  rollback: string;
  status: StepStatus;
  note: string;
  started_at: string | null;
  finished_at: string | null;
  started_by: string | null;
  finished_by: string | null;
}

export interface Checklist {
  steps: CutoverStep[];
  gate: StepStatus | null;
  planned_minutes: number;
  actual_minutes: number;
  done: number;
}

export interface Refusal {
  code?: string;
  detail?: string;
}

const API = "/api/v1/platform/cutover";

export const getChecklist = (): Promise<ApiResult<Checklist>> => apiRequest<Checklist>(API);

export const runAction = (
  key: string,
  action: StepAction,
  note = "",
): Promise<ApiResult<CutoverStep | Refusal>> =>
  apiRequest(`${API}/${encodeURIComponent(key)}/${action}`, { method: "POST", body: { note } });

export const setOwner = (
  key: string,
  ownerName: string,
): Promise<ApiResult<CutoverStep | Refusal>> =>
  apiRequest(`${API}/${encodeURIComponent(key)}`, {
    method: "PATCH",
    body: { owner_name: ownerName },
  });

/** Whole minutes since `iso` (a running step's timer). */
export function elapsedMinutes(iso: string, now: number = Date.now()): number {
  return Math.max(0, Math.floor((now - new Date(iso).getTime()) / 60000));
}

/** The actions a step offers in its status (the server enforces order and the gate). */
export function actionsFor(step: CutoverStep, gateKey = "CO-00"): StepAction[] {
  switch (step.status) {
    case "pending":
      return step.key === gateKey ? ["start"] : ["start", "skip"];
    case "running":
      return ["finish", "roll-back"];
    case "done":
      return ["roll-back"];
    case "rolled_back":
      return step.key === gateKey ? ["reopen"] : ["reopen", "skip"];
    default:
      return [];
  }
}

export const NOTE_REQUIRED: ReadonlySet<StepAction> = new Set(["roll-back", "skip"]);
