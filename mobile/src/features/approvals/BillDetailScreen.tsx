// Y-02-T25 / T26: a bill to decide with its evidence — header (supplier, amount, due date, status),
// the approval block (limit indicator, why not, Approve / Reject → DecisionSheet), the attachments
// (image zoom, PDF download + open/share), the lines, the tax, the PO/GRN match summary, duplicate
// suspects and the history. The server computes every figure; nothing is recalculated here.
import { useLocalSearchParams } from "expo-router";
import { useState, type ReactNode } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { useWriteGuard } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import {
  AmountText,
  Button,
  Card,
  ListRow,
  SkeletonList,
  StatusChip,
  Text,
  useTheme,
  type ConfirmSummaryRow,
  type StatusTone,
} from "@/ui";

import { BillChips } from "./ApprovalChips";
import {
  APPROVE_FEATURE,
  useBill,
  useBillApproval,
  useBillAttachments,
  useBillPreview,
  type BillApprovalRow,
  type BillDetail,
  type BillHistoryEvent,
  type BillStatus,
  type MatchRow,
} from "./api";
import { AttachmentViewer } from "./AttachmentViewer";
import { DecisionSheet, type DecisionAction } from "./DecisionSheet";
import { useBlockedText } from "./reasons";

const STATUS_TONE: Record<BillStatus, StatusTone> = {
  draft: "neutral",
  awaiting_approval: "warning",
  awaiting_payment: "info",
  partially_paid: "info",
  paid: "success",
  void: "neutral",
};
const MATCH_TONE: Record<MatchRow["status"], StatusTone> = {
  green: "success",
  amber: "warning",
  red: "danger",
};

export function BillDetailScreen() {
  const { id = "" } = useLocalSearchParams<{ id: string }>();
  const theme = useTheme();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const bill = useBill(orgId, id);
  const approval = useBillApproval(orgId, id);
  const preview = useBillPreview(orgId, id);
  const attachments = useBillAttachments(orgId, id);
  const [action, setAction] = useState<DecisionAction | null>(null);
  const t = useT("mobileApprovals.bill");

  if (bill.isPending) {
    return (
      <View testID="bill-loading" style={{ padding: theme.space["4"] }}>
        <SkeletonList rows={5} />
      </View>
    );
  }
  if (bill.isError && !bill.data) {
    return (
      <QueryErrorView
        testID="bill-error"
        error={bill.error}
        org={orgId}
        onRetry={() => void bill.refetch()}
        retrying={bill.isFetching}
      />
    );
  }
  const data = bill.data;
  if (!data) return null;
  const row = approval.data?.approval ?? null;
  const refreshAll = () => {
    void bill.refetch();
    void approval.refetch();
    void preview.refetch();
    void attachments.refetch();
  };

  return (
    <View style={{ flex: 1 }}>
      <ScrollView
        testID="bill-detail"
        style={{ backgroundColor: theme.colors.surface.subtle }}
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
        refreshControl={
          <RefreshControl
            refreshing={bill.isRefetching}
            onRefresh={refreshAll}
            accessibilityLabel={t("refresh")}
          />
        }
      >
        <BillHeader bill={data} />
        {row ? <ApprovalBlock row={row} onDecide={setAction} /> : <Decided bill={data} />}
        <Section title={t("attachments")} testID="bill-attachments">
          {attachments.isPending ? (
            <SkeletonList rows={1} />
          ) : attachments.isError ? (
            <QueryErrorView
              compact
              error={attachments.error}
              org={orgId}
              onRetry={() => void attachments.refetch()}
            />
          ) : orgId ? (
            <AttachmentViewer
              orgId={orgId}
              testID="bill-attachment-list"
              documents={(attachments.data ?? []).map((link) => ({
                id: link.document.id,
                name: link.document.name,
                mime: link.document.mime,
              }))}
            />
          ) : null}
        </Section>
        <Lines bill={data} />
        <Totals bill={data} />
        <Section title={t("match.title")} testID="bill-match">
          {preview.isPending ? (
            <SkeletonList rows={1} />
          ) : preview.isError ? (
            <QueryErrorView
              compact
              error={preview.error}
              org={orgId}
              onRetry={() => void preview.refetch()}
            />
          ) : (
            <MatchSummary bill={data} rows={preview.data?.match ?? []} />
          )}
          {preview.data?.duplicates.map((suspect) => (
            <StatusChip
              key={suspect.id}
              testID={`bill-duplicate-${suspect.id}`}
              tone="warning"
              label={suspect.message}
            />
          ))}
        </Section>
        <Section title={t("history.title")} testID="bill-history">
          {approval.isPending ? (
            <SkeletonList rows={2} />
          ) : approval.isError ? (
            <QueryErrorView
              compact
              error={approval.error}
              org={orgId}
              onRetry={() => void approval.refetch()}
            />
          ) : (
            <History events={approval.data?.history ?? []} />
          )}
        </Section>
      </ScrollView>
      {row && action ? (
        <DecisionSheet
          orgId={orgId}
          kind="bill"
          id={data.id}
          action={action}
          onClose={() => setAction(null)}
          party={data.supplier.name}
          context={{
            amount: row.amount,
            limit: row.limit,
            currency: row.currency,
            routing: row.routing,
          }}
          rows={summaryRows(data, t)}
          variance={row.match === "amber" || row.match === "red"}
        />
      ) : null}
    </View>
  );
}

