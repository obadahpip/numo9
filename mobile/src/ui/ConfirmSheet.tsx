/**
 * ConfirmSheet (Y-01-T08): the confirmation for ledger-affecting actions (approve a bill,
 * approve/send an invoice, post a spend, submit a revision) — a bottom sheet summarising what
 * will happen: amount, account, tax rows, plus an optional message ("This creates revision
 * 101-1…"). The confirm button names the action ("Approve $1,250.00"); it shows a reason when
 * it can't be used (e.g. "Needs connection").
 */
import type { ReactNode } from "react";
import { View } from "react-native";

import type { MoneyValue } from "@/format";
import { useT } from "@/i18n";
import { Text, useTheme } from "@/theme";

import { AmountText } from "./AmountText";
import { Button } from "./Button";
import { Icon } from "./icons/Icon";
import { Sheet } from "./Sheet";

export interface ConfirmSummaryRow {
  label: string;
  /** Text value (account, supplier, tax code)… */
  value?: string;
  /** …or an amount (formatted and spoken like everywhere else). */
  amount?: MoneyValue;
  currency?: string;
  /** Emphasise (the total). */
  strong?: boolean;
}

export interface ConfirmSheetProps {
  visible: boolean;
  title: string;
  rows: readonly ConfirmSummaryRow[];
  /** Consequence to read before confirming (revision, re-posting, filed period). */
  message?: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  destructive?: boolean;
  loading?: boolean;
  /** Why confirming isn't possible now; disables the button. */
  confirmDisabledReason?: string;
  /** Extra content under the summary (e.g. a reason field). */
  children?: ReactNode;
  testID?: string;
}

export function ConfirmSheet({
  visible,
  title,
  rows,
  message,
  confirmLabel,
  onConfirm,
  onCancel,
  destructive = false,
  loading = false,
  confirmDisabledReason,
  children,
  testID,
}: ConfirmSheetProps) {
  const theme = useTheme();
  const t = useT("mobileUi.confirm");
  const stacked = theme.largeText;
  return (
    <Sheet
      visible={visible}
      onClose={loading ? () => undefined : onCancel}
      title={title}
      hideCloseButton
      testID={testID}
      footer={
        <>
          <Button
            label={confirmLabel}
            variant={destructive ? "destructive" : "primary"}
            loading={loading}
            disabledReason={confirmDisabledReason}
            onPress={onConfirm}
            testID={testID ? `${testID}-confirm` : undefined}
          />
          <Button label={t("cancel")} variant="secondary" onPress={onCancel} disabled={loading} />
        </>
      }
    >
      <View
        style={{
          borderWidth: 1,
          borderColor: theme.colors.border.default,
          borderRadius: theme.radius.lg,
        }}
      >
        {rows.map((row, index) => (
          <View
            key={`${row.label}-${index}`}
            testID={testID ? `${testID}-row-${index}` : undefined}
            style={{
              flexDirection: stacked ? "column" : "row",
              alignItems: stacked ? "flex-start" : "center",
              gap: theme.space["2"],
              minHeight: 44,
              paddingHorizontal: theme.space["3"],
              paddingVertical: theme.space["2"],
              borderTopWidth: index ? 1 : 0,
              borderTopColor: theme.colors.border.default,
            }}
          >
            <View style={{ flex: stacked ? 0 : 1 }}>
              <Text variant="label" tone="muted">
                {row.label}
              </Text>
            </View>
            {row.amount !== undefined ? (
              <AmountText
                value={row.amount}
                currency={row.currency}
                variant={row.strong ? "subheading" : "amount"}
                style={{ fontVariant: ["tabular-nums"] }}
              />
            ) : (
              <Text variant={row.strong ? "bodyStrong" : "body"}>{row.value ?? ""}</Text>
            )}
          </View>
        ))}
      </View>
      {message ? (
        <View
          accessible
          accessibilityRole="text"
          style={{
            flexDirection: "row",
            gap: theme.space["2"],
            padding: theme.space["3"],
            borderRadius: theme.radius.lg,
            backgroundColor: theme.colors.surface.infoSubtle,
          }}
        >
          <Icon name="info" color={theme.colors.text.info} />
          <View style={{ flex: 1 }}>
            <Text>{message}</Text>
          </View>
        </View>
      ) : null}
      {children}
    </Sheet>
  );
}
