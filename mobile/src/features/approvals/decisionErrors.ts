// Y-02-T26: what an approve / reject refusal means for the person — mapped from the backend's
// stable codes (the server is the authority; the app never decides who may approve):
//
//   409 (any) · purchases.bill.not_draft · purchases.bill.not_awaiting_approval ·
//   purchases.expense.not_submitted                           → already decided: refresh + say so
//   approval.limit_exceeded (403, body limit / amount)         → over the A-03 limit
//   approval.no_limit (403)                                    → no limit for this document type
//   purchases.bill.self_approval · purchases.expense.self_approval ·
//   approval.self_approval                                     → approver ≠ creator
//   purchases.bill.not_routed_to_you                           → routed to another role (E-02-T07)
//   purchases.bill.variance                                    → PO/receipt variance to accept
//   purchases.bill.reason_required · purchases.expense.reason_required → reason needed
//   anything else (incl. 402, 403 permission, network)         → the shared error view
import { ApiError, ConflictError } from "@/api";

export type DecisionProblem =
  | { kind: "alreadyDecided" }
  | { kind: "limit"; limit: string | null; amount: string | null; detail: string }
  | { kind: "noLimit"; detail: string }
  | { kind: "self" }
  | { kind: "notRouted"; detail: string }
  | { kind: "variance"; detail: string }
  | { kind: "reasonRequired" }
  | { kind: "other"; error: unknown };

const ALREADY_DECIDED = new Set([
  "purchases.bill.not_draft",
  "purchases.bill.not_awaiting_approval",
  "purchases.expense.not_submitted",
]);
const SELF = new Set([
  "purchases.bill.self_approval",
  "purchases.expense.self_approval",
  "approval.self_approval",
]);
const REASON = new Set(["purchases.bill.reason_required", "purchases.expense.reason_required"]);

function field(body: unknown, key: string): string | null {
  if (typeof body !== "object" || body === null) return null;
  const value = (body as Record<string, unknown>)[key];
  return typeof value === "string" ? value : null;
}

export function decisionProblem(error: unknown): DecisionProblem {
  if (error instanceof ConflictError) return { kind: "alreadyDecided" };
  if (!(error instanceof ApiError)) return { kind: "other", error };
  const code = error.code ?? "";
  if (ALREADY_DECIDED.has(code)) return { kind: "alreadyDecided" };
  if (code === "approval.limit_exceeded") {
    return {
      kind: "limit",
      limit: field(error.body, "limit"),
      amount: field(error.body, "amount"),
      detail: error.message,
    };
  }
  if (code === "approval.no_limit") return { kind: "noLimit", detail: error.message };
  if (SELF.has(code)) return { kind: "self" };
  if (code === "purchases.bill.not_routed_to_you") {
    return { kind: "notRouted", detail: error.message };
  }
  if (code === "purchases.bill.variance") return { kind: "variance", detail: error.message };
  if (REASON.has(code)) return { kind: "reasonRequired" };
  return { kind: "other", error };
}