function summaryRows(bill: BillDetail, t: ReturnType<typeof useT>) {
  const accounts = [
    ...new Set(
      bill.lines.map((line) => (line.account ? `${line.account.code} ${line.account.name}` : "")),
    ),
  ].filter(Boolean);
  const rows: ConfirmSummaryRow[] = [];
  if (bill.supplier_invoice_no)
    rows.push({ label: t("supplierInvoice"), value: bill.supplier_invoice_no });
  if (accounts.length > 0) {
    rows.push({
      label: t("account", { count: accounts.length }),
      value: accounts.length === 1 ? accounts[0] : t("accounts", { count: accounts.length }),
    });
  }
  rows.push({ label: t("tax"), amount: bill.tax_total, currency: bill.currency });
  return rows;
}

function Section({
  title,
  testID,
  children,
}: {
  title: string;
  testID?: string;
  children: ReactNode;
}) {
  const theme = useTheme();
  return (
    <Card testID={testID}>
      <View style={{ gap: theme.space["2"] }}>
        <Text variant="subheading" accessibilityRole="header">
          {title}
        </Text>
        {children}
      </View>
    </Card>
  );
}

function BillHeader({ bill }: { bill: BillDetail }) {
  const theme = useTheme();
  const t = useT("mobileApprovals.bill");
  const f = useFormat();
  return (
    <Card testID="bill-header">
      <View style={{ gap: theme.space["2"] }}>
        <Text variant="heading" accessibilityRole="header">
          {bill.supplier.name}
        </Text>
        <AmountText value={bill.total} currency={bill.currency} variant="amountLarge" />
        <StatusChip
          testID="bill-status"
          tone={STATUS_TONE[bill.status] ?? "neutral"}
          label={bill.status_label}
        />
        <Text tone="muted">
          {[
            bill.number || t("noNumber"),
            bill.supplier_invoice_no
              ? t("supplierInvoiceNo", { number: bill.supplier_invoice_no })
              : null,
          ]
            .filter(Boolean)
            .join(" · ")}
        </Text>
        <Text tone="muted">
          {t("dates", {
            date: f.date(bill.date),
            due: bill.due_date ? f.date(bill.due_date) : t("noDue"),
          })}
        </Text>
      </View>
    </Card>
  );
}

function ApprovalBlock({
  row,
  onDecide,
}: {
  row: BillApprovalRow;
  onDecide: (action: DecisionAction) => void;
}) {
  const theme = useTheme();
  const t = useT("mobileApprovals.bill");
  const tDecision = useT("mobileApprovals.decision");
  const online = useWriteGuard(APPROVE_FEATURE.bill);
  const blockedText = useBlockedText();
  const reason = row.blocked
    ? blockedText("bill", row.blocked, {
        amount: row.amount,
        limit: row.limit,
        currency: row.currency,
        routing: row.routing,
      })
    : undefined;
  const rejectReason = row.blocked === "self" || row.blocked === "not_routed" ? reason : undefined;
  return (
    <Card testID="bill-approval">
      <View style={{ gap: theme.space["3"] }}>
        <Text variant="subheading" accessibilityRole="header">
          {t("approvalTitle")}
        </Text>
        <BillChips row={row} />
        {row.routing ? <Text tone="muted">{row.routing}</Text> : null}
        {online.blockedBy === "offline" ? (
          <Text tone="warning" testID="bill-offline" accessibilityRole="alert">
            {t("offline")}
          </Text>
        ) : null}
        <Button
          testID="bill-approve"
          label={tDecision("approve")}
          disabledReason={row.can_approve ? online.disabledReason : reason}
          onPress={online.guard(() => onDecide("approve"))}
        />
        <Button
          testID="bill-reject"
          label={tDecision("reject")}
          variant="secondary"
          disabledReason={rejectReason ?? online.disabledReason}
          onPress={online.guard(() => onDecide("reject"))}
        />
      </View>
    </Card>
  );
}

