// Y-02-T23: the contact card (route /customers/[id]) — name, email, phone, billing address; the
// balance owing and the overdue part from the contact's receivables (the server's AR aging row
// for the contact: the card's balance IS the aging report's total for them), the aging buckets;
// "Share statement" saves the outstanding statement PDF on the phone and opens the share sheet;
// "New invoice" starts an invoice.
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useState, type ReactNode } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { ApiError } from "@/api";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useApi } from "@/shell/api";
import { AmountText, Button, Card, SkeletonList, Text, useTheme } from "@/ui";

import { saveStatementPdf, sharePdf } from "../invoices/device";
import { invoiceRoutes } from "../invoices/navigation";
import { fetchStatementPdf, useContact, useReceivables, type Receivables } from "./api";

export function CustomerCardScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.customers");
  const tProvince = useT("mobileInvoices.province");
  const params = useLocalSearchParams<{ id?: string }>();
  const id = typeof params.id === "string" ? params.id : null;
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const contact = useContact(orgId, id);
  const receivables = useReceivables(orgId, id);
  const router = useRouter();
  const data = contact.data;

  let content: ReactNode;
  if (contact.isPending) {
    content = (
      <View testID="customer-loading" style={{ padding: theme.space["4"] }}>
        <SkeletonList rows={5} />
      </View>
    );
  } else if (!data) {
    content = (
      <View style={{ padding: theme.space["4"] }}>
        <QueryErrorView
          testID="customer-error"
          error={contact.error}
          org={orgId}
          onRetry={() => void contact.refetch()}
          retrying={contact.isFetching}
        />
      </View>
    );
  } else {
    const billing = data.addresses.find((a) => a.kind === "billing");
    const address = billing
      ? [
          billing.line1,
          billing.line2,
          [billing.city, billing.province ? tProvince("name", { code: billing.province }) : ""]
            .filter(Boolean)
            .join(", "),
          billing.postal_code,
        ]
          .filter(Boolean)
          .join("\n")
      : "";
    content = (
      <ScrollView
        testID="customer-card"
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
        refreshControl={
          <RefreshControl
            refreshing={contact.isRefetching || receivables.isRefetching}
            onRefresh={() => {
              void contact.refetch();
              void receivables.refetch();
            }}
            accessibilityLabel={t("refresh")}
          />
        }
      >
        <Card testID="customer-header">
          <View style={{ gap: theme.space["2"] }}>
            <Text variant="title" accessibilityRole="header">
              {data.display_name}
            </Text>
            {data.number ? <Text tone="muted">{data.number}</Text> : null}
            {data.email ? <Field label={t("email")} value={data.email} /> : null}
            {data.phone ? <Field label={t("phone")} value={data.phone} /> : null}
            {address ? <Field label={t("address")} value={address} /> : null}
            {data.credit_hold ? (
              <Text tone="warning" testID="customer-credit-hold">
                {t("creditHold")}
              </Text>
            ) : null}
          </View>
        </Card>
        <BalanceCard
          receivables={receivables.data}
          loading={receivables.isPending}
          error={receivables.data ? null : receivables.error}
          onRetry={() => void receivables.refetch()}
          orgId={orgId}
        />
        {id && orgId ? (
          <StatementButton orgId={orgId} contactId={id} receivables={receivables.data} />
        ) : null}
        <Button
          testID="customer-new-invoice"
          variant="secondary"
          icon="plus"
          label={t("newInvoice")}
          onPress={() => router.push(invoiceRoutes.create())}
        />
      </ScrollView>
    );
  }
  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <Stack.Screen options={{ title: data?.display_name ?? "" }} />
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

function BalanceCard({
  receivables,
  loading,
  error,
  onRetry,
  orgId,
}: {
  receivables: Receivables | undefined;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  orgId: string | null;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.customers");
  const f = useFormat();
  if (loading) {
    return (
      <Card testID="customer-balance-loading">
        <SkeletonList rows={2} />
      </Card>
    );
  }
  if (!receivables) {
    return (
      <QueryErrorView
        testID="customer-balance-error"
        error={error}
        org={orgId}
        onRetry={onRetry}
        compact
      />
    );
  }
  const c = receivables.currency;
  const overdue = /[1-9]/.test(receivables.overdue);
  return (
    <Card testID="customer-balance">
      <View style={{ gap: theme.space["3"] }}>
        <Text variant="subheading" accessibilityRole="header">
          {t("balanceTitle")}
        </Text>
        <View
          testID="customer-balance-owing"
          style={{ flexDirection: "row", justifyContent: "space-between", gap: theme.space["2"] }}
        >
          <Text variant="bodyStrong">{t("owing")}</Text>
          <AmountText value={receivables.balance} currency={c} variant="amountLarge" />
        </View>
        <View
          testID="customer-balance-overdue"
          style={{ flexDirection: "row", justifyContent: "space-between", gap: theme.space["2"] }}
        >
          <Text tone={overdue ? "danger" : "default"}>{t("overdue")}</Text>
          <AmountText value={receivables.overdue} currency={c} />
        </View>
        {receivables.buckets.map((bucket) => (
          <View
            key={bucket.key}
            testID={`customer-bucket-${bucket.key}`}
            style={{ flexDirection: "row", justifyContent: "space-between", gap: theme.space["2"] }}
          >
            <Text variant="caption" tone="muted">
              {bucket.label}
            </Text>
            <AmountText value={bucket.amount} currency={c} variant="caption" />
          </View>
        ))}
        <Text variant="caption" tone="muted">
          {t("asOf", { date: f.date(receivables.as_of), count: receivables.open_documents })}
        </Text>
      </View>
    </Card>
  );
}

function StatementButton({
  orgId,
  contactId,
  receivables,
}: {
  orgId: string;
  contactId: string;
  receivables: Receivables | undefined;
}) {
  const t = useT("mobileInvoices.customers");
  const api = useApi();
  const online = useOnlineAction();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const asOf = receivables?.as_of ?? new Date().toISOString().slice(0, 10);
  const share = online.guard(() => {
    setBusy(true);
    setError(null);
    void fetchStatementPdf(api, orgId, contactId, asOf)
      .then((bytes) => saveStatementPdf(contactId, asOf, bytes))
      .then((saved) => sharePdf(saved, t("statementTitle")))
      .catch((failure: unknown) =>
        setError(failure instanceof ApiError ? failure.message : t("statementFailed")),
      )
      .finally(() => setBusy(false));
  });
  return (
    <View>
      <Button
        testID="customer-statement"
        icon="document"
        label={t("shareStatement")}
        loading={busy}
        disabledReason={online.disabledReason}
        onPress={share}
      />
      {error ? (
        <Text tone="danger" testID="customer-statement-error" accessibilityRole="alert">
          {error}
        </Text>
      ) : null}
    </View>
  );
}
