// Y-01-T34 → Y-02-T05: the owner's Home — every card from GET /api/v1/mobile/home in one request:
// Bank balances first, Needs-you preview, Money in / out (chart, Y-02-T06), Invoices owed, Bills
// to pay, Tax due countdown, and Loans / SKU highlights when the organisation has them (a
// GatedCard naming the product when its package doesn't include them).
//
// Each card owns its states (skeleton while loading; gated / forbidden / error from the server,
// with a "Try again" that reloads that card only — HomeCards.tsx), so one failing card never
// breaks the others (gap-05). Pull to refresh reloads everything; "Updated 10:42" is the cache
// time (the speed cache shows the last Home instantly at start). An organisation with no data
// shows $0.00 everywhere — never "—" or "k" (gap-04).
import { useQueryClient } from "@tanstack/react-query";
import { RefreshControl, ScrollView } from "react-native";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useT } from "@/i18n";
import { useLastUpdated } from "@/query";
import { Text, useTheme } from "@/ui";

import {
  AgedCard,
  BankBalancesCard,
  CardSkeleton,
  LoansCard,
  MoneyInOutCard,
  NeedsYouPreviewCard,
  SkuHighlightsCard,
  TaxDueCard,
} from "./HomeCards";
import { HOME_SECTION_NAMES, ownerHomeKey, useOwnerHome } from "./homeData";
import { needsYouKey } from "./needsYou/needsYouData";

export {
  HOME_SECTION_NAMES,
  HOME_SECTIONS,
  ownerHomeKey,
  useOwnerHome,
  type MobileHome,
} from "./homeData";
export { BankBalancesCard } from "./HomeCards";

export function OwnerHomeScreen() {
  const theme = useTheme();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const timeZone = activeOrg?.time_zone;
  const home = useOwnerHome(orgId);
  const updated = useLastUpdated(orgId ? ownerHomeKey(orgId) : null);
  const queryClient = useQueryClient();
  const t = useT("mobileShell.home");
  const sections = home.data?.sections;

  const refresh = () => {
    void home.refetch();
    if (orgId) void queryClient.invalidateQueries({ queryKey: needsYouKey(orgId) });
  };

  return (
    <ScrollView
      testID="owner-home"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      refreshControl={
        <RefreshControl
          refreshing={home.isRefetching}
          onRefresh={refresh}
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
        HOME_SECTION_NAMES.slice(0, 6).map((name) => <CardSkeleton key={name} name={name} />)
      ) : home.isError && !sections ? (
        <QueryErrorView
          compact
          error={home.error}
          org={orgId}
          onRetry={() => void home.refetch()}
          retrying={home.isFetching}
        />
      ) : sections ? (
        <>
          <BankBalancesCard section={sections.bank_accounts} orgId={orgId} />
          <NeedsYouPreviewCard section={sections.needs_you} orgId={orgId} />
          <MoneyInOutCard section={sections.money_in_out} orgId={orgId} />
          <AgedCard name="invoices_owed" section={sections.invoices_owed} orgId={orgId} />
          <AgedCard name="bills_to_pay" section={sections.bills_to_pay} orgId={orgId} />
          <TaxDueCard section={sections.tax_due} orgId={orgId} timeZone={timeZone} />
          <LoansCard section={sections.loans} orgId={orgId} timeZone={timeZone} />
          <SkuHighlightsCard section={sections.sku_highlights} orgId={orgId} />
        </>
      ) : null}
    </ScrollView>
  );
}
