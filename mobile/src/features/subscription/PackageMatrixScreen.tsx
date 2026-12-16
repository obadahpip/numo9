// Y-02-T37: "What's in my package" — the U-01 feature matrix, the same data and grouping as the
// web's Settings ▸ Package and features (gap-61): products with their features, a package picker
// (the organisation's own package first selected, "You are here"), a tick or a dash per feature
// with the words "Included in Grow" / "Not in Grow" for screen readers, "Kept after a downgrade"
// on read features, and a search. Read-only; nothing to buy (store rules).
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { View } from "react-native";

import { unwrap } from "@/api";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useT } from "@/i18n";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";
import {
  Card,
  ListRow,
  SearchField,
  SegmentedFilter,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { MoreScroll, SectionTitle } from "../more/layout";
import { includedIn, matrixGroups, type OrganisationMatrix } from "./matrix";

export const matrixKey = (org: string) => orgKey(org, "package-features");

export function usePackageMatrix(org: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: org ? matrixKey(org) : userKey("package-features", "none"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/package-features", { params: { path: { org: org as string } } }),
      ),
    enabled: Boolean(org),
    staleTime: STALE_TIMES.reference,
  });
}

export function PackageMatrixScreen() {
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const matrix = usePackageMatrix(org);
  return (
    <MoreScroll
      testID="package-matrix"
      refreshing={matrix.isRefetching}
      onRefresh={() => void matrix.refetch()}
    >
      {matrix.isPending ? (
        <Card testID="package-matrix-loading">
          <SkeletonList rows={6} />
        </Card>
      ) : matrix.isError && !matrix.data ? (
        <QueryErrorView
          error={matrix.error}
          org={org}
          onRetry={() => void matrix.refetch()}
          retrying={matrix.isFetching}
        />
      ) : matrix.data ? (
        <MatrixBody matrix={matrix.data} />
      ) : null}
    </MoreScroll>
  );
}

function MatrixBody({ matrix }: { matrix: OrganisationMatrix }) {
  const theme = useTheme();
  const t = useT("mobileMore.matrix");
  const [query, setQuery] = useState("");
  const packages = matrix.packages;
  const current = matrix.current_package;
  const [selected, setSelected] = useState<string | null>(
    current && packages.some((p) => p.code === current) ? current : (packages[0]?.code ?? null),
  );
  const groups = useMemo(() => matrixGroups(matrix, query), [matrix, query]);
  const shown = groups.reduce((sum, g) => sum + g.rows.length, 0);
  const pkg = packages.find((p) => p.code === selected) ?? null;
  const included = pkg
    ? groups.reduce((sum, g) => sum + g.rows.filter((r) => includedIn(r, pkg.code)).length, 0)
    : 0;

  return (
    <>
      <Text tone="muted">{t("intro")}</Text>
      {packages.length === 0 ? (
        <Card tone="subtle" testID="package-matrix-no-packages">
          <Text>{t("noPackages")}</Text>
        </Card>
      ) : (
        <View style={{ gap: theme.space["2"] }}>
          <SegmentedFilter
            testID="package-picker"
            accessibilityLabel={t("packagesLabel")}
            value={selected ?? ""}
            onChange={setSelected}
            options={packages.map((p) => ({ value: p.code, label: p.name }))}
          />
          <View
            style={{
              flexDirection: "row",
              flexWrap: "wrap",
              alignItems: "center",
              gap: theme.space["2"],
            }}
          >
            {pkg && pkg.code === current ? (
              <StatusChip
                testID="package-you-are-here"
                label={t("youAreHere")}
                tone="accent"
                icon="star"
              />
            ) : null}
            <Text tone="muted" testID="package-included-count">
              {t("includedCount", { count: included })}
            </Text>
          </View>
        </View>
      )}
      <SearchField
        testID="package-search"
        label={t("search")}
        placeholder={t("searchHint")}
        value={query}
        onChangeText={setQuery}
      />
      {query.trim() ? (
        <Text accessibilityLiveRegion="polite" testID="package-results">
          {t("results", { count: shown, query: query.trim() })}
        </Text>
      ) : null}
      {groups.map(({ product, rows }) => (
        <Card key={product.code} padded={false} testID={`matrix-product-${product.code}`}>
          <View style={{ padding: theme.space["4"], paddingBottom: 0, gap: theme.space["1"] }}>
            <SectionTitle>{product.name}</SectionTitle>
            {!product.billable ? <Text tone="muted">{t("free")}</Text> : null}
          </View>
          {rows.map((row) => {
            const yes = pkg ? includedIn(row, pkg.code) : null;
            const words =
              pkg && yes !== null
                ? t(yes ? "included" : "notIncluded", { package: pkg.name })
                : undefined;
            return (
              <ListRow
                key={row.key}
                testID={`matrix-feature-${row.key}`}
                title={row.description}
                value={
                  yes === null ? undefined : (
                    <Text
                      testID={`matrix-mark-${row.key}`}
                      accessibilityElementsHidden
                      importantForAccessibility="no-hide-descendants"
                      tone={yes ? "success" : "muted"}
                      variant="bodyStrong"
                    >
                      {yes ? "✓" : "—"}
                    </Text>
                  )
                }
                detail={
                  row.is_read_only ? <StatusChip label={t("readKept")} tone="neutral" /> : undefined
                }
                accessibilityValueText={[words, row.is_read_only ? t("readKept") : null]
                  .filter(Boolean)
                  .join(", ")}
              />
            );
          })}
        </Card>
      ))}
    </>
  );
}
