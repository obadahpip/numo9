// Y-03-T10: leave balances (route /leave/balances) — per leave type (vacation, sick, personal…):
// balance, pending approval, available, the vacation pay held; how the leave builds up (the M-03
// accrual method and entitlement: % of earnings, hours worked, yearly grant, weeks by years of
// service and the next step); statutory holidays and leave without a balance explained; a year
// selector (a past year shows the balance on December 31).
import { Stack } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useEmployeeOrg } from "@/features/pay/api";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { AmountText, Card, SegmentedFilter, SkeletonList, Text, useTheme } from "@/ui";

import { days, useLeave, type LeaveBalance, type LeavePolicy } from "./leaveApi";

function Line({ label, value, testID }: { label: string; value: string; testID?: string }) {
  const theme = useTheme();
  return (
    <View
      testID={testID}
      style={{
        flexDirection: "row",
        justifyContent: "space-between",
        flexWrap: "wrap",
        paddingVertical: theme.space["1"],
      }}
    >
      <Text tone="muted">{label}</Text>
      <Text variant="bodyStrong">{value}</Text>
    </View>
  );
}

/** "You earn 4 % of your pay each pay period…" — from the policy and the entitlement. */
export function useAccrualText() {
  const te = useT("mobileEmployee.balances");
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  return (balance: LeaveBalance, policy: LeavePolicy | undefined): string[] => {
    const lines: string[] = [];
    const got = balance.entitlement;
    const method = policy?.accrual_method ?? "none";
    lines.push(
      te("accrual", {
        method,
        pct: got?.pct ?? policy?.accrual_rate ?? "",
        rate: got?.per_hour ?? policy?.accrual_rate ?? "",
        days: days(got?.annual_days ?? policy?.annual_days),
      }),
    );
    if (got?.weeks) {
      lines.push(te("entitlement", { weeks: days(got.weeks), years: got.years_of_service ?? 0 }));
    }
    if (got?.next_step?.weeks) {
      lines.push(
        te("nextStep", {
          date: f.date(got.next_step.on, { style: "long" }),
          weeks: days(got.next_step.weeks),
        }),
      );
    }
    return lines;
  };
}

export function LeaveBalancesScreen() {
  const theme = useTheme();
  const ts = useT("selfService.leave");
  const te = useT("mobileEmployee.balances");
  const tl = useT("leave");
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const [year, setYear] = useState<number | null>(null);
  const leave = useLeave(year);
  const accrual = useAccrualText();
  const current = useLeave(null);
  const years = current.data?.years ?? leave.data?.years ?? [];

  let body;
  if (leave.isPending) {
    body = (
      <Card testID="balances-loading">
        <SkeletonList rows={4} />
      </Card>
    );
  } else if (leave.isError && !leave.data) {
    body = (
      <QueryErrorView
        error={leave.error}
        onRetry={() => void leave.refetch()}
        retrying={leave.isFetching}
      />
    );
  } else if (leave.data) {
    const data = leave.data;
    const policies = new Map(data.policies.map((p) => [p.id, p]));
    const noBalance = data.policies.filter((p) => !p.has_balance);
    body = (
      <>
        <Text variant="caption" tone="muted" testID="balances-as-of">
          {te("asOf", { date: f.date(data.as_of, { style: "long" }) })}
        </Text>
        {data.balances.length === 0 ? <Text tone="muted">{ts("noPolicy")}</Text> : null}
        {data.balances.map((balance) => {
          const policy = policies.get(balance.policy.id);
          return (
            <Card key={balance.policy.id} testID={`balance-${balance.policy.id}`}>
              <Text variant="subheading" accessibilityRole="header">
                {balance.policy.name}
              </Text>
              <Text variant="caption" tone="muted">
                {tl("type", { type: balance.policy.leave_type })}
              </Text>
              <Line
                label={te("balance")}
                value={te("days", { days: days(balance.days) })}
                testID={`balance-${balance.policy.id}-days`}
              />
              <Line
                label={te("pending")}
                value={te("days", { days: days(balance.pending) })}
                testID={`balance-${balance.policy.id}-pending`}
              />
              <Line
                label={te("available")}
                value={te("days", { days: days(balance.available) })}
                testID={`balance-${balance.policy.id}-available`}
              />
              {balance.amount ? (
                <View
                  style={{
                    flexDirection: "row",
                    justifyContent: "space-between",
                    paddingVertical: theme.space["1"],
                  }}
                >
                  <Text tone="muted">{te("vacationPay")}</Text>
                  <AmountText
                    value={balance.amount}
                    testID={`balance-${balance.policy.id}-amount`}
                  />
                </View>
              ) : null}
              <View style={{ marginTop: theme.space["2"], gap: theme.space["1"] }}>
                {accrual(balance, policy).map((line) => (
                  <Text
                    key={line}
                    variant="caption"
                    testID={`balance-${balance.policy.id}-accrual`}
                  >
                    {line}
                  </Text>
                ))}
              </View>
            </Card>
          );
        })}
        {noBalance.map((policy) => (
          <Card key={policy.id} tone="subtle" testID={`no-balance-${policy.id}`}>
            <Text variant="bodyStrong">{policy.name}</Text>
            <Text variant="caption">
              {policy.leave_type === "statutory" ? te("statutoryInfo") : te("noBalance")}
            </Text>
          </Card>
        ))}
        {!noBalance.some((p) => p.leave_type === "statutory") ? (
          <Card tone="subtle" testID="statutory-info">
            <Text variant="bodyStrong">{tl("type", { type: "statutory" })}</Text>
            <Text variant="caption">{te("statutoryInfo")}</Text>
          </Card>
        ) : null}
      </>
    );
  }

  return (
    <ScrollView
      testID="leave-balances"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Stack.Screen options={{ title: ts("balances") }} />
      {years.length > 1 ? (
        <SegmentedFilter<string>
          accessibilityLabel={te("year")}
          value={String(year ?? years[0])}
          onChange={(value) => setYear(Number(value) === years[0] ? null : Number(value))}
          options={years.map((y) => ({ value: String(y), label: String(y) }))}
          testID="balances-year"
        />
      ) : null}
      {body}
    </ScrollView>
  );
}
