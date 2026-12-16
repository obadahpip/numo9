// Y-02-T24: the flags of a bill awaiting approval — the limit indicator (within / over the
// person's A-03 limit, or no limit), "Possible duplicate" (E-02-T03), the PO match status
// (E-01/E-02-T08: matched / variance / mismatch; nothing without a PO) and "You created this".
// Text + icon on each chip (never colour alone).
import { View } from "react-native";

import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { StatusChip, useTheme, type StatusTone } from "@/ui";

import type { BillApprovalRow, ClaimApprovalRow, MatchStatus } from "./api";

const MATCH_TONE: Record<Exclude<MatchStatus, "none">, StatusTone> = {
  green: "success",
  amber: "warning",
  red: "danger",
};

export function LimitChip({
  row,
  testID,
}: {
  row: Pick<BillApprovalRow | ClaimApprovalRow, "limit" | "blocked">;
  testID?: string;
}) {
  const t = useT("mobileApprovals.chips");
  const f = useFormat();
  if (row.limit === null) {
    return <StatusChip testID={testID} tone="neutral" label={t("noLimit")} />;
  }
  const over = row.blocked === "limit";
  return (
    <StatusChip
      testID={testID}
      tone={over ? "danger" : "success"}
      label={t(over ? "overLimit" : "withinLimit", { limit: f.money(row.limit) })}
    />
  );
}

export function BillChips({ row }: { row: BillApprovalRow }) {
  const theme = useTheme();
  const t = useT("mobileApprovals.chips");
  return (
    <View
      testID={`bill-chips-${row.id}`}
      style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}
    >
      <LimitChip row={row} testID={`bill-limit-${row.id}`} />
      {row.duplicates > 0 ? (
        <StatusChip
          testID={`bill-duplicate-${row.id}`}
          tone="warning"
          label={t("duplicate", { count: row.duplicates })}
        />
      ) : null}
      {row.match !== "none" ? (
        <StatusChip
          testID={`bill-match-${row.id}`}
          tone={MATCH_TONE[row.match]}
          label={t(`match.${row.match}`, { po: row.purchase_order?.number ?? "" })}
        />
      ) : null}
      {row.mine ? (
        <StatusChip testID={`bill-mine-${row.id}`} tone="info" label={t("mine")} />
      ) : null}
    </View>
  );
}

export function ClaimChips({ row }: { row: ClaimApprovalRow }) {
  const theme = useTheme();
  const t = useT("mobileApprovals.chips");
  return (
    <View
      testID={`claim-chips-${row.id}`}
      style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}
    >
      <LimitChip row={row} testID={`claim-limit-${row.id}`} />
      {row.receipts > 0 ? (
        <StatusChip tone="neutral" icon="document" label={t("receipts", { count: row.receipts })} />
      ) : null}
      {row.mine ? (
        <StatusChip testID={`claim-mine-${row.id}`} tone="info" label={t("mineClaim")} />
      ) : null}
    </View>
  );
}
