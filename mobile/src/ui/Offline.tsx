/**
 * Offline states (Y-01-T08, ADR-006 — the app needs a connection):
 * - OfflineBanner: a slim notice over cached content ("You're offline. 2 items waiting to send.
 *   Updated 10:42"), announced politely, never blocking.
 * - OfflineScreen: the full-screen "You're offline" state with the number of items waiting to
 *   send (the write queue) and Retry.
 */
import { View } from "react-native";

import { useT } from "@/i18n";
import { Text, useTheme } from "@/theme";

import { Button } from "./Button";
import { Icon } from "./icons/Icon";

export interface OfflineBannerProps {
  /** Items in the write queue. */
  queueCount: number;
  /** Already-formatted time of the cached data ("10:42"), shown as "Updated 10:42". */
  updatedAt?: string;
  onRetry?: () => void;
  testID?: string;
}

export function OfflineBanner({ queueCount, updatedAt, onRetry, testID }: OfflineBannerProps) {
  const theme = useTheme();
  const t = useT("mobileUi.offline");
  const message = t("banner", { count: queueCount });
  const updated = updatedAt ? t("updated", { time: updatedAt }) : null;
  return (
    <View
      testID={testID}
      accessibilityLiveRegion="polite"
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: theme.space["2"],
        paddingHorizontal: theme.space["4"],
        paddingVertical: theme.space["2"],
        backgroundColor: theme.colors.surface.inverse,
        minHeight: 44,
      }}
    >
      <Icon name="offline" color={theme.colors.text.inverse} />
      <View
        style={{ flex: 1 }}
        accessible
        accessibilityRole="text"
        accessibilityLabel={[message, updated].filter(Boolean).join(" ")}
      >
        <Text variant="label" tone="inverse">
          {message}
        </Text>
        {updated ? (
          <Text variant="caption" style={{ color: theme.colors.text.inverseMuted }}>
            {updated}
          </Text>
        ) : null}
      </View>
      {onRetry ? (
        <Button label={t("retry")} variant="primary" fullWidth={false} onPress={onRetry} />
      ) : null}
    </View>
  );
}

export interface OfflineScreenProps {
  queueCount: number;
  onRetry: () => void;
  /** Retry in progress (checking the connection). */
  retrying?: boolean;
  testID?: string;
}

export function OfflineScreen({
  queueCount,
  onRetry,
  retrying = false,
  testID,
}: OfflineScreenProps) {
  const theme = useTheme();
  const t = useT("mobileUi.offline");
  return (
    <View
      testID={testID}
      style={{
        flex: 1,
        alignItems: "center",
        justifyContent: "center",
        gap: theme.space["4"],
        padding: theme.space["6"],
        backgroundColor: theme.colors.surface.default,
      }}
    >
      <View
        style={{
          padding: theme.space["5"],
          borderRadius: theme.radius.full,
          backgroundColor: theme.colors.surface.muted,
        }}
      >
        <Icon name="offline" size={40} color={theme.colors.text.default} />
      </View>
      <Text variant="title" align="center">
        {t("title")}
      </Text>
      <Text tone="muted" align="center">
        {t("body")}
      </Text>
      <Text
        variant="bodyStrong"
        align="center"
        accessibilityLiveRegion="polite"
        testID={testID ? `${testID}-queue` : undefined}
      >
        {t("queue", { count: queueCount })}
      </Text>
      <Button
        label={retrying ? t("retrying") : t("retry")}
        icon="refresh"
        loading={retrying}
        onPress={onRetry}
      />
    </View>
  );
}
