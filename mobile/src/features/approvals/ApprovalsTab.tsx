// Y-02-T24 / T27: the Approvals tab — bills awaiting approval and, for roles that approve them,
// expense claims (GET /api/v1/mobile/approvals). Each bill: supplier, amount, due date, the limit
// indicator (the person's A-03 limit), duplicate flag, PO match status; Approve opens the confirm
// sheet, and an item the person can't approve shows a disabled Approve with the reason ("You can
// approve bills up to $5,000.00. This bill is $5,001.00 — ask an owner or admin to approve it.").
// A tap on the item opens its detail (attachment, lines, tax, match, history).
import { useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, RefreshControl, View } from "react-native";

import { useWriteGuard } from "@/entitlements";
import { packagesWebUrl, QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Button,
  Card,
  EmptyState,
  ErrorState,
  GatedCard,
  ListRow,
  SegmentedFilter,
  SkeletonList,
  Text,
  useTheme,
} from "@/ui";

import { BillChips, ClaimChips } from "./ApprovalChips";
import {
  APPROVE_FEATURE,
  approvalsKey,
  useApprovals,
  type ApprovalSection,
  type BillApprovalRow,
  type ClaimApprovalRow,
  type DecisionKind,
} from "./api";
import { DecisionSheet, type DecisionAction } from "./DecisionSheet";
import { useBlockedText } from "./reasons";

type Segment = "bills" | "claims";
type Open =
  | { kind: "bill"; row: BillApprovalRow; action: DecisionAction }
  | { kind: "claim"; row: ClaimApprovalRow; action: DecisionAction };

const visible = (section: ApprovalSection<unknown> | undefined) =>
  !!section && section.state !== "forbidden";

export function ApprovalsTab() {
  const theme = useTheme();
  const t = useT("mobileApprovals.tab");
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const approvals = useApprovals(orgId);
  const updated = useLastUpdated(orgId ? approvalsKey(orgId) : null);
  const [segment, setSegment] = useState<Segment | null>(null);
  const [open, setOpen] = useState<Open | null>(null);

  if (approvals.isPending) {
    return (
      <View testID="approvals-loading" style={{ padding: theme.space["4"] }}>
        <SkeletonList rows={4} />
      </View>
    );
  }
  if (approvals.isError && !approvals.data) {
    return (
      <QueryErrorView
        testID="approvals-error"
        error={approvals.error}
        org={orgId}
        onRetry={() => void approvals.refetch()}
        retrying={approvals.isFetching}
      />
    );
  }
  const data = approvals.data;
  const bills = data?.bills;
  const claims = data?.expense_claims;
  const showBills = visible(bills);
  const showClaims = visible(claims);
  if (!showBills && !showClaims) {
    return (
      <EmptyState
        testID="approvals-none-for-role"
        icon="approvals"
        title={t("noneForRole.title")}
        body={t("noneForRole.body")}
      />
    );
  }
  const current: Segment = segment ?? (showBills ? "bills" : "claims");
  const count = (section: ApprovalSection<{ can_approve: boolean }> | undefined) =>
    section?.results.filter((row) => row.can_approve).length ?? 0;
  const options = [
    ...(showBills ? [{ value: "bills" as const, label: t("bills"), count: count(bills) }] : []),
    ...(showClaims ? [{ value: "claims" as const, label: t("claims"), count: count(claims) }] : []),
  ];
  const refresh = (
    <RefreshControl
      refreshing={approvals.isRefetching}
      onRefresh={() => void approvals.refetch()}
      accessibilityLabel={t("refresh")}
    />
  );
  const header = (
    <View style={{ gap: theme.space["3"], paddingBottom: theme.space["3"] }}>
      {options.length > 1 ? (
        <SegmentedFilter
          testID="approvals-segments"
          accessibilityLabel={t("segments")}
          options={options}
          value={current}
          onChange={setSegment}
        />
      ) : null}
      {updated.label ? (
        <Text variant="caption" tone="muted" testID="approvals-updated">
          {updated.label}
        </Text>
      ) : null}
    </View>
  );

  const section = current === "bills" ? bills : claims;
  const sectionState = section ? (
    <SectionState
      section={section}
      orgId={orgId}
      segment={current}
      onRetry={() => void approvals.refetch()}
    />
  ) : undefined;

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }} testID="approvals-tab">
      {current === "bills" ? (
        <FlatList
          testID="approvals-bills"
          data={bills?.state === "ok" ? bills.results : []}
          keyExtractor={(row) => row.id}
          contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["3"] }}
          ListHeaderComponent={header}
          ListEmptyComponent={sectionState}
          refreshControl={refresh}
          renderItem={({ item }) => (
            <BillItem
              row={item}
              onDecide={(action) => setOpen({ kind: "bill", row: item, action })}
            />
          )}
        />
      ) : (
        <FlatList
          testID="approvals-claims"
          data={claims?.state === "ok" ? claims.results : []}
          keyExtractor={(row) => row.id}
          contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["3"] }}
          ListHeaderComponent={header}
          ListEmptyComponent={sectionState}
          refreshControl={refresh}
          renderItem={({ item }) => (
            <ClaimItem
              row={item}
              onDecide={(action) => setOpen({ kind: "claim", row: item, action })}
            />
          )}
        />
      )}
      {open ? (
        <DecisionSheet
          key={`${open.kind}-${open.row.id}-${open.action}`}
          orgId={orgId}
          kind={open.kind}
          id={open.row.id}
          action={open.action}
          onClose={() => setOpen(null)}
          party={open.kind === "bill" ? open.row.supplier.name : (open.row.claimant?.name ?? "")}
          context={{
            amount: open.row.amount,
            limit: open.row.limit,
            currency: open.row.currency,
            routing: open.kind === "bill" ? open.row.routing : undefined,
          }}
          variance={
            open.kind === "bill" && (open.row.match === "amber" || open.row.match === "red")
          }
        />
      ) : null}
    </View>
  );
}

