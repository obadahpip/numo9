// Y-02-T26 / T27: approve or reject a bill or an expense claim — online only (ADR-0024: never
// queued), the server deciding who may (A-03 limits, approver ≠ creator, routing). On success the
// lists and the record are refetched, a snackbar confirms, a typed reject reason is remembered for
// this person, and after an approval the app asks for push permission (once per installation,
// Y-01-T27). "Already decided" (409, or the codes in decisionErrors.ts) refetches and says so.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useReportGated } from "@/entitlements";
import { useT } from "@/i18n";
import { requestPushPermissionAfter } from "@/push";
import { orgKey } from "@/query";
import { recordPositiveMoment } from "@/review";
import { useApi } from "@/shell/api";
import { useSnackbar } from "@/ui";

import { decide, type Decision, type DecisionKind } from "./api";
import { decisionProblem, type DecisionProblem } from "./decisionErrors";

export interface UseDecisionOptions {
  orgId: string | null;
  kind: DecisionKind;
  id: string;
  /** After a decision (or an "already decided" refresh): close the sheet. */
  onSettled?: () => void;
  /** A reject reason the server accepted (remembered as a quick reply). */
  onRejected?: (reason: string) => void;
}

export function useDecision({ orgId, kind, id, onSettled, onRejected }: UseDecisionOptions) {
  const api = useApi();
  const client = useQueryClient();
  const snackbar = useSnackbar();
  const reportGated = useReportGated(orgId);
  const t = useT("mobileApprovals.decision");
  const [problem, setProblem] = useState<DecisionProblem | null>(null);

  const refresh = () =>
    orgId ? client.invalidateQueries({ queryKey: orgKey(orgId, "approvals") }) : Promise.resolve();

  const mutation = useMutation({
    mutationFn: (decision: Decision) => decide(api, orgId as string, kind, id, decision),
    onMutate: () => setProblem(null),
    onSuccess: (_data, decision) => {
      void refresh();
      if (decision.action === "approve") {
        snackbar.show({ message: t(`approved.${kind}`) });
        void requestPushPermissionAfter("approval");
        void recordPositiveMoment("approval"); // Y-04-T25: the store review prompt
      } else {
        onRejected?.(decision.reason);
        snackbar.show({ message: t(`rejected.${kind}`) });
      }
      onSettled?.();
    },
    onError: (error) => {
      reportGated(error);
      const found = decisionProblem(error);
      if (found.kind === "alreadyDecided") {
        void refresh();
        snackbar.show({ message: t(`alreadyDecided.${kind}`) });
        onSettled?.();
        return;
      }
      setProblem(found);
    },
  });

  return {
    decide: (decision: Decision) => mutation.mutate(decision),
    pending: mutation.isPending,
    problem,
    clearProblem: () => setProblem(null),
  };
}
