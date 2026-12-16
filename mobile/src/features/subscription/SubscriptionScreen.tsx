// Y-02-T36: Subscription — read-only status of the organisation's Numo9 subscription: package,
// products (and products kept for reading), renewal date, trial days left, payment-overdue grace
// and read-only state, the founding badge.
//
// Store rules (docs/mobile/store-checklist.md A8 / G7 — Apple 3.1.1 / 3.1.3, Google Play payments
// policy): NOTHING is sold in the app and there is no button, link or call to action to buy or
// upgrade anywhere — on either platform. The screen only says, as plain text, that the
// organisation's owner manages the subscription on the Numo9 website.
//
// Data: the entitlements bootstrap GET /o/{org}/entitlements (package, status, trial, grace,
// read-only, founding, products — every member) and GET /o/{org}/billing (renewal date, interval,
// pending change — organisation.billing.view, owners; a 403 just leaves those lines out).
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { View } from "react-native";

import { PermissionError, unwrap, type Schema } from "@/api";
import { entitlementsKey, useEntitlements, type Entitlements } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { orgKey, STALE_TIMES, useLastUpdated, userKey } from "@/query";
import { useApi } from "@/shell/api";
import { Card, ListRow, SkeletonList, StatusChip, Text, useTheme, type StatusTone } from "@/ui";

import { MoreScroll, SectionTitle } from "../more/layout";

type BillingOverview = Schema<"BillingOverview">;

interface BillingSubscription {
  status: string;
  package: { code: string; name: string } | null;
  interval: string;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  grace_until: string | null;
}

interface PendingChange {
  package: { code: string; name: string };
  interval: string;
  effective_at: string;
}

const STATUS_TONES: Record<string, StatusTone> = {
  trialing: "info",
  active: "success",
  past_due: "warning",
  read_only: "danger",
  cancelled: "neutral",
  demo: "accent",
};

export const billingKey = (org: string) => orgKey(org, "billing");

/** The billing overview; null when the person's role may not see it (403). */
export function useBillingOverview(org: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: org ? billingKey(org) : userKey("billing", "none"),
    queryFn: async (): Promise<BillingOverview | null> => {
      try {
        return await unwrap(
          api.GET("/api/v1/o/{org}/billing", { params: { path: { org: org as string } } }),
        );
      } catch (error) {
        if (error instanceof PermissionError) return null;
        throw error;
      }
    },
    enabled: Boolean(org),
    staleTime: STALE_TIMES.reference,
  });
}

export function SubscriptionScreen() {
  const { activeOrg } = useShell();
  const org = activeOrg?.id ?? null;
  const entitlements = useEntitlements(org);
  const billing = useBillingOverview(org);
  const updated = useLastUpdated(org ? entitlementsKey(org) : null);

  return (
    <MoreScroll
      testID="subscription"
      refreshing={entitlements.isRefetching}
      onRefresh={() => {
        void entitlements.refetch();
        void billing.refetch();
      }}
      updatedLabel={updated.label}
    >
      {entitlements.isPending ? (
        <Card testID="subscription-loading">
          <SkeletonList rows={4} />
        </Card>
      ) : entitlements.isError && !entitlements.data ? (
        <QueryErrorView
          error={entitlements.error}
          org={org}
          onRetry={() => void entitlements.refetch()}
          retrying={entitlements.isFetching}
        />
      ) : entitlements.data ? (
        <SubscriptionBody
          data={entitlements.data}
          billing={billing.data ?? null}
          timeZone={activeOrg?.time_zone}
        />
      ) : null}
    </MoreScroll>
  );
}

