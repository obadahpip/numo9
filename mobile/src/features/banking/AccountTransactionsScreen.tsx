// Y-02-T09: one bank account's transactions (route /banking/<account id>) — the account register
// (GET bank-accounts/<id>/register: every line that moved the account, with its running balance,
// newest first, 50 per page) in a FlashList with infinite scroll. Filters: date range (all, last
// 30 / 90 days, this year, custom from / to), money in / out, unreconciled only. A line of a
// spend / receive money transaction opens its detail (/bank-transactions/<id>); other lines
// (payments, transfers, journals) open a sheet with the line's details.
import { FlashList } from "@shopify/flash-list";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { RefreshControl, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { addDays, todayIn, useFormat, type IsoDate } from "@/format";
import { useT } from "@/i18n";
import { usePrivacyMode } from "@/privacy";
import {
  AmountText,
  Button,
  Card,
  DatePicker,
  EmptyState,
  ListRow,
  SegmentedFilter,
  Sheet,
  SkeletonList,
  StatusChip,
  Switch,
  Text,
  useTheme,
} from "@/ui";

import { displayBalance, isNegativeAsset, NegativeExplanation } from "./BankAccountsScreen";
import { NO_FILTERS, useRegister, type RegisterFilters } from "./queries";
import type { RegisterRow } from "./types";

type Range = "all" | "30d" | "90d" | "year" | "custom";

/** The date filter of a preset range, in the organisation's calendar. */
export function rangeDates(
  range: Range,
  today: IsoDate,
): { from: IsoDate | null; to: IsoDate | null } {
  if (range === "30d") return { from: addDays(today, -29), to: today };
  if (range === "90d") return { from: addDays(today, -89), to: today };
  if (range === "year") return { from: `${today.slice(0, 4)}-01-01`, to: today };
  return { from: null, to: null };
}

export function AccountTransactionsScreen() {
  const theme = useTheme();
  const t = useT("mobileBanking.transactions");
  const { id } = useLocalSearchParams<{ id: string }>();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const f = useFormat(activeOrg?.time_zone);
  const today = todayIn(f.timeZone);
  const router = useRouter();

  const [range, setRange] = useState<Range>("all");
  const [custom, setCustom] = useState<{ from: IsoDate | null; to: IsoDate | null }>({
    from: null,
    to: null,
  });
  const [picking, setPicking] = useState<"from" | "to" | null>(null);
  const [direction, setDirection] = useState<RegisterFilters["direction"]>("all");
  const [unreconciled, setUnreconciled] = useState(false);
  const [line, setLine] = useState<RegisterRow | null>(null);

  const dates = range === "custom" ? custom : rangeDates(range, today);
  const filters: RegisterFilters = {
    ...NO_FILTERS,
    direction,
    unreconciled,
    dateFrom: dates.from,
    dateTo: dates.to,
  };
  const register = useRegister(orgId, id ?? "", filters);
  const rows = useMemo(
    () => register.data?.pages.flatMap((page) => page.results) ?? [],
    [register.data],
  );
  const account = register.data?.pages[0]?.account ?? null;
  const count = register.data?.pages[0]?.count ?? 0;

  const header = (
    <View style={{ gap: theme.space["3"], padding: theme.space["4"] }}>
      {account ? (
        <Card testID="account-header">
          <Text variant="subheading" accessibilityRole="header">
            {account.display_name}
          </Text>
          <AmountText
            value={displayBalance(account).value}
            currency={displayBalance(account).currency}
            variant="amountLarge"
            toneBySign={!account.is_liability}
          />
          <Text variant="caption" tone="muted">
            {account.type_label}
          </Text>
        </Card>
      ) : null}
      {account && isNegativeAsset(account) ? <NegativeExplanation account={account} /> : null}
      <SegmentedFilter
        testID="filter-range"
        accessibilityLabel={t("filters.range")}
        value={range}
        onChange={setRange}
        options={[
          { value: "all", label: t("filters.all") },
          { value: "30d", label: t("filters.days", { count: 30 }) },
          { value: "90d", label: t("filters.days", { count: 90 }) },
          { value: "year", label: t("filters.year") },
          { value: "custom", label: t("filters.custom") },
        ]}
      />
      {range === "custom" ? (
        <View style={{ flexDirection: "row", gap: theme.space["2"] }}>
          <Button
            testID="filter-from"
            variant="secondary"
            label={
              custom.from ? t("filters.from", { date: f.date(custom.from) }) : t("filters.pickFrom")
            }
            onPress={() => setPicking("from")}
            style={{ flex: 1 }}
          />
          <Button
            testID="filter-to"
            variant="secondary"
            label={custom.to ? t("filters.to", { date: f.date(custom.to) }) : t("filters.pickTo")}
            onPress={() => setPicking("to")}
            style={{ flex: 1 }}
          />
        </View>
      ) : null}
      <SegmentedFilter
        testID="filter-direction"
        accessibilityLabel={t("filters.direction")}
        value={direction}
        onChange={setDirection}
        options={[
          { value: "all", label: t("filters.allMoney") },
          { value: "in", label: t("filters.in") },
          { value: "out", label: t("filters.out") },
        ]}
      />
      <Switch
        testID="filter-unreconciled"
        label={t("filters.unreconciled")}
        value={unreconciled}
        onValueChange={setUnreconciled}
      />
      {register.data ? (
        <Text variant="caption" tone="muted" testID="transactions-count">
          {t("count", { count })}
        </Text>
      ) : null}
    </View>
  );

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      {register.isPending ? (
        <View style={{ padding: theme.space["4"] }}>
          <Card testID="transactions-loading">
            <SkeletonList rows={6} />
          </Card>
        </View>
      ) : register.isError && !register.data ? (
        <QueryErrorView
          error={register.error}
          org={orgId}
          onRetry={() => void register.refetch()}
          retrying={register.isFetching}
        />
      ) : (
        <FlashList
          testID="transactions-list"
          data={rows}
          keyExtractor={(row) => row.id}
          ListHeaderComponent={header}
          renderItem={({ item }) => (
            <TransactionRow
              row={item}
              onPress={() =>
                item.transaction
                  ? router.push(`/bank-transactions/${item.transaction}`)
                  : setLine(item)
              }
            />
          )}
          ListEmptyComponent={
            <EmptyState
              testID="transactions-empty"
              icon="inbox"
              title={t("emptyTitle")}
              body={
                direction !== "all" || unreconciled || dates.from || dates.to
                  ? t("emptyFiltered")
                  : t("emptyBody")
              }
            />
          }
          ListFooterComponent={
            register.isFetchingNextPage ? (
              <View style={{ padding: theme.space["4"] }} testID="transactions-more">
                <SkeletonList rows={2} />
              </View>
            ) : null
          }
          onEndReached={() => {
            if (register.hasNextPage && !register.isFetchingNextPage) void register.fetchNextPage();
          }}
          onEndReachedThreshold={0.5}
          refreshControl={
            <RefreshControl
              refreshing={register.isRefetching && !register.isFetchingNextPage}
              onRefresh={() => void register.refetch()}
              accessibilityLabel={t("refresh")}
            />
          }
        />
      )}
      <DatePicker
        testID="filter-date-picker"
        visible={picking !== null}
        value={picking === "from" ? custom.from : custom.to}
        today={today}
        max={today}
        min={picking === "to" ? (custom.from ?? undefined) : undefined}
        title={picking === "from" ? t("filters.pickFrom") : t("filters.pickTo")}
        onClose={() => setPicking(null)}
        onChange={(date) => {
          setCustom((c) => (picking === "from" ? { ...c, from: date } : { ...c, to: date }));
          setPicking(null);
        }}
      />
      <LineSheet row={line} onClose={() => setLine(null)} />
    </View>
  );
}