/** A bill not awaiting approval (decided, or still a draft): who approved it, when. */
function Decided({ bill }: { bill: BillDetail }) {
  const t = useT("mobileApprovals.bill");
  const f = useFormat();
  if (!bill.approved_at) return null;
  return (
    <Card testID="bill-decided">
      <Text>
        {t("approvedBy", {
          name: bill.approved_by || t("someone"),
          date: f.dateTime(bill.approved_at),
        })}
      </Text>
    </Card>
  );
}

function Lines({ bill }: { bill: BillDetail }) {
  const t = useT("mobileApprovals.bill");
  const f = useFormat();
  return (
    <Section title={t("lines", { count: bill.lines.length })} testID="bill-lines">
      {bill.lines.map((line) => (
        <ListRow
          key={line.id}
          testID={`bill-line-${line.id}`}
          title={line.description || t("lineNoDescription")}
          subtitle={[
            line.account ? `${line.account.code} ${line.account.name}` : t("noAccount"),
            t("quantityPrice", {
              quantity: Number(line.quantity),
              price: f.money(line.unit_price, { currency: bill.currency }),
            }),
            line.tax_code ? line.tax_code.code : null,
          ]
            .filter(Boolean)
            .join(" · ")}
          value={<AmountText value={line.amount} currency={bill.currency} />}
        />
      ))}
    </Section>
  );
}

function Totals({ bill }: { bill: BillDetail }) {
  const theme = useTheme();
  const t = useT("mobileApprovals.bill");
  const row = (label: string, value: string, testID: string, strong = false) => (
    <View
      key={testID}
      testID={testID}
      style={{ flexDirection: "row", justifyContent: "space-between", gap: theme.space["2"] }}
    >
      <Text variant={strong ? "bodyStrong" : "body"}>{label}</Text>
      <AmountText value={value} currency={bill.currency} variant={strong ? "bodyStrong" : "body"} />
    </View>
  );
  return (
    <Section title={t("totals")} testID="bill-totals">
      {row(t("subtotal"), bill.subtotal, "bill-subtotal")}
      {Number(bill.discount_total) !== 0
        ? row(t("discount"), bill.discount_total, "bill-discount")
        : null}
      {row(t("tax"), bill.tax_total, "bill-tax")}
      {row(t("total"), bill.total, "bill-total", true)}
      {Number(bill.holdback_amount) !== 0
        ? row(t("holdback"), bill.holdback_amount, "bill-holdback")
        : null}
    </Section>
  );
}

function MatchSummary({ bill, rows }: { bill: BillDetail; rows: MatchRow[] }) {
  const t = useT("mobileApprovals.bill.match");
  if (!bill.purchase_order && rows.length === 0) {
    return (
      <Text tone="muted" testID="bill-match-none">
        {t("none")}
      </Text>
    );
  }
  return (
    <View>
      {bill.purchase_order ? (
        <Text testID="bill-match-po">{t("po", { po: bill.purchase_order.number })}</Text>
      ) : null}
      {rows.map((row) => (
        <ListRow
          key={row.line}
          testID={`bill-match-line-${row.line}`}
          title={row.description || row.po}
          subtitle={t("figures", {
            ordered: Number(row.ordered),
            received: Number(row.received),
            billed: Number(row.quantity),
          })}
          detail={<StatusChip tone={MATCH_TONE[row.status]} label={t(`status.${row.status}`)} />}
        />
      ))}
    </View>
  );
}

const KNOWN_VERBS = [
  "created",
  "updated",
  "submitted",
  "approved",
  "rejected",
  "voided",
  "deleted",
];

function History({ events }: { events: BillHistoryEvent[] }) {
  const t = useT("mobileApprovals.bill.history");
  const f = useFormat();
  if (events.length === 0) {
    return <Text tone="muted">{t("empty")}</Text>;
  }
  return (
    <View>
      {events.map((event) => (
        <ListRow
          key={event.id}
          testID={`history-${event.id}`}
          title={KNOWN_VERBS.includes(event.verb) ? t(`verbs.${event.verb}`) : event.label}
          subtitle={[
            t("by", { name: event.actor || t("numo9"), date: f.dateTime(event.at) }),
            event.reason ? t("reason", { reason: event.reason }) : null,
          ]
            .filter(Boolean)
            .join("\n")}
        />
      ))}
    </View>
  );
}
