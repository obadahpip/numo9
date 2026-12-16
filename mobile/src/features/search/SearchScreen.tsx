// Y-02-T43: global search (header search icon) — one field over the organisation (A-09): records
// grouped (journals, accounts, contacts, invoices, bills, other records) and settings; locked
// results name what they need, never open; recent searches of this person in this organisation;
// offline the field is disabled with "Search needs a connection" (ADR-0024: nothing is searched
// on the phone). A result opens the app's screen when the app has one (invoices, bills… through
// the link router), else the page on the web (in-app browser).
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useSpokenAmount } from "@/features/more/layout";
import { openLink, opensInApp } from "@/features/notifications/open";
import { useShell } from "@/features/shell/ShellProvider";
import { useT } from "@/i18n";
import { useOnline } from "@/net";
import {
  AmountText,
  Button,
  Card,
  EmptyState,
  ListRow,
  SearchField,
  SkeletonList,
  Text,
  useTheme,
} from "@/ui";

import { groupResults, MIN_QUERY, useSearch, type ResultItem } from "./api";
import { useRecents } from "./recents";

export const DEBOUNCE_MS = 250;

export function SearchScreen() {
  const theme = useTheme();
  const t = useT("mobileSettings.search");
  const router = useRouter();
  const online = useOnline();
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const { recents, add, clear } = useRecents(org);

  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [text]);

  const search = useSearch(org, query, online);
  const groups = search.data ? groupResults(search.data) : [];
  const searching = query.length >= MIN_QUERY;

  const open = (item: ResultItem) => {
    if (item.locked) return;
    void add(query);
    openLink(item.url, router);
  };

  return (
    <View testID="search" style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <View style={{ padding: theme.space["4"], paddingBottom: theme.space["2"] }}>
        <SearchField
          testID="search-field"
          label={t("label")}
          placeholder={t("placeholder")}
          value={text}
          onChangeText={setText}
          onSubmit={(q) => {
            setQuery(q.trim());
            if (q.trim().length >= MIN_QUERY) void add(q);
          }}
          disabled={!online}
          autoFocus
        />
        {!online ? (
          <Text tone="muted" testID="search-offline" accessibilityLiveRegion="polite">
            {t("offline")}
          </Text>
        ) : null}
      </View>
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ padding: theme.space["4"], paddingTop: 0, gap: theme.space["4"] }}
      >
        {!searching ? (
          recents.length > 0 ? (
            <View style={{ gap: theme.space["2"] }} testID="search-recents">
              <View style={{ flexDirection: "row", alignItems: "center" }}>
                <Text variant="subheading" accessibilityRole="header" style={{ flex: 1 }}>
                  {t("recents")}
                </Text>
                <Button
                  testID="search-recents-clear"
                  label={t("clearRecents")}
                  variant="ghost"
                  onPress={() => void clear()}
                />
              </View>
              <Card padded={false}>
                {recents.map((recent) => (
                  <ListRow
                    key={recent}
                    testID={`search-recent-${recent}`}
                    title={recent}
                    leadingIcon="clock"
                    accessibilityHint={t("recentHint")}
                    disabled={!online}
                    onPress={() => {
                      setText(recent);
                      setQuery(recent);
                    }}
                  />
                ))}
              </Card>
            </View>
          ) : (
            <EmptyState
              testID="search-start"
              icon="search"
              title={t("startTitle")}
              body={t("start")}
            />
          )
        ) : search.isPending && search.fetchStatus !== "idle" ? (
          <Card testID="search-loading">
            <SkeletonList rows={4} />
          </Card>
        ) : search.isError && !search.data ? (
          <QueryErrorView
            error={search.error}
            onRetry={() => void search.refetch()}
            retrying={search.isFetching}
          />
        ) : search.data && groups.length === 0 ? (
          <EmptyState
            testID="search-empty"
            icon="search"
            title={t("noResultsTitle")}
            body={t("noResults", { query })}
          />
        ) : (
          groups.map(([group, items]) => (
            <View key={group} style={{ gap: theme.space["2"] }} testID={`search-group-${group}`}>
              <Text variant="subheading" accessibilityRole="header">
                {t(`groups.${group}`)}
              </Text>
              <Card padded={false}>
                {items.map((item) => (
                  <ResultRow key={item.key} item={item} onOpen={() => open(item)} />
                ))}
              </Card>
            </View>
          ))
        )}
      </ScrollView>
    </View>
  );
}

function ResultRow({ item, onOpen }: { item: ResultItem; onOpen: () => void }) {
  const t = useT("mobileSettings.search");
  const spoken = useSpokenAmount();
  const inApp = opensInApp(item.url);
  const subtitle = item.locked
    ? item.reason || t("locked")
    : [item.code && item.code !== item.title ? item.code : null, item.subtitle]
        .filter(Boolean)
        .join(" · ");
  return (
    <ListRow
      testID={`search-result-${item.key}`}
      title={item.title}
      subtitle={subtitle || undefined}
      leadingIcon={item.locked ? "lock" : inApp ? "document" : "external"}
      value={item.amount ? <AmountText value={item.amount} /> : undefined}
      accessibilityValueText={item.amount ? spoken(item.amount) : undefined}
      accessibilityHint={item.locked ? undefined : inApp ? t("opensInApp") : t("opensOnWeb")}
      disabled={item.locked}
      showChevron={!item.locked}
      onPress={onOpen}
    />
  );
}
