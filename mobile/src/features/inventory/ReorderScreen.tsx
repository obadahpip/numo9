// Y-02-T41: Low-stock & reorder suggestions [v2.1] — the H-07 suggestions grouped by preferred
// supplier: on hand, reorder point, the EOQ (H-11) and the quantity Numo9 suggests, with its
// estimated amount (all server figures). Pick lines (those to order are picked) and "Create PO
// draft" → ConfirmSheet → POST /inventory/reorder/purchase-orders creates one draft PO per
// supplier on the server (online only, nothing sent to the supplier) → a confirmation listing
// the drafts with a link to each on the web, where they are reviewed and sent.
import { useMemo, useState } from "react";
import { View } from "react-native";

import { useEntitlement, useReportGated, useWriteGuard } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useT } from "@/i18n";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  GatedCard,
  SkeletonList,
  StatusChip,
  Switch,
  Text,
  useTheme,
} from "@/ui";

import { FieldLine, MoreScroll, SectionTitle } from "../more/layout";
import { openWeb } from "../more/web";
import {
  suggestionsKey,
  useCreateDrafts,
  useSuggestions,
  type DraftOrder,
  type Suggestion,
} from "./api";

/** Picked by default: a line the server suggests ordering (quantity above zero, not covered). */
export const toOrder = (s: Suggestion) => Number(s.qty) > 0 && !s.covered;

export function ReorderScreen() {
  const theme = useTheme();
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const t = useT("mobileMore.reorder");
  const tInv = useT("mobileMore.inventory");
  const entitlement = useEntitlement("inventory.items.read");
  const poWrite = useEntitlement("accounting.purchase_orders.write");
  const gated = entitlement.state === "gated";
  const suggestions = useSuggestions(org, !gated);
  const updated = useLastUpdated(org ? suggestionsKey(org) : null);
  const create = useCreateDrafts(org);
  const reportGated = useReportGated();
  // Y-02-T45: online + not read-only + Purchase orders in the package.
  const online = useWriteGuard("accounting.purchase_orders.write");
  const [unpicked, setUnpicked] = useState<Set<string>>(new Set());
  const [confirming, setConfirming] = useState(false);
  const [created, setCreated] = useState<DraftOrder[] | null>(null);

  const rows = useMemo(
    () => (suggestions.data?.groups ?? []).flatMap((g) => g.rows),
    [suggestions.data],
  );
  const picked = rows.filter((row) => toOrder(row) && !unpicked.has(row.rule));

  if (gated) {
    return (
      <MoreScroll testID="reorder">
        <GatedCard
          testID="reorder-gated"
          product={entitlement.productName ?? "Inventory"}
          feature={tInv("reorderFeature")}
        />
      </MoreScroll>
    );
  }

  if (created) {
    return (
      <MoreScroll testID="reorder">
        <Card testID="reorder-created">
          <View style={{ gap: theme.space["3"] }}>
            <Text variant="subheading" accessibilityRole="header" accessibilityLiveRegion="polite">
              {t("createdTitle", { count: created.length })}
            </Text>
            <Text>{t("createdBody", { count: created.length })}</Text>
            {created.map((order) => {
              const supplier = order.supplier?.name ?? t("noSupplier");
              return (
                <View key={order.id} style={{ gap: theme.space["1"] }}>
                  <FieldLine label={t("draftRow", { supplier, lines: order.lines })}>
                    <AmountText value={order.total} variant="bodyStrong" />
                  </FieldLine>
                  <Button
                    testID={`reorder-open-${order.id}`}
                    variant="secondary"
                    icon="external"
                    label={t("openDraft", { supplier })}
                    onPress={() => openWeb(order.url)}
                  />
                </View>
              );
            })}
            <Button
              testID="reorder-done"
              label={t("done")}
              onPress={() => {
                setCreated(null);
                setUnpicked(new Set());
              }}
            />
          </View>
        </Card>
      </MoreScroll>
    );
  }

  const data = suggestions.data;
  const canCreate = poWrite.state !== "gated";
  return (
    <MoreScroll
      testID="reorder"
      refreshing={suggestions.isRefetching}
      onRefresh={() => void suggestions.refetch()}
      updatedLabel={updated.label}
    >
      <Text tone="muted">{t("intro")}</Text>
      {suggestions.isPending ? (
        <Card testID="reorder-loading">
          <SkeletonList rows={4} />
        </Card>
      ) : suggestions.isError && !data ? (
        <QueryErrorView
          error={suggestions.error}
          org={org}
          onRetry={() => void suggestions.refetch()}
          retrying={suggestions.isFetching}
        />
      ) : data && rows.length === 0 ? (
        <EmptyState
          testID="reorder-empty"
          icon="success"
          title={t("emptyTitle")}
          body={t("empty")}
        />
      ) : data ? (
        <>
          {data.groups.map((group) => (
            <View key={group.supplier?.id ?? "none"} style={{ gap: theme.space["2"] }}>
              <SectionTitle>{group.supplier?.name ?? t("noSupplier")}</SectionTitle>
              {group.rows.map((row) => (
                <SuggestionCard
                  key={row.rule}
                  row={row}
                  picked={toOrder(row) && !unpicked.has(row.rule)}
                  onToggle={(on) =>
                    setUnpicked((current) => {
                      const next = new Set(current);
                      if (on) next.delete(row.rule);
                      else next.add(row.rule);
                      return next;
                    })
                  }
                />
              ))}
            </View>
          ))}
          <Text testID="reorder-selected">{t("selectedCount", { count: picked.length })}</Text>
          {create.isError ? (
            <QueryErrorView compact error={create.error} org={org} testID="reorder-error" />
          ) : null}
          {canCreate ? (
            <Button
              testID="reorder-create"
              label={t("createDraft")}
              icon="plus"
              accessibilityHint={t("createDraftHint")}
              disabledReason={
                online.disabledReason ??
                (picked.length === 0 ? t("selectedCount", { count: 0 }) : undefined)
              }
              onPress={online.guard(() => setConfirming(true))}
            />
          ) : (
            <Text tone="muted" testID="reorder-no-po">
              {t("noPermission")}
            </Text>
          )}
          <ConfirmSheet
            testID="reorder-confirm"
            visible={confirming}
            title={t("confirmTitle")}
            message={t("confirmBody", { count: picked.length })}
            rows={picked.map((row) => ({
              label: row.item.name,
              value: t("suggested", { qty: row.qty }),
            }))}
            confirmLabel={t("confirm")}
            loading={create.isPending}
            confirmDisabledReason={online.disabledReason}
            onCancel={() => setConfirming(false)}
            onConfirm={online.guard(() =>
              create.mutate(picked, {
                onSuccess: (orders) => {
                  setConfirming(false);
                  setCreated(orders);
                },
                onError: (error) => {
                  setConfirming(false);
                  reportGated(error);
                },
              }),
            )}
          />
        </>
      ) : null}
    </MoreScroll>
  );
}

