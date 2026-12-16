// Y-02-T35: one tax payment (route /tax-payments/:id — push and record links open it):
// amount, status chip (web words), what it pays, the confirmation number once confirmed, why it
// failed, and its status history — GET /o/{org}/tax-payments/payments/{id}. Read-only: "View on
// web" / "Try again on web" open the web payment page or the pay review (expo-web-browser).
import { useLocalSearchParams } from "expo-router";
import { View } from "react-native";

import { useEntitlement } from "@/entitlements";
import { packagesWebUrl, QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import {
  AmountText,
  Button,
  Card,
  GatedCard,
  ListRow,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { FieldLine, MoreScroll, SectionTitle } from "../more/layout";
import { openWeb, WEB_PATHS } from "../more/web";
import { usePayment, type PaymentDetail } from "./api";
import { statusKey, statusTone } from "./status";

export function TaxPaymentDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const t = useT("mobileMore.taxes");
  const entitlement = useEntitlement("tax.payments.read");
  const payment = usePayment(entitlement.state === "gated" ? null : org, id);

  if (entitlement.state === "gated") {
    return (
      <MoreScroll testID="tax-payment">
        <GatedCard
          testID="tax-payment-gated"
          product={entitlement.productName ?? "Tax"}
          feature={t("feature")}
          webUrl={packagesWebUrl(org)}
        />
      </MoreScroll>
    );
  }
  return (
    <MoreScroll
      testID="tax-payment"
      refreshing={payment.isRefetching}
      onRefresh={() => void payment.refetch()}
    >
      {payment.isPending ? (
        <Card testID="tax-payment-loading">
          <SkeletonList rows={4} />
        </Card>
      ) : payment.isError && !payment.data ? (
        <QueryErrorView
          error={payment.error}
          org={org}
          onRetry={() => void payment.refetch()}
          retrying={payment.isFetching}
        />
      ) : payment.data ? (
        <PaymentBody payment={payment.data} org={org as string} timeZone={activeOrg?.time_zone} />
      ) : null}
    </MoreScroll>
  );
}

function PaymentBody({
  payment,
  org,
  timeZone,
}: {
  payment: PaymentDetail;
  org: string;
  timeZone?: string;
}) {
  const theme = useTheme();
  const t = useT("mobileMore.taxes");
  const tDetail = useT("mobileMore.taxes.detail");
  const f = useFormat(timeZone);
  const online = useOnlineAction();
  const status = t(`status.${statusKey(payment.status)}`);
  const failed = payment.status === "failed" || payment.status === "cancelled";
  return (
    <>
      <Card testID="tax-payment-summary">
        <View style={{ gap: theme.space["2"] }}>
          <Text variant="caption" tone="muted">
            {payment.obligation.label}
          </Text>
          <AmountText
            value={payment.amount}
            currency={payment.currency}
            variant="amountLarge"
            testID="tax-payment-amount"
          />
          <View style={{ flexDirection: "row" }}>
            <StatusChip
              testID="tax-payment-status"
              label={status}
              tone={statusTone(payment.status)}
            />
          </View>
          <FieldLine label={t("confirmationLabel")} testID="tax-payment-confirmation">
            {payment.confirmation_no || t("noConfirmation")}
          </FieldLine>
          {payment.failure_reason ? (
            <FieldLine label={tDetail("failure")} testID="tax-payment-failure">
              <Text tone="danger">{payment.failure_reason}</Text>
            </FieldLine>
          ) : null}
          <FieldLine label={tDetail("dueDate")}>{f.date(payment.obligation.due_date)}</FieldLine>
          {payment.payment_date ? (
            <FieldLine label={tDetail("paymentDate")}>{f.date(payment.payment_date)}</FieldLine>
          ) : null}
          {payment.route_label ? (
            <FieldLine label={tDetail("route")}>{payment.route_label}</FieldLine>
          ) : null}
          {payment.source_account ? (
            <FieldLine label={tDetail("from")}>{payment.source_account.name}</FieldLine>
          ) : null}
        </View>
      </Card>
      <Button
        testID="tax-payment-web"
        label={failed ? tDetail("retryOnWeb") : tDetail("viewOnWeb")}
        icon="external"
        variant="secondary"
        accessibilityHint={t("payOnWebHint")}
        disabledReason={online.disabledReason}
        onPress={online.guard(() =>
          openWeb(
            failed
              ? WEB_PATHS.payObligation(org, payment.obligation.id)
              : WEB_PATHS.taxPayment(org, payment.id),
          ),
        )}
      />
      {payment.timeline.length > 0 ? (
        <Card padded={false} testID="tax-payment-timeline">
          <View style={{ padding: theme.space["4"], paddingBottom: 0 }}>
            <SectionTitle>{tDetail("timeline")}</SectionTitle>
          </View>
          {payment.timeline.map((event, index) => (
            <ListRow
              key={`${event.at}-${index}`}
              testID={`tax-payment-event-${index}`}
              title={t(`status.${statusKey(event.to)}`)}
              subtitle={[
                f.dateTime(event.at),
                event.actor ? tDetail("by", { name: event.actor.name }) : event.source_label,
                event.note || null,
              ]
                .filter(Boolean)
                .join(" · ")}
            />
          ))}
        </Card>
      ) : null}
    </>
  );
}
