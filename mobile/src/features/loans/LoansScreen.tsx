// Y-02-T38: Loans [v2.1] — one card per loan: balance (the GL liability the FN-03 postings
// reduce), rate, next payment date and amount, a progress bar of the principal repaid, interest
// this financial year. Every figure is the backend's (GET /api/v1/mobile/loans); the bar's width
// is the server's `progress` ratio. Gated without the Finance product (GatedCard, no web link).
import { useRouter } from "expo-router";
import { View } from "react-native";

import { useEntitlement } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Card,
  EmptyState,
  GatedCard,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { FieldLine, MoreScroll, useSpokenAmount } from "../more/layout";
import { loansKey, useLoanCards, type LoanCard } from "./api";

export function LoansScreen() {
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const t = useT("mobileMore.loans");
  const entitlement = useEntitlement("finance.loans.read");
  const gated = entitlement.state === "gated";
  const loans = useLoanCards(org, !gated);
  const updated = useLastUpdated(org ? loansKey(org) : null);

  if (gated) {
    return (
      <MoreScroll testID="loans">
        <GatedCard
          testID="loans-gated"
          product={entitlement.productName ?? "Finance"}
          feature={t("feature")}
        />
      </MoreScroll>
    );
  }
  return (
    <MoreScroll
      testID="loans"
      refreshing={loans.isRefetching}
      onRefresh={() => void loans.refetch()}
      updatedLabel={updated.label}
    >
      {loans.isPending ? (
        <Card testID="loans-loading">
          <SkeletonList rows={4} />
        </Card>
      ) : loans.isError && !loans.data ? (
        <QueryErrorView
          error={loans.error}
          org={org}
          onRetry={() => void loans.refetch()}
          retrying={loans.isFetching}
        />
      ) : loans.data && loans.data.loans.length === 0 ? (
        <EmptyState testID="loans-empty" icon="wallet" title={t("emptyTitle")} body={t("empty")} />
      ) : loans.data ? (
        loans.data.loans.map((loan) => (
          <LoanCardView key={loan.id} loan={loan} timeZone={activeOrg?.time_zone} />
        ))
      ) : null}
    </MoreScroll>
  );
}

function LoanCardView({ loan, timeZone }: { loan: LoanCard; timeZone?: string }) {
  const theme = useTheme();
  const t = useT("mobileMore.loans");
  const f = useFormat(timeZone);
  const router = useRouter();
  const spoken = useSpokenAmount();
  const rate = f.percent(loan.nominal_annual_rate, { points: true, maxFractionDigits: 2 });
  const next =
    loan.next_payment && loan.next_payment_date
      ? { amount: loan.next_payment, date: f.date(loan.next_payment_date) }
      : null;
  const share = loan.progress !== null ? f.percent(loan.progress, { maxFractionDigits: 0 }) : null;
  // The register's label often names the lender already ("Vehicle loan — RBC Royal Bank").
  const lender = loan.lender && !loan.label.includes(loan.lender) ? loan.lender : null;
  const label = [
    loan.label,
    lender,
    `${t("balance")} ${spoken(loan.balance, loan.currency)}`,
    t("rate", { rate }),
    `${t("nextPayment")}: ${
      next
        ? t("nextPaymentValue", { amount: spoken(next.amount, loan.currency), date: next.date })
        : t("noNextPayment")
    }`,
    `${t("interestYtd")}: ${spoken(loan.interest_ytd, loan.currency)}`,
    share ? t("progress", { percent: share }) : null,
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <Card
      testID={`loan-card-${loan.id}`}
      onPress={() => router.push(`/loans/${loan.id}`)}
      accessibilityLabel={label}
      accessibilityHint={t("cardHint")}
    >
      <View style={{ gap: theme.space["2"] }}>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
          <View style={{ flex: 1, minWidth: 160 }}>
            <Text variant="bodyStrong">{loan.label}</Text>
            {lender ? <Text tone="muted">{lender}</Text> : null}
          </View>
          {loan.status !== "active" ? (
            <StatusChip label={t("status", { status: loan.status })} tone="neutral" />
          ) : null}
          {loan.direction === "lent" ? <StatusChip label={t("lent")} tone="info" /> : null}
          {loan.is_revolving ? <StatusChip label={t("lineOfCredit")} tone="neutral" /> : null}
        </View>
        <View>
          <Text variant="caption" tone="muted">
            {t("balance")}
          </Text>
          <AmountText
            value={loan.balance}
            currency={loan.currency}
            variant="amountLarge"
            testID={`loan-balance-${loan.id}`}
          />
          <Text tone="muted">{t("rate", { rate })}</Text>
        </View>
        {loan.progress !== null && share ? (
          <ProgressBar
            ratio={loan.progress}
            label={t("progress", { percent: share })}
            testID={`loan-progress-${loan.id}`}
          />
        ) : null}
        <FieldLine label={t("nextPayment")} testID={`loan-next-${loan.id}`}>
          {next ? (
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["1"] }}>
              <AmountText value={next.amount} currency={loan.currency} variant="bodyStrong" />
              <Text variant="bodyStrong">{t("nextPaymentOn", { date: next.date })}</Text>
            </View>
          ) : (
            t("noNextPayment")
          )}
        </FieldLine>
        <FieldLine label={t("interestYtd")}>
          <AmountText
            value={loan.interest_ytd}
            currency={loan.currency}
            variant="bodyStrong"
            testID={`loan-interest-${loan.id}`}
          />
        </FieldLine>
      </View>
    </Card>
  );
}

/** A bar filled to the server's ratio ("0.1250"), with its sentence under it. */
export function ProgressBar({
  ratio,
  label,
  testID,
}: {
  ratio: string;
  label: string;
  testID?: string;
}) {
  const theme = useTheme();
  const value = Math.min(Math.max(Number(ratio), 0), 1);
  return (
    <View
      testID={testID}
      accessible
      accessibilityRole="progressbar"
      accessibilityLabel={label}
      accessibilityValue={{ min: 0, max: 100, now: Math.round(value * 100) }}
      style={{ gap: theme.space["1"] }}
    >
      <View
        style={{
          height: 8,
          borderRadius: theme.radius.full,
          backgroundColor: theme.colors.surface.muted,
          overflow: "hidden",
        }}
      >
        <View
          testID={testID ? `${testID}-fill` : undefined}
          style={{
            width: `${value * 100}%`,
            height: "100%",
            backgroundColor: theme.colors.surface.accent,
          }}
        />
      </View>
      <Text variant="caption" tone="muted">
        {label}
      </Text>
    </View>
  );
}