function SectionState({
  section,
  orgId,
  segment,
  onRetry,
}: {
  section: ApprovalSection<unknown>;
  orgId: string | null;
  segment: Segment;
  onRetry: () => void;
}) {
  const t = useT("mobileApprovals.tab");
  if (section.state === "gated" && section.gated) {
    return (
      <GatedCard
        testID={`approvals-${segment}-gated`}
        product={section.gated.product_name}
        feature={t(segment)}
        webUrl={packagesWebUrl(orgId)}
      />
    );
  }
  if (section.state === "error") {
    return (
      <ErrorState
        testID={`approvals-${segment}-error`}
        body={section.error?.detail}
        reference={section.error?.code ?? ""}
        onRetry={onRetry}
      />
    );
  }
  return (
    <EmptyState
      testID={`approvals-${segment}-empty`}
      icon="success"
      title={t("empty.title")}
      body={t(`empty.${segment}`)}
    />
  );
}

/** The two decision buttons of a row: disabled with the reason when the person can't. */
function DecisionButtons({
  kind,
  id,
  canApprove,
  approveReason,
  rejectReason,
  onDecide,
}: {
  kind: DecisionKind;
  id: string;
  canApprove: boolean;
  approveReason?: string;
  rejectReason?: string;
  onDecide: (action: DecisionAction) => void;
}) {
  const theme = useTheme();
  const t = useT("mobileApprovals.decision");
  const online = useWriteGuard(APPROVE_FEATURE[kind]);
  return (
    <View style={{ flexDirection: theme.largeText ? "column" : "row", gap: theme.space["2"] }}>
      <Button
        testID={`approve-${id}`}
        label={t("approve")}
        disabledReason={canApprove ? online.disabledReason : approveReason}
        onPress={online.guard(() => onDecide("approve"))}
        style={theme.largeText ? undefined : { flex: 1 }}
      />
      <Button
        testID={`reject-${id}`}
        label={t("reject")}
        variant="secondary"
        disabledReason={rejectReason ?? online.disabledReason}
        onPress={online.guard(() => onDecide("reject"))}
        style={theme.largeText ? undefined : { flex: 1 }}
      />
    </View>
  );
}

function useDueText() {
  const t = useT("mobileApprovals.row");
  const f = useFormat();
  return (dueDate: string | null, overdue: boolean) =>
    dueDate ? t(overdue ? "overdue" : "due", { date: f.date(dueDate) }) : t("noDueDate");
}

function BillItem({
  row,
  onDecide,
}: {
  row: BillApprovalRow;
  onDecide: (action: DecisionAction) => void;
}) {
  const theme = useTheme();
  const router = useRouter();
  const t = useT("mobileApprovals.row");
  const blockedText = useBlockedText();
  const due = useDueText();
  const reason = row.blocked
    ? blockedText("bill", row.blocked, {
        amount: row.amount,
        limit: row.limit,
        currency: row.currency,
        routing: row.routing,
      })
    : undefined;
  // Sending back needs the same "who" as approving (never the writer; the routed role), not the
  // amount limit.
  const rejectBlocked = row.blocked === "self" || row.blocked === "not_routed" ? reason : undefined;
  const subtitle = [due(row.due_date, row.overdue), row.supplier_invoice_no]
    .filter(Boolean)
    .join(" · ");
  return (
    <Card padded={false} testID={`bill-row-${row.id}`}>
      <ListRow
        testID={`bill-open-${row.id}`}
        title={row.supplier.name}
        subtitle={subtitle}
        value={<AmountText value={row.amount} currency={row.currency} />}
        showChevron
        accessibilityHint={t("openBill")}
        onPress={() => router.push(`/bills/${row.id}`)}
      />
      <View style={{ padding: theme.space["4"], paddingTop: 0, gap: theme.space["3"] }}>
        <BillChips row={row} />
        <DecisionButtons
          kind="bill"
          id={row.id}
          canApprove={row.can_approve}
          approveReason={reason}
          rejectReason={rejectBlocked}
          onDecide={onDecide}
        />
      </View>
    </Card>
  );
}

function ClaimItem({
  row,
  onDecide,
}: {
  row: ClaimApprovalRow;
  onDecide: (action: DecisionAction) => void;
}) {
  const theme = useTheme();
  const router = useRouter();
  const t = useT("mobileApprovals.row");
  const blockedText = useBlockedText();
  const reason = row.blocked
    ? blockedText("claim", row.blocked, {
        amount: row.amount,
        limit: row.limit,
        currency: row.currency,
      })
    : undefined;
  return (
    <Card padded={false} testID={`claim-row-${row.id}`}>
      <ListRow
        testID={`claim-open-${row.id}`}
        title={row.claimant?.name ?? row.number}
        subtitle={[row.number, row.title].filter(Boolean).join(" · ")}
        value={<AmountText value={row.amount} currency={row.currency} />}
        showChevron
        accessibilityHint={t("openClaim")}
        onPress={() => router.push(`/expense-claims/${row.id}`)}
      />
      <View style={{ padding: theme.space["4"], paddingTop: 0, gap: theme.space["3"] }}>
        <ClaimChips row={row} />
        <DecisionButtons
          kind="claim"
          id={row.id}
          canApprove={row.can_approve}
          approveReason={reason}
          rejectReason={row.blocked === "self" ? reason : undefined}
          onDecide={onDecide}
        />
      </View>
    </Card>
  );
}
