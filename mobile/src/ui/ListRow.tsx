/**
 * ListRow (Y-01-T06): title, optional subtitle, trailing value (amount, date) and trailing
 * detail (status chip), leading icon, chevron when pressable. ≥ 44 pt.
 * Reflow: at ≥ 150 % text size the trailing part moves under the title instead of squeezing it.
 * The row is one element for screen readers: "title, subtitle, value, detail".
 */
import type { ReactNode } from "react";
import {
  Pressable,
  View,
  type AccessibilityActionEvent,
  type AccessibilityActionInfo,
  type ViewStyle,
} from "react-native";

import { Text, TOUCH_TARGET, useTheme } from "@/theme";

import { Icon, type IconName } from "./icons/Icon";

export interface ListRowProps {
  title: string;
  subtitle?: string;
  /** Trailing value: a string, or a node such as <AmountText/> (give `accessibilityLabel` then). */
  value?: ReactNode;
  /** Under the value: e.g. a <StatusChip/>. */
  detail?: ReactNode;
  leadingIcon?: IconName;
  onPress?: () => void;
  /** Default: title, subtitle and string value/detail joined. */
  accessibilityLabel?: string;
  accessibilityHint?: string;
  /** Extra words for the default label, e.g. the spoken amount and status of node values. */
  accessibilityValueText?: string;
  showChevron?: boolean;
  disabled?: boolean;
  testID?: string;
  style?: ViewStyle;
  /** Screen-reader actions of the row (e.g. the swipe actions of a list: "Approve", "Snooze"). */
  accessibilityActions?: readonly AccessibilityActionInfo[];
  onAccessibilityAction?: (event: AccessibilityActionEvent) => void;
}

export function ListRow({
  title,
  subtitle,
  value,
  detail,
  leadingIcon,
  onPress,
  accessibilityLabel,
  accessibilityHint,
  accessibilityValueText,
  showChevron,
  disabled = false,
  testID,
  style,
  accessibilityActions,
  onAccessibilityAction,
}: ListRowProps) {
  const theme = useTheme();
  const stacked = theme.largeText;
  const label =
    accessibilityLabel ??
    [
      title,
      subtitle,
      typeof value === "string" ? value : null,
      typeof detail === "string" ? detail : null,
      accessibilityValueText,
    ]
      .filter(Boolean)
      .join(", ");
  const trailing =
    value !== undefined || detail !== undefined ? (
      <View
        testID={testID ? `${testID}-trailing` : undefined}
        style={{
          alignItems: stacked ? "flex-start" : "flex-end",
          gap: theme.space["1"],
          flexShrink: 0,
          maxWidth: stacked ? "100%" : "50%",
        }}
      >
        {typeof value === "string" ? <Text variant="amount">{value}</Text> : value}
        {typeof detail === "string" ? (
          <Text variant="caption" tone="muted">
            {detail}
          </Text>
        ) : (
          detail
        )}
      </View>
    ) : null;
  const content = (
    <>
      {leadingIcon ? <Icon name={leadingIcon} color={theme.colors.text.muted} /> : null}
      <View
        testID={testID ? `${testID}-body` : undefined}
        style={{
          flex: 1,
          flexDirection: stacked ? "column" : "row",
          alignItems: stacked ? "flex-start" : "center",
          gap: theme.space["2"],
        }}
      >
        <View style={{ flex: stacked ? 0 : 1, gap: theme.space["0-5"] }}>
          <Text variant="bodyStrong">{title}</Text>
          {subtitle ? (
            <Text variant="label" tone="muted">
              {subtitle}
            </Text>
          ) : null}
        </View>
        {trailing}
      </View>
      {(showChevron ?? !!onPress) ? (
        <Icon name="chevronRight" color={theme.colors.text.subtle} />
      ) : null}
    </>
  );
  const rowStyle: ViewStyle = {
    minHeight: TOUCH_TARGET,
    flexDirection: "row",
    alignItems: "center",
    gap: theme.space["3"],
    paddingHorizontal: theme.space["4"],
    paddingVertical: theme.space["3"],
    backgroundColor: theme.colors.surface.default,
  };
  if (!onPress) {
    return (
      <View
        testID={testID}
        accessible
        accessibilityLabel={label}
        accessibilityActions={accessibilityActions}
        onAccessibilityAction={onAccessibilityAction}
        style={[rowStyle, style]}
      >
        {content}
      </View>
    );
  }
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled }}
      accessibilityActions={accessibilityActions}
      onAccessibilityAction={onAccessibilityAction}
      disabled={disabled}
      onPress={disabled ? undefined : onPress}
      style={({ pressed }) => [rowStyle, { opacity: pressed ? 0.7 : 1 }, style]}
    >
      {content}
    </Pressable>
  );
}
