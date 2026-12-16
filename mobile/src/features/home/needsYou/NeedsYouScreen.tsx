// Y-02-T07: the full Needs-you list (route /needs-you) — grouped by kind in the server's priority
// order (tax due, bills, expense claims, revised invoices, captures to review), pull to refresh,
// "You're all caught up" when empty. Swipe right on a bill / expense claim → a confirm sheet
// summarising it whose button opens the record to approve it there: this screen NEVER approves.
// Swipe left → snoozed for one day on this phone (Undo in the snackbar).
import { useRouter } from "expo-router";
import { useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import {
  Card,
  ConfirmSheet,
  EmptyState,
  SkeletonList,
  StatusChip,
  Text,
  useSnackbar,
  useTheme,
  type ConfirmSummaryRow,
} from "@/ui";

import {
  groupNeedsYou,
  itemRoute,
  useNeedsYou,
  useSnooze,
  useVisibleNeedsYou,
  type NeedsYouItem,
} from "./needsYouData";
import { NeedsYouRow } from "./NeedsYouRow";

export function NeedsYouScreen() {
  const theme = useTheme();
  const t = useT("mobileHome.needsYou");
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const f = useFormat(activeOrg?.time_zone);
  const router = useRouter();
  const snackbar = useSnackbar();
  const list = useNeedsYou(orgId);
  const visible = useVisibleNeedsYou(orgId, list.data?.results);
  const { snooze, undo } = useSnooze(orgId);
  const [confirming, setConfirming] = useState<NeedsYouItem | null>(null);

  const onSnooze = (item: NeedsYouItem) => {
    snooze(item);
    snackbar.show({ message: t("snoozed", { title: item.title }), onUndo: () => undo(item) });
  };

  const failing = Object.entries(list.data?.sources ?? {})
    .filter(([, state]) => state === "error")
    .map(([type]) => type);

  const rows: ConfirmSummaryRow[] = confirming
    ? [
        { label: t("confirm.what"), value: t(`type.${confirming.type}`) },
        { label: t("confirm.from"), value: confirming.title },
        ...(confirming.amount != null
          ? [
              {
                label: t("confirm.amount"),
                amount: confirming.amount,
                currency: confirming.currency,
                strong: true,
              },
            ]
          : []),
        ...(confirming.due_date
          ? [{ label: t("confirm.due"), value: f.date(confirming.due_date) }]
          : []),
      ]
    : [];

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <ScrollView
        testID="needs-you-screen"
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
        refreshControl={
          <RefreshControl
            refreshing={list.isRefetching}
            onRefresh={() => void list.refetch()}
            accessibilityLabel={t("refresh")}
          />
        }
      >
        {list.isPending ? (
          <Card testID="needs-you-loading">
            <SkeletonList rows={5} />
          </Card>
        ) : list.isError && !list.data ? (
          <QueryErrorView
            error={list.error}
            org={orgId}
            onRetry={() => void list.refetch()}
            retrying={list.isFetching}
          />
        ) : visible.length === 0 ? (
          <EmptyState
            testID="needs-you-empty"
            icon="success"
            title={t("caughtUp")}
            body={t("caughtUpBody")}
          />
        ) : (
          groupNeedsYou(visible).map((group) => (
            <View key={group.type} style={{ gap: theme.space["2"] }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["2"] }}>
                <Text
                  variant="subheading"
                  accessibilityRole="header"
                  testID={`needs-you-group-${group.type}`}
                >
                  {t(`group.${group.type}`)}
                </Text>
                <StatusChip tone="neutral" label={String(group.items.length)} />
              </View>
              <Card padded={false} style={{ overflow: "hidden" }}>
                {group.items.map((item) => (
                  <NeedsYouRow
                    key={`${item.type}:${item.id}`}
                    item={item}
                    onApprove={setConfirming}
                    onSnooze={onSnooze}
                  />
                ))}
              </Card>
            </View>
          ))
        )}
        {failing.length > 0 ? (
          <Text tone="muted" testID="needs-you-partial">
            {t("partial", { count: failing.length })}
          </Text>
        ) : null}
      </ScrollView>
      <ConfirmSheet
        testID="needs-you-confirm"
        visible={confirming !== null}
        title={confirming ? t(`confirm.title.${confirming.type}`) : ""}
        rows={rows}
        message={t("confirm.message")}
        confirmLabel={t("confirm.review")}
        onCancel={() => setConfirming(null)}
        onConfirm={() => {
          const item = confirming;
          setConfirming(null);
          if (item) router.push(itemRoute(item));
        }}
      />
    </View>
  );
}
