// Y-01-T34 → Y-03-T04: the employee's Home over GET /api/v1/me/employee (+ …/leave when the
// organisation's package has leave): the next pay date (`cards.next_pay`, the employee's pay
// schedule), the latest pay stub (take-home pay — hidden by Privacy mode like every AmountText),
// the running-timer slot (filled by the time feature), leave available per type and the requests
// waiting for approval. A person not linked to an employee record sees why, never a blank screen.
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { RefreshControl, ScrollView, View } from "react-native";

import { NotFoundError } from "@/api";
import { QueryErrorView } from "@/errors";
import { days, useLeave } from "@/features/requests/leaveApi";
import { LEAVE_DRAFT } from "@/features/requests/leaveDraft";
import {
  employeeQueryKey,
  fetchEmployee,
  type EmployeeSummary,
} from "@/features/shell/organisations";
import { useShell } from "@/features/shell/ShellProvider";
import { HomeTimerCard } from "@/features/time/HomeTimerCard";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { STALE_TIMES, useLastUpdated, userKey } from "@/query";
import { useQueue } from "@/queue";
import { useApi } from "@/shell/api";
import { AmountText, Card, EmptyState, SkeletonList, Text, useTheme } from "@/ui";

export function useEmployeeHome(orgId: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? employeeQueryKey(orgId) : userKey("me", "employee", "none"),
    queryFn: () => fetchEmployee(api, orgId as string),
    enabled: !!orgId,
    staleTime: STALE_TIMES.profile,
  });
}

function PayCards({ me, timeZone }: { me: EmployeeSummary; timeZone?: string }) {
  const theme = useTheme();
  const t = useT("mobileShell.home.employee");
  const te = useT("mobileEmployee.home");
  const tp = useT("selfService.pay");
  const router = useRouter();
  const f = useFormat(timeZone);
  const next = me.cards?.next_pay ?? null;
  const latest = me.cards?.latest_pay ?? null;
  return (
    <>
      <Card testID="pay-card">
        <Text variant="subheading" accessibilityRole="header">
          {t("nextPayTitle")}
        </Text>
        <Text variant="title" testID="next-pay-date">
          {next ? f.date(next.pay_date, { style: "long" }) : t("noNextPay")}
        </Text>
        {next?.period_start && next.period_end ? (
          <Text variant="caption" tone="muted" testID="next-pay-period">
            {te("nextPayPeriod", {
              start: f.date(next.period_start, { style: "medium" }),
              end: f.date(next.period_end, { style: "medium" }),
            })}
          </Text>
        ) : null}
      </Card>
      {latest ? (
        <Card
          testID="latest-stub-card"
          onPress={() => router.push(`/pay-stubs/${latest.id}`)}
          accessibilityLabel={te("latestStubLabel", {
            date: f.date(latest.pay_date, { style: "long" }),
          })}
          accessibilityHint={te("openStub")}
        >
          <Text variant="subheading" accessibilityRole="header">
            {te("latestStubTitle")}
          </Text>
          <View style={{ gap: theme.space["1"] }}>
            <Text tone="muted" testID="latest-pay">
              {t("latestPay", { date: f.date(latest.pay_date, { style: "long" }) })}
            </Text>
            {latest.net ? (
              <>
                <Text variant="label" tone="muted">
                  {tp("takeHome")}
                </Text>
                <AmountText variant="amountLarge" value={latest.net} testID="latest-net" />
              </>
            ) : null}
          </View>
        </Card>
      ) : (
        <Card tone="subtle" testID="latest-stub-none">
          <Text tone="muted">{te("noPay")}</Text>
        </Card>
      )}
    </>
  );
}