function TransactionRow({ row, onPress }: { row: RegisterRow; onPress: () => void }) {
  const t = useT("mobileBanking.transactions");
  const f = useFormat();
  const { privacyMode } = usePrivacyMode();
  const tAmount = useT("mobileUi.amount");
  const received = row.received != null && row.received !== "0.00";
  const amount = received ? (row.received ?? "0.00") : `-${row.spent ?? "0.00"}`;
  const title = row.contact?.name || row.description || row.journal.number;
  const spoken = privacyMode ? tAmount("hidden") : f.money(amount, { sign: "always" });
  return (
    <ListRow
      testID={`transaction-${row.id}`}
      title={title}
      subtitle={[f.date(row.date), row.contact ? row.description : null, row.reference]
        .filter(Boolean)
        .join(" · ")}
      value={<AmountText value={amount} sign="always" toneBySign />}
      detail={
        row.voided ? (
          <StatusChip tone="neutral" label={t("voided")} />
        ) : !row.reconciled ? (
          <StatusChip
            testID={`transaction-unreconciled-${row.id}`}
            tone="info"
            label={t("unreconciled")}
          />
        ) : undefined
      }
      accessibilityValueText={[
        received ? t("in") : t("out"),
        spoken,
        row.voided ? t("voided") : row.reconciled ? null : t("unreconciled"),
        t("balanceAfter", {
          amount: privacyMode ? tAmount("hidden") : f.money(row.balance),
        }),
      ]
        .filter(Boolean)
        .join(", ")}
      onPress={onPress}
    />
  );
}

function LineSheet({ row, onClose }: { row: RegisterRow | null; onClose: () => void }) {
  const theme = useTheme();
  const t = useT("mobileBanking.transactions");
  const f = useFormat();
  return (
    <Sheet visible={row !== null} onClose={onClose} title={t("lineTitle")} testID="line-sheet">
      {row ? (
        <View style={{ gap: theme.space["2"] }}>
          <Field label={t("detail.date")} value={f.date(row.date)} />
          <Field label={t("detail.journal")} value={row.journal.number} />
          {row.contact ? <Field label={t("detail.contact")} value={row.contact.name} /> : null}
          {row.description ? (
            <Field label={t("detail.description")} value={row.description} />
          ) : null}
          {row.reference ? <Field label={t("detail.reference")} value={row.reference} /> : null}
          <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
            <Text tone="muted">{row.received ? t("in") : t("out")}</Text>
            <AmountText value={row.received ?? row.spent ?? "0.00"} />
          </View>
          <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
            <Text tone="muted">{t("detail.balance")}</Text>
            <AmountText value={row.balance} toneBySign />
          </View>
          <Field
            label={t("detail.reconciliation")}
            value={row.reconciled ? t("reconciled") : t("unreconciled")}
          />
        </View>
      ) : null}
    </Sheet>
  );
}

export function Field({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
      <Text tone="muted">{label}</Text>
      <Text style={{ flexShrink: 1, textAlign: "right" }}>{value}</Text>
    </View>
  );
}
