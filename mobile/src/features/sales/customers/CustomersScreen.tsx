// Y-02-T23: the Sales tab's Customers — search the organisation's customers (the server's
// search: accents ignored, number, email, BN) and open a contact card (/customers/<id>).
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useT } from "@/i18n";
import { EmptyState, ListRow, SearchField, SkeletonList, useTheme } from "@/ui";

import { useCustomerSearch } from "../invoices/editorApi";

export const customerRoutes = { card: (id: string) => `/customers/${id}` };

function useDebounced(value: string, delay: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function CustomersScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.customers");
  const tProvince = useT("mobileInvoices.province");
  const router = useRouter();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const [search, setSearch] = useState("");
  const q = useDebounced(search.trim(), 300);
  const list = useCustomerSearch(orgId, q);
  const rows = list.data ?? [];

  let body: React.ReactNode;
  if (list.isPending) {
    body = <SkeletonList rows={5} />;
  } else if (list.isError && rows.length === 0) {
    body = (
      <QueryErrorView
        testID="customers-error"
        error={list.error}
        org={orgId}
        onRetry={() => void list.refetch()}
        retrying={list.isFetching}
      />
    );
  } else if (rows.length === 0) {
    body = (
      <EmptyState
        testID="customers-empty"
        icon="search"
        title={q ? t("noResults", { query: q }) : t("emptyTitle")}
        body={q ? t("noResultsBody") : t("emptyBody")}
      />
    );
  } else {
    body = (
      <View style={{ backgroundColor: theme.colors.surface.default }}>
        {rows.map((row) => (
          <ListRow
            key={row.id}
            testID={`customer-row-${row.id}`}
            title={row.display_name}
            subtitle={[row.email, row.province ? tProvince("name", { code: row.province }) : ""]
              .filter(Boolean)
              .join(" · ")}
            accessibilityHint={t("rowHint")}
            onPress={() => router.push(customerRoutes.card(row.id))}
          />
        ))}
      </View>
    );
  }

  return (
    <ScrollView
      testID="customers-list"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ gap: theme.space["3"], paddingBottom: theme.space["6"] }}
      keyboardShouldPersistTaps="handled"
      refreshControl={
        <RefreshControl
          refreshing={list.isRefetching}
          onRefresh={() => void list.refetch()}
          accessibilityLabel={t("refresh")}
        />
      }
    >
      <View style={{ paddingHorizontal: theme.space["4"] }}>
        <SearchField
          testID="customers-search"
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