function SuggestionCard({
  row,
  picked,
  onToggle,
}: {
  row: Suggestion;
  picked: boolean;
  onToggle: (on: boolean) => void;
}) {
  const theme = useTheme();
  const t = useT("mobileMore.reorder");
  const orderable = toOrder(row);
  return (
    <Card testID={`reorder-row-${row.rule}`}>
      <View style={{ gap: theme.space["1"] }}>
        <Text variant="bodyStrong">{row.item.name}</Text>
        <Text tone="muted">{[row.item.code, row.location?.name].filter(Boolean).join(" · ")}</Text>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
          <Text>{t("onHand", { qty: row.on_hand })}</Text>
          <Text>{t("point", { qty: row.reorder_point })}</Text>
          {Number(row.on_order) > 0 ? <Text>{t("onOrder", { qty: row.on_order })}</Text> : null}
        </View>
        {row.eoq !== null ? (
          <Text testID={`reorder-eoq-${row.rule}`}>{t("eoq", { qty: row.eoq })}</Text>
        ) : (
          <Text tone="muted" testID={`reorder-eoq-${row.rule}`}>
            {t("eoqPending")}
          </Text>
        )}
        <View
          style={{
            flexDirection: "row",
            flexWrap: "wrap",
            alignItems: "center",
            gap: theme.space["2"],
          }}
        >
          <Text variant="bodyStrong" testID={`reorder-qty-${row.rule}`}>
            {t("suggested", { qty: row.qty })}
          </Text>
          <AmountText value={row.amount} tone="muted" />
          {row.covered ? <StatusChip label={t("covered")} tone="success" /> : null}
        </View>
        {orderable ? (
          <Switch
            testID={`reorder-pick-${row.rule}`}
            label={t("select", { name: row.item.name })}
            value={picked}
            onValueChange={onToggle}
          />
        ) : null}
      </View>
    </Card>
  );
}
