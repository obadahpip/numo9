// Y-02-T44 / Y-04-T08: "Delete my account" — the in-app account-deletion request the stores require
// (App Store 5.1.1(v), Google Play). It says what happens (support confirms it is you, deletes the
// account and personal information within 30 days; an organisation's records it must keep by law
// stay with it), takes an optional reason, and sends POST /api/v1/support/account-deletion — a
// support ticket + a confirmation email. An open request is shown instead of the form (asking
// again answers the same request). The same flow is on the web at /account/delete (Play listing).
import { useState } from "react";
import { ScrollView, View } from "react-native";

import { useSession } from "@/auth";
import { useRemoteConfig } from "@/config";
import { QueryErrorView } from "@/errors";
import { useFormat } from "@/format";
import { useLocale, useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useActiveOrgId } from "@/state";
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  SkeletonList,
  Text,
  TextField,
  useTheme,
} from "@/ui";

import { useAccountDeletion, useRequestAccountDeletion, type AccountDeletion } from "./api";

export function DeleteAccountScreen() {
  const theme = useTheme();
  const t = useT("mobileSettings.deletion");
  const existing = useAccountDeletion();
  const request = useRequestAccountDeletion();
  const online = useOnlineAction();
  const email = useSession((s) => s.email);
  const org = useActiveOrgId();
  const locale = useLocale();
  const { appVersion } = useRemoteConfig();
  const [reason, setReason] = useState("");
  const [confirming, setConfirming] = useState(false);

  const done = request.data ?? existing.data ?? null;
  return (
    <ScrollView
      testID="delete-account"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      keyboardShouldPersistTaps="handled"
    >
      {existing.isPending ? (
        <Card testID="delete-account-loading">
          <SkeletonList rows={3} />
        </Card>
      ) : existing.isError && !existing.data ? (
        <QueryErrorView
          error={existing.error}
          onRetry={() => void existing.refetch()}
          retrying={existing.isFetching}
        />
      ) : done ? (
        <Requested request={done} fresh={request.isSuccess} />
      ) : (
        <>
          <Card>
            <View style={{ gap: theme.space["2"] }}>
              <Text variant="subheading" accessibilityRole="header">
                {t("title")}
              </Text>
              <Text>{t("intro", { email: email ?? "" })}</Text>
              <Text>{t("what")}</Text>
              <Text>{t("kept")}</Text>
              <Text tone="muted">{t("notNow")}</Text>
            </View>
          </Card>
          <TextField
            testID="delete-account-reason"
            label={t("reason")}
            optional
            multiline
            value={reason}
            onChangeText={setReason}
            maxLength={2000}
          />
          {request.isError ? (
            <QueryErrorView compact error={request.error} testID="delete-account-error" />
          ) : null}
          <Button
            testID="delete-account-request"
            label={t("request")}
            variant="destructive"
            disabledReason={online.disabledReason}
            onPress={online.guard(() => setConfirming(true))}
          />
          <ConfirmSheet
            testID="delete-account-confirm"
            visible={confirming}
            title={t("confirmTitle")}
            message={t("confirmBody")}
            rows={[]}
            confirmLabel={t("confirm")}
            destructive
            loading={request.isPending}
            confirmDisabledReason={online.disabledReason}
            onCancel={() => setConfirming(false)}
            onConfirm={online.guard(() =>
              request.mutate(
                { reason, org, appVersion: appVersion ?? "", locale },
                { onSettled: () => setConfirming(false) },
              ),
            )}
          />
        </>
      )}
    </ScrollView>
  );
}

function Requested({ request, fresh }: { request: AccountDeletion; fresh: boolean }) {
  const t = useT("mobileSettings.deletion");
  const f = useFormat();
  return (
    <View testID="delete-account-requested" accessibilityLiveRegion="polite">
      <EmptyState
        icon="success"
        title={
          fresh
            ? t("sentTitle", { number: request.number })
            : t("openTitle", { number: request.number })
        }
        body={t("sentBody", { email: request.email, date: f.date(request.reported_at) })}
      />
    </View>
  );
}
