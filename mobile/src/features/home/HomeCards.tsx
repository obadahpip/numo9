// Y-02-T05: the owner Home's cards. Every card has its own states — skeleton while the Home
// loads, the server's per-card `gated` (GatedCard naming the product, gap-14) / `forbidden`
// (the reason) / `error` (cause, Ref and "Try again" that reloads that card only, gap-05) — so one
// failing card never breaks the others. Amounts always go through AmountText: an empty
// organisation reads "$0.00", never "—" or "k" (gap-04).
import { useRouter } from "expo-router";
import type { ReactNode } from "react";
import { View } from "react-native";

import type { Schema } from "@/api";
import { ApiError } from "@/api";
import { packagesWebUrl } from "@/errors";
import { daysBetween, todayIn, useFormat } from "@/format";
import { useT } from "@/i18n";
import { usePrivacyMode } from "@/privacy";
import {
  AmountText,
  Button,
  Card,
  ErrorState,
  GatedCard,
  Icon,
  ListRow,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
} from "@/ui";

import { useRetrySection, type HomeSectionName, type SectionEnvelope } from "./homeData";
import { MoneyInOutChart } from "./MoneyInOutChart";
import { NEEDS_YOU_TYPES, useNeedsYou, useVisibleNeedsYou } from "./needsYou/needsYouData";
import { NeedsYouRow } from "./needsYou/NeedsYouRow";

type BankAccount = Schema<"MobileBankAccount">;
/** The loans card body; `due_this_week` is sent but missing from the generated schema. */
export type LoansData = Schema<"MobileLoansData"> & {
  due_this_week?: Schema<"MobileLoanPayments">;
};

/** The test id of each card (`bank-card`, `bank-card-gated`, `bank-card-error`…). */
export const CARD_IDS: Record<HomeSectionName, string> = {
  bank_accounts: "bank",
  needs_you: "needs-you",
  money_in_out: "money",
  invoices_owed: "invoices-owed",
  bills_to_pay: "bills-to-pay",
  tax_due: "tax-due",
  loans: "loans",
  sku_highlights: "sku",
};

/** What a screen reader says for an amount (follows Privacy mode like AmountText). */
export function useSpokenAmount() {
  const f = useFormat();
  const { privacyMode } = usePrivacyMode();
  const tAmount = useT("mobileUi.amount");
  return (value: string, currency?: string) =>
    privacyMode ? tAmount("hidden") : f.spokenMoney(value, { currency });
}

export function CardTitle({ children, action }: { children: string; action?: ReactNode }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
      <Text variant="subheading" accessibilityRole="header" style={{ flexShrink: 1 }}>
        {children}
      </Text>
      {action}
    </View>
  );
}

export function CardSkeleton({ name }: { name: HomeSectionName }) {
  return (
    <Card testID={`${CARD_IDS[name]}-card-loading`}>
      <SkeletonList rows={name === "bank_accounts" ? 3 : 2} />
    </Card>
  );
}

interface SectionCardProps<D> {
  name: HomeSectionName;
  title: string;
  section: SectionEnvelope<D> | undefined;
  orgId: string | null;
  /** Hide the card when its data has nothing to show (loans / SKU highlights "when present"). */
  hideWhen?: (data: D) => boolean;
  children: (data: D) => ReactNode;
}

/** The frame of one card: the server's state for it, or its content. */
export function SectionCard<D>({
  name,
  title,
  section,
  orgId,
  hideWhen,
  children,
}: SectionCardProps<D>) {
  const t = useT("mobileHome.card");
  const retry = useRetrySection(orgId, name);
  const id = CARD_IDS[name];

  if (retry.isError && !retry.isPending) {
    const error = retry.error;
    return (
      <Card testID={`${id}-card-error`}>
        <CardTitle>{title}</CardTitle>
        <ErrorState
          compact
          testID={`${id}-card-error-state`}
          body={error instanceof ApiError ? error.message : t("error")}
          reference={error instanceof ApiError ? (error.reference ?? error.code ?? "—") : "—"}
          onRetry={() => retry.mutate()}
          retrying={retry.isPending}
        />
      </Card>
    );
  }
  if (!section) return null;
  if (section.state === "gated") {
    return (
      <GatedCard
        testID={`${id}-card-gated`}
        product={section.gated?.product_name ?? ""}
        feature={title}
        webUrl={packagesWebUrl(orgId)}
      />
    );
  }
  if (section.state === "forbidden") {
    return (
      <Card testID={`${id}-card-forbidden`}>
        <CardTitle>{title}</CardTitle>
        <Text tone="muted">{section.forbidden?.detail ?? t("forbidden")}</Text>
      </Card>
    );
  }
  if (section.state === "error" || section.data == null) {
    return (
      <Card testID={`${id}-card-error`}>
        <CardTitle>{title}</CardTitle>
        <ErrorState
          compact
          testID={`${id}-card-error-state`}
          body={section.error?.detail ?? t("error")}
          reference={section.error?.code ?? "mobile.home.section_failed"}
          onRetry={() => retry.mutate()}
          retrying={retry.isPending}
        />
      </Card>
    );
  }
  if (hideWhen?.(section.data)) return null;
  return <>{children(section.data)}</>;
}

