// Y-02-T22: a quote, read-only (route /quotes/[id]) — number and title, the web's status chip,
// customer, dates (quote date, expiry), lines (optional / not chosen lines marked; only counted
// lines make the total, D-02-T03), totals, what happened (accepted by, declined with the reason,
// invoiced as …, superseded by …). Changing a quote is done on the web.
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import type { ReactNode } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { AmountText, Button, Card, ListRow, SkeletonList, StatusChip, Text, useTheme } from "@/ui";

import { invoiceRoutes } from "../invoices/navigation";
import { useQuote, useQuoteStatus, type QuoteDetail } from "./api";

function trim(value: string): string {
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
}

export function QuoteDetailScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.quotes");
  const params = useLocalSearchParams<{ id?: string }>();
  const id = typeof params.id === "string" ? params.id : null;
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const quote = useQuote(orgId, id);
  const data = quote.data;

  let content: ReactNode;
  if (quote.isPending) {
    content = (
      <View testID="quote-loading" style={{ padding: theme.space["4"] }}>
        <SkeletonList rows={6} />
      </View>
    );
  } else if (!data) {
    content = (
      <View style={{ padding: theme.space["4"] }}>
        <QueryErrorView
          testID="quote-error"
          error={quote.error}
          org={orgId}
          onRetry={() => void quote.refetch()}
          retrying={quote.isFetching}
        />
      </View>
    );
  } else {
    content = (
      <ScrollView
        testID="quote-detail"
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
        refreshControl={
          <RefreshControl
            refreshing={quote.isRefetching}
            onRefresh={() => void quote.refetch()}
            accessibilityLabel={t("title", { number: data.number })}
          />
        }
      >
        <QuoteHeader quote={data} />
        <QuoteLines quote={data} />
        <QuoteTotals quote={data} />
        <Text variant="caption" tone="muted" testID="quote-read-only">
          {t("readOnly")}
        </Text>
      </ScrollView>
    );
  }
  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <Stack.Screen options={{ title: data ? t("title", { number: data.number }) : "" }} />
      {content}
    </View>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  const theme = useTheme();
  return (
    <View accessible accessibilityLabel={`${label}, ${value}`} style={{ gap: theme.space["0-5"] }}>
      <Text variant="caption" tone="muted">
        {label}
      </Text>
      <Text>{value}</Text>
    </View>
  );
}

function QuoteHeader({ quote }: { quote: QuoteDetail }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.quotes");
  const f = useFormat();
  const router = useRouter();
  const status = useQuoteStatus()(quote.status);
  const outcome = (() => {
    if (quote.status === "accepted" && quote.acceptance)
      return t("acceptedBy", {
        name: quote.acceptance.typed_name,
        date: f.date(quote.acceptance.accepted_at),
      });
    if (quote.status === "declined")
      return t("declined", { reason: quote.decline_reason || "none" });
    if (quote.status === "expired") return t("expiredOn", { date: f.date(quote.expiry_date) });
    return null;
  })();
  return (
    <Card testID="quote-header">
      <View style={{ gap: theme.space["2"] }}>
        <Text variant="title" accessibilityRole="header">
          {t("title", { number: quote.number })}
        </Text>
        {quote.title ? <Text variant="bodyStrong">{quote.title}</Text> : null}
        <View style={{ flexDirection: "row" }}>
          <StatusChip testID="quote-status" label={status.label} tone={status.tone} />
        </View>
        {outcome ? (
          <Text testID="quote-outcome" tone="muted">
            {outcome}
          </Text>
        ) : null}
        <Field label={t("customer")} value={quote.customer.name} />
        <Field label={t("date")} value={f.date(quote.date)} />
        <Field label={t("expiry")} value={f.date(quote.expiry_date)} />
        {quote.reference ? <Field label={t("reference")} value={quote.reference} /> : null}
        {quote.invoice ? (
          <Button
            testID="quote-invoice"
            variant="secondary"
            label={t("openInvoice", { number: quote.invoice.number || "—" })}
            onPress={() => quote.invoice && router.push(invoiceRoutes.detail(quote.invoice.id))}
          />
        ) : null}
        {quote.superseded_by ? (
          <Text tone="muted" testID="quote-superseded">
            {t("supersededBy", { number: quote.superseded_by.number })}
          </Text>
        ) : null}
      </View>
    </Card>
  );
}

function QuoteLines({ quote }: { quote: QuoteDetail }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.quotes");
  const f = useFormat();
  return (
    <Card testID="quote-lines" padded={false}>
      <Text
        variant="subheading"
        accessibilityRole="header"
        style={{ paddingHorizontal: theme.space["4"], paddingTop: theme.space["4"] }}
      >
        {t("lines")}
      </Text>
      {quote.lines.map((line) => (
        <ListRow
          key={line.id}
          testID={`quote-line-${line.position}`}
          title={line.description || line.item?.name || "—"}
          subtitle={[
            t("lineDetail", {
              quantity: trim(line.quantity),
              price: f.money(line.unit_price, { currency: quote.currency }),
            }),
            line.is_optional ? t("optional") : "",
            line.counted ? "" : t("notCounted"),
          ]
            .filter(Boolean)
            .join(" · ")}
          value={<AmountText value={line.net} currency={quote.currency} />}
        />
      ))}
    </Card>
  );
}

function QuoteTotals({ quote }: { quote: QuoteDetail }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.quotes");
  const row = (label: string, value: string, strong = false, testID?: string) => (
    <View
      testID={testID}
      style={{ flexDirection: "row", justifyContent: "space-between", gap: theme.space["2"] }}
    >
      <Text variant={strong ? "bodyStrong" : "body"}>{label}</Text>
      <AmountText
        value={value}
        currency={quote.currency}
        variant={strong ? "amountLarge" : "amount"}
      />
    </View>
  );
  return (
    <Card testID="quote-totals">
      <View style={{ gap: theme.space["2"] }}>
        {row(t("subtotal"), quote.subtotal)}
        {/[1-9]/.test(quote.discount_total) ? row(t("discount"), `-${quote.discount_total}`) : null}
        {row(t("tax"), quote.tax_total)}
        {row(t("total"), quote.total, true, "quote-total")}
      </View>
    </Card>
  );
}
