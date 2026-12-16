// Y-02-T26 / T27: the approve / reject sheet. Approve = ConfirmSheet summarising what posts
// (supplier or claimant, amount, tax, account) — the button names the amount ("Approve
// $1,250.00"); a bill whose PO match isn't green says the variance is accepted. Reject = a
// required reason with quick replies (the presets + this person's own reasons, kept on the
// phone). Both are online only ("Needs connection"); a refusal (limit, own record, routing)
// stays in the sheet in plain words; "already decided" closes it and reloads (useDecision).
import { useState } from "react";
import { Pressable, View } from "react-native";

import { useWriteGuard } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { ConfirmSheet, Text, TextField, useTheme, type ConfirmSummaryRow } from "@/ui";

import { APPROVE_FEATURE, type DecisionKind } from "./api";
import { useProblemText, type BlockedContext } from "./reasons";
import { MAX_REASON_LENGTH, quickReplies, useSavedReasons } from "./reasonTemplates";
import { useDecision } from "./useDecision";

export type DecisionAction = "approve" | "reject";

export interface DecisionSheetProps {
  orgId: string | null;
  kind: DecisionKind;
  id: string;
  /** null: closed. */
  action: DecisionAction | null;
  onClose: () => void;
  /** Supplier (bill) or claimant (claim). */
  party: string;
  context: BlockedContext;
  /** Extra summary rows (tax, account, number). */
  rows?: readonly ConfirmSummaryRow[];
  /** The bill's PO match isn't green: approving accepts the variance (E-02-T13). */
  variance?: boolean;
}

const PRESETS = ["wrongSupplier", "duplicate", "amountMismatch", "missingReceipt", "notOurs"];

export function DecisionSheet({
  orgId,
  kind,
  id,
  action,
  onClose,
  party,
  context,
  rows = [],
  variance = false,
}: DecisionSheetProps) {
  const theme = useTheme();
  const t = useT("mobileApprovals.decision");
  const tReasons = useT("mobileApprovals.reasons");
  const f = useFormat();
  // Y-02-T45: online + not read-only + approving in the package.
  const online = useWriteGuard(APPROVE_FEATURE[kind]);
  const problemText = useProblemText();
  const { saved, remember } = useSavedReasons();
  const [reason, setReason] = useState("");
  const close = () => {
    setReason("");
    clearProblem();
    onClose();
  };
  const { decide, pending, problem, clearProblem } = useDecision({
    orgId,
    kind,
    id,
    onSettled: close,
    onRejected: remember,
  });

  const amount = f.money(context.amount, { currency: context.currency });
  const summary: ConfirmSummaryRow[] = [
    { label: t(`party.${kind}`), value: party },
    ...rows,
    { label: t("amount"), amount: context.amount, currency: context.currency, strong: true },
  ];
  const message = problem ? problemText(kind, problem, context) : null;
  const problemView =
    problem && message ? (
      <Text tone="danger" accessibilityRole="alert" testID="decision-problem">
        {message}
      </Text>
    ) : problem && problem.kind === "other" ? (
      <QueryErrorView compact error={problem.error} org={orgId} testID="decision-error" />
    ) : null;

  if (action === "approve") {
    return (
      <ConfirmSheet
        visible
        testID="approve-sheet"
        title={t(`approveTitle.${kind}`)}
        rows={summary}
        message={variance ? t("varianceMessage") : t(`approveMessage.${kind}`)}
        confirmLabel={t("approveAmount", { amount })}
        loading={pending}
        confirmDisabledReason={online.disabledReason}
        onConfirm={online.guard(() =>
          decide({
            action: "approve",
            ...(kind === "bill" && variance ? { withVariance: true } : {}),
          }),
        )}
        onCancel={close}
      >
        {problemView}
      </ConfirmSheet>
    );
  }

  const trimmed = reason.trim();
  const replies = quickReplies(
    PRESETS.map((key) => tReasons(`presets.${key}`)),
    saved,
  );
  return (
    <ConfirmSheet
      visible={action === "reject"}
      testID="reject-sheet"
      title={t(`rejectTitle.${kind}`)}
      rows={summary}
      message={t(`rejectMessage.${kind}`)}
      confirmLabel={t("reject")}
      destructive
      loading={pending}
      confirmDisabledReason={online.disabledReason ?? (trimmed ? undefined : t("reasonNeeded"))}
      onConfirm={online.guard(() => decide({ action: "reject", reason: trimmed }))}
      onCancel={close}
    >
      <TextField
        testID="reject-reason"
        label={tReasons("label")}
        hint={tReasons("hint")}
        value={reason}
        onChangeText={setReason}
        maxLength={MAX_REASON_LENGTH}
        multiline
      />
      <Text variant="caption" tone="muted" accessibilityRole="header">
        {tReasons("quickReplies")}
      </Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
        {replies.map((reply, index) => (
          <Pressable
            key={reply}
            testID={`reason-template-${index}`}
            accessibilityRole="button"
            accessibilityLabel={reply}
            accessibilityHint={tReasons("useHint")}
            accessibilityState={{ selected: trimmed === reply }}
            onPress={() => setReason(reply)}
            style={{
              minHeight: 44,
              justifyContent: "center",
              paddingHorizontal: theme.space["3"],
              borderRadius: theme.radius.full,
              borderWidth: 1,
              borderColor: theme.colors.border.default,
              backgroundColor:
                trimmed === reply
                  ? theme.colors.surface.accentSubtle
                  : theme.colors.surface.default,
            }}
          >
            <Text variant="caption" maxFontSizeMultiplier={2}>
              {reply}
            </Text>
          </Pressable>
        ))}
      </View>
      {problemView}
    </ConfirmSheet>
  );
}