// ---- Bank balances (Y-01-T34, first card) ------------------------------------------------------

const ACCOUNT_TYPES = ["chequing", "savings", "cash", "credit_card", "line_of_credit", "loan"];

export function BankBalancesCard({
  section,
  orgId,
}: {
  section: SectionEnvelope<Schema<"MobileBankAccountsData">>;
  orgId: string | null;
}) {
  const theme = useTheme();
  const t = useT("mobileShell.home.bank");
  const tHome = useT("mobileHome.bank");
  const spoken = useSpokenAmount();
  const router = useRouter();

  return (
    <SectionCard name="bank_accounts" title={t("title")} section={section} orgId={orgId}>
      {({ accounts, total, negative }) => (
        <Card testID="bank-card" padded={false}>
          <View style={{ padding: theme.space["4"], gap: theme.space["1"] }}>
            <CardTitle
              action={
                <Button
                  testID="bank-see-all"
                  variant="ghost"
                  label={tHome("seeAll")}
                  accessibilityHint={tHome("seeAllHint")}
                  onPress={() => router.push("/banking")}
                />
              }
            >
              {t("title")}
            </CardTitle>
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
      )}
    </SectionCard>
  );
}

function AccountRow({ account }: { account: BankAccount }) {
  const t = useT("mobileShell.home.bank");
  const spoken = useSpokenAmount();
  const router = useRouter();
  const type = ACCOUNT_TYPES.includes(account.type) ? t(`type.${account.type}`) : account.type;
  return (
    <ListRow
      testID={`bank-account-${account.id}`}
      title={account.name}
      subtitle={account.code ? `${type} · ${account.code}` : type}
      value={<AmountText value={account.balance} currency={account.currency} toneBySign />}
      onPress={() => router.push(`/banking/${account.id}`)}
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

// ---- Needs-you preview -------------------------------------------------------------------------

export const NEEDS_YOU_PREVIEW = 3;

export function NeedsYouPreviewCard({
  section,
  orgId,
}: {
  section: SectionEnvelope<Schema<"MobileNeedsYouCount">>;
  orgId: string | null;
}) {
  const theme = useTheme();
  const t = useT("mobileHome.needsYou");
  const router = useRouter();
  const list = useNeedsYou(orgId, section.state === "ok" && (section.data?.count ?? 0) > 0);
  const visible = useVisibleNeedsYou(orgId, list.data?.results);

  return (
    <SectionCard name="needs_you" title={t("title")} section={section} orgId={orgId}>
      {({ count }) => (
        <Card testID="needs-you-card" padded={false}>
          <View style={{ padding: theme.space["4"], gap: theme.space["1"] }}>
            <CardTitle
              action={
                count > 0 ? (
                  <Button
                    testID="needs-you-see-all"
                    variant="ghost"
                    label={t("seeAll", { count })}
                    onPress={() => router.push("/needs-you")}
                  />
                ) : undefined
              }
            >
              {t("title")}
            </CardTitle>
            {count === 0 ? (
              <View
                testID="needs-you-caught-up"
                style={{ flexDirection: "row", gap: theme.space["2"], alignItems: "center" }}
              >
                <Icon name="success" size={20} color={theme.colors.text.success} />
                <Text tone="muted">{t("caughtUp")}</Text>
              </View>
            ) : (
              <Text variant="caption" tone="muted" testID="needs-you-count">
                {t("count", { count })}
              </Text>
            )}
          </View>
          {count > 0 && list.isPending ? (
            <View style={{ paddingHorizontal: theme.space["4"], paddingBottom: theme.space["4"] }}>
              <SkeletonList rows={NEEDS_YOU_PREVIEW} />
            </View>
          ) : null}
          {count > 0 && list.isError && !list.data ? (
            <ErrorState
              compact
              testID="needs-you-list-error"
              body={list.error instanceof ApiError ? list.error.message : undefined}
              reference={
                list.error instanceof ApiError
                  ? (list.error.reference ?? list.error.code ?? "—")
                  : "—"
              }
              onRetry={() => void list.refetch()}
              retrying={list.isFetching}
            />
          ) : null}
          {visible.slice(0, NEEDS_YOU_PREVIEW).map((item) => (
            <NeedsYouRow key={`${item.type}:${item.id}`} item={item} compact />
          ))}
        </Card>
      )}
    </SectionCard>
  );
}

// ---- Money in / out ----------------------------------------------------------------------------

export function MoneyInOutCard({
  section,
  orgId,
}: {
  section: SectionEnvelope<Schema<"MobileMoneyInOutData">>;
  orgId: string | null;
}) {
  const t = useT("mobileHome.money");
  const f = useFormat();
  const { privacyMode } = usePrivacyMode();
  const tAmount = useT("mobileUi.amount");
  return (
    <SectionCard name="money_in_out" title={t("title")} section={section} orgId={orgId}>
      {(data) => (
        <Card testID="money-card">
          <CardTitle>{t("title")}</CardTitle>
          <View
            accessible
            testID="money-summary"
            accessibilityLabel={t("totalsLabel", {
              count: data.months.length,
              in: privacyMode ? tAmount("hidden") : f.money(data.total_in),
              out: privacyMode ? tAmount("hidden") : f.money(data.total_out),
            })}
            style={{ flexDirection: "row", justifyContent: "space-between" }}
          >
            <Total label={t("totalIn", { count: data.months.length })} value={data.total_in} />
            <Total label={t("totalOut", { count: data.months.length })} value={data.total_out} />
          </View>
          <MoneyInOutChart months={data.months} />
        </Card>
      )}
    </SectionCard>
  );
}

function Total({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ gap: 2 }}>
      <Text variant="caption" tone="muted">
        {label}
      </Text>
      <AmountText value={value} variant="bodyStrong" />
    </View>
  );
}