function LeaveCards({ orgId }: { orgId: string }) {
  const theme = useTheme();
  const ts = useT("selfService.leave");
  const te = useT("mobileEmployee.home");
  const router = useRouter();
  const leave = useLeave();
  const queue = useQueue();
  if (leave.isPending) {
    return (
      <Card testID="leave-card-loading">
        <SkeletonList rows={2} />
      </Card>
    );
  }
  if (leave.isError && !leave.data) {
    return (
      <QueryErrorView
        compact
        error={leave.error}
        org={orgId}
        onRetry={() => void leave.refetch()}
        retrying={leave.isFetching}
      />
    );
  }
  const balances = leave.data?.balances ?? [];
  const pending = (leave.data?.requests ?? []).filter((r) => r.status === "submitted").length;
  const waiting = queue.items.filter(
    (job) => job.type === LEAVE_DRAFT && job.orgId === orgId && job.status !== "done",
  ).length;
  return (
    <>
      <Card
        testID="leave-card"
        onPress={() => router.push("/leave/balances")}
        accessibilityLabel={ts("title")}
        accessibilityHint={te("openBalances")}
      >
        <Text variant="subheading" accessibilityRole="header">
          {ts("title")}
        </Text>
        {balances.length === 0 ? (
          <Text tone="muted">{ts("noPolicy")}</Text>
        ) : (
          balances.map((balance) => (
            <View
              key={balance.policy.id}
              testID={`home-leave-${balance.policy.id}`}
              style={{
                flexDirection: "row",
                justifyContent: "space-between",
                flexWrap: "wrap",
                paddingVertical: theme.space["1"],
              }}
            >
              <Text>{balance.policy.name}</Text>
              <Text variant="bodyStrong">{ts("available", { days: days(balance.available) })}</Text>
            </View>
          ))
        )}
      </Card>
      <Card
        testID="pending-card"
        onPress={() => router.push("/requests")}
        accessibilityLabel={te("pending", { count: pending })}
        accessibilityHint={te("openRequests")}
      >
        <Text variant="subheading" accessibilityRole="header">
          {te("pendingTitle")}
        </Text>
        <Text testID="pending-count">{te("pending", { count: pending })}</Text>
        {waiting > 0 ? (
          <Text variant="caption" tone="warning" testID="pending-waiting">
            {te("waiting", { count: waiting })}
          </Text>
        ) : null}
      </Card>
    </>
  );
}

export function EmployeeHomeScreen() {
  const theme = useTheme();
  const t = useT("mobileShell.home.employee");
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const me = useEmployeeHome(orgId);
  const updated = useLastUpdated(orgId ? employeeQueryKey(orgId) : null);

  let content;
  if (me.isPending) {
    content = (
      <Card testID="pay-card-loading">
        <SkeletonList rows={2} />
      </Card>
    );
  } else if (me.error instanceof NotFoundError) {
    content = (
      <EmptyState
        testID="employee-not-linked"
        icon="info"
        title={t("notLinkedTitle")}
        body={t("notLinkedBody", { org: activeOrg?.name ?? "" })}
      />
    );
  } else if (me.isError && !me.data) {
    content = (
      <QueryErrorView
        compact
        error={me.error}
        org={orgId}
        onRetry={() => void me.refetch()}
        retrying={me.isFetching}
      />
    );
  } else if (me.data) {
    const sections = me.data.sections ?? {};
    content = (
      <>
        {sections.pay !== false ? <PayCards me={me.data} timeZone={activeOrg?.time_zone} /> : null}
        <HomeTimerCard />
        {sections.leave && orgId ? <LeaveCards orgId={orgId} /> : null}
      </>
    );
  }

  return (
    <ScrollView
      testID="employee-home"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      refreshControl={
        <RefreshControl refreshing={me.isRefetching} onRefresh={() => void me.refetch()} />
      }
    >
      {me.data?.worker?.name ? (
        <Text variant="title" accessibilityRole="header">
          {t("greeting", { name: me.data.worker.name })}
        </Text>
      ) : null}
      {updated.label ? (
        <Text variant="caption" tone="muted">
          {updated.label}
        </Text>
      ) : null}
      {content}
    </ScrollView>
  );
}
