// Y-01-T20: the header of every tab (IA §3.2 "Global"): organisation avatar + name (opens the
// organisation switcher), the role switcher for a person with both roles, search, and the
// notifications bell with the unread count.
import { useQuery } from "@tanstack/react-query";
import { useContext } from "react";
import { Pressable, View } from "react-native";
import { SafeAreaInsetsContext } from "react-native-safe-area-context";

import { unwrap } from "@/api";
import { useT } from "@/i18n";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";
import { TOUCH_TARGET } from "@/theme";
import { Icon, IconButton, Text, useTheme } from "@/ui";

import { OrgAvatar } from "./OrgAvatar";
import { OrgStateBanner } from "./OrgStateBanner";
import { useShell } from "./ShellProvider";

export const unreadCountKey = (orgId: string) => orgKey(orgId, "notifications", "unread-count");

/** GET /api/v1/o/{org}/notifications/unread-count (0 while unknown). */
export function useUnreadCount(orgId: string | null): number {
  const api = useApi();
  const query = useQuery({
    queryKey: orgId ? unreadCountKey(orgId) : userKey("notifications", "unread-count"),
    queryFn: async () =>
      (
        await unwrap(
          api.GET("/api/v1/o/{org}/notifications/unread-count", {
            params: { path: { org: orgId as string } },
          }),
        )
      ).unread_count,
    enabled: !!orgId,
    staleTime: STALE_TIMES.live,
  });
  return query.data ?? 0;
}

export interface ShellHeaderProps {
  onOpenOrgSwitcher: () => void;
  onOpenSearch: () => void;
  onOpenNotifications: () => void;
}

export function ShellHeader({
  onOpenOrgSwitcher,
  onOpenSearch,
  onOpenNotifications,
}: ShellHeaderProps) {
  const theme = useTheme();
  const t = useT("mobileShell.header");
  const tBell = useT("notifications");
  const { activeOrg } = useShell();
  const insets = useContext(SafeAreaInsetsContext) ?? { top: 0 };
  const unread = useUnreadCount(activeOrg?.id ?? null);
  const name = activeOrg?.name ?? "";

  return (
    <View
      testID="shell-header"
      style={{
        paddingTop: insets.top,
        paddingHorizontal: theme.space["2"],
        backgroundColor: theme.colors.surface.default,
        borderBottomWidth: 1,
        borderBottomColor: theme.colors.border.default,
      }}
    >
      <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["1"] }}>
        <Pressable
          testID="org-switcher-button"
          accessibilityRole="button"
          accessibilityLabel={t("organisation", { name })}
          accessibilityHint={t("organisationHint")}
          onPress={onOpenOrgSwitcher}
          style={({ pressed }) => ({
            flex: 1,
            minHeight: TOUCH_TARGET,
            flexDirection: "row",
            alignItems: "center",
            gap: theme.space["2"],
            paddingHorizontal: theme.space["2"],
            opacity: pressed ? 0.7 : 1,
          })}
        >
          <OrgAvatar name={name} />
          <Text variant="bodyStrong" numberOfLines={1} style={{ flexShrink: 1 }}>
            {name}
          </Text>
          <Icon name="chevronDown" size={16} color={theme.colors.text.muted} />
        </Pressable>
        <RoleSwitcher />
        <IconButton
          testID="header-search"
          icon="search"
          accessibilityLabel={t("search")}
          onPress={onOpenSearch}
        />
        <View>
          <IconButton
            testID="header-notifications"
            icon="bell"
            accessibilityLabel={tBell("bell", { count: unread })}
            onPress={onOpenNotifications}
          />
          {unread > 0 ? <Badge count={unread} /> : null}
        </View>
      </View>
      {/* Y-02-T45: read-only / grace / demo (nothing in the normal state). */}
      <View style={{ marginHorizontal: -theme.space["2"] }}>
        <OrgStateBanner />
      </View>
    </View>
  );
}

function Badge({ count }: { count: number }) {
  const theme = useTheme();
  return (
    <View
      testID="notifications-badge"
      pointerEvents="none"
      accessible={false}
      importantForAccessibility="no-hide-descendants"
      accessibilityElementsHidden
      style={{
        position: "absolute",
        top: 4,
        right: 2,
        minWidth: 18,
        paddingHorizontal: 4,
        borderRadius: theme.radius.full,
        backgroundColor: theme.colors.text.danger,
        alignItems: "center",
      }}
    >
      <Text variant="caption" tone="inverse" maxFontSizeMultiplier={1.3}>
        {count > 99 ? "99+" : String(count)}
      </Text>
    </View>
  );
}

/**
 * The owner ↔ employee switch, only for a person with both roles in the active organisation.
 * One tap switches (no confirmation: nothing is lost, the other tabs open on their Home).
 */
export function RoleSwitcher() {
  const theme = useTheme();
  const t = useT("mobileShell.roleSwitcher");
  const { experiences, experience, setExperience } = useShell();
  if (experiences.length < 2 || !experience) return null;
  const next = experience === "owner" ? "employee" : "owner";
  return (
    <Pressable
      testID="role-switcher"
      accessibilityRole="button"
      accessibilityLabel={t("label", { current: experience })}
      accessibilityHint={t("hint", { next })}
      onPress={() => setExperience(next)}
      style={({ pressed }) => ({
        minHeight: TOUCH_TARGET,
        flexDirection: "row",
        alignItems: "center",
        gap: theme.space["1"],
        paddingHorizontal: theme.space["3"],
        borderRadius: theme.radius.full,
        backgroundColor: theme.colors.surface.muted,
        opacity: pressed ? 0.7 : 1,
      })}
    >
      <Icon name="swap" size={16} />
      <Text variant="label">{t("current", { current: experience })}</Text>
    </Pressable>
  );
}
