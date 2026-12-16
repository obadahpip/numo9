// Y-02-T35: Tax payments status (G-09) — what the organisation owes by registration and period
// (GST/HST, QST, payroll source deductions, corporate instalments), the due-date countdown, the
// status chips with the web's words (initiated / submitted / confirmed / failed…), and for a paid
// period its confirmation number. Read-only: "Pay on web" opens the web's pay review for the
// amount (expo-web-browser) — the payment is confirmed and audited there. Without the Tax product
// the screen is a GatedCard ("Included in Tax"), never a redirect.
//
// Data: GET /o/{org}/tax-payments/obligations/ (tabs, counts, owing total — server figures) and
// GET /o/{org}/tax-payments/payments/ (the confirmation number of each paid obligation).
import { useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { View } from "react-native";

import { useEntitlement } from "@/entitlements";
import { packagesWebUrl, QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { daysBetween, todayIn, useFormat } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Button,
  Card,
  EmptyState,
  GatedCard,
  SegmentedFilter,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { MoreScroll, SectionTitle, useSpokenAmount } from "../more/layout";
import { openWeb, WEB_PATHS } from "../more/web";
import {
  confirmedByObligation,
  obligationsKey,
  useObligations,
  usePayments,
  type Obligation,
  type Payment,
  type Tab,
} from "./api";
import { statusKey, statusTone } from "./status";

const TABS: readonly Tab[] = ["owing", "scheduled", "in_progress", "paid"];
const TAB_KEYS: Record<Tab, string> = {
  owing: "owing",
  scheduled: "scheduled",
  in_progress: "inProgress",
  paid: "paid",
};

export function TaxPaymentsScreen() {
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const t = useT("mobileMore.taxes");
  const entitlement = useEntitlement("tax.payments.read");
  const gated = entitlement.state === "gated";
  const obligations = useObligations(org, !gated);
  const payments = usePayments(org, !gated);
  const updated = useLastUpdated(org ? obligationsKey(org) : null);
  const [tab, setTab] = useState<Tab>("owing");
  const confirmed = useMemo(() => confirmedByObligation(payments.data ?? []), [payments.data]);

  if (gated) {
    return (
      <MoreScroll testID="tax-payments">
        <GatedCard
          testID="tax-payments-gated"
          product={entitlement.productName ?? "Tax"}
          feature={t("feature")}
          webUrl={packagesWebUrl(org)}
        />
      </MoreScroll>
    );
  }

  const data = obligations.data;
  const rows = data ? data.results.filter((row) => row.tab === tab) : [];
  return (
    <MoreScroll
      testID="tax-payments"
      refreshing={obligations.isRefetching}
      onRefresh={() => {
        void obligations.refetch();
        void payments.refetch();
      }}
      updatedLabel={updated.label}
    >
      {obligations.isPending ? (
        <Card testID="tax-payments-loading">
          <SkeletonList rows={4} />
        </Card>
      ) : obligations.isError && !data ? (
        <QueryErrorView
          error={obligations.error}
          org={org}
          onRetry={() => void obligations.refetch()}
          retrying={obligations.isFetching}
        />
      ) : data ? (
        <>
          <OwingCard total={data.owing_total} count={data.counts.owing} />
          {data.gated.map((gate) => (
            <Text key={gate.feature} tone="muted" testID={`tax-payments-hidden-${gate.product}`}>
              {t("payrollHidden", { count: gate.hidden, product: gate.product_name })}
            </Text>
          ))}
          <SegmentedFilter
            testID="tax-tabs"
            accessibilityLabel={t("tabsLabel")}
            value={tab}
            onChange={setTab}
            options={TABS.map((value) => ({
              value,
              label: t(`tab.${TAB_KEYS[value]}`),
              count: data.counts[value],
            }))}
          />
          {rows.length === 0 ? (
            <EmptyState
              testID={`tax-empty-${tab}`}
              icon="success"
              title={t("emptyTitle")}
              body={t(`empty.${TAB_KEYS[tab]}`)}
            />
          ) : (
            groups(rows).map(([title, items]) => (
              <View key={title} style={{ gap: 8 }}>
                <SectionTitle>{title}</SectionTitle>
                {items.map((row) => (
                  <ObligationCard
                    key={row.id}
                    row={row}
                    org={org as string}
                    timeZone={activeOrg?.time_zone}
                    confirmed={confirmed.get(row.id) ?? null}
                    canPay={data.can.initiate}
                  />
                ))}
              </View>
            ))
          )}
        </>
      ) : null}
    </MoreScroll>
  );

  /** Rows grouped by registration (kind + program account), in the server's due-date order. */
  function groups(items: readonly Obligation[]): [string, Obligation[]][] {
    const found = new Map<string, Obligation[]>();
    for (const row of items) {
      const kind = t("kindLabel", { kind: row.kind });
      const title = row.program_account
        ? t("groupTitle", { kind, account: row.program_account })
        : kind;
      found.set(title, [...(found.get(title) ?? []), row]);
    }
    return [...found.entries()];
  }
}

function OwingCard({ total, count }: { total: string; count: number }) {
  const t = useT("mobileMore.taxes");
  const spoken = useSpokenAmount();
  return (
    <Card testID="tax-owing">
      <View
        accessible
        accessibilityLabel={`${t("owingNow")}: ${spoken(total)}. ${t("owingCount", { count })}`}
      >
        <Text variant="caption" tone="muted">
          {t("owingNow")}
        </Text>
        <AmountText value={total} variant="amountLarge" testID="tax-owing-total" />
        <Text tone="muted">{t("owingCount", { count })}</Text>
      </View>
    </Card>
  );
}

function ObligationCard({
  row,
  org,
  timeZone,
  confirmed,
  canPay,
}: {
  row: Obligation;
  org: string;
  timeZone?: string;
  confirmed: Payment | null;
  canPay: boolean;
}) {
  const theme = useTheme();
  const t = useT("mobileMore.taxes");
  const f = useFormat(timeZone);
  const router = useRouter();
  const online = useOnlineAction();
  const spoken = useSpokenAmount();
  const payment = row.in_flight;
  const status = payment ? payment.status : row.status;
  const statusLabel = t(`status.${statusKey(status)}`);
  const amount = payment ? payment.amount : row.tab === "paid" ? row.amount_paid : row.balance;
  const period =
    row.period_start && row.period_end
      ? t("period", { from: f.date(row.period_start), to: f.date(row.period_end) })
      : row.period_end
        ? t("periodEnd", { date: f.date(row.period_end) })
        : null;
  const days = daysBetween(todayIn(f.timeZone), row.due_date);
  const countdown =
    row.tab === "paid" ? null : days < 0 ? t("overdue", { days: -days }) : t("due", { days });
  // A payable row (nothing in flight) never opens: its button is the action.
  const target = payment?.id ?? (row.tab === "paid" ? (confirmed?.id ?? null) : null);
  const open = target ? () => router.push(`/tax-payments/${target}`) : undefined;
  const label = [
    row.label,
    period,
    spoken(amount),
    statusLabel,
    countdown,
    confirmed?.confirmation_no ? t("confirmation", { number: confirmed.confirmation_no }) : null,
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <Card
      testID={`tax-obligation-${row.id}`}
      onPress={open}
      accessibilityLabel={open ? label : undefined}
      accessibilityHint={open ? t("rowHint") : undefined}
    >
      <View
        accessible={!open}
        accessibilityLabel={open ? undefined : label}
        style={{ gap: theme.space["1"] }}
      >
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
          <View style={{ flex: 1, minWidth: 160 }}>
            <Text variant="bodyStrong">{row.label}</Text>
            {period ? <Text tone="muted">{period}</Text> : null}
          </View>
          <AmountText value={amount} variant="amount" testID={`tax-amount-${row.id}`} />
        </View>
        <View
          style={{
            flexDirection: "row",
            flexWrap: "wrap",
            alignItems: "center",
            gap: theme.space["2"],
          }}
        >
          <StatusChip
            testID={`tax-status-${row.id}`}
            label={statusLabel}
            tone={statusTone(status)}
          />
          {countdown ? (
            <Text
              testID={`tax-due-${row.id}`}
              tone={days < 0 ? "danger" : days <= 7 ? "warning" : "muted"}
            >
              {countdown}
            </Text>
          ) : null}
          {row.tab !== "paid" ? (
            <Text tone="muted">{t("dueOn", { date: f.date(row.due_date) })}</Text>
          ) : null}
        </View>
        {row.tab === "paid" ? (
          <Text testID={`tax-confirmation-${row.id}`} variant="label">
            {confirmed?.confirmation_no
              ? t("confirmation", { number: confirmed.confirmation_no })
              : t("noConfirmation")}
          </Text>
        ) : null}
      </View>
      {row.payable && canPay ? (
        <Button
          testID={`tax-pay-${row.id}`}
          label={t("payOnWeb")}
          icon="external"
          variant="secondary"
          accessibilityHint={t("payOnWebHint")}
          disabledReason={online.disabledReason}
          onPress={online.guard(() => openWeb(WEB_PATHS.payObligation(org, row.id)))}
          style={{ marginTop: theme.space["3"] }}
        />
      ) : null}
    </Card>
  );
}
