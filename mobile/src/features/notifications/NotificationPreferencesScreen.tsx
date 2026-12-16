// Y-02-T42: notification preferences (Settings ▸ Notifications; the bell's settings button) —
// per type of this organisation (system, security, jobs, documents, approvals, reminders, billing)
// push to this phone on / off: PATCH /api/v1/o/{org}/notifications/preferences {category, push}.
// Security can't be turned off (locked by the server). Plus amounts on the lock screen (the
// person's, all organisations). In-app and email choices stay on the web's settings page.
import { ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { LockScreenAmounts } from "@/features/settings/LockScreenAmounts";
import { useShell } from "@/features/shell/ShellProvider";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { Card, SkeletonList, Switch, Text, useSnackbar, useTheme } from "@/ui";

import { useNotificationPreferences, useSetPushPreference } from "./api";

export function NotificationPreferencesScreen() {
  const theme = useTheme();
  const t = useT("notifications.prefs");
  const tm = useT("mobileSettings.notifications");
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const prefs = useNotificationPreferences(org);
  const setPush = useSetPushPreference(org);
  const online = useOnlineAction();
  const snackbar = useSnackbar();

  return (
    <ScrollView
      testID="notification-preferences"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Text tone="muted">{tm("prefsIntro", { organisation: activeOrg?.name ?? "" })}</Text>
      {prefs.isPending ? (
        <Card testID="notification-preferences-loading">
          <SkeletonList rows={6} />
        </Card>
      ) : prefs.isError && !prefs.data ? (
        <QueryErrorView
          error={prefs.error}
          onRetry={() => void prefs.refetch()}
          retrying={prefs.isFetching}
        />
      ) : (
        <Card>
          <View style={{ gap: theme.space["3"] }}>
            <Text variant="subheading" accessibilityRole="header">
              {tm("pushTitle")}
            </Text>
            {(prefs.data ?? []).map((row) => (
              <Switch
                key={row.category}
                testID={`push-pref-${row.category}`}
                label={row.category_label}
                value={row.push}
                description={row.locked ? t("locked") : undefined}
                disabledReason={row.locked ? t("locked") : online.disabledReason}
                onValueChange={(push) =>
                  setPush.mutate(
                    { category: row.category, push },
                    {
                      onSuccess: () =>
                        snackbar.show({ message: t("saved", { category: row.category_label }) }),
                      onError: () =>
                        snackbar.show({
                          message: t("saveFailed", { category: row.category_label }),
                        }),
                    },
                  )
                }
              />
            ))}
          </View>
        </Card>
      )}
      <Card>
        <LockScreenAmounts />
      </Card>
      <Text variant="caption" tone="muted">
        {tm("webChoices")}
      </Text>
    </ScrollView>
  );
}