function SubscriptionBody({
  data,
  billing,
  timeZone,
}: {
  data: Entitlements;
  billing: BillingOverview | null;
  timeZone?: string;
}) {
  const theme = useTheme();
  const t = useT("mobileMore.subscription");
  const tMenu = useT("mobileMore.menu");
  const f = useFormat(timeZone ?? data.time_zone);
  const router = useRouter();
  const readOnly = data.mode === "read_only";
  const status = readOnly ? "read_only" : (data.status ?? data.reason);
  const subscription = (billing?.subscription ?? null) as BillingSubscription | null;
  const pending = (billing?.pending_change ?? null) as PendingChange | null;
  const trial = data.trial_days_left !== null && data.trial_days_left !== undefined;
  const name = (code: string) => data.product_names[code] ?? code;

  return (
    <>
      <Card testID="subscription-package">
        <View style={{ gap: theme.space["2"] }}>
          <Text variant="caption" tone="muted">
            {t("package")}
          </Text>
          <Text variant="title" testID="subscription-package-name">
            {data.package_name ?? t("noPackage")}
          </Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
            <StatusChip
              testID="subscription-status"
              label={t("status", { status })}
              tone={STATUS_TONES[status] ?? "neutral"}
            />
            {data.founding ? (
              <StatusChip
                testID="subscription-founding"
                label={t("founding")}
                tone="accent"
                icon="star"
              />
            ) : null}
          </View>
          {data.founding ? (
            <Text tone="muted" variant="caption">
              {t("foundingHint")}
            </Text>
          ) : null}
          {trial ? (
            <View testID="subscription-trial">
              <Text variant="bodyStrong">
                {t("trialDaysLeft", { days: data.trial_days_left ?? 0 })}
              </Text>
              {data.trial_ends_at ? (
                <Text tone="muted">{t("trialEnds", { date: f.date(data.trial_ends_at) })}</Text>
              ) : null}
            </View>
          ) : null}
          {subscription?.current_period_end && !readOnly ? (
            <Text testID="subscription-renewal">
              {t(subscription.cancel_at_period_end ? "endsOn" : "renews", {
                date: f.date(subscription.current_period_end),
              })}
              {subscription.interval
                ? ` · ${t("interval", { interval: subscription.interval })}`
                : ""}
            </Text>
          ) : null}
          {pending ? (
            <Text testID="subscription-pending">
              {t("pendingChange", {
                package: pending.package.name,
                date: f.date(pending.effective_at),
              })}
            </Text>
          ) : null}
        </View>
      </Card>

      {data.grace_until && !readOnly ? (
        <Card testID="subscription-grace" tone="subtle">
          <Text variant="subheading" tone="warning" accessibilityRole="header">
            {t("graceTitle")}
          </Text>
          <Text>{t("graceBody", { date: f.date(data.grace_until) })}</Text>
        </Card>
      ) : null}

      {readOnly ? (
        <Card testID="subscription-read-only" tone="subtle">
          <Text variant="subheading" tone="danger" accessibilityRole="header">
            {t("readOnlyTitle")}
          </Text>
          <Text>{t("readOnlyBody", { reason: data.reason })}</Text>
          {data.since ? (
            <Text tone="muted">{t("readOnlySince", { date: f.date(data.since) })}</Text>
          ) : null}
        </Card>
      ) : null}

      <Card testID="subscription-products" padded={false}>
        <View style={{ padding: theme.space["4"], paddingBottom: 0, gap: theme.space["1"] }}>
          <SectionTitle>{t("products")}</SectionTitle>
          <Text tone="muted">{t("productsCount", { count: data.products.length })}</Text>
        </View>
        {data.products.map((code) => (
          <ListRow key={code} testID={`subscription-product-${code}`} title={name(code)} />
        ))}
        {data.read_products.map((code) => (
          <ListRow
            key={`read-${code}`}
            testID={`subscription-read-product-${code}`}
            title={name(code)}
            detail={<StatusChip label={t("readKept")} tone="neutral" />}
            accessibilityValueText={t("readKept")}
          />
        ))}
      </Card>

      <Card padded={false}>
        <ListRow
          testID="subscription-matrix"
          title={t("seeMatrix")}
          subtitle={tMenu("packageHint")}
          leadingIcon="document"
          showChevron
          accessibilityHint={t("seeMatrixHint")}
          onPress={() => router.push("/subscription/features")}
        />
      </Card>

      {/* Store rules: plain text only — no link, button or call to action to buy elsewhere. */}
      <Text tone="muted" testID="subscription-managed-on-web">
        {t("managedByOwner")}
      </Text>
    </>
  );
}
