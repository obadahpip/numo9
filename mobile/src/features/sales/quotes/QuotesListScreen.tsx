// Y-02-T22: the Sales tab's Quotes — read-only list with the web's tabs and counts (All · Draft ·
// Sent · Accepted · Declined · Expired · Invoiced, `sales.quotes.tab`) and status names
// (`sales.quote.status`, identical to the web: an expired quote says "Expired"), server search,
// 50 a page. Tapping a quote opens its read-only detail (/quotes/<id>).
import { useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import {
  AmountText,
  Button,
  EmptyState,
  ListRow,
  SearchField,
  SegmentedFilter,
  SkeletonList,
  StatusChip,
  useTheme,
} from "@/ui";

import { QUOTE_TABS, useQuoteList, useQuoteStatus, type QuoteRow, type QuoteTab } from "./api";

export const quoteRoutes = { detail: (id: string) => `/quotes/${id}` };

function useDebounced(value: string, delay: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function QuotesListScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.quotes");
  const tTab = useT("sales.quotes.tab");
  const router = useRouter();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const [tab, setTab] = useState<QuoteTab>("all");
  const [search, setSearch] = useState("");
  const q = useDebounced(search.trim(), 300);
  const list = useQuoteList(orgId, tab, q);
  const counts = list.data?.pages[0]?.tabs;
  const options = useMemo(
    () =>
      QUOTE_TABS.map((value) => ({
        value,
        label: tTab(value),
        ...(counts && typeof counts[value] === "number" ? { count: counts[value] } : {}),
      })),
    [counts, tTab],
  );
  const rows = list.data?.pages.flatMap((p) => p.results) ?? [];

  let body: React.ReactNode;
  if (list.isPending) {
    body = <SkeletonList rows={5} />;
  } else if (list.isError && rows.length === 0) {
    body = (
      <QueryErrorView
        testID="quotes-error"
        error={list.error}
        org={orgId}
        onRetry={() => void list.refetch()}
        retrying={list.isFetching}
      />
    );
  } else if (rows.length === 0) {
    body = (
      <EmptyState
        testID="quotes-empty"
        icon="document"
        title={q ? t("noResults", { query: q }) : t("emptyTitle")}
        body={q ? t("noResultsBody") : t("emptyBody")}
      />
    );
  } else {
    body = (
      <View style={{ backgroundColor: theme.colors.surface.default }}>
        {rows.map((row) => (
          <QuoteListRow
            key={row.id}
            row={row}
            onPress={() => router.push(quoteRoutes.detail(row.id))}
          />
        ))}
        {list.hasNextPage ? (
          <View style={{ padding: theme.space["4"] }}>
            <Button
              testID="quotes-more"
              variant="secondary"
              label={t("showMore")}
              loading={list.isFetchingNextPage}
              onPress={() => void list.fetchNextPage()}
            />
          </View>
        ) : null}
      </View>
    );
  }

  return (
    <ScrollView
      testID="quotes-list"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ gap: theme.space["3"], paddingBottom: theme.space["6"] }}
      refreshControl={
        <RefreshControl
          refreshing={list.isRefetching && !list.isFetchingNextPage}
          onRefresh={() => void list.refetch()}
          accessibilityLabel={t("refresh")}
        />
      }
    >
      <View style={{ gap: theme.space["3"], paddingHorizontal: theme.space["4"] }}>
        <SegmentedFilter
          testID="quote-filters"
          accessibilityLabel={t("filters")}
          options={options}
          value={tab}
          onChange={setTab}
        />
        <SearchField
          testID="quote-search"
          label={t("search")}
          placeholder={t("search")}
          value={search}
          onChangeText={setSearch}
        />
      </View>
      {body}
    </ScrollView>
  );
}

function QuoteListRow({ row, onPress }: { row: QuoteRow; onPress: () => void }) {
  const t = useT("mobileInvoices.quotes");
  const f = useFormat();
  const status = useQuoteStatus()(row.status);
  return (
    <ListRow
      testID={`quote-row-${row.id}`}
      title={row.customer.name}
      subtitle={[row.number, row.title, t("expires", { date: f.date(row.expiry_date) })]
        .filter(Boolean)
        .join(" · ")}
      value={<AmountText value={row.total} />}
      detail={
        <StatusChip testID={`quote-status-${row.id}`} label={status.label} tone={status.tone} />
      }
      accessibilityLabel={t("rowLabel", {
        number: row.number,
        customer: row.customer.name,
        status: status.label,
        amount: f.spokenMoney(row.total),
      })}
      accessibilityHint={t("rowHint")}
      onPress={onPress}
    />
  );
}
