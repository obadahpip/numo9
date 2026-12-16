// Y-01-T34: the owner's Home — minimal: the bank balances card from GET /api/v1/mobile/home
// (`sections=bank_accounts`). Y-02 extends this screen (Needs-you, money in/out, tax due, loans,
// SKU highlights — the same endpoint, every section).
//
// The card: one row per account (name, type, balance; negative balances carry a "Negative" chip,
// never colour alone), the total ("$0.00" when there is no account — never "—"), and "Updated
// 10:42" (the cache time; the speed cache shows it instantly at start). Gated / forbidden / error
// sections come from the server per card (402 → GatedCard naming the product).
import { useQuery } from "@tanstack/react-query";
import { RefreshControl, ScrollView, View } from "react-native";

import { unwrap, type Schema } from "@/api";
import { packagesWebUrl, QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { usePrivacyMode } from "@/privacy";
import { useT } from "@/i18n";
import { orgKey, STALE_TIMES, useLastUpdated, userKey } from "@/query";
import { useApi } from "@/shell/api";
import {
  AmountText,
  Card,
  ErrorState,
  GatedCard,
  ListRow,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

export type MobileHome = Schema<"MobileHome">;
type BankSection = Schema<"MobileHomeBankAccountsSection">;
type BankAccount = Schema<"MobileBankAccount">;

export const HOME_SECTIONS = "bank_accounts";

export const ownerHomeKey = (orgId: string) => orgKey(orgId, "mobile", "home", HOME_SECTIONS);

export function useOwnerHome(orgId: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? ownerHomeKey(orgId) : userKey("mobile", "home", "none"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/mobile/home", {
          params: {
            header: { "X-Numo9-Org": orgId as string },
            query: { sections: HOME_SECTIONS },
          },
        }),
      ),
    enabled: !!orgId,
    staleTime: STALE_TIMES.live,
  });
}

export function OwnerHomeScreen() {
  const theme = useTheme();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const home = useOwnerHome(orgId);
  const updated = useLastUpdated(orgId ? ownerHomeKey(orgId) : null);
  const t = useT("mobileShell.home");

  return (
    <ScrollView
      testID="owner-home"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      refreshControl={
        <RefreshControl
          refreshing={home.isRefetching}
          onRefresh={() => void home.refetch()}
          accessibilityLabel={t("refresh")}
        />
      }
    >
      {updated.label ? (
        <Text variant="caption" tone="muted" testID="home-updated">
          {updated.label}
        </Text>
      ) : null}
      {home.isPending ? (
        <Card testID="bank-card-loading">
          <SkeletonList rows={3} />
        </Card>
      ) : home.isError && !home.data ? (
        <QueryErrorView
          compact
          error={home.error}
          org={orgId}
          onRetry={() => void home.refetch()}
          retrying={home.isFetching}
        />
      ) : home.data ? (
        <BankBalancesCard section={home.data.sections.bank_accounts} orgId={orgId} />
      ) : null}
    </ScrollView>
  );
}

const ACCOUNT_TYPES = ["chequing", "savings", "cash", "credit_card", "line_of_credit", "loan"];

export function BankBalancesCard({
  section,
  orgId,
}: {
  section: BankSection;
  orgId: string | null;
}) {
  const theme = useTheme();
  const t = useT("mobileShell.home.bank");
  const spoken = useSpokenAmount();

  if (section.state === "gated") {
    return (
      <GatedCard
        testID="bank-card-gated"
        product={section.gated.product_name}
        feature={t("title")}
        webUrl={packagesWebUrl(orgId)}
      />
    );
  }
  if (section.state === "forbidden" || section.state === "error") {
    const detail = section.state === "forbidden" ? section.forbidden.detail : section.error.detail;
    return (
      <Card testID={`bank-card-${section.state}`}>
        <Text variant="subheading" accessibilityRole="header">
          {t("title")}
        </Text>
        {section.state === "error" ? (
          <ErrorState compact body={detail} reference={section.error.code} />
        ) : (
          <Text tone="muted">{detail}</Text>
        )}
      </Card>
    );
  }

  const { accounts, total, negative } = section.data;
  return (
    <Card testID="bank-card" padded={false}>
      <View style={{ padding: theme.space["4"], gap: theme.space["1"] }}>
        <Text variant="subheading" accessibilityRole="header">
          {t("title")}
        </Text>
        <View
          testID="bank-total"
          accessible
          accessibilityLabel={t("totalLabel", { amount: spoken(total) })}
          style={{ flexDirection: "row", alignItems: "baseline", gap: theme.space["2"] }}
        >
          <AmountText value={total} variant="amountLarge" toneBySign />
        </View>
        <Text variant="caption" tone="muted">
          {t("totalCaption", { count: accounts.length })}
        </Text>
        {negative > 0 ? (
          <StatusChip
            testID="bank-negative-summary"
            tone="danger"
            label={t("negativeCount", { count: negative })}
          />
        ) : null}
      </View>
      {accounts.length === 0 ? (
        <View style={{ paddingHorizontal: theme.space["4"], paddingBottom: theme.space["4"] }}>
          <Text tone="muted" testID="bank-empty">
            {t("empty")}
          </Text>
        </View>
      ) : (
        accounts.map((account) => <AccountRow key={account.id} account={account} />)
      )}
    </Card>
  );
}

/** What a screen reader says for an amount (follows Privacy mode like AmountText). */
function useSpokenAmount() {
  const f = useFormat();
  const { privacyMode } = usePrivacyMode();
  const tAmount = useT("mobileUi.amount");
  return (value: string, currency?: string) =>
    privacyMode ? tAmount("hidden") : f.spokenMoney(value, { currency });
}

function AccountRow({ account }: { account: BankAccount }) {
  const t = useT("mobileShell.home.bank");
  const spoken = useSpokenAmount();
  const type = ACCOUNT_TYPES.includes(account.type) ? t(`type.${account.type}`) : account.type;
  return (
    <ListRow
      testID={`bank-account-${account.id}`}
      title={account.name}
      subtitle={account.code ? `${type} · ${account.code}` : type}
      value={<AmountText value={account.balance} currency={account.currency} toneBySign />}
      detail={
        account.negative ? (
          <StatusChip testID={`bank-negative-${account.id}`} tone="danger" label={t("negative")} />
        ) : undefined
      }
      accessibilityValueText={[
        spoken(account.balance, account.currency),
        account.negative ? t("negative") : null,
      ]
        .filter(Boolean)
        .join(", ")}
    />
  );
}
