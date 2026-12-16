// Y-02-T39: Loan detail [v2.1] — the loan's balance (GL, GET /finance/loans/{id}), the summary of
// its amortisation schedule (total interest over the term, total of payments, payoff date,
// payments left) and the schedule itself split into past payments (posted lines, newest first)
// and upcoming payments, each line with its payment, principal / interest split and balance after.
// Figures straight from GET /finance/loans/{id}/schedule (FN-02) — nothing is recomputed here, so
// every line matches the web schedule to the cent (tie-out test on the API fixture).
import { useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { View } from "react-native";

import { useEntitlement } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import {
  AmountText,
  Button,
  Card,
  GatedCard,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { FieldLine, MoreScroll, SectionTitle, useSpokenAmount } from "../more/layout";
import {
  splitSchedule,
  useLoan,
  useLoanSchedule,
  type LoanDetail,
  type LoanSchedule,
  type ScheduleLine,
} from "./api";

/** Upcoming lines shown before "Show N more". */
export const UPCOMING_SHOWN = 12;

export function LoanDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { activeOrg } = useShell();
  const t = useT("mobileMore.loans");
  const entitlement = useEntitlement("finance.loans.read");
  const org = entitlement.state === "gated" ? null : (activeOrg?.id ?? null);
  const loan = useLoan(org, id);
  const schedule = useLoanSchedule(org, id);

  if (entitlement.state === "gated") {
    return (
      <MoreScroll testID="loan">
        <GatedCard
          testID="loan-gated"
          product={entitlement.productName ?? "Finance"}
          feature={t("feature")}
        />
      </MoreScroll>
    );
  }
  const failed = loan.isError ? loan : schedule.isError ? schedule : null;
  return (
    <MoreScroll
      testID="loan"
      refreshing={loan.isRefetching || schedule.isRefetching}
      onRefresh={() => {
        void loan.refetch();
        void schedule.refetch();
      }}
    >
      {failed && !(loan.data && schedule.data) ? (
        <QueryErrorView
          error={failed.error}
          org={org}
          onRetry={() => {
            void loan.refetch();
            void schedule.refetch();
          }}
          retrying={loan.isFetching || schedule.isFetching}
        />
      ) : loan.data && schedule.data ? (
        <LoanBody loan={loan.data} schedule={schedule.data} timeZone={activeOrg?.time_zone} />
      ) : (
        <Card testID="loan-loading">
          <SkeletonList rows={6} />
        </Card>
      )}
    </MoreScroll>
  );
}

function LoanBody({
  loan,
  schedule,
  timeZone,
}: {
  loan: LoanDetail;
  schedule: LoanSchedule;
  timeZone?: string;
}) {
  const theme = useTheme();
  const t = useT("mobileMore.loans");
  const f = useFormat(timeZone);
  const [showAll, setShowAll] = useState(false);
  const { summary } = schedule;
  const currency = schedule.currency;
  const { past, upcoming } = splitSchedule(schedule.lines);
  const shownUpcoming = showAll ? upcoming : upcoming.slice(0, UPCOMING_SHOWN);
  const rate = f.percent(schedule.nominal_annual_rate, { points: true, maxFractionDigits: 2 });

  return (
    <>
      <Card testID="loan-summary">
        <View style={{ gap: theme.space["2"] }}>
          <Text variant="bodyStrong">{loan.label}</Text>
          {loan.contact ? <Text tone="muted">{loan.contact.name}</Text> : null}
          <Text variant="caption" tone="muted">
            {t("balance")}
          </Text>
          <AmountText
            value={loan.balance ?? "0.00"}
            currency={currency}
            variant="amountLarge"
            testID="loan-balance"
          />
          <Text tone="muted">{t("rate", { rate })}</Text>
          {loan.principal ? (
            <FieldLine label={t("principalPart")} testID="loan-principal">
              <AmountText value={loan.principal} currency={currency} variant="bodyStrong" />
            </FieldLine>
          ) : null}
        </View>
      </Card>

      {schedule.kind === "revolving" ? (
        <Card tone="subtle" testID="loan-revolving">
          <Text>{t("revolving")}</Text>
        </Card>
      ) : (
        <>
          <Card testID="loan-totals">
            <FieldLine label={t("totalInterest")} testID="loan-total-interest">
              <AmountText
                value={summary.total_interest ?? "0.00"}
                currency={currency}
                variant="bodyStrong"
              />
            </FieldLine>
            <FieldLine label={t("totalPaid")} testID="loan-total-paid">
              <AmountText
                value={summary.total_paid ?? "0.00"}
                currency={currency}
                variant="bodyStrong"
              />
            </FieldLine>
            {summary.payoff_date ? (
              <FieldLine label={t("payoffDate")} testID="loan-payoff">
                {f.date(summary.payoff_date)}
              </FieldLine>
            ) : null}
            <Text tone="muted" testID="loan-remaining">
              {t("remaining", { count: summary.remaining_payments })}
            </Text>
          </Card>

          <Card padded={false} testID="loan-past">
            <View style={{ padding: theme.space["4"], paddingBottom: 0 }}>
              <SectionTitle>{t("pastTitle")}</SectionTitle>
            </View>
            {past.length === 0 ? (
              <Text tone="muted" style={{ padding: theme.space["4"] }}>
                {t("pastEmpty")}
              </Text>
            ) : (
              past.map((line) => (
                <LineRow key={line.n} line={line} currency={currency} timeZone={timeZone} />
              ))
            )}
          </Card>

          <Card padded={false} testID="loan-upcoming">
            <View style={{ padding: theme.space["4"], paddingBottom: 0 }}>
              <SectionTitle>{t("upcomingTitle")}</SectionTitle>
            </View>
            {shownUpcoming.map((line) => (
              <LineRow key={line.n} line={line} currency={currency} timeZone={timeZone} />
            ))}
            {upcoming.length > shownUpcoming.length ? (
              <View style={{ padding: theme.space["4"] }}>
                <Button
                  testID="loan-show-all"
                  variant="ghost"
                  label={t("showAll", { count: upcoming.length - shownUpcoming.length })}
                  onPress={() => setShowAll(true)}
                />
              </View>
            ) : null}
          </Card>
        </>
      )}
    </>
  );
}

function LineRow({
  line,
  currency,
  timeZone,
}: {
  line: ScheduleLine;
  currency: string;
  timeZone?: string;
}) {
  const theme = useTheme();
  const t = useT("mobileMore.loans");
  const f = useFormat(timeZone);
  const spoken = useSpokenAmount();
  const date = f.date(line.date);
  const zero = "0.00";
  return (
    <View
      testID={`loan-line-${line.n}`}
      accessible
      accessibilityLabel={t("rowLabel", {
        n: line.n,
        date,
        payment: spoken(line.payment ?? zero, currency),
        principal: spoken(line.principal ?? zero, currency),
        interest: spoken(line.interest ?? zero, currency),
        closing: spoken(line.closing ?? zero, currency),
      })}
      style={{
        paddingHorizontal: theme.space["4"],
        paddingVertical: theme.space["3"],
        borderTopWidth: 1,
        borderTopColor: theme.colors.border.default,
        gap: theme.space["1"],
      }}
    >
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
        <Text variant="bodyStrong" style={{ flex: 1, minWidth: 140 }}>
          {t("row", { n: line.n, date })}
        </Text>
        {line.status !== "posted" && line.status !== "scheduled" ? (
          <StatusChip label={t("skipped")} tone="neutral" />
        ) : null}
        <AmountText
          value={line.payment ?? zero}
          currency={currency}
          variant="bodyStrong"
          testID={`loan-line-${line.n}-payment`}
        />
      </View>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["3"] }}>
        <Split
          label={t("principalPart")}
          value={line.principal ?? zero}
          currency={currency}
          testID={`loan-line-${line.n}-principal`}
        />
        <Split
          label={t("interestPart")}
          value={line.interest ?? zero}
          currency={currency}
          testID={`loan-line-${line.n}-interest`}
        />
        <Split
          label={t("closing")}
          value={line.closing ?? zero}
          currency={currency}
          testID={`loan-line-${line.n}-closing`}
        />
      </View>
    </View>
  );
}

function Split({
  label,
  value,
  currency,
  testID,
}: {
  label: string;
  value: string;
  currency: string;
  testID: string;
}) {
  return (
    <View>
      <Text variant="caption" tone="muted">
        {label}
      </Text>
      <AmountText value={value} currency={currency} variant="caption" testID={testID} />
    </View>
  );
}
