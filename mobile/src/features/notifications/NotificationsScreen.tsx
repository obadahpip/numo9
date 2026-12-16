// Y-02-T42: the notifications centre (header bell) — the organisation's in-app notifications
// (A-07), newest first, unread ones with a dot; tap → marked read and opened (an app record via
// the link router — each push type's link opens the same screen; other pages in the in-app
// browser); "Mark all as read"; "Show older"; the preferences per type (push on / off) behind the
// settings button. Loading skeleton, empty, error + retry; offline → ConnectivityGate.
import { useNavigation, useRouter } from "expo-router";
import { useLayoutEffect } from "react";
import { Pressable, ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useUnreadCount } from "@/features/shell/ShellHeader";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { TOUCH_TARGET } from "@/theme";
import { Button, Card, EmptyState, Icon, IconButton, SkeletonList, Text, useTheme } from "@/ui";

import { useMarkAllRead, useMarkRead, useNotifications, type AppNotification } from "./api";
import { openLink } from "./open";

export function NotificationsScreen() {
  const theme = useTheme();
  const t = useT("notifications");
  const tm = useT("mobileSettings.notifications");
  const router = useRouter();
  const navigation = useNavigation();
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const list = useNotifications(org);
  const markRead = useMarkRead(org);
  const markAll = useMarkAllRead(org);
  const online = useOnlineAction();

  // The settings button in the stack header.
  useLayoutEffect(() => {
    navigation.setOptions({
      headerRight: () => (
        <IconButton
          testID="notifications-settings"
          icon="more"
          accessibilityLabel={t("settings")}
          onPress={() => router.push("/settings/notifications")}
        />
      ),
    });
  }, [navigation, router, t]);

  const items = list.data?.pages.flatMap((page) => page.results) ?? [];
  // The bell's count (kept in step by mark read / mark all read), else the list's.
  const bell = useUnreadCount(org);
  const unread = list.data ? bell : 0;

  const open = (item: AppNotification) => {
    if (!item.read) markRead.mutate(item.id);
    openLink(item.link, router);
  };

  return (
    <ScrollView
      testID="notifications"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["3"] }}
    >
      {list.isPending ? (
        <Card testID="notifications-loading">
          <SkeletonList rows={5} />
        </Card>
      ) : list.isError && !list.data ? (
        <QueryErrorView
          error={list.error}
          onRetry={() => void list.refetch()}
          retrying={list.isFetching}
        />
      ) : items.length === 0 ? (
        <EmptyState testID="notifications-empty" icon="bell" title={t("title")} body={t("empty")} />
      ) : (
        <>
          <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["2"] }}>
            <Text tone="muted" style={{ flex: 1 }} testID="notifications-unread">
              {tm("unread", { count: unread })}
            </Text>
            {unread > 0 ? (
              <Button
                testID="notifications-mark-all"
                label={t("markAll")}
                variant="ghost"
                loading={markAll.isPending}
                disabledReason={online.disabledReason}
                onPress={online.guard(() => markAll.mutate())}
              />
            ) : null}
          </View>
          <Card padded={false}>
            {items.map((item, index) => (
              <NotificationRow
                key={item.id}
                item={item}
                first={index === 0}
                timeZone={activeOrg?.time_zone}
                onOpen={() => open(item)}
              />
            ))}
          </Card>
          {list.hasNextPage ? (
            <Button
              testID="notifications-more"
              label={t("more")}
              variant="secondary"
              loading={list.isFetchingNextPage}
              onPress={() => void list.fetchNextPage()}
            />
          ) : null}
        </>
      )}
    </ScrollView>
  );
}

function NotificationRow({
  item,
  first,
  timeZone,
  onOpen,
}: {
  item: AppNotification;
  first: boolean;
  timeZone?: string;
  onOpen: () => void;
}) {
  const theme = useTheme();
  const t = useT("notifications");
  const tm = useT("mobileSettings.notifications");
  const f = useFormat(timeZone);
  const meta = t("meta", { category: item.category_label, time: f.relative(item.created_at) });
  const label = [item.read ? null : tm("unreadLabel"), item.title, item.body, meta]
    .filter(Boolean)
    .join(". ");
  return (
    <Pressable
      testID={`notification-${item.id}`}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={item.link ? tm("openHint") : tm("readHint")}
      onPress={onOpen}
      style={({ pressed }) => ({
        minHeight: TOUCH_TARGET,
        flexDirection: "row",
        gap: theme.space["3"],
        padding: theme.space["4"],
        borderTopWidth: first ? 0 : 1,
        borderTopColor: theme.colors.border.default,
        backgroundColor: item.read ? undefined : theme.colors.surface.accentSubtle,
        opacity: pressed ? 0.7 : 1,
      })}
    >
      <View style={{ width: 10, paddingTop: 6 }}>
        {item.read ? null : (
          <View
            testID={`notification-unread-${item.id}`}
            style={{
              width: 10,
              height: 10,
              borderRadius: 5,
              backgroundColor: theme.colors.text.danger,
            }}
          />
        )}
      </View>
      <View style={{ flex: 1, gap: theme.space["1"] }}>
        <Text variant={item.read ? "body" : "bodyStrong"}>{item.title}</Text>
        {item.body ? <Text tone="muted">{item.body}</Text> : null}
        <Text variant="caption" tone="subtle">
          {meta}
        </Text>
      </View>
      {item.link ? <Icon name="chevronRight" size={18} color={theme.colors.text.muted} /> : null}
    </Pressable>
  );
}
