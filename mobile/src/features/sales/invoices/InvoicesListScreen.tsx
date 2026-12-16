// Y-02-T12: the Sales tab — the invoices list (gap-06).
//
// - Filters All · Draft · Awaiting payment · Overdue · Paid · Revised: the web list's tabs (same
//   `tab` of GET /o/{org}/invoices, same counts from `tabs` — lists.SalesListQuery, the one query
//   behind the web tabs and the overview tiles) plus Revised (current revision ≥ 1). The counts
//   are the organisation's: searching never changes them (the web rule).
// - Search on the server (number, revision number "101-1", reference, customer, amount).
// - Rows: customer, number at the current revision, due date, total (foreign currencies with
//   their code, R-02), status chip (the web's names), "Revised · 101-1" badge.
// - Infinite scroll (50 a page), pull to refresh, the speed cache ("Updated 10:42").
import { FlashList } from "@shopify/flash-list";
import { useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { ActivityIndicator, RefreshControl, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Button,
  EmptyState,
  ListRow,
  SearchField,
  SegmentedFilter,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { invoiceKeys, LIST_TABS, useInvoiceList, type InvoiceRow, type ListTab } from "./api";
import { invoiceRoutes } from "./navigation";
import { useInvoiceStatus } from "./status";

const SEARCH_DELAY_MS = 300;

function useDebounced(value: string, delay: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function InvoicesListScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.list");
  const router = useRouter();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const [tab, setTab] = useState<ListTab>("all");
  const [search, setSearch] = useState("");
  const q = useDebounced(search.trim(), SEARCH_DELAY_MS);
  const list = useInvoiceList(orgId, tab, q);
  const updated = useLastUpdated(orgId ? invoiceKeys.list(orgId, tab, q) : null);

  // The counts stay while another filter or search loads (they never depend on either):
  // kept from the last page seen (React's "adjust state while rendering" pattern).
  const firstPage = list.data?.pages[0];
  const [counts, setCounts] = useState<{ page: unknown; map: Map<string, number | null> }>({
    page: null,
    map: new Map(),
  });
  if (firstPage && firstPage !== counts.page) {
    setCounts({ page: firstPage, map: new Map(firstPage.tabs.map((x) => [x.key, x.count])) });
  }

  const options = useMemo(
    () =>
      LIST_TABS.map((value) => {
        const count = counts.map.get(value);
        return {
          value,
          label: t("tab", { tab: value }),
          ...(typeof count === "number" ? { count } : {}),
        };
      }),
    [counts, t],
  );
  const rows = useMemo(() => list.data?.pages.flatMap((p) => p.results) ?? [], [list.data]);
  const loadMore = () => {
    if (list.hasNextPage && !list.isFetchingNextPage) void list.fetchNextPage();
  };

  const header = (
    <View
      style={{ gap: theme.space["3"], padding: theme.space["4"], paddingBottom: theme.space["2"] }}
    >
      <SegmentedFilter
        testID="invoice-filters"
        accessibilityLabel={t("filters")}
        options={options}
        value={tab}
        onChange={setTab}
      />
      <SearchField
        testID="invoice-search"
        label={t("search")}
        placeholder={t("search")}
        value={search}
        onChangeText={setSearch}
      />
      {updated.label ? (
        <Text variant="caption" tone="muted" testID="invoices-updated">
          {updated.label}
        </Text>
      ) : null}
    </View>
  );

  let body: React.ReactNode = null;
  if (list.isPending) {
    body = (
      <View testID="invoices-loading" style={{ paddingHorizontal: theme.space["4"] }}>
        <SkeletonList rows={6} />
      </View>
    );
  } else if (list.isError && rows.length === 0) {
    body = (
      <View style={{ padding: theme.space["4"] }}>
        <QueryErrorView
          testID="invoices-error"
          error={list.error}
          org={orgId}
          onRetry={() => void list.refetch()}
          retrying={list.isFetching}
        />
      </View>
    );
  } else if (rows.length === 0) {
    body = q ? (
      <EmptyState
        testID="invoices-no-results"
        icon="search"
        title={t("noResults", { query: q })}
        body={t("noResultsBody")}
        action={{ label: t("clearSearch"), onPress: () => setSearch("") }}
      />
    ) : (
      <EmptyState
        testID="invoices-empty"
        icon="document"
        title={t("emptyTitle")}
        body={t("emptyBody", { tab })}
        action={{ label: t("create"), onPress: () => router.push(invoiceRoutes.create()) }}
      />
    );
  }

  return (
    <View testID="invoices-list" style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <FlashList
        testID="invoices-flashlist"
        data={body ? [] : rows}
        keyExtractor={(row) => row.id}
        ListHeaderComponent={
          <>
            {header}
            {body}
          </>
        }
        renderItem={({ item }) => (
          <InvoiceListRow row={item} onPress={() => router.push(invoiceRoutes.detail(item.id))} />
        )}
        ItemSeparatorComponent={() => (
          <View style={{ height: 1, backgroundColor: theme.colors.border.default }} />
        )}
        onEndReachedThreshold={0.5}
        onEndReached={loadMore}
        ListFooterComponent={
          list.isFetchingNextPage ? (
            <ActivityIndicator
              testID="invoices-loading-more"
              accessibilityLabel={t("loadingMore")}
              style={{ padding: theme.space["4"] }}
            />
          ) : list.hasNextPage && !body ? (
            // Screen readers and switch control can't "scroll to the end": a button does it too.
            <View style={{ padding: theme.space["4"] }}>
              <Button
                testID="invoices-more"
                variant="secondary"
                label={t("showMore")}
                onPress={loadMore}
              />
            </View>
          ) : null
        }
        refreshControl={
          <RefreshControl
            refreshing={list.isRefetching && !list.isFetchingNextPage}
            onRefresh={() => void list.refetch()}
            accessibilityLabel={t("refresh")}
          />
        }
      />
    </View>
  );
}

/** One invoice: customer, number (current revision), due date, total, status, Revised badge. */
export function InvoiceListRow({ row, onPress }: { row: InvoiceRow; onPress: () => void }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.list");
  const f = useFormat();
  const status = useInvoiceStatus()(row.status, row.overdue);
  const subtitle = [
    row.number_display,
    row.due_date ? t("due", { date: f.date(row.due_date) }) : null,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <ListRow
      testID={`invoice-row-${row.id}`}
      title={row.customer.name}
      subtitle={subtitle}
      onPress={onPress}
      accessibilityLabel={t("rowLabel", {
        number: row.number_display,
        customer: row.customer.name,
        status: status.label,
        revised: row.revised ? "yes" : "no",
        amount: f.spokenMoney(row.total, { currency: row.currency }),
      })}
      accessibilityHint={t("rowHint")}
      value={<AmountText value={row.total} currency={row.currency} />}
      detail={
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["1"] }}>
          <StatusChip testID={`invoice-status-${row.id}`} label={status.label} tone={status.tone} />
          {row.revised ? (
            <StatusChip
              testID={`invoice-revised-${row.id}`}
              label={t("revisedBadge", { number: row.number_display })}
              tone="accent"
              icon="refresh"
            />
          ) : null}
        </View>
      }
    />
  );
}
