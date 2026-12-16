// Y-02-T13: the invoice detail (route /invoices/[id]) — the CURRENT revision, as the web shows
// it: header "Invoice 101-1" (long press copies the number), status chip and Revised badge,
// customer and dates, lines, tax per component, totals, payments, an activity timeline, and the
// sticky action bar (Send · Share pay link · Edit · More) — each action only when the person's
// permissions (GET my-permissions) and the invoice's status allow it.
//
// Y-02-T15: a link that named a revision (`?revision=n` — an email, a push or a web link sent while
// that revision was current) waits for a FRESH answer (never the speed cache), then shows the
// current revision with the banner "Updated to 101-2" and "View 101-1" (its read-only view).
//
// Navigation targets (create / edit / send, Y-02-T16…T18) are in ./navigation.ts; Send opens the
// approve-and-send sheet (./InvoiceSendSheet).
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useMemo, useState, type ReactNode } from "react";
import { Pressable, RefreshControl, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useLastUpdated } from "@/query";
import {
  AmountText,
  Button,
  Card,
  Icon,
  ListRow,
  Sheet,
  SkeletonList,
  StatusChip,
  Text,
  useSnackbar,
  useTheme,
  type IconName,
} from "@/ui";

import {
  invoiceKeys,
  PERMISSIONS,
  useInvoice,
  useInvoiceReminders,
  useMyPermissions,
  useRevisions,
  type InvoiceDetail,
  type InvoiceReminders,
  type RevisionList,
} from "./api";
import { copyText } from "./device";
import { invoiceRoutes } from "./navigation";
import { useInvoiceSendAction } from "./InvoiceSendSheet";
import { PayLinkSheet } from "./PayLinkSheet";
import { reminderActionVisible, ReminderSheet } from "./ReminderSheet";
import { RevisionHistorySheet } from "./RevisionHistorySheet";
import { OPEN_STATUSES, useInvoiceStatus } from "./status";

const POSTED = new Set(["approved", "sent", "partially_paid", "paid"]);

export function InvoiceDetailScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.detail");
  const params = useLocalSearchParams<{ id?: string; revision?: string }>();
  const id = typeof params.id === "string" ? params.id : null;
  const linked =
    typeof params.revision === "string" && /^\d{1,4}$/.test(params.revision)
      ? Number(params.revision)
      : null;
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const [openedAt] = useState(() => Date.now());
  const invoice = useInvoice(orgId, id, { alwaysRefetch: linked !== null });
  // Linked to a revision: only data fetched since the screen opened (never stale data).
  const fresh = linked === null || invoice.dataUpdatedAt >= openedAt;
  const data = fresh ? invoice.data : undefined;
  const revised = (data?.revision ?? 0) > 0;
  const revisions = useRevisions(orgId, id, !!data && data.revision !== null);
  const reminders = useInvoiceReminders(orgId, id, !!data && POSTED.has(data.status));
  const updated = useLastUpdated(orgId && id ? invoiceKeys.detail(orgId, id) : null);
  const tSales = useT("sales.invoice");
  // Y-02-T48: a draft has no number yet — "Draft invoice", not "Invoice " (title and heading).
  const title = data
    ? data.number_display || data.number
      ? t("title", { number: data.number_display || data.number })
      : tSales("draftTitle")
    : "";
  const router = useRouter();
  const [history, setHistory] = useState(false);

  let content: ReactNode;
  if (invoice.isPending || (!data && invoice.isFetching)) {
    content = (
      <View testID="invoice-loading" style={{ padding: theme.space["4"] }}>
        <SkeletonList rows={6} />
      </View>
    );
  } else if (!data) {
    content = (
      <View style={{ flex: 1, padding: theme.space["4"] }}>
        <QueryErrorView
          testID="invoice-error"
          error={invoice.error}
          org={orgId}
          onRetry={() => void invoice.refetch()}
          retrying={invoice.isFetching}
        />
      </View>
    );
  } else {
    content = (
      <>
        <ScrollView
          testID="invoice-detail"
          style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
          contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
          refreshControl={
            <RefreshControl
              refreshing={invoice.isRefetching}
              onRefresh={() => void invoice.refetch()}
              accessibilityLabel={title}
            />
          }
        >
          {updated.label ? (
            <Text variant="caption" tone="muted" testID="invoice-updated">
              {updated.label}
            </Text>
          ) : null}
          {linked !== null && data.revision !== null && linked !== data.revision ? (
            <UpdatedBanner
              invoice={data}
              linked={linked}
              revisions={revisions.data}
              onViewOld={() => router.push(invoiceRoutes.revision(data.id, linked))}
            />
          ) : null}
          <InvoiceHeader invoice={data} />
          <LinesCard invoice={data} />
          <TotalsCard invoice={data} />
          {POSTED.has(data.status) ? <PaymentsCard invoice={data} /> : null}
          {revised ? (
            <Button
              testID="invoice-history"
              variant="secondary"
              icon="clock"
              label={t("history", { count: revisions.data?.revisions.length ?? 2 })}
              accessibilityHint={t("historyHint")}
              onPress={() => setHistory(true)}
            />
          ) : null}
          <ActivityCard
            invoice={data}
            revisions={revised ? revisions.data : undefined}
            reminders={reminders.data}
          />
        </ScrollView>
        <ActionBar
          invoice={data}
          orgId={orgId}
          reminders={reminders.data}
          onHistory={() => setHistory(true)}
        />
        <RevisionHistorySheet
          visible={history}
          onClose={() => setHistory(false)}
          orgId={orgId}
          invoiceId={data.id}
          currency={data.currency}
          revisions={revisions.data}
          loading={revisions.isPending}
          error={revisions.data ? null : revisions.error}
          onRetry={() => void revisions.refetch()}
          onOpenRevision={(n) => {
            setHistory(false);
            router.push(invoiceRoutes.revision(data.id, n));
          }}
        />
      </>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <Stack.Screen options={{ title }} />
      {content}
    </View>
  );
}

