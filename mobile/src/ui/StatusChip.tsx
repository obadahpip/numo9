/**
 * StatusChip (Y-01-T06): a status as text + icon on a tinted background — never colour alone.
 * The label comes from the same catalogue key as the web's status badge (status names match).
 */
import { View } from "react-native";

import { Text, useTheme, type Theme } from "@/theme";

import { Icon, type IconName } from "./icons/Icon";

export type StatusTone = "neutral" | "info" | "success" | "warning" | "danger" | "accent";

export interface StatusChipProps {
  label: string;
  tone?: StatusTone;
  /** Default per tone: neutral ○, info ⓘ, success ✓, warning △, danger ⊗, accent ☆. */
  icon?: IconName;
  testID?: string;
}

export const STATUS_ICONS: Record<StatusTone, IconName> = {
  neutral: "circle",
  info: "info",
  success: "success",
  warning: "warning",
  danger: "error",
  accent: "star",
};

function colours(theme: Theme, tone: StatusTone) {
  const { surface, text } = theme.colors;
  switch (tone) {
    case "neutral":
      return { bg: surface.muted, fg: text.muted };
    case "info":
      return { bg: surface.infoSubtle, fg: text.info };
    case "success":
      return { bg: surface.successSubtle, fg: text.success };
    case "warning":
      return { bg: surface.warningSubtle, fg: text.warning };
    case "danger":
      return { bg: surface.dangerSubtle, fg: text.danger };
    case "accent":
      return { bg: surface.accentSubtle, fg: text.default };
  }
}

export function StatusChip({ label, tone = "neutral", icon, testID }: StatusChipProps) {
  const theme = useTheme();
  const { bg, fg } = colours(theme, tone);
  return (
    <View
      testID={testID}
      accessible
      accessibilityRole="text"
      accessibilityLabel={label}
      style={{
        flexDirection: "row",
        alignItems: "center",
        alignSelf: "flex-start",
        gap: theme.space["1"],
        paddingHorizontal: theme.space["2"],
        paddingVertical: theme.space["0-5"],
        borderRadius: theme.radius.full,
        backgroundColor: bg,
        maxWidth: "100%",
      }}
    >
      <Icon name={icon ?? STATUS_ICONS[tone]} size={14} color={fg} />
      <Text variant="label" style={{ color: fg }}>
        {label}
      </Text>
    </View>
  );
}
