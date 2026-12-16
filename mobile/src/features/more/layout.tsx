// Y-02-T35…T41: small layout pieces shared by the More screens (tax payments, subscription, loans,
// inventory): a pull-to-refresh scroll with the "Updated 10:42" stamp, a section heading, a
// label/value line, and the spoken form of an amount (follows Privacy mode like AmountText).
import type { ReactNode } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { usePrivacyMode } from "@/privacy";
import { Text, useTheme } from "@/ui";

export function MoreScroll({
  testID,
  children,
  refreshing = false,
  onRefresh,
  updatedLabel,
}: {
  testID: string;
  children: ReactNode;
  refreshing?: boolean;
  onRefresh?: () => void;
  updatedLabel?: string | null;
}) {
  const theme = useTheme();
  const tWeb = useT("mobileShell.home");
  return (
    <ScrollView
      testID={testID}
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      refreshControl={
        onRefresh ? (
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            accessibilityLabel={tWeb("refresh")}
          />
        ) : undefined
      }
    >
      {updatedLabel ? (
        <Text variant="caption" tone="muted" testID={`${testID}-updated`}>
          {updatedLabel}
        </Text>
      ) : null}
      {children}
    </ScrollView>
  );
}

export function SectionTitle({ children, testID }: { children: string; testID?: string }) {
  return (
    <Text variant="subheading" accessibilityRole="header" testID={testID}>
      {children}
    </Text>
  );
}

/** "Label ........ value" on one line (wraps under at large text sizes). */
export function FieldLine({
  label,
  children,
  testID,
}: {
  label: string;
  children: ReactNode;
  testID?: string;
}) {
  const theme = useTheme();
  return (
    <View
      testID={testID}
      style={{
        flexDirection: "row",
        flexWrap: "wrap",
        justifyContent: "space-between",
        alignItems: "baseline",
        gap: theme.space["2"],
        paddingVertical: theme.space["1"],
      }}
    >
      <Text tone="muted">{label}</Text>
      {typeof children === "string" ? <Text variant="bodyStrong">{children}</Text> : children}
    </View>
  );
}

/** What a screen reader says for an amount (hidden in Privacy mode). */
export function useSpokenAmount() {
  const f = useFormat();
  const { privacyMode } = usePrivacyMode();
  const tAmount = useT("mobileUi.amount");
  return (value: string, currency?: string) =>
    privacyMode ? tAmount("hidden") : f.spokenMoney(value, { currency });
}
