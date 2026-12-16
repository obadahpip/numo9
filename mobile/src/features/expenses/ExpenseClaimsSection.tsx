// Y-03-T14: the expense claims section of the Requests tab — your claims (E-04, newest first) with
// their status (Draft / Submitted / Approved / Rejected / Reimbursed) and the reimbursement date
// (paid on, or expected by the reimbursement bill's due date), a status filter, the drafts still
// waiting on the phone to be sent (send queue), and "New claim" / "Mileage claim". A row opens
// /claims/:id. After the employment ended (Y-03-T25) the section is not shown (the Requests tab
// shows the banner instead).
import { useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useEmployeeAccess } from "@/features/employee/access";
import { useEmployeeOrg } from "@/features/pay/api";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useQueue } from "@/queue";
import {
  AmountText,
  Button,
  Card,
  EmptyState,
  ListRow,
  SegmentedFilter,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
  type StatusTone,
} from "@/ui";

import { useClaims, type ClaimRow, type ClaimStatus } from "./api";
import { EXPENSE_DRAFT } from "./claimDraft";

/** The status shown: a claim whose reimbursement is paid reads "Reimbursed". */
export function shownStatus(row: Pick<ClaimRow, "status" | "reimbursed_on">): ClaimStatus {
  return row.reimbursed_on ? "paid" : row.status;
}

export const CLAIM_TONE: Readonly<Record<ClaimStatus, StatusTone>> = {
  draft: "neutral",
  submitted: "warning",
  approved: "info",
  rejected: "danger",
  paid: "success",
};

export function ClaimStatusChip({
  row,
  testID,
}: {
  row: Pick<ClaimRow, "status" | "reimbursed_on">;
  testID?: string;
}) {
  const t = useT("mobileEmployee.claims");
  const status = shownStatus(row);
  return <StatusChip label={t("status", { status })} tone={CLAIM_TONE[status]} testID={testID} />;
}

/** "Reimbursed on Dec 20, 2026" / "Reimbursement expected by Jan 5, 2027" (else null). */
export function useReimbursementText() {
  const t = useT("mobileEmployee.claims");
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  return (row: Pick<ClaimRow, "reimbursed_on" | "reimbursement_due">): string | null => {
    if (row.reimbursed_on) {
      return t("reimbursedOn", { date: f.date(row.reimbursed_on, { style: "medium" }) });
    }
    if (row.reimbursement_due) {
      return t("reimbursementDue", { date: f.date(row.reimbursement_due, { style: "medium" }) });
    }
    return null;
  };
}

type Filter = "all" | ClaimStatus;
const FILTERS: readonly Filter[] = ["all", "draft", "submitted", "approved", "rejected", "paid"];

function ClaimRowView({ row }: { row: ClaimRow }) {
  const router = useRouter();
  const t = useT("mobileEmployee.claims");
  const reimbursement = useReimbursementText();
  const title = row.number ? `${row.number} · ${row.title}` : row.title || t("untitled");
  const when = reimbursement(row);
  return (
    <ListRow
      testID={`claim-row-${row.id}`}
      title={title}
      subtitle={when ?? undefined}
      value={
        <AmountText value={row.total} currency={row.currency} testID={`claim-total-${row.id}`} />
      }
      detail={<ClaimStatusChip row={row} testID={`claim-status-${row.id}`} />}
      accessibilityValueText={t("status", { status: shownStatus(row) })}
      accessibilityHint={t("rowHint")}
      onPress={() => router.push(`/claims/${row.id}`)}
    />
  );
}

export function ExpenseClaimsSection() {
  const theme = useTheme();
  const t = useT("mobileEmployee.claims");
  const router = useRouter();
  const { orgId } = useEmployeeOrg();
  const access = useEmployeeAccess();
  const claims = useClaims(access.sections.claims !== false && !access.ended);
  const queue = useQueue();
  const [filter, setFilter] = useState<Filter>("all");

  const waiting = queue.items.filter(
    (job) => job.type === EXPENSE_DRAFT && job.orgId === orgId && job.status !== "done",
  );
  const rows = useMemo(() => claims.data?.results ?? [], [claims.data]);
  const shown = filter === "all" ? rows : rows.filter((r) => shownStatus(r) === filter);
  const counts = useMemo(() => {
    const found: Partial<Record<Filter, number>> = {};
    for (const row of rows) found[shownStatus(row)] = (found[shownStatus(row)] ?? 0) + 1;
    return found;
  }, [rows]);

  // Expense claims aren't in the organisation's package, or the employment ended.
  if (access.sections.claims === false || access.ended) return null;

  let body;
  if (claims.isPending) {
    body = (
      <Card testID="claims-loading">
        <SkeletonList rows={3} />
      </Card>
    );
  } else if (claims.isError && !claims.data) {
    body = (
      <QueryErrorView
        compact
        error={claims.error}
        org={orgId}
        onRetry={() => void claims.refetch()}
        retrying={claims.isFetching}
      />
    );
  } else {
    body = (
      <>
        <View style={{ flexDirection: "row", gap: theme.space["2"] }}>
          <View style={{ flex: 1 }}>
            <Button
              label={t("newClaim")}
              icon="camera"
              onPress={() => router.push("/claims/new")}
              testID="claim-new"
            />
          </View>
          <View style={{ flex: 1 }}>
            <Button
              label={t("newMileage")}
              variant="secondary"
              onPress={() => router.push("/claims/new?kind=mileage")}
              testID="claim-new-mileage"
            />
          </View>
        </View>
        {waiting.length > 0 ? (
          <Card
            tone="subtle"
            testID="claims-waiting"
            onPress={() => router.push("/queue")}
            accessibilityLabel={t("waiting", { count: waiting.length })}
          >
            <Text>{t("waiting", { count: waiting.length })}</Text>
          </Card>
        ) : null}
        {rows.length > 0 ? (
          <SegmentedFilter<Filter>
            accessibilityLabel={t("filterLabel")}
            value={filter}
            onChange={setFilter}
            options={FILTERS.map((value) => ({
              value,
              label: value === "all" ? t("filterAll") : t("status", { status: value }),
              count: value === "all" ? undefined : counts[value],
            }))}
            testID="claims-filter"
          />
        ) : null}
        {shown.length === 0 ? (
          <EmptyState
            testID="claims-empty"
            icon="wallet"
            title={rows.length === 0 ? t("empty") : t("noneWithStatus")}
          />
        ) : (
          <Card padded={false} testID="claims-list">
            {shown.map((row) => (
              <ClaimRowView key={row.id} row={row} />
            ))}
          </Card>
        )}
      </>
    );
  }

  return (
    <View testID="claims-section" style={{ gap: theme.space["3"] }}>
      <Text variant="heading" accessibilityRole="header">
        {t("title")}
      </Text>
      {body}
    </View>
  );
}
