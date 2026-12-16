// Y-02-T08: Bank accounts (More → Banking, route /banking) — every ledger bank, cash, credit-card,
// line-of-credit and loan account of the organisation with its ledger balance (GET bank-accounts,
// the web's own figures, F-01). An asset account below zero carries a "Negative" badge with the
// reason and the fix (Petty Cash −$994.17: cash on hand can't be negative); a card or line of
// credit reads "Owed". No account yet → a set-up prompt that opens the web (accounts are created
// there). Spend / Receive money buttons open the forms (Y-02-T10).
import { useRouter } from "expo-router";
import { Linking, RefreshControl, ScrollView, View } from "react-native";

import { resolveApiBaseUrl } from "@/api";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { isNegativeMoney, useFormat } from "@/format";
import { useT } from "@/i18n";
import { usePrivacyMode } from "@/privacy";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Button,
  Card,
  EmptyState,
  ListRow,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { bankingKey, useBankAccounts } from "./queries";
import type { BankAccountRow } from "./types";

/** The web page where bank accounts are added (frontend/src/app/o/[org]/banking). */
export function bankingWebUrl(org: string, baseUrl: string = resolveApiBaseUrl()): string {
  return `${baseUrl}/o/${encodeURIComponent(org)}/banking`;
}

/** The balance the person reads: the account's own currency when it is foreign. */
export function displayBalance(account: BankAccountRow): { value: string; currency: string } {
  return account.currency_balance != null
    ? { value: account.currency_balance, currency: account.currency }
    : { value: account.ledger_balance, currency: account.ledger_currency || "CAD" };
}

/** An asset (bank, cash) account below zero — liabilities read negative when owed (normal). */
export function isNegativeAsset(account: BankAccountRow): boolean {
  return !account.is_liability && isNegativeMoney(account.ledger_balance);
}

export function BankAccountsScreen() {
  const theme = useTheme();
  const t = useT("mobileBanking.accounts");
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const router = useRouter();
  const accounts = useBankAccounts(orgId);
  const updated = useLastUpdated(orgId ? bankingKey(orgId, "accounts") : null);
  const rows = (accounts.data ?? []).filter((a) => a.archived_at == null);

  return (
    <ScrollView
      testID="bank-accounts-screen"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      refreshControl={
        <RefreshControl
          refreshing={accounts.isRefetching}
          onRefresh={() => void accounts.refetch()}
          accessibilityLabel={t("refresh")}
        />
      }
    >
      {updated.label ? (
        <Text variant="caption" tone="muted">
          {updated.label}
        </Text>
      ) : null}
      {accounts.isPending ? (
        <Card testID="bank-accounts-loading">
          <SkeletonList rows={4} />
        </Card>
      ) : accounts.isError && !accounts.data ? (
        <QueryErrorView
          error={accounts.error}
          org={orgId}
          onRetry={() => void accounts.refetch()}
          retrying={accounts.isFetching}
        />
      ) : rows.length === 0 ? (
        <EmptyState
          testID="bank-accounts-empty"
          icon="wallet"
          title={t("emptyTitle")}
          body={t("emptyBody")}
          action={{
            label: t("setUpOnWeb"),
            onPress: () => (orgId ? void Linking.openURL(bankingWebUrl(orgId)) : undefined),
          }}
        />
      ) : (
        <>
          <View style={{ flexDirection: "row", gap: theme.space["2"] }}>
            <Button
              testID="bank-spend"
              label={t("spend")}
              icon="minus"
              variant="secondary"
              onPress={() => router.push("/spend-money")}
              style={{ flex: 1 }}
            />
            <Button
              testID="bank-receive"
              label={t("receive")}
              icon="plus"
              variant="secondary"
              onPress={() => router.push("/receive-money")}
              style={{ flex: 1 }}
            />
          </View>
          <Card padded={false} style={{ overflow: "hidden" }}>
            {rows.map((account) => (
              <AccountRow key={account.id} account={account} />
            ))}
          </Card>
          {rows.filter(isNegativeAsset).map((account) => (
            <NegativeExplanation key={account.id} account={account} />
          ))}
        </>
      )}
    </ScrollView>
  );
}

function AccountRow({ account }: { account: BankAccountRow }) {
  const t = useT("mobileBanking.accounts");
  const f = useFormat();
  const { privacyMode } = usePrivacyMode();
  const tAmount = useT("mobileUi.amount");
  const router = useRouter();
  const balance = displayBalance(account);
  const negative = isNegativeAsset(account);
  const owed = account.is_liability && isNegativeMoney(account.ledger_balance);
  const subtitle = [account.type_label, account.masked_number || account.ledger_account.code]
    .filter(Boolean)
    .join(" · ");
  return (
    <ListRow
      testID={`bank-account-row-${account.id}`}
      title={account.display_name}
      subtitle={subtitle}
      value={<AmountText value={balance.value} currency={balance.currency} toneBySign={!owed} />}
      detail={
        negative ? (
          <StatusChip
            testID={`bank-account-negative-${account.id}`}
            tone="danger"
            label={t("negative")}
          />
        ) : owed ? (
          <StatusChip tone="neutral" label={t("owed")} />
        ) : undefined
      }
      accessibilityValueText={[
        privacyMode
          ? tAmount("hidden")
          : f.spokenMoney(balance.value, { currency: balance.currency }),
        negative ? t("negative") : owed ? t("owed") : null,
      ]
        .filter(Boolean)
        .join(", ")}
      accessibilityHint={t("openHint")}
      onPress={() => router.push(`/banking/${account.id}`)}
    />
  );
}

/** Why a bank / cash account is below zero and what to do (F-07 wording, §3.5). */
export function NegativeExplanation({ account }: { account: BankAccountRow }) {
  const theme = useTheme();
  const t = useT("mobileBanking.accounts");
  const f = useFormat();
  const { privacyMode } = usePrivacyMode();
  const tAmount = useT("mobileUi.amount");
  const amount = privacyMode ? tAmount("hidden") : f.money(account.ledger_balance);
  return (
    <Card testID={`bank-negative-explanation-${account.id}`} tone="subtle">
      <View style={{ flexDirection: "row", gap: theme.space["2"], alignItems: "center" }}>
        <StatusChip tone="danger" label={t("negative")} />
        <Text variant="bodyStrong" style={{ flexShrink: 1 }}>
          {t("negativeTitle", { name: account.display_name, amount })}
        </Text>
      </View>
      <Text tone="muted">{account.type === "cash" ? t("negativeCash") : t("negativeBank")}</Text>
    </Card>
  );
}
