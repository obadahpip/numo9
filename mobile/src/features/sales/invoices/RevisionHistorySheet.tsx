// Y-02-T14: the revision history sheet — 101 → 101-1 → 101-2 (newest first), who saved each
// revision, when and why, Current / Superseded, and what changed: diff rows (old → new quantity,
// unit price, tax, line total; tax per component; invoice total) from the backend's revision
// diff (GET …/revisions/{n}/diff, the A-04 field diffs of the two snapshots). Tapping a
// superseded revision opens its read-only view (/invoices/<id>/revisions/<n>).
import { View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { ListRow, Sheet, SkeletonList, StatusChip, Text, useTheme } from "@/ui";

import {
  useRevisionDiff,
  type DiffValue,
  type RevisionDiff,
  type RevisionList,
  type RevisionRow,
} from "./api";

export interface RevisionHistorySheetProps {
  visible: boolean;
  onClose: () => void;
  orgId: string | null;
  invoiceId: string;
  currency: string;
  revisions: RevisionList | undefined;
  loading: boolean;
  /** The revisions couldn't be read (shown with its cause and Try again). */
  error: unknown;
  onRetry: () => void;
  /** Open a superseded revision (read-only view). */
  onOpenRevision: (revision: number) => void;
}

export function RevisionHistorySheet(props: RevisionHistorySheetProps) {
  const theme = useTheme();
  const t = useT("mobileInvoices.revisions");
  const rows = [...(props.revisions?.revisions ?? [])].sort((a, b) => b.revision - a.revision);
  return (
    <Sheet
      testID="revision-history"
      visible={props.visible}
      onClose={props.onClose}
      title={t("title")}
      scrollable
    >
      <View style={{ gap: theme.space["3"] }}>
        <Text tone="muted">{t("intro")}</Text>
        {props.loading ? (
          <SkeletonList rows={3} />
        ) : props.error ? (
          <QueryErrorView compact error={props.error} org={props.orgId} onRetry={props.onRetry} />
        ) : rows.length <= 1 ? (
          <Text testID="revision-single">{t("single")}</Text>
        ) : (
          rows.map((row) => (
            <RevisionEntry
              key={row.id}
              row={row}
              orgId={props.orgId}
              invoiceId={props.invoiceId}
              currency={props.currency}
              onOpen={() => props.onOpenRevision(row.revision)}
            />
          ))
        )}
      </View>
    </Sheet>
  );
}

function RevisionEntry({
  row,
  orgId,
  invoiceId,
  currency,
  onOpen,
}: {
  row: RevisionRow;
  orgId: string | null;
  invoiceId: string;
  currency: string;
  onOpen: () => void;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.revisions");
  const f = useFormat();
  const money = (value: string) => f.money(value, { currency });
  const subtitle = [
    row.created_by ? t("by", { name: row.created_by }) : null,
    t("total", { total: money(row.total), tax: money(row.tax_total) }),
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <View testID={`revision-${row.revision}`} style={{ gap: theme.space["2"] }}>
      <ListRow
        testID={`revision-row-${row.revision}`}
        title={t("row", { number: row.number_display, date: f.date(row.issued_on) })}
        subtitle={subtitle}
        detail={
          <StatusChip
            label={row.current ? t("current") : t("superseded")}
            tone={row.current ? "success" : "neutral"}
          />
        }
        {...(row.current
          ? {}
          : { onPress: onOpen, accessibilityHint: t("open", { number: row.number_display }) })}
      />
      {row.reason ? (
        <Text style={{ paddingHorizontal: theme.space["4"] }}>
          {t("reason", { reason: row.reason })}
        </Text>
      ) : null}
      {row.revision > 0 ? (
        <RevisionDiffRows
          orgId={orgId}
          invoiceId={invoiceId}
          revision={row.revision}
          currency={currency}
        />
      ) : null}
    </View>
  );
}

const LINE_FIELDS = ["quantity", "unit", "tax_code", "amount", "description"] as const;
const MONEY_FIELDS = new Set(["unit", "amount"]);

/** The diff rows of one revision against the one before it. */
export function RevisionDiffRows({
  orgId,
  invoiceId,
  revision,
  currency,
}: {
  orgId: string | null;
  invoiceId: string;
  revision: number;
  currency: string;
}) {
  const diff = useRevisionDiff(orgId, invoiceId, revision);
  if (diff.isPending) return <SkeletonList rows={2} />;
  if (!diff.data) {
    return (
      <QueryErrorView compact error={diff.error} org={orgId} onRetry={() => void diff.refetch()} />
    );
  }
  return <DiffRows diff={diff.data} currency={currency} />;
}

function DiffRows({ diff, currency }: { diff: RevisionDiff; currency: string }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.revisions");
  const f = useFormat();
  const show = (field: string, value: DiffValue): string => {
    if (value === null || value === undefined || value === "") return t("empty");
    if (MONEY_FIELDS.has(field) && typeof value === "string") return f.money(value, { currency });
    return String(value);
  };
  const rows: { key: string; text: string }[] = [];
  for (const line of diff.lines) {
    const before = line.before ?? {};
    const after = line.after ?? {};
    for (const field of LINE_FIELDS) {
      const a = before[field] ?? null;
      const b = after[field] ?? null;
      if (a === b) continue;
      rows.push({
        key: `line-${line.line}-${field}`,
        text: `${t("line", { line: line.line, change: line.change })} · ${t("diffRow", {
          field: t("field", { field }),
          before: show(field, a),
          after: show(field, b),
        })}`,
      });
    }
  }
  for (const [key, tax] of Object.entries(diff.taxes)) {
    rows.push({
      key: `tax-${key}`,
      text: t("diffRow", {
        field: tax.name,
        before: show("amount", tax.before),
        after: show("amount", tax.after),
      }),
    });
  }
  const money = (value: string) => f.money(value, { currency });
  const totals = diff.totals;
  return (
    <View
      testID={`revision-diff-${diff.revision}`}
      style={{
        gap: theme.space["1"],
        marginHorizontal: theme.space["4"],
        padding: theme.space["3"],
        borderRadius: theme.radius.md,
        backgroundColor: theme.colors.surface.subtle,
      }}
    >
      <Text variant="label">
        {t("changes", { before: diff.against_number ?? "", after: diff.number_display })}
      </Text>
      {rows.length === 0 ? <Text tone="muted">{t("noChanges")}</Text> : null}
      {rows.map((row) => (
        <Text key={row.key} testID={`diff-${diff.revision}-${row.key}`}>
          {row.text}
        </Text>
      ))}
      <Text testID={`diff-${diff.revision}-total`} variant="bodyStrong">
        {t("totals", {
          before: money(totals.total.before),
          after: money(totals.total.after),
          delta: f.money(totals.total.delta, { currency, sign: "always" }),
        })}
      </Text>
      <Text testID={`diff-${diff.revision}-tax`}>
        {t("taxTotals", {
          before: money(totals.tax_total.before),
          after: money(totals.tax_total.after),
          delta: f.money(totals.tax_total.delta, { currency, sign: "always" }),
        })}
      </Text>
    </View>
  );
}
