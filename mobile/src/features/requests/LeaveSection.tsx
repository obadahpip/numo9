// Y-03-T10 / T13: the leave section of the Requests tab — what is available per leave type,
// "Request time off", requests waiting on the phone to be sent (send queue) and your requests
// with their status (Pending / Approved / Rejected / Cancelled, filterable). A row opens
// /leave/:id (details, cancel with Undo).
import { useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useEmployeeOrg } from "@/features/pay/api";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useQueue } from "@/queue";
import {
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

import { days, useLeave, type LeaveRequestBody, type LeaveStatus } from "./leaveApi";
import { LEAVE_DRAFT } from "./leaveDraft";

export const STATUS_TONE: Readonly<Record<LeaveStatus, StatusTone>> = {
  draft: "neutral",
  submitted: "warning",
  approved: "success",
  rejected: "danger",
  cancelled: "neutral",
};

type Filter = "all" | "submitted" | "approved" | "rejected" | "cancelled";
const FILTERS: readonly Filter[] = ["all", "submitted", "approved", "rejected", "cancelled"];

export function LeaveStatusChip({ status, testID }: { status: LeaveStatus; testID?: string }) {
  const tl = useT("leave");
  return <StatusChip label={tl("status", { status })} tone={STATUS_TONE[status]} testID={testID} />;
}

/** "Dec 28 – Dec 30, 2026" (one day: just the day), with the half-day marks. */
export function useLeaveDates() {
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const ts = useT("selfService.leave");
  return (row: Pick<LeaveRequestBody, "start_date" | "end_date">) =>
    row.start_date === row.end_date
      ? f.date(row.start_date, { style: "medium" })
      : ts("dates", {
          start: f.date(row.start_date, { style: "medium" }),
          end: f.date(row.end_date, { style: "medium" }),
        });
}

export function LeaveRequestRow({ row }: { row: LeaveRequestBody }) {
  const router = useRouter();
  const te = useT("mobileEmployee.leave");
  const tl = useT("leave");
  const dates = useLeaveDates();
  return (
    <ListRow
      testID={`leave-row-${row.id}`}
      title={row.policy.name}
      subtitle={`${dates(row)} · ${te("days", { days: days(row.days) })}`}
      detail={<LeaveStatusChip status={row.status} testID={`leave-status-${row.id}`} />}
      accessibilityValueText={tl("status", { status: row.status })}
      accessibilityHint={te("rowHint")}
      onPress={() => router.push(`/leave/${row.id}`)}
    />
  );
}

export function LeaveSection() {
  const theme = useTheme();
  const ts = useT("selfService.leave");
  const te = useT("mobileEmployee.leave");
  const tl = useT("leave");
  const router = useRouter();
  const { orgId } = useEmployeeOrg();
  const leave = useLeave();
  const queue = useQueue();
  const [filter, setFilter] = useState<Filter>("all");

  const waiting = queue.items.filter(
    (job) => job.type === LEAVE_DRAFT && job.orgId === orgId && job.status !== "done",
  );
  const requests = useMemo(() => leave.data?.requests ?? [], [leave.data]);
  const shown = filter === "all" ? requests : requests.filter((r) => r.status === filter);
  const counts = useMemo(() => {
    const found: Partial<Record<Filter, number>> = {};
    for (const row of requests)
      found[row.status as Filter] = (found[row.status as Filter] ?? 0) + 1;
    return found;
  }, [requests]);

  let body;
  if (leave.isPending) {
    body = (
      <Card testID="leave-loading">
        <SkeletonList rows={3} />
      </Card>
    );
  } else if (leave.isError && !leave.data) {
    body = (
      <QueryErrorView
        compact
        error={leave.error}
        org={orgId}
        onRetry={() => void leave.refetch()}
        retrying={leave.isFetching}
      />
    );
  } else if (leave.data) {
    const balances = leave.data.balances;
    body = (
      <>
        {balances.length === 0 ? (
          <Text tone="muted">{ts("noPolicy")}</Text>
        ) : (
          <Card
            testID="leave-balances-card"
            onPress={() => router.push("/leave/balances")}
            accessibilityLabel={ts("balances")}
            accessibilityHint={te("seeBalances")}
          >
            <Text variant="subheading" accessibilityRole="header">
              {ts("balances")}
            </Text>
            {balances.map((balance) => (
              <View
                key={balance.policy.id}
                testID={`leave-available-${balance.policy.id}`}
                style={{
                  flexDirection: "row",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  paddingVertical: theme.space["1"],
                }}
              >
                <Text>{balance.policy.name}</Text>
                <Text variant="bodyStrong">
                  {ts("available", { days: days(balance.available) })}
                </Text>
              </View>
            ))}
            <Text tone="link" variant="label">
              {te("seeBalances")}
            </Text>
          </Card>
        )}
        <Button
          label={ts("request")}
          icon="plus"
          onPress={() => router.push("/leave/new")}
          testID="leave-new"
        />
        {waiting.length > 0 ? (
          <Card
            tone="subtle"
            testID="leave-waiting"
            onPress={() => router.push("/queue")}
            accessibilityLabel={te("waiting", { count: waiting.length })}
          >
            <Text>{te("waiting", { count: waiting.length })}</Text>
          </Card>
        ) : null}
        <Text variant="subheading" accessibilityRole="header">
          {ts("requests")}
        </Text>
        {requests.length > 0 ? (
          <SegmentedFilter<Filter>
            accessibilityLabel={te("filterLabel")}
            value={filter}
            onChange={setFilter}
            options={FILTERS.map((value) => ({
              value,
              label: value === "all" ? te("filterAll") : tl("status", { status: value }),
              count: value === "all" ? undefined : counts[value],
            }))}
            testID="leave-filter"
          />
        ) : null}
        {shown.length === 0 ? (
          <EmptyState
            testID="leave-empty"
            icon="calendar"
            title={requests.length === 0 ? ts("noRequests") : te("noneWithStatus")}
          />
        ) : (
          <Card padded={false} testID="leave-requests">
            {shown.map((row) => (
              <LeaveRequestRow key={row.id} row={row} />
            ))}
          </Card>
        )}
      </>
    );
  }

  return (
    <View testID="leave-section" style={{ gap: theme.space["3"] }}>
      <Text variant="heading" accessibilityRole="header">
        {ts("title")}
      </Text>
      {body}
    </View>
  );
}