// ---- "Updated to 101-2" (a link to an older revision) -----------------------------------------

function UpdatedBanner({
  invoice,
  linked,
  revisions,
  onViewOld,
}: {
  invoice: InvoiceDetail;
  linked: number;
  revisions: RevisionList | undefined;
  onViewOld: () => void;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.detail");
  const listed = revisions?.revisions.find((r) => r.revision === linked);
  // The number the link was sent with (ADR-0006: "<number>-<n>", 0 = the number itself).
  const old =
    listed?.number_display ?? (linked === 0 ? invoice.number : `${invoice.number}-${linked}`);
  const exists = !revisions || !!listed;
  return (
    <Card testID="invoice-updated-banner" tone="accent">
      <View
        accessible
        accessibilityRole="alert"
        accessibilityLiveRegion="polite"
        style={{ gap: theme.space["1"] }}
      >
        <Text variant="subheading">{t("updatedTitle", { number: invoice.number_display })}</Text>
        <Text>{t("updatedBody", { old })}</Text>
      </View>
      {exists && linked < (invoice.revision ?? 0) ? (
        <Button
          testID="invoice-view-old"
          variant="ghost"
          label={t("viewOld", { old })}
          onPress={onViewOld}
          style={{ marginTop: theme.space["2"] }}
        />
      ) : null}
    </Card>
  );
}

// ---- header -----------------------------------------------------------------------------------

function InvoiceHeader({ invoice }: { invoice: InvoiceDetail }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.detail");
  const tList = useT("mobileInvoices.list");
  const f = useFormat();
  const snackbar = useSnackbar();
  const status = useInvoiceStatus()(invoice.status, isOverdue(invoice, f.timeZone));
  const tSales = useT("sales.invoice");
  const number = invoice.number_display || invoice.number;
  const heading = number ? t("title", { number }) : tSales("draftTitle");
  const revised = (invoice.revision ?? 0) > 0;
  const copy = () => {
    if (!number) return;
    void copyText(number).then(() => snackbar.show({ message: t("copied", { number }) }));
  };
  return (
    <Card testID="invoice-header">
      <View style={{ gap: theme.space["2"] }}>
        <Pressable
          testID="invoice-number"
          accessibilityRole="header"
          accessibilityLabel={heading}
          accessibilityHint={number ? t("numberHint") : undefined}
          accessibilityActions={number ? [{ name: "longpress", label: t("numberHint") }] : []}
          onAccessibilityAction={(event) => {
            if (event.nativeEvent.actionName === "longpress") copy();
          }}
          onLongPress={copy}
          style={{ minHeight: 44, justifyContent: "center" }}
        >
          <Text variant="title">{heading}</Text>
        </Pressable>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
          <StatusChip testID="invoice-status" label={status.label} tone={status.tone} />
          {revised ? (
            <StatusChip
              testID="invoice-revised"
              label={tList("revisedBadge", { number })}
              tone="accent"
              icon="refresh"
            />
          ) : null}
        </View>
        {invoice.disputed ? (
          <Banner testID="invoice-disputed" icon="warning" text={t("disputed")} />
        ) : null}
        {invoice.status === "void" ? (
          <Banner testID="invoice-voided" icon="info" text={t("voided")} />
        ) : null}
        <Field label={t("customer")} value={invoice.customer.name} />
        <Field label={t("date")} value={f.date(invoice.date)} />
        {invoice.due_date ? <Field label={t("dueDate")} value={f.date(invoice.due_date)} /> : null}
        {invoice.reference ? <Field label={t("reference")} value={invoice.reference} /> : null}
      </View>
    </Card>
  );
}

function isOverdue(invoice: InvoiceDetail, timeZone: string): boolean {
  if (!OPEN_STATUSES.has(invoice.status) || !invoice.due_date) return false;
  const today = new Intl.DateTimeFormat("en-CA", { timeZone }).format(new Date());
  return invoice.due_date < today && !/^-?0+(\.0+)?$/.test(invoice.amount_due);
}

export function Banner({ icon, text, testID }: { icon: IconName; text: string; testID?: string }) {
  const theme = useTheme();
  return (
    <View
      testID={testID}
      accessible
      accessibilityRole="alert"
      accessibilityLabel={text}
      style={{
        flexDirection: "row",
        gap: theme.space["2"],
        padding: theme.space["3"],
        borderRadius: theme.radius.md,
        backgroundColor: theme.colors.surface.subtle,
      }}
    >
      <Icon name={icon} />
      <Text style={{ flex: 1 }}>{text}</Text>
    </View>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  const theme = useTheme();
  return (
    <View accessible accessibilityLabel={`${label}, ${value}`} style={{ gap: theme.space["0-5"] }}>
      <Text variant="caption" tone="muted">
        {label}
      </Text>
      <Text>{value}</Text>
    </View>
  );
}

// ---- lines, totals, payments ------------------------------------------------------------------

function quantityText(value: string): string {
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
}

function SectionTitle({ children }: { children: string }) {
  const theme = useTheme();
  return (
    <Text
      variant="subheading"
      accessibilityRole="header"
      style={{ paddingHorizontal: theme.space["4"], paddingTop: theme.space["4"] }}
    >
      {children}
    </Text>
  );
}

function LinesCard({ invoice }: { invoice: InvoiceDetail }) {
  const t = useT("mobileInvoices.detail");
  const f = useFormat();
  return (
    <Card testID="invoice-lines" padded={false}>
      <SectionTitle>{t("lines")}</SectionTitle>
      {invoice.lines.map((line) => (
        <ListRow
          key={line.id}
          testID={`invoice-line-${line.position}`}
          title={line.description || line.item?.name || "—"}
          subtitle={[
            t("lineDetail", {
              quantity: quantityText(line.quantity),
              price: f.money(line.unit_price, { currency: invoice.currency }),
            }),
            line.tax_code ? t("lineTax", { code: line.tax_code.code }) : null,
          ]
            .filter(Boolean)
            .join(" · ")}
          value={<AmountText value={line.net} currency={invoice.currency} />}
        />
      ))}
    </Card>
  );
}

function TotalRow({
  label,
  value,
  currency,
  strong = false,
  testID,
}: {
  label: string;
  value: string;
  currency: string;
  strong?: boolean;
  testID?: string;
}) {
  const theme = useTheme();
  return (
    <View
      testID={testID}
      style={{ flexDirection: "row", justifyContent: "space-between", gap: theme.space["2"] }}
    >
      <Text variant={strong ? "bodyStrong" : "body"} style={{ flexShrink: 1 }}>
        {label}
      </Text>
      <AmountText value={value} currency={currency} variant={strong ? "amountLarge" : "amount"} />
    </View>
  );
}

const isZero = (value: string) => !/[1-9]/.test(value);

function TotalsCard({ invoice }: { invoice: InvoiceDetail }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.detail");
  const c = invoice.currency;
  return (
    <Card testID="invoice-totals">
      <View style={{ gap: theme.space["2"] }}>
        <TotalRow label={t("subtotal")} value={invoice.subtotal} currency={c} />
        {!isZero(invoice.discount_total) ? (
          <TotalRow label={t("discount")} value={`-${invoice.discount_total}`} currency={c} />
        ) : null}
        {invoice.taxes.map((tax) => (
          <TotalRow
            key={tax.key}
            testID={`invoice-tax-${tax.key}`}
            label={tax.name}
            value={tax.amount}
            currency={c}
          />
        ))}
        <TotalRow
          testID="invoice-total"
          label={t("total")}
          value={invoice.total}
          currency={c}
          strong
        />
        {!isZero(invoice.amount_paid) ? (
          <TotalRow label={t("paid")} value={`-${invoice.amount_paid}`} currency={c} />
        ) : null}
        {POSTED.has(invoice.status) ? (
          <TotalRow
            testID="invoice-amount-due"
            label={t("amountDue")}
            value={invoice.amount_due}
            currency={c}
            strong
          />
        ) : null}
      </View>
    </Card>
  );
}

function PaymentsCard({ invoice }: { invoice: InvoiceDetail }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.detail");
  const f = useFormat();
  return (
    <Card testID="invoice-payments" padded={false}>
      <SectionTitle>{t("payments")}</SectionTitle>
      {invoice.payments.length === 0 ? (
        <Text tone="muted" style={{ padding: theme.space["4"] }}>
          {t("noPayments")}
        </Text>
      ) : (
        invoice.payments.map((payment) => (
          <ListRow
            key={`${payment.kind}-${payment.id}-${payment.date}`}
            testID={`invoice-payment-${payment.id}`}
            title={t("paymentKind", { kind: payment.kind })}
            subtitle={t("paymentRow", {
              date: f.date(payment.date),
              reference: payment.reference || "none",
            })}
            value={<AmountText value={payment.amount} currency={invoice.currency} />}
          />
        ))
      )}
    </Card>
  );
}

// ---- activity ---------------------------------------------------------------------------------

interface ActivityEvent {
  key: string;
  at: string;
  text: string;
  detail?: string;
}

function useActivity(
  invoice: InvoiceDetail,
  revisions: RevisionList | undefined,
  reminders: InvoiceReminders | undefined,
): ActivityEvent[] {
  const t = useT("mobileInvoices.detail");
  const f = useFormat();
  return useMemo(() => {
    const events: ActivityEvent[] = [];
    const add = (key: string, at: string | null, values: Record<string, string>) => {
      if (at) events.push({ key, at, text: t("event", { name: "none", ...values }) });
    };
    add("submitted", invoice.submitted_at, { event: "submitted" });
    add("approved", invoice.approved_at, {
      event: "approved",
      name: invoice.approved_by || "none",
    });
    add("sent", invoice.sent_at, { event: "sent" });
    add("voided", invoice.voided_at, { event: "voided" });
    for (const row of revisions?.revisions ?? []) {
      if (row.revision === 0) continue;
      events.push({
        key: `revised-${row.revision}`,
        at: row.created_at,
        text: t("event", {
          event: "revised",
          number: row.number_display,
          name: row.created_by || "none",
        }),
        ...(row.reason ? { detail: t("eventReason", { reason: row.reason }) } : {}),
      });
    }
    for (const payment of invoice.payments) {
      events.push({
        key: `payment-${payment.kind}-${payment.id}-${payment.date}`,
        at: payment.date,
        text: t("event", {
          event: "payment",
          kind: payment.kind,
          name: "none",
          amount: f.money(payment.amount, { currency: invoice.currency }),
        }),
      });
    }
    for (const log of reminders?.log ?? []) {
      events.push({
        key: `reminder-${log.id}`,
        at: log.at,
        text: t("event", { event: "reminder", status: log.status, name: "none" }),
        ...(log.recipients.length ? { detail: log.recipients.join(", ") } : {}),
      });
    }
    return events.sort((a, b) => (a.at < b.at ? 1 : a.at > b.at ? -1 : 0));
  }, [invoice, revisions, reminders, t, f]);
}

function ActivityCard(props: {
  invoice: InvoiceDetail;
  revisions: RevisionList | undefined;
  reminders: InvoiceReminders | undefined;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.detail");
  const f = useFormat();
  const events = useActivity(props.invoice, props.revisions, props.reminders);
  if (events.length === 0) return null;
  return (
    <Card testID="invoice-activity">
      <View style={{ gap: theme.space["3"] }}>
        <Text variant="subheading" accessibilityRole="header">
          {t("activity")}
        </Text>
        {events.map((event) => (
          <View
            key={event.key}
            testID={`activity-${event.key}`}
            accessible
            style={{ flexDirection: "row", gap: theme.space["3"] }}
          >
            <Icon name="dot" color={theme.colors.text.muted} />
            <View style={{ flex: 1, gap: theme.space["0-5"] }}>
              <Text>{event.text}</Text>
              {event.detail ? (
                <Text variant="caption" tone="muted">
                  {event.detail}
                </Text>
              ) : null}
              <Text variant="caption" tone="muted">
                {event.at.length > 10 ? f.dateTime(event.at) : f.date(event.at)}
              </Text>
            </View>
          </View>
        ))}
      </View>
    </Card>
  );
}

// ---- the sticky action bar --------------------------------------------------------------------

function ActionBar({
  invoice,
  orgId,
  reminders,
  onHistory,
}: {
  invoice: InvoiceDetail;
  orgId: string | null;
  reminders: InvoiceReminders | undefined;
  onHistory: () => void;
}) {
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  const t = useT("mobileInvoices.detail");
  const router = useRouter();
  const permissions = useMyPermissions(orgId);
  const can = (permission: string) => permissions.data?.has(permission) ?? false;
  const send = useInvoiceSendAction(invoice, orgId);
  const [more, setMore] = useState(false);
  const [payLink, setPayLink] = useState(false);
  const [remind, setRemind] = useState(false);

  const status = invoice.status;
  const canSend =
    send.visible && can(PERMISSIONS.send) && (status !== "draft" || can(PERMISSIONS.approve));
  // A draft is edited; a posted invoice is revised (ADR-0006: needs the approve permission).
  const canEdit =
    status === "draft" ? can(PERMISSIONS.write) : POSTED.has(status) && can(PERMISSIONS.approve);

  const moreItems: { key: string; label: string; icon: IconName; onPress: () => void }[] = [];
  moreItems.push({
    key: "pdf",
    label: t("pdf"),
    icon: "document",
    onPress: () => router.push(invoiceRoutes.pdf(invoice.id)),
  });
  // Y-02-T21: never for paid, void or disputed invoices.
  if (can(PERMISSIONS.send) && reminderActionVisible(invoice, reminders)) {
    moreItems.push({
      key: "remind",
      label: t("remind"),
      icon: "bell",
      onPress: () => setRemind(true),
    });
  }
  if ((invoice.revision ?? 0) > 0) {
    moreItems.push({ key: "history", label: t("revisions"), icon: "clock", onPress: onHistory });
  }

  return (
    <View
      testID="invoice-actions"
      accessibilityRole="toolbar"
      accessibilityLabel={t("actions")}
      style={{
        flexDirection: "row",
        flexWrap: "wrap",
        gap: theme.space["2"],
        paddingHorizontal: theme.space["4"],
        paddingTop: theme.space["3"],
        paddingBottom: theme.space["3"] + insets.bottom,
        borderTopWidth: 1,
        borderTopColor: theme.colors.border.default,
        backgroundColor: theme.colors.surface.default,
      }}
    >
      {canSend ? (
        <Button testID="action-send" label={t("send")} icon="external" onPress={send.start} />
      ) : null}
      {OPEN_STATUSES.has(status) ? (
        <Button
          testID="action-pay-link"
          variant="secondary"
          label={t("shareLink")}
          icon="wallet"
          onPress={() => setPayLink(true)}
        />
      ) : null}
      {canEdit ? (
        <Button
          testID="action-edit"
          variant="secondary"
          label={t("edit")}
          onPress={() => router.push(invoiceRoutes.edit(invoice.id))}
        />
      ) : null}
      {moreItems.length > 0 ? (
        <Button
          testID="action-more"
          variant="ghost"
          label={t("more")}
          icon="more"
          onPress={() => setMore(true)}
        />
      ) : null}
      {send.sheet}
      <PayLinkSheet
        visible={payLink}
        onClose={() => setPayLink(false)}
        orgId={orgId}
        invoice={invoice}
        canCreate={can(PERMISSIONS.send)}
      />
      <ReminderSheet
        visible={remind}
        onClose={() => setRemind(false)}
        orgId={orgId}
        invoice={invoice}
      />
      <Sheet
        testID="invoice-more"
        visible={more}
        onClose={() => setMore(false)}
        title={t("moreTitle")}
      >
        {moreItems.map((item) => (
          <ListRow
            key={item.key}
            testID={`more-${item.key}`}
            title={item.label}
            leadingIcon={item.icon}
            onPress={() => {
              setMore(false);
              item.onPress();
            }}
          />
        ))}
      </Sheet>
    </View>
  );
}
