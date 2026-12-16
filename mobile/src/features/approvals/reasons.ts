// Y-02-T24…T27: why the person can't approve — the same sentence on the list row, the detail and
// after a refusal (Phase 7 §3.5: "You can approve bills up to $5,000.00. This bill is $5,001.00 —
// ask an owner or admin to approve it.").
import { useFormat } from "@/format";
import { useT } from "@/i18n";

import type { DecisionKind } from "./api";
import type { DecisionProblem } from "./decisionErrors";

/** The reasons both lists share, plus the bill-only routing. */
export type BlockedReason = "self" | "not_routed" | "no_limit" | "limit";

export interface BlockedContext {
  amount: string;
  limit: string | null;
  currency?: string;
  /** The routing explanation (E-02-T07) for `not_routed`. */
  routing?: string;
}

export function useBlockedText() {
  const t = useT("mobileApprovals.blocked");
  const f = useFormat();
  return (kind: DecisionKind, reason: BlockedReason, context: BlockedContext): string => {
    switch (reason) {
      case "self":
        return t(`self.${kind}`);
      case "not_routed":
        return context.routing ? t("notRouted", { routing: context.routing }) : t("notRoutedPlain");
      case "no_limit":
        return t(`noLimit.${kind}`, { amount: f.money(context.amount) });
      case "limit":
        return t(`limit.${kind}`, {
          limit: context.limit ? f.money(context.limit) : "",
          amount: f.money(context.amount),
        });
    }
  };
}

/** The sentence of a refused decision (null: the shared error view shows it). */
export function useProblemText() {
  const blocked = useBlockedText();
  const t = useT("mobileApprovals.blocked");
  return (kind: DecisionKind, problem: DecisionProblem, context: BlockedContext): string | null => {
    switch (problem.kind) {
      case "limit":
        return blocked(kind, "limit", {
          ...context,
          limit: problem.limit ?? context.limit,
          amount: problem.amount ?? context.amount,
        });
      case "noLimit":
        return blocked(kind, "no_limit", context);
      case "self":
        return blocked(kind, "self", context);
      case "notRouted":
        return problem.detail;
      case "variance":
        return t("variance");
      case "reasonRequired":
        return t("reasonRequired");
      default:
        return null;
    }
  };
}
