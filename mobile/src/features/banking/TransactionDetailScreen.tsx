// Y-02-T09: a spend / receive money transaction (route /bank-transactions/<id>, GET
// bank-transactions/<id>): kind, status, date, bank account, contact, reference, lines (account,
// description, tax code, net, tax), totals, the journal number and — when it was posted past a
// negative-balance warning (F-07) — who gave which reason.
import { useLocalSearchParams } from "expo-router";
import { ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { AmountText, Card, SkeletonList, StatusChip, Text, useTheme } from "@/ui";

import { Field } from "./AccountTransactionsScreen";
import { useBankTransaction } from "./queries";

export function TransactionDetailScreen() {
  const theme = useTheme();
  const t = useT("mobileBanking.detail");
  const { id } = useLocalSearchParams<{ id: string }>();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const f = useFormat(activeOrg?.time_zone);
  const txn = useBankTransaction(orgId, id ?? "");

  if (txn.isPending) {
    return (
      <View style={{ padding: theme.space["4"] }}>
        <Card testID="transaction-loading">
          <SkeletonList rows={5} />
        </Card>
      </View>
    );
  }
  if (txn.isError || !txn.data) {
    return (
      <QueryErrorView
        error={txn.error}
        org={orgId}
        onRetry={() => void txn.refetch()}
        retrying={txn.isFetching}
      />
    );
  }
  const d = txn.data;
  const spend = d.kind === "spend";
  return (
    <ScrollView
      testID="transaction-detail"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Card>
        <View style={{ flexDirection: "row", gap: theme.space["2"], alignItems: "center" }}>
          <Text variant="subheading" accessibilityRole="header" style={{ flexShrink: 1 }}>
            {spend ? t("spend") : t("receive")}
          </Text>
          <StatusChip
            testID="transaction-status"
            tone={d.status === "voided" ? "neutral" : "success"}
            label={d.status === "voided" ? t("voided") : t("posted")}
          />
        </View>
        <AmountText value={spend ? `-${d.total}` : d.total} variant="amountLarge" sign="always" />
        <Field label={t("date")} value={f.date(d.date)} />
        <Field label={t("bankAccount")} value={d.bank_account.name} />
        {d.contact ? <Field label={t("contact")} value={d.contact.name} /> : null}
        {d.reference ? <Field label={t("reference")} value={d.reference} /> : null}
        {d.journal ? <Field label={t("journal")} value={d.journal.number} /> : null}
      </Card>
      {d.lines && d.lines.length > 0 ? (
        <Card>
          <Text variant="bodyStrong" accessibilityRole="header">
            {t("lines")}
          </Text>
          {d.lines.map((line) => (
            <View key={line.line} testID={`transaction-line-${line.line}`} style={{ gap: 2 }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                <Text style={{ flexShrink: 1 }}>
                  {[line.account.code, line.description].filter(Boolean).join(" · ")}
                </Text>
                <AmountText value={line.amount} />
              </View>
              {line.tax_code ? (
                <Text variant="caption" tone="muted">
                  {t("lineTax", { code: line.tax_code, amount: f.money(line.tax_amount) })}
                </Text>
              ) : null}
            </View>
          ))}
          <View style={{ height: 1, backgroundColor: theme.colors.border.default }} />
          <Totals label={t("subtotal")} value={d.subtotal} />
          <Totals label={t("tax")} value={d.tax_total} />
          <Totals label={t("total")} value={d.total} strong />
        </Card>
      ) : null}
      {d.override ? (
        <Card testID="transaction-override" tone="subtle">
          <Text variant="bodyStrong">{t("overrideTitle")}</Text>
          <Text tone="muted">
            {t("overrideBody", { by: d.override.by, reason: d.override.reason })}
          </Text>
        </Card>
      ) : null}
    </ScrollView>
  );
}

function Totals({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
      <Text tone={strong ? "default" : "muted"} variant={strong ? "bodyStrong" : "body"}>
        {label}
      </Text>
      <AmountText value={value} variant={strong ? "bodyStrong" : "amount"} />
    </View>
  );
}