// ---- Invoices owed / Bills to pay --------------------------------------------------------------

export function AgedCard({
  name,
  section,
  orgId,
}: {
  name: "invoices_owed" | "bills_to_pay";
  section: SectionEnvelope<Schema<"MobileAgedData">>;
  orgId: string | null;
}) {
  const theme = useTheme();
  const t = useT(`mobileHome.${name === "invoices_owed" ? "invoicesOwed" : "billsToPay"}`);
  const tAged = useT("mobileHome.aged");
  const spoken = useSpokenAmount();
  const id = CARD_IDS[name];
  return (
    <SectionCard name={name} title={t("title")} section={section} orgId={orgId}>
      {(data) => (
        <Card testID={`${id}-card`}>
          <CardTitle>{t("title")}</CardTitle>
          <View
            accessible
            accessibilityLabel={tAged("totalLabel", {
              amount: spoken(data.total),
              count: data.open_count,
            })}
          >
            <AmountText value={data.total} variant="amountLarge" />
            <Text variant="caption" tone="muted">
              {tAged("open", { count: data.open_count })}
            </Text>
          </View>
          <View
            accessible
            testID={`${id}-overdue`}
            accessibilityLabel={tAged("overdueLabel", {
              amount: spoken(data.overdue),
              count: data.overdue_count,
            })}
            style={{ flexDirection: "row", alignItems: "center", gap: theme.space["2"] }}
          >
            {data.overdue_count > 0 ? (
              <StatusChip tone="danger" label={tAged("overdue", { count: data.overdue_count })} />
            ) : (
              <StatusChip tone="success" label={tAged("noneOverdue")} />
            )}
            <AmountText value={data.overdue} tone={data.overdue_count > 0 ? "danger" : "muted"} />
          </View>
        </Card>
      )}
    </SectionCard>
  );
}

// ---- Tax due countdown -------------------------------------------------------------------------

