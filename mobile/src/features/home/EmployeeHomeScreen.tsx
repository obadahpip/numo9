// Y-01-T34: the employee's Home — placeholder over GET /api/v1/me/employee: the next pay date
// (when the backend sends one: `cards.next_pay` — not yet, Y-03 Home), else the last pay date
// and net pay of the latest pay stub. Y-03 extends this screen (latest stub, leave balance,
// pending items). A person not linked to an employee record sees why, never a blank screen.
import { useQuery } from "@tanstack/react-query";
import { RefreshControl, ScrollView } from "react-native";

import { NotFoundError } from "@/api";
import { QueryErrorView } from "@/errors";
import { employeeQueryKey, fetchEmployee } from "@/features/shell/organisations";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { STALE_TIMES, useLastUpdated, userKey } from "@/query";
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

export function EmployeeHomeScreen() {
  const theme = useTheme();
  const t = useT("mobileShell.home.employee");
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const me = useEmployeeHome(orgId);
  const f = useFormat(activeOrg?.time_zone);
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
  } else {
    const next = me.data?.cards?.next_pay?.pay_date ?? null;
    const latest = me.data?.cards?.latest_pay ?? null;
    content = (
      <Card testID="pay-card">
        <Text variant="subheading" accessibilityRole="header">
          {t("nextPayTitle")}
        </Text>
        <Text variant="title" testID="next-pay-date">
          {next ? f.date(next, { style: "long" }) : t("noNextPay")}
        </Text>
        {latest ? (
          <Text tone="muted" testID="latest-pay">
            {t("latestPay", { date: f.date(latest.pay_date, { style: "long" }) })}
          </Text>
        ) : null}
        {latest?.net ? <AmountText value={latest.net} testID="latest-net" /> : null}
      </Card>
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
