/**
 * Client for the worker-classification API (N-11-T08), under
 * `/api/v1/o/<org>/people/classifications`. Every call resolves (never throws on an HTTP error).
 * Shapes mirror `numo9/people/classification_api.py`; the questionnaire texts, guidance and the
 * "why" sentences arrive already in the person's language.
 */
import { apiRequest, type ApiResult } from "@/auth/client";
import type { Attachment } from "@/files/api";

export type AnswerValue = "yes" | "no" | "not_sure";
export type Side = "employee" | "contractor" | "neither";
export type SuggestionOutcome = "employee_leaning" | "contractor_leaning" | "inconclusive";
export type Outcome = "employee" | "contractor";
export type BadgeState = "undecided" | "in_progress" | "employee" | "contractor" | "needs_review";

export const ANSWERS: readonly AnswerValue[] = ["yes", "no", "not_sure"];
export const BADGE_STATES: readonly BadgeState[] = [
  "undecided",
  "in_progress",
  "employee",
  "contractor",
  "needs_review",
];

export interface Question {
  code: string;
  text: string;
  help: string;
  points_to: Partial<Record<"yes" | "no", Side>>;
}

export interface Factor {
  code: string;
  title: string;
  guidance: string;
  quebec_note: string;
  questions: Question[];
}

export interface Questionnaire {
  code: string;
  name: string;
  version: number;
  lean_threshold: string;
  client_confirmed: boolean;
  factors: Factor[];
}

export interface Guidance {
  disclaimer: string;
  disclaimer_short: string;
  suggestion_not_decision: string;
  incomplete: string;
  outcomes: Record<SuggestionOutcome, string>;
  treatments: Record<Outcome, string>;
  ytd_kept: string;
  reassess: string;
  evidence: string;
  quebec: string;
}

export interface WhyLine {
  kind: "answer" | "not_sure" | "missing";
  factor: string;
  factor_title: string;
  question: string;
  side: Side;
  points: number;
  text: string;
}

export interface SuggestionNow {
  outcome: SuggestionOutcome;
  outcome_label: string;
  employee_points: number;
  contractor_points: number;
  threshold: string;
  employee_share: string | null;
  contractor_share: string | null;
  answered: number;
  total: number;
  missing_factors: string[];
  why: WhyLine[];
}

export interface PersonRef {
  id: string;
  name: string;
}

export interface Determination {
  assessment: string;
  determination: Outcome;
  determination_label: string;
  treatment: "statutory" | "no_withholding";
  treatment_label: string;
  effective_from: string;
  previous_type: Outcome | "";
  suggestion: SuggestionOutcome | "";
  suggestion_label: string;
  employee_points: number;
  contractor_points: number;
  differs_from_suggestion: boolean;
  reason: string;
  determined_by: PersonRef | null;
  determined_at: string;
  factor_set: { code: string; version: number };
}

export interface AssessmentSummary {
  id: string;
  worker: PersonRef;
  status: "draft" | "determined";
  factor_set: { code: string; version: number };
  suggestion: SuggestionOutcome | "";
  employee_points: number;
  contractor_points: number;
  determination: Outcome | "";
  treatment: string;
  effective_from: string | null;
  created_at: string;
  determined_at: string | null;
}

export interface SavedAnswer {
  id: string;
  answer: AnswerValue;
  note: string;
  evidence: number;
}

export interface Assessment extends AssessmentSummary {
  quebec: boolean;
  questionnaire: Questionnaire;
  answers: Record<string, SavedAnswer>;
  progress: {
    answered: number;
    total: number;
    complete: boolean;
    factors: { code: string; title: string; answered: number; total: number }[];
  };
  suggestion_now: SuggestionNow;
  determination_detail: Determination | null;
  guidance: Guidance;
  locked: boolean;
}

export interface Badge {
  worker: string;
  name: string;
  type: Outcome;
  state: BadgeState;
  draft: string | null;
  answered: number;
  total: number;
  determination: string | null;
  effective_from: string | null;
  upcoming: { determination: Outcome; effective_from: string } | null;
}

export interface BadgesAnswer {
  results: Badge[];
  counts: Record<BadgeState, number>;
}

export interface Treatment {
  code: "statutory" | "no_withholding";
  slip: "T4" | "T4A";
  t4a_box: string;
  withhold_cpp_qpp: boolean;
  withhold_ei: boolean;
  withhold_income_tax: boolean;
  regular_run_allowed: boolean;
}

export interface History {
  worker: { id: string; name: string; type: Outcome };
  today: string;
  type_today: Outcome;
  treatment_today: Treatment;
  determinations: Determination[];
  draft: AssessmentSummary | null;
  badge: Badge | null;
  guidance: Guidance;
}

export interface DeterminationInput {
  determination: Outcome;
  effective_from: string;
  reason: string;
}

export type FieldErrors = Record<string, string[]>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/people/classifications`;
const one = (org: string, id: string) => `${base(org)}/${encodeURIComponent(id)}`;
const answerUrl = (org: string, id: string, question: string) =>
  `${one(org, id)}/answers/${encodeURIComponent(question)}`;

export function classificationUrl(org: string, workerId: string): string {
  return `/o/${org}/people/employees/${workerId}/classification`;
}

export interface GuidanceAnswer {
  guidance: Guidance;
  questionnaire: Questionnaire | null;
  quebec: boolean;
}

export const classificationApi = {
  guidance: (org: string, worker: string): Promise<ApiResult<GuidanceAnswer>> =>
    apiRequest(`${base(org)}/guidance?worker=${encodeURIComponent(worker)}`),
  history: (org: string, worker: string): Promise<ApiResult<History>> =>
    apiRequest(`${base(org)}/history?worker=${encodeURIComponent(worker)}`),
  badges: (org: string, states: BadgeState[] = []): Promise<ApiResult<BadgesAnswer>> =>
    apiRequest(
      states.length ? `${base(org)}/badges?state=${states.join(",")}` : `${base(org)}/badges`,
    ),
  start: (org: string, worker: string): Promise<ApiResult<Assessment>> =>
    apiRequest(base(org), { method: "POST", body: { worker } }),
  get: (org: string, id: string): Promise<ApiResult<Assessment>> => apiRequest(one(org, id)),
  discard: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(one(org, id), { method: "DELETE" }),
  answer: (
    org: string,
    id: string,
    question: string,
    answer: AnswerValue,
    note = "",
  ): Promise<ApiResult<Assessment>> =>
    apiRequest(answerUrl(org, id, question), { method: "PUT", body: { answer, note } }),
  clear: (org: string, id: string, question: string): Promise<ApiResult<Assessment>> =>
    apiRequest(answerUrl(org, id, question), { method: "DELETE" }),
  evidence: (
    org: string,
    id: string,
    question: string,
  ): Promise<ApiResult<{ results: Attachment[] }>> =>
    apiRequest(`${answerUrl(org, id, question)}/evidence`),
  attach: (
    org: string,
    id: string,
    question: string,
    document: string,
  ): Promise<ApiResult<Attachment>> =>
    apiRequest(`${answerUrl(org, id, question)}/evidence`, {
      method: "POST",
      body: { document },
    }),
  suggest: (org: string, id: string): Promise<ApiResult<Assessment>> =>
    apiRequest(`${one(org, id)}/suggestion`, { method: "POST" }),
  determine: (
    org: string,
    id: string,
    body: DeterminationInput,
  ): Promise<ApiResult<Assessment | FieldErrors>> =>
    apiRequest(`${one(org, id)}/determination`, { method: "POST", body }),
};
