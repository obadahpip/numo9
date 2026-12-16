// Y-03-T13: one leave request (route /leave/:id) — type, dates (half days), working days, the
// statutory holidays left out, note, attachments, who decides, the decision and its reason — and
// "Cancel request" for a pending one: the request shows as cancelled at once with an Undo
// snackbar for 5 s; only when the snackbar goes away is the cancel sent to the server.
import { useQueryClient } from "@tanstack/react-query";
import { Stack, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";

import { ApiError } from "@/api";
import { QueryErrorView } from "@/errors";
import { useEmployeeOrg } from "@/features/pay/api";
import { useFormat } from "@/format";
import { useLocale, useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useApi } from "@/shell/api";
import { Button, Card, SkeletonList, Text, useSnackbar, useTheme } from "@/ui";

import { cancelLeaveRequest, days, leaveKeys, useLeaveRequest } from "./leaveApi";
import { LeaveStatusChip, useLeaveDates } from "./LeaveSection";

export function LeaveRequestDetailScreen() {
  const theme = useTheme();
  const ts = useT("selfService.leave");
  const te = useT("mobileEmployee.leave");
  const tl = useT("leave");
  const locale = useLocale();
  const { id } = useLocalSearchParams<{ id: string }>();
  const api = useApi();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const dates = useLeaveDates();
  const request = useLeaveRequest(id);
  /** Cancelled on screen, waiting for the Undo window to close. */
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (request.isPending) {
    return (
      <View testID="leave-detail-loading" style={{ padding: theme.space["4"] }}>
        <Card>
          <SkeletonList rows={4} />
        </Card>
      </View>
    );
  }
  if (request.isError || !request.data) {
    return (
      <QueryErrorView
        testID="leave-detail-error"
        error={request.error}
        org={orgId}
        onRetry={() => void request.refetch()}
        retrying={request.isFetching}
      />
    );
  }
  const row = request.data;
  const status = cancelling ? "cancelled" : row.status;
  const canCancel =
    !cancelling &&
    (row.status === "submitted" || row.status === "draft") &&
    row.allowed_actions.includes("cancelled");

  const cancel = () => {
    if (!orgId || !id) return;
    setError(null);
    setCancelling(true);
    snackbar.show({
      message: te("cancelledSnack", { dates: dates(row) }),
      onUndo: () => setCancelling(false),
      onTimeout: () => {
        cancelLeaveRequest(api, orgId, id)
          .then(() => queryClient.invalidateQueries({ queryKey: leaveKeys.all(orgId) }))
          .catch((failure: unknown) => {
            setCancelling(false);
            const message =
              failure instanceof ApiError && failure.message ? failure.message : te("cancelFailed");
            setError(message);
            snackbar.show({ message });
          });
      },
    });
  };

  const half = [
    row.starts_afternoon ? tl("request.afternoon") : null,
    row.ends_morning ? tl("request.morning") : null,
  ].filter(Boolean);

  return (
    <ScrollView
      testID="leave-detail"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Stack.Screen options={{ title: row.policy.name }} />
      <Card testID="leave-detail-summary">
        <View style={{ flexDirection: "row", justifyContent: "space-between", flexWrap: "wrap" }}>
          <Text variant="title" accessibilityRole="header">
            {row.policy.name}
          </Text>
          <LeaveStatusChip status={status} testID="leave-detail-status" />
        </View>
        <Text testID="leave-detail-dates">{dates(row)}</Text>
        {half.map((text) => (
          <Text key={text as string} variant="caption" tone="muted">
            {text}
          </Text>
        ))}
        <Text variant="bodyStrong" testID="leave-detail-days">
          {te("days", { days: days(row.days) })}
        </Text>
        {row.note ? <Text tone="muted">{row.note}</Text> : null}
      </Card>
      {row.holidays && row.holidays.length > 0 ? (
        <Card testID="leave-detail-holidays">
          <Text variant="subheading" accessibilityRole="header">
            {te("holidaysTitle")}
          </Text>
          {row.holidays.map((h) => (
            <Text key={h.date}>
              {tl("inbox.holidayFlag", {
                name: locale === "fr-CA" && h.name_fr ? h.name_fr : h.name,
                date: f.date(h.date, { style: "medium" }),
              })}
            </Text>
          ))}
        </Card>
      ) : null}
      {row.attachments && row.attachments.length > 0 ? (
        <Card testID="leave-detail-attachments">
          <Text variant="subheading" accessibilityRole="header">
            {te("attachmentsTitle")}
          </Text>
          {row.attachments.map((a) => (
            <Text key={a.id}>{a.name}</Text>
          ))}
        </Card>
      ) : null}
      <Card testID="leave-detail-decision">
        {row.submitted_at ? (
          <Text variant="caption" tone="muted">
            {te("submittedOn", { date: f.date(row.submitted_at, { style: "long" }) })}
          </Text>
        ) : null}
        {row.status === "submitted" && row.approver ? (
          <Text>{te("waitingFor", { name: row.approver })}</Text>
        ) : null}
        {row.decided_at && row.decided_by ? (
          <Text>
            {te("decidedBy", {
              status: row.status,
              name: row.decided_by,
              date: f.date(row.decided_at, { style: "long" }),
            })}
          </Text>
        ) : null}
        {row.decision_reason ? (
          <Text testID="leave-detail-reason">{ts("reason", { reason: row.decision_reason })}</Text>
        ) : null}
      </Card>
      {canCancel ? (
        <Button
          label={ts("cancel")}
          variant="destructive"
          onPress={online.guard(cancel)}
          disabledReason={online.disabledReason}
          testID="leave-cancel"
        />
      ) : null}
      {error ? (
        <Text tone="danger" accessibilityRole="alert" testID="leave-cancel-error">
          {error}
        </Text>
      ) : null}
    </ScrollView>
  );
}
