// Y-02-T14: a superseded revision, read-only (route /invoices/[id]/revisions/[revision]) — the
// "Superseded" banner naming the revision that replaces it, the revision as issued (date, who,
// reason, total and tax) and what changed in the revision that replaced it. Nothing here can be
// edited, sent or paid; "Open 101-1" goes to the current revision. The current revision's
// number opens the detail screen instead (never a second copy of it).
import { Redirect, Stack, useLocalSearchParams, useRouter } from "expo-router";
import { ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { Button, Card, EmptyState, SkeletonList, StatusChip, Text, useTheme } from "@/ui";

import { useInvoice, useRevisions } from "./api";
import { Banner } from "./InvoiceDetailScreen";
import { invoiceRoutes } from "./navigation";
import { RevisionDiffRows } from "./RevisionHistorySheet";

export function SupersededRevisionScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.superseded");
  const tRev = useT("mobileInvoices.revisions");
  const f = useFormat();
  const router = useRouter();
  const params = useLocalSearchParams<{ id?: string; revision?: string }>();
  const id = typeof params.id === "string" ? params.id : null;
  const wanted = Number(params.revision);
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const revisions = useRevisions(orgId, id);
  const invoice = useInvoice(orgId, id);
  const list = revisions.data;

  if (!id) return null;
  if (revisions.isPending) {
    return (
      <View testID="superseded-loading" style={{ padding: theme.space["4"] }}>
        <SkeletonList rows={4} />
      </View>
    );
  }
  if (!list) {
    return (
      <View style={{ flex: 1, padding: theme.space["4"] }}>
        <QueryErrorView
          error={revisions.error}
          org={orgId}
          onRetry={() => void revisions.refetch()}
        />
      </View>
    );
  }
  const row = list.revisions.find((r) => r.revision === wanted);
  if (!row || !Number.isInteger(wanted)) {
    return (
      <View testID="superseded-not-found" style={{ flex: 1, justifyContent: "center" }}>
        <EmptyState icon="document" title={t("notFound", { revision: String(params.revision) })} />
      </View>
    );
  }
  if (row.current) return <Redirect href={invoiceRoutes.detail(id)} />;

  const current = list.revisions.find((r) => r.current) ?? list.revisions[0];
  const currentNumber = current?.number_display ?? list.number;
  const currency = invoice.data?.currency ?? "CAD";
  const money = (value: string) => f.money(value, { currency });
  const next = list.revisions.some((r) => r.revision === row.revision + 1)
    ? row.revision + 1
    : null;

  return (
    <ScrollView
      testID="superseded-revision"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Stack.Screen options={{ title: t("title", { number: row.number_display }) }} />
      <Card testID="superseded-banner">
        <View style={{ gap: theme.space["2"] }}>
          <StatusChip label={t("banner")} tone="warning" icon="warning" />
          <Text variant="title" accessibilityRole="header">
            {t("title", { number: row.number_display })}
          </Text>
          <Text>
            {t("bannerBody", {
              number: row.number_display,
              date: f.date(row.issued_on),
              current: currentNumber,
            })}
          </Text>
          <Button
            testID="superseded-open-current"
            label={t("openCurrent", { current: currentNumber })}
            onPress={() => router.replace(invoiceRoutes.detail(id))}
          />
        </View>
      </Card>
      <Banner icon="lock" text={t("readOnly")} testID="superseded-read-only" />
      <Card testID="superseded-summary">
        <View style={{ gap: theme.space["2"] }}>
          <Text>{tRev("row", { number: row.number_display, date: f.date(row.issued_on) })}</Text>
          {row.created_by ? <Text tone="muted">{tRev("by", { name: row.created_by })}</Text> : null}
          {row.reason ? <Text>{tRev("reason", { reason: row.reason })}</Text> : null}
          <Text variant="bodyStrong" testID="superseded-total">
            {tRev("total", { total: money(row.total), tax: money(row.tax_total) })}
          </Text>
        </View>
      </Card>
      <Button
        testID="superseded-pdf"
        variant="secondary"
        icon="document"
        label={t("pdf", { number: row.number_display })}
        onPress={() => router.push(invoiceRoutes.pdf(id, row.revision))}
      />
      {next !== null ? (
        <RevisionDiffRows orgId={orgId} invoiceId={id} revision={next} currency={currency} />
      ) : null}
    </ScrollView>
  );
}
