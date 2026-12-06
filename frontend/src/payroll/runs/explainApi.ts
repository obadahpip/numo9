/**
 * Client for "Explain this deduction" (N-04-T24): `GET /api/v1/o/<org>/payroll/runs/<run>/lines/
 * <line>/explain` — the statutory calculation of one line as stored at its last calculation
 * (never recomputed). Values arrive as text with a type tag (`decimal`, `int`, `bool`, `text`,
 * `null`); money is plain text ("147.61").
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import { runUrl } from "./runApi";

/** Steps of the calculation, in the order the engine runs them (backend `trace.STEPS`). */
export type TraceStep =
  "inputs" | "cpp" | "cpp2" | "qpp" | "qpp2" | "ei" | "qpip" | "federal" | "provincial" | "bonus";

export interface TraceEntry {
  step: string;
  /** The T4127 / TP-1015.F variable (`PI`, `C`, `A`, `K2`, `T1` …). */
  variable: string;
  value: string | number | boolean | null;
  type: "decimal" | "int" | "bool" | "text" | "null";
  /** The formula reference, as the engine wrote it (English, T4127 wording). */
  formula: string;
  /** The edition the figures come from. */
  edition: string;
  /** The substituted arithmetic ("0.0595 × (2,615.38 − 134.61)"), when written. */
  working: string;
  /** A message code (`payroll.calc.cpp_max_reached` …), when the step left one. */
  note: string;
}

export interface MaximumReached {
  code: "cpp" | "cpp2" | "qpp" | "qpp2" | "ei" | "qpip";
  label: string;
  year: number | null;
  maximum: string | null;
  deducted: string;
}

export interface Explanation {
  line: string;
  run: { id: string; number: string; status: string; pay_date: string; stale: boolean };
  worker: { id: string; name: string; employee_number: string };
  province: string;
  status: "calculated" | "not_calculated" | "never_calculated";
  reason: string | null;
  message: string | null;
  edition: { id: string | null; name: string } | null;
  items: { kind: "statutory" | "employer"; code: string; amount: string }[];
  maxima_reached: string[];
  maxima: MaximumReached[];
  warnings: string[];
  results: Record<string, unknown>;
  steps: { step: TraceStep | string; entries: TraceEntry[] }[];
  inputs: { periods?: number; pay_date?: string; province?: string } | null;
}

export function explainUrl(org: string, runId: string, lineId: string): string {
  return `${runUrl(org, runId)}/lines/${encodeURIComponent(lineId)}/explain`;
}

export const explainApi = {
  get: (org: string, runId: string, lineId: string): Promise<ApiResult<Explanation>> =>
    apiRequest<Explanation>(explainUrl(org, runId, lineId)),
};

/** What an ⓘ explains: the pension plan, the premiums, the income tax, or everything. */
export type ExplainFocus = "pension" | "premiums" | "tax" | "all";

/** The steps a focus opens first. */
export const FOCUS_STEPS: Record<ExplainFocus, readonly string[]> = {
  pension: ["cpp", "cpp2", "qpp", "qpp2"],
  premiums: ["ei", "qpip"],
  tax: ["federal", "provincial", "bonus"],
  all: [],
};

/** The item code whose amount a step produces (shown next to the step's name). */
export function stepAmount(explanation: Explanation, step: string): string | null {
  const codes: Record<string, string[]> = {
    cpp: ["cpp"],
    cpp2: ["cpp2"],
    qpp: ["qpp"],
    qpp2: ["qpp2"],
    ei: ["ei"],
    qpip: ["qpip"],
    federal: ["federal_tax"],
    provincial: ["provincial_tax", "quebec_tax"],
  };
  const wanted = codes[step];
  if (!wanted) return null;
  const item = explanation.items.find(
    (row) => row.kind === "statutory" && wanted.includes(row.code),
  );
  return item ? item.amount : "0.00";
}

/** True when a key press should open the Explain drawer: a plain `E`, not typed into a field. */
export function isExplainShortcut(event: {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  target: EventTarget | null;
}): boolean {
  if (event.key !== "e" && event.key !== "E") return false;
  if (event.ctrlKey || event.metaKey || event.altKey) return false;
  const target = event.target as HTMLElement | null;
  if (!target || typeof target.closest !== "function") return true;
  return !target.closest("input, textarea, select, [contenteditable=''], [contenteditable='true']");
}
