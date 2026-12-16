// Y-03-T14 / T17 / T18: one of your claims (route /claims/:id) — status, number, total, when it was
// submitted / decided, the reimbursement date, every line (receipts and trips with the server's
// amounts), and what you can do: a draft → "Edit" and "Submit" (online, ConfirmSheet); a rejected
// claim → the reason, "Edit and resubmit". Submitted / approved / reimbursed claims are read-only.
import { useQueryClient } from "@tanstack/react-query";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";

import { ApiError } from "@/api";
import { QueryErrorView } from "@/errors";
import { useEmployeeOrg } from "@/features/pay/api";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useApi } from "@/shell/api";
import {
  AmountText,
  Button,
  Card,
  ConfirmSheet,
  ListRow,
  SkeletonList,
  Text,
  useSnackbar,
  useTheme,
} from "@/ui";

import { claimKeys, submitClaim, useClaim, type ClaimLine } from "./api";
import { ClaimStatusChip, useReimbursementText } from "./ExpenseClaimsSection";

function LineRow({ line }: { line: ClaimLine }) {
  const t = useT("mobileEmployee.claims.detail");
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const date = f.date(line.date, { style: "medium" });
  const mileage = line.kind === "mileage";
  const route = line.from_place && line.to_place ? `${line.from_place} → ${line.to_place}` : "";
  const title = mileage
    ? t("trip", { km: Number(line.distance_km ?? 0) })
    : line.merchant || line.account?.name || t("receipt");
  const parts = [date, mileage ? route : line.account?.name, line.description].filter(
    (part): part is string => !!part && part !== title,
  );
  return (
    <ListRow
      testID={`claim-line-${line.id}`}
      title={title}
      subtitle={parts.join(" · ")}
      value={<AmountText value={line.amount} />}
      leadingIcon={mileage ? "clock" : "document"}
      accessibilityValueText={f.money(line.amount)}
    />
  );
}

export function ClaimDetailScreen() {
  const theme = useTheme();
  const t = useT("mobileEmployee.claims.detail");
  const tf = useT("mobileEmployee.claims.form");
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const api = useApi();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const reimbursement = useReimbursementText();
  const claim = useClaim(id);
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (claim.isPending) {
    return (
      <View testID="claim-detail-loading" style={{ padding: theme.space["4"] }}>
        <Card>
          <SkeletonList rows={4} />
        </Card>
      </View>
    );
  }
  if (claim.isError || !claim.data) {
    return (
      <QueryErrorView
        testID="claim-detail-error"
        error={claim.error}
        org={orgId}
        onRetry={() => void claim.refetch()}
        retrying={claim.isFetching}
      />
    );
  }
  const data = claim.data;
  const when = reimbursement(data);
  const draft = data.status === "draft";
  const rejected = data.status === "rejected";

  const submit = async () => {
    if (!orgId) return;
    setConfirming(false);
    setSending(true);
    setError(null);
    try {
      const done = await submitClaim(api, orgId, data.id, false);
      queryClient.setQueryData(claimKeys.claim(orgId, data.id), done);
      void queryClient.invalidateQueries({ queryKey: claimKeys.all(orgId) });
      snackbar.show({ message: tf("submitted") });
    } catch (failure) {
      setError(failure instanceof ApiError && failure.message ? failure.message : tf("saveFailed"));
    } finally {
      setSending(false);
    }
  };

  return (
    <ScrollView
      testID="claim-detail"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Stack.Screen options={{ title: data.number || t("title") }} />
      <Card>
        <View style={{ gap: theme.space["2"] }}>
          <Text variant="subheading" accessibilityRole="header">
            {data.title}
          </Text>
          <ClaimStatusChip row={data} testID="claim-detail-status" />
          <AmountText variant="amountLarge" value={data.total} currency={data.currency} />
          {data.submitted_at ? (
            <Text tone="muted">
              {t("submittedOn", { date: f.date(data.submitted_at, { style: "medium" }) })}
            </Text>
          ) : null}
          {data.decided_by && data.decided_at && data.status !== "rejected" ? (
            <Text tone="muted">
              {t("approvedBy", {
                name: data.decided_by.name,
                date: f.date(data.decided_at, { style: "medium" }),
              })}
            </Text>
          ) : null}
          {when ? (
            <Text variant="bodyStrong" testID="claim-detail-reimbursement">
              {when}
            </Text>
          ) : null}
        </View>
      </Card>
      {rejected ? (
        <Card tone="subtle" testID="claim-detail-rejected">
          <Text variant="bodyStrong" tone="danger">
            {data.decided_by && data.decided_at
              ? t("rejectedBy", {
                  name: data.decided_by.name,
                  date: f.date(data.decided_at, { style: "medium" }),
                })
              : t("rejected")}
          </Text>
          <Text testID="claim-detail-reason">
            {t("reason", { reason: data.rejection_reason || "—" })}
          </Text>
        </Card>
      ) : null}
      <Text variant="subheading" accessibilityRole="header">
        {t("lines")}
      </Text>
      <Card padded={false} testID="claim-detail-lines">
        {data.lines.map((line) => (
          <LineRow key={line.id} line={line} />
        ))}
      </Card>
      {data.notes ? <Text tone="muted">{data.notes}</Text> : null}
      {error ? (
        <Text tone="danger" accessibilityRole="alert" testID="claim-detail-error-text">
          {error}
        </Text>
      ) : null}
      {data.can_edit && (draft || rejected) ? (
        <Button
          label={rejected ? t("editResubmit") : t("edit")}
          variant={rejected ? "primary" : "secondary"}
          onPress={() => router.push(`/claims/new?id=${data.id}`)}
          testID="claim-edit"
        />
      ) : null}
      {draft && data.can_edit ? (
        <Button
          label={tf("submit")}
          onPress={() => setConfirming(true)}
          loading={sending}
          disabledReason={online.disabledReason}
          testID="claim-detail-submit"
        />
      ) : null}
      <ConfirmSheet
        visible={confirming}
        title={tf("confirmTitle")}
        rows={[
          { label: tf("confirmTitleRow"), value: data.title },
          { label: tf("confirmLines"), value: String(data.lines.length) },
          { label: tf("total"), amount: data.total, strong: true },
        ]}
        message={tf("confirmMessage")}
        confirmLabel={tf("submit")}
        onConfirm={online.guard(() => void submit())}
        onCancel={() => setConfirming(false)}
        loading={sending}
        confirmDisabledReason={online.disabledReason}
        testID="claim-detail-confirm"
      />
    </ScrollView>
  );
}
