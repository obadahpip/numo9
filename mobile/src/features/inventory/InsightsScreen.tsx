// Y-02-T40: Inventory insights [v2.1] — best-selling items by quantity, revenue or margin over a
// period (H-09 ranking: the server ranks, the app shows its order), with each item's rank
// movement, margin %, and a 12-month sparkline of the chosen metric (`trend=1`). Gated without
// the Inventory product (GatedCard, no web link).
import { useState } from "react";
import { View } from "react-native";

import { useEntitlement } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Card,
  EmptyState,
  GatedCard,
  SegmentedFilter,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { MoreScroll, useSpokenAmount } from "../more/layout";
import {
  METRICS,
  PRESETS,
  rankingsKey,
  trendValues,
  useRankings,
  type Metric,
  type Preset,
  type RankingRow,
} from "./api";
import { Sparkline } from "./Sparkline";

export function InsightsScreen() {
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const t = useT("mobileMore.inventory");
  const f = useFormat(activeOrg?.time_zone);
  const [metric, setMetric] = useState<Metric>("revenue");
  const [preset, setPreset] = useState<Preset>("this_quarter");
  const entitlement = useEntitlement("inventory.analytics.read");
  const gated = entitlement.state === "gated";
  const rankings = useRankings(org, metric, preset, !gated);
  const updated = useLastUpdated(org ? rankingsKey(org, metric, preset) : null);

  if (gated) {
    return (
      <MoreScroll testID="insights">
        <GatedCard
          testID="insights-gated"
          product={entitlement.productName ?? "Inventory"}
          feature={t("feature")}
        />
      </MoreScroll>
    );
  }
  const data = rankings.data;
  return (
    <MoreScroll
      testID="insights"
      refreshing={rankings.isRefetching}
      onRefresh={() => void rankings.refetch()}
      updatedLabel={updated.label}
    >
      <SegmentedFilter
        testID="insights-metric"
        accessibilityLabel={t("metricLabel")}
        value={metric}
        onChange={setMetric}
        options={METRICS.map((value) => ({ value, label: t(`metric.${value}`) }))}
      />
      <SegmentedFilter
        testID="insights-period"
        accessibilityLabel={t("periodLabel")}
        value={preset}
        onChange={setPreset}
        options={PRESETS.map((value) => ({ value, label: t(`preset.${value}`) }))}
      />
      {data ? (
        <Text tone="muted" testID="insights-range">
          {t("periodRange", { from: f.date(data.period.from), to: f.date(data.period.to) })}
        </Text>
      ) : null}
      {rankings.isPending ? (
        <Card testID="insights-loading">
          <SkeletonList rows={5} />
        </Card>
      ) : rankings.isError && !data ? (
        <QueryErrorView
          error={rankings.error}
          org={org}
          onRetry={() => void rankings.refetch()}
          retrying={rankings.isFetching}
        />
      ) : data && data.rows.length === 0 ? (
        <EmptyState
          testID="insights-empty"
          icon="sales"
          title={t("emptyTitle")}
          body={t("empty")}
        />
      ) : data ? (
        <Card padded={false} testID="insights-list">
          {data.rows.map((row) => (
            <RankRowView key={`${row.rank}-${row.item.code}`} row={row} metric={metric} />
          ))}
        </Card>
      ) : null}
    </MoreScroll>
  );
}

function RankRowView({ row, metric }: { row: RankingRow; metric: Metric }) {
  const theme = useTheme();
  const t = useT("mobileMore.inventory");
  const f = useFormat();
  const spoken = useSpokenAmount();
  const key = row.item.id ?? row.item.code;
  const qty = t("qty", { qty: row.qty });
  const margin =
    row.margin_pct !== null
      ? t("marginPct", {
          percent: f.percent(row.margin_pct, { points: true, maxFractionDigits: 1 }),
        })
      : t("marginNa");
  const movement =
    row.movement === null
      ? t("movementNew")
      : row.movement > 0
        ? t("movementUp", { places: row.movement })
        : row.movement < 0
          ? t("movementDown", { places: -row.movement })
          : null;
  const shownValue =
    metric === "qty" ? qty : spoken(metric === "margin" ? (row.margin ?? "0.00") : row.revenue);
  return (
    <View
      testID={`insights-row-${key}`}
      accessible
      accessibilityLabel={[
        t("rowLabel", { rank: row.rank, name: row.item.name, value: shownValue }),
        metric === "qty" ? null : qty,
        margin,
        movement,
      ]
        .filter(Boolean)
        .join(", ")}
      style={{
        flexDirection: "row",
        alignItems: "center",
        flexWrap: "wrap",
        gap: theme.space["3"],
        padding: theme.space["4"],
        borderTopWidth: 1,
        borderTopColor: theme.colors.border.default,
      }}
    >
      <Text variant="bodyStrong" testID={`insights-rank-${key}`}>
        {t("rank", { rank: row.rank })}
      </Text>
      <View style={{ flex: 1, minWidth: 140, gap: theme.space["1"] }}>
        <Text variant="bodyStrong">{row.item.name}</Text>
        <Text tone="muted">
          {[row.item.code, metric === "qty" ? null : qty, margin].filter(Boolean).join(" · ")}
        </Text>
        {movement ? (
          <View style={{ flexDirection: "row" }}>
            <StatusChip
              label={movement}
              tone={
                row.movement === null ? "info" : (row.movement ?? 0) > 0 ? "success" : "warning"
              }
            />
          </View>
        ) : null}
      </View>
      <View style={{ alignItems: "flex-end", gap: theme.space["1"] }}>
        {metric === "qty" ? (
          <Text variant="bodyStrong" testID={`insights-value-${key}`}>
            {row.qty}
          </Text>
        ) : (
          <AmountText
            value={(metric === "margin" ? row.margin : row.revenue) ?? "0.00"}
            variant="bodyStrong"
            testID={`insights-value-${key}`}
          />
        )}
        {row.trend ? (
          <Sparkline
            testID={`insights-spark-${key}`}
            values={trendValues(row.trend, metric)}
            label={t("trendLabel", { metric: t(`metric.${metric}`) })}
          />
        ) : null}
      </View>
    </View>
  );
}
