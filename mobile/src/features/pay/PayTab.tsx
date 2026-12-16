// Y-03-T05 / T08: the Pay tab — pay stubs grouped by year (pay date, net pay; "Corrected" on a
// re-issued stub) and tax slips by tax year (T4 / T4A / RL-1, "Amended", and for a year whose
// slips aren't issued yet "Your 2026 tax slips will be here by February 28, 2027" — a message,
// not an empty error). Tapping a row opens /pay-stubs/:id or /slips/:id.
import { useRouter } from "expo-router";
import { useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Card,
  EmptyState,
  ListRow,
  SegmentedFilter,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import {
  payKeys,
  usePayStubs,
  useSlips,
  useEmployeeOrg,
  type PayStubRow,
  type SlipRow,
  type SlipYear,
} from "./api";

type Segment = "stubs" | "slips";

/** Stubs grouped by the year of their pay date, newest first (the API's order is kept). */
export function stubsByYear(rows: readonly PayStubRow[]): { year: number; rows: PayStubRow[] }[] {
  const groups = new Map<number, PayStubRow[]>();
  for (const row of rows) {
    const year = Number(row.pay_date.slice(0, 4));
    groups.set(year, [...(groups.get(year) ?? []), row]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => b - a)
    .map(([year, list]) => ({ year, rows: list }));
}

export function PayTab() {
  const theme = useTheme();
  const t = useT("selfService.pay");
  const [segment, setSegment] = useState<Segment>("stubs");
  return (
    <View testID="pay-tab" style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <View style={{ paddingHorizontal: theme.space["4"], paddingTop: theme.space["3"] }}>
        <SegmentedFilter<Segment>
          accessibilityLabel={t("switch")}
          value={segment}
          onChange={setSegment}
          options={[
            { value: "stubs", label: t("stubsTab") },
            { value: "slips", label: t("slipsTab") },
          ]}
          testID="pay-segments"
        />
      </View>
      {segment === "stubs" ? <PayStubsList /> : <SlipsList />}
    </View>
  );
}

export function PayStubsList() {
  const theme = useTheme();
  const t = useT("selfService.pay");
  const te = useT("mobileEmployee.pay");
  const router = useRouter();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const stubs = usePayStubs();
  const updated = useLastUpdated(orgId ? payKeys.stubs(orgId) : null);

  let body;
  if (stubs.isPending) {
    body = (
      <Card testID="stubs-loading">
        <SkeletonList rows={4} />
      </Card>
    );
  } else if (stubs.isError && !stubs.data) {
    body = (
      <QueryErrorView
        error={stubs.error}
        org={orgId}
        onRetry={() => void stubs.refetch()}
        retrying={stubs.isFetching}
      />
    );
  } else if (!stubs.data?.results.length) {
    body = (
      <EmptyState
        testID="stubs-empty"
        icon="wallet"
        title={t("noStubsTitle")}
        body={t("noStubsBody")}
      />
    );
  } else {
    body = stubsByYear(stubs.data.results).map((group) => (
      <View key={group.year} style={{ gap: theme.space["2"] }} testID={`stubs-year-${group.year}`}>
        <Text variant="subheading" accessibilityRole="header">
          {String(group.year)}
        </Text>
        <Card padded={false}>
          {group.rows.map((row) => {
            const date = f.date(row.pay_date, { style: "long" });
            const period =
              row.period_start && row.period_end
                ? t("rowPeriod", {
                    type: row.run_type_label,
                    start: f.date(row.period_start, { style: "medium" }),
                    end: f.date(row.period_end, { style: "medium" }),
                  })
                : row.run_type_label;
            return (
              <ListRow
                key={row.id}
                testID={`stub-row-${row.id}`}
                title={date}
                subtitle={period}
                value={
                  row.net ? <AmountText value={row.net} testID={`stub-net-${row.id}`} /> : null
                }
                detail={
                  row.stub?.reissued ? <StatusChip label={t("corrected")} tone="info" /> : null
                }
                accessibilityLabel={te("rowLabel", { date, period })}
                accessibilityHint={te("rowHint")}
                onPress={() => router.push(`/pay-stubs/${row.id}`)}
              />
            );
          })}
        </Card>
      </View>
    ));
  }

  return (
    <ScrollView
      testID="stubs-list"
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      refreshControl={
        <RefreshControl refreshing={stubs.isRefetching} onRefresh={() => void stubs.refetch()} />
      }
    >
      {updated.label ? (
        <Text variant="caption" tone="muted">
          {updated.label}
        </Text>
      ) : null}
      {body}
    </ScrollView>
  );
}

const SLIP_NAME_KEYS: Readonly<Record<string, string>> = {
  t4: "t4Name",
  t4a: "t4aName",
  rl1: "rl1Name",
  t5: "t5Name",
};

/** "Feuillet T4" / "T4 slip"; the CRA form name as the subtitle. */
export function useSlipNames() {
  const ts = useT("selfService.slips");
  const te = useT("mobileEmployee.slips");
  return (slip: Pick<SlipRow, "slip_type">) => ({
    title: te("slipTitle", { type: slip.slip_type }),
    name: SLIP_NAME_KEYS[slip.slip_type] ? ts(SLIP_NAME_KEYS[slip.slip_type] as string) : "",
  });
}

function SlipYearSection({ year }: { year: SlipYear }) {
  const theme = useTheme();
  const ts = useT("selfService.slips");
  const te = useT("mobileEmployee.slips");
  const router = useRouter();
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const names = useSlipNames();
  const due = f.date(year.available_by, { style: "long" });
  return (
    <View style={{ gap: theme.space["2"] }} testID={`slips-year-${year.tax_year}`}>
      <Text variant="subheading" accessibilityRole="header">
        {ts("year", { year: year.tax_year })}
      </Text>
      {year.slips.length === 0 ? (
        <Card tone="subtle" testID={`slips-pending-${year.tax_year}`}>
          <Text>{te("notYet", { year: year.tax_year, date: due })}</Text>
        </Card>
      ) : (
        <Card padded={false}>
          {year.slips.map((slip) => {
            const { title, name } = names(slip);
            return (
              <ListRow
                key={slip.id}
                testID={`slip-row-${slip.id}`}
                title={title}
                subtitle={name}
                detail={
                  slip.amended ? (
                    <StatusChip
                      label={ts("amended")}
                      tone="warning"
                      testID={`slip-amended-${slip.id}`}
                    />
                  ) : null
                }
                accessibilityValueText={slip.amended ? ts("amended") : undefined}
                accessibilityHint={te("rowHint")}
                onPress={() => router.push(`/slips/${slip.id}`)}
              />
            );
          })}
        </Card>
      )}
    </View>
  );
}

export function SlipsList() {
  const theme = useTheme();
  const ts = useT("selfService.slips");
  const { orgId } = useEmployeeOrg();
  const slips = useSlips();

  let body;
  if (slips.isPending) {
    body = (
      <Card testID="slips-loading">
        <SkeletonList rows={3} />
      </Card>
    );
  } else if (slips.isError && !slips.data) {
    body = (
      <QueryErrorView
        error={slips.error}
        org={orgId}
        onRetry={() => void slips.refetch()}
        retrying={slips.isFetching}
      />
    );
  } else if (!slips.data?.years.length) {
    body = (
      <EmptyState testID="slips-empty" icon="document" title={ts("empty")} body={ts("emptyBody")} />
    );
  } else {
    body = (
      <>
        <Text tone="muted">{ts("intro")}</Text>
        {slips.data.years.map((year) => (
          <SlipYearSection key={year.tax_year} year={year} />
        ))}
      </>
    );
  }
  return (
    <ScrollView
      testID="slips-list"
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      refreshControl={
        <RefreshControl refreshing={slips.isRefetching} onRefresh={() => void slips.refetch()} />
      }
    >
      {body}
    </ScrollView>
  );
}
