// Y-02-T27: an expense claim to approve — claimant, title, total, status, each line with its
// receipt (image zoom / PDF open-share) or trip, and Approve / Reject (DecisionSheet) for people
// who may. The submitter never approves their own claim: the server says so (`blocked: "self"`,
// purchases.expense.self_approval) and the app shows the reason on a disabled Approve.
import { useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { useWriteGuard } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import {
  AmountText,
  Button,
  Card,
  ListRow,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
  type StatusTone,
} from "@/ui";

import { LimitChip } from "./ApprovalChips";
import {
  APPROVE_FEATURE,
  useApprovals,
  useClaim,
  type ClaimApprovalRow,
  type ClaimDetail,
} from "./api";
import { AttachmentViewer } from "./AttachmentViewer";
import { DecisionSheet, type DecisionAction } from "./DecisionSheet";
import { documentKind } from "./files";
import { useBlockedText } from "./reasons";

const STATUS_TONE: Record<string, StatusTone> = {
  draft: "neutral",
  submitted: "warning",
  approved: "success",
  rejected: "danger",
  reimbursed: "success",
};

export function ExpenseClaimDetailScreen() {
  const { id = "" } = useLocalSearchParams<{ id: string }>();
  const theme = useTheme();
  const t = useT("mobileApprovals.claim");
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const claim = useClaim(orgId, id);
  // The tab's list says what limit applies and why not (same server rules as the claim's own
  // `blocked`); the claim's `can_approve` is the authority for the buttons.
  const approvals = useApprovals(orgId);
  const [action, setAction] = useState<DecisionAction | null>(null);

  if (claim.isPending) {
    return (
      <View testID="claim-loading" style={{ padding: theme.space["4"] }}>
        <SkeletonList rows={4} />
      </View>
    );
  }
  if (claim.isError && !claim.data) {
    return (
      <QueryErrorView
        testID="claim-error"
        error={claim.error}
        org={orgId}
        onRetry={() => void claim.refetch()}
        retrying={claim.isFetching}
      />
    );
  }
  const data = claim.data;
  if (!data) return null;
  const row = approvals.data?.expense_claims?.results.find((item) => item.id === data.id) ?? null;
  const submitted = data.status === "submitted";

  return (
    <View style={{ flex: 1 }}>
      <ScrollView
        testID="claim-detail"
        style={{ backgroundColor: theme.colors.surface.subtle }}
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
        refreshControl={
          <RefreshControl
            refreshing={claim.isRefetching}
            onRefresh={() => {
              void claim.refetch();
              void approvals.refetch();
            }}
            accessibilityLabel={t("refresh")}
          />
        }
      >
        <ClaimHeader claim={data} />
        {submitted ? (
          <ClaimApproval claim={data} row={row} onDecide={setAction} />
        ) : (
          <Outcome claim={data} />
        )}
        <ClaimLines claim={data} orgId={orgId} />
      </ScrollView>
      {action ? (
        <DecisionSheet
          orgId={orgId}
          kind="claim"
          id={data.id}
          action={action}
          onClose={() => setAction(null)}
          party={data.claimant?.name ?? ""}
          context={{ amount: data.total, limit: row?.limit ?? null, currency: data.currency }}
          rows={[
            { label: t("number"), value: data.number },
            { label: t("titleLabel"), value: data.title },
          ]}
        />
      ) : null}
    </View>
  );
}

function ClaimHeader({ claim }: { claim: ClaimDetail }) {
  const theme = useTheme();
  const t = useT("mobileApprovals.claim");
  const f = useFormat();
  return (
    <Card testID="claim-header">
      <View style={{ gap: theme.space["2"] }}>
        <Text variant="heading" accessibilityRole="header">
          {claim.claimant?.name ?? claim.number}
        </Text>
        <Text tone="muted">{[claim.number, claim.title].filter(Boolean).join(" · ")}</Text>
        <AmountText value={claim.total} currency={claim.currency} variant="amountLarge" />
        <StatusChip
          testID="claim-status"
          tone={STATUS_TONE[claim.status] ?? "neutral"}
          label={claim.status_label}
        />
        {claim.submitted_at ? (
          <Text tone="muted">
            {t("submitted", {
              name: claim.submitted_by?.name ?? claim.claimant?.name ?? "",
              date: f.dateTime(claim.submitted_at),
            })}
          </Text>
        ) : null}
      </View>
    </Card>
  );
}

function ClaimApproval({
  claim,
  row,
  onDecide,
}: {
  claim: ClaimDetail;
  row: ClaimApprovalRow | null;
  onDecide: (action: DecisionAction) => void;
}) {
  const theme = useTheme();
  const t = useT("mobileApprovals.claim");
  const tDecision = useT("mobileApprovals.decision");
  const online = useWriteGuard(APPROVE_FEATURE.claim);
  const blockedText = useBlockedText();
  const context = { amount: claim.total, limit: row?.limit ?? null, currency: claim.currency };
  // The claim's own answer first (E-04 `_blocked`), the tab's for the limit wording.
  const reason =
    claim.blocked === "self"
      ? blockedText("claim", "self", context)
      : claim.blocked === "limit"
        ? blockedText(
            "claim",
            row?.blocked === "no_limit" || !row?.limit ? "no_limit" : "limit",
            context,
          )
        : claim.blocked === "permission"
          ? t("noPermission")
          : undefined;
  return (
    <Card testID="claim-approval">
      <View style={{ gap: theme.space["3"] }}>
        <Text variant="subheading" accessibilityRole="header">
          {t("approvalTitle")}
        </Text>
        {row ? <LimitChip row={row} testID="claim-limit" /> : null}
        {online.blockedBy === "offline" ? (
          <Text tone="warning" testID="claim-offline" accessibilityRole="alert">
            {t("offline")}
          </Text>
        ) : null}
        <Button
          testID="claim-approve"
          label={tDecision("approve")}
          disabledReason={claim.can_approve ? online.disabledReason : reason}
          onPress={online.guard(() => onDecide("approve"))}
        />
        <Button
          testID="claim-reject"
          label={tDecision("reject")}
          variant="secondary"
          disabledReason={
            claim.blocked === "self" || claim.blocked === "permission"
              ? reason
              : online.disabledReason
          }
          onPress={online.guard(() => onDecide("reject"))}
        />
      </View>
    </Card>
  );
}

function Outcome({ claim }: { claim: ClaimDetail }) {
  const t = useT("mobileApprovals.claim");
  const f = useFormat();
  if (!claim.decided_at) return null;
  return (
    <Card testID="claim-outcome">
      <Text>
        {claim.status === "rejected"
          ? t("rejectedBy", {
              name: claim.decided_by?.name ?? "",
              date: f.dateTime(claim.decided_at),
              reason: claim.rejection_reason,
            })
          : t("approvedBy", {
              name: claim.decided_by?.name ?? "",
              date: f.dateTime(claim.decided_at),
            })}
      </Text>
    </Card>
  );
}

function ClaimLines({ claim, orgId }: { claim: ClaimDetail; orgId: string | null }) {
  const theme = useTheme();
  const t = useT("mobileApprovals.claim");
  const f = useFormat();
  return (
    <Card testID="claim-lines">
      <View style={{ gap: theme.space["2"] }}>
        <Text variant="subheading" accessibilityRole="header">
          {t("lines", { count: claim.lines.length })}
        </Text>
        {claim.lines.map((line) => (
          <View key={line.id} style={{ gap: theme.space["1"] }}>
            <ListRow
              testID={`claim-line-${line.id}`}
              title={
                line.kind === "mileage"
                  ? t("trip", { from: line.from_place ?? "", to: line.to_place ?? "" })
                  : line.merchant || line.description || t("receiptLine")
              }
              subtitle={[
                f.date(line.date),
                line.account ? line.account.name : null,
                line.kind === "mileage" && line.distance_km
                  ? t("distance", { km: Number(line.distance_km) })
                  : null,
              ]
                .filter(Boolean)
                .join(" · ")}
              value={<AmountText value={line.amount} currency={claim.currency} />}
            />
            {line.kind === "receipt" ? (
              line.receipt && orgId ? (
                <AttachmentViewer
                  orgId={orgId}
                  testID={`claim-receipt-${line.id}`}
                  documents={[
                    {
                      id: line.receipt.id,
                      name: line.receipt.name,
                      mime:
                        documentKind(null, line.receipt.name) === "pdf" ? "application/pdf" : "",
                    },
                  ]}
                />
              ) : (
                <Text tone="muted" testID={`claim-no-receipt-${line.id}`}>
                  {t("noReceipt")}
                </Text>
              )
            ) : null}
          </View>
        ))}
      </View>
    </Card>
  );
}