export function TaxDueCard({
  section,
  orgId,
  timeZone,
}: {
  section: SectionEnvelope<Schema<"MobileTaxDueData">>;
  orgId: string | null;
  timeZone?: string;
}) {
  const theme = useTheme();
  const t = useT("mobileHome.taxDue");
  const f = useFormat(timeZone);
  const spoken = useSpokenAmount();
  const router = useRouter();
  return (
    <SectionCard name="tax_due" title={t("title")} section={section} orgId={orgId}>
      {(data) => {
        const next = data.next_due;
        const days = next ? daysBetween(todayIn(f.timeZone), next.due_date) : 0;
        return (
          <Card
            testID="tax-due-card"
            onPress={next ? () => router.push(`/tax-payments/${next.id}`) : undefined}
            accessibilityLabel={
              next
                ? t("nextLabel", {
                    label: next.label,
                    amount: spoken(next.balance),
                    when: countdown(t, days),
                    date: f.date(next.due_date),
                  })
                : undefined
            }
          >
            <CardTitle>{t("title")}</CardTitle>
            {next ? (
              <>
                <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["2"] }}>
                  <Icon
                    name="clock"
                    size={20}
                    color={days < 0 ? theme.colors.text.danger : theme.colors.text.default}
                  />
                  <Text variant="bodyStrong" testID="tax-due-countdown">
                    {countdown(t, days)}
                  </Text>
                </View>
                <Text>{next.label}</Text>
                <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                  <Text tone="muted">{f.date(next.due_date)}</Text>
                  <AmountText value={next.balance} variant="bodyStrong" />
                </View>
                {data.count > 1 ? (
                  <Text variant="caption" tone="muted">
                    {t("more", { count: data.count - 1 })}
                  </Text>
                ) : null}
              </>
            ) : (
              <View testID="tax-due-none">
                <Text tone="muted">{t("none")}</Text>
                <AmountText value={data.amount} variant="bodyStrong" />
              </View>
            )}
          </Card>
        );
      }}
    </SectionCard>
  );
}

function countdown(t: ReturnType<typeof useT>, days: number) {
  if (days === 0) return t("dueToday");
  if (days < 0) return t("overdueBy", { count: -days });
  return t("dueIn", { count: days });
}

// ---- Loans [v2.1] ------------------------------------------------------------------------------

export function LoansCard({
  section,
  orgId,
  timeZone,
}: {
  section: SectionEnvelope<LoansData>;
  orgId: string | null;
  timeZone?: string;
}) {
  const t = useT("mobileHome.loans");
  const f = useFormat(timeZone);
  return (
    <SectionCard
      name="loans"
      title={t("title")}
      section={section}
      orgId={orgId}
      hideWhen={(data) => data.active.count === 0}
    >
      {(data) => (
        <Card testID="loans-card" padded={false}>
          <View style={{ padding: 16, gap: 4 }}>
            <CardTitle>{t("title")}</CardTitle>
            <Text variant="caption" tone="muted">
              {t("active", { count: data.active.count })}
            </Text>
            {data.overdue.count > 0 ? (
              <StatusChip
                testID="loans-overdue"
                tone="danger"
                label={t("overdue", { count: data.overdue.count })}
              />
            ) : null}
            {(data.due_this_week?.count ?? 0) > 0 ? (
              <StatusChip
                tone="warning"
                label={t("dueThisWeek", { count: data.due_this_week?.count ?? 0 })}
              />
            ) : null}
          </View>
          {data.active.items.slice(0, 3).map((loan) => (
            <ListRow
              key={loan.id}
              testID={`loan-${loan.id}`}
              title={loan.label}
              subtitle={
                loan.next_payment_date
                  ? t("nextPayment", { date: f.date(loan.next_payment_date) })
                  : undefined
              }
              value={
                loan.balance != null ? (
                  <AmountText value={loan.balance} currency={loan.currency} />
                ) : undefined
              }
            />
          ))}
        </Card>
      )}
    </SectionCard>
  );
}

// ---- SKU highlights [v2.1] ---------------------------------------------------------------------

export function SkuHighlightsCard({
  section,
  orgId,
}: {
  section: SectionEnvelope<Schema<"MobileSkuHighlightsData">>;
  orgId: string | null;
}) {
  const t = useT("mobileHome.sku");
  const f = useFormat();
  return (
    <SectionCard
      name="sku_highlights"
      title={t("title")}
      section={section}
      orgId={orgId}
      hideWhen={(data) => data.count === 0 && data.low_stock.open === 0}
    >
      {(data) => (
        <Card testID="sku-card" padded={false}>
          <View style={{ padding: 16, gap: 4 }}>
            <CardTitle>{t("title")}</CardTitle>
            <Text variant="caption" tone="muted">
              {t("period", { from: f.date(data.period.from), to: f.date(data.period.to) })}
            </Text>
            {data.low_stock.open > 0 ? (
              <StatusChip
                testID="sku-low-stock"
                tone="warning"
                label={t("lowStock", { count: data.low_stock.open })}
              />
            ) : null}
          </View>
          {data.items.slice(0, 3).map((row) => (
            <ListRow
              key={row.item.code}
              testID={`sku-${row.item.code}`}
              title={t("rank", { rank: row.rank, name: row.item.name })}
              subtitle={row.item.code}
              value={row.margin != null ? <AmountText value={row.margin} /> : undefined}
            />
          ))}
        </Card>
      )}
    </SectionCard>
  );
}

export { NEEDS_YOU_TYPES };
