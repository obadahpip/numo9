/** IconButton (Y-01-T06): an icon-only button; the label is required (screen readers). ≥ 44 pt. */
import { Pressable, type ViewStyle } from "react-native";

import { TOUCH_TARGET, useTheme } from "@/theme";

import { Icon, type IconName } from "./icons/Icon";

export interface IconButtonProps {
  icon: IconName;
  accessibilityLabel: string;
  onPress: () => void;
  variant?: "plain" | "filled";
  disabled?: boolean;
  /** Read as the hint when disabled (and disables the button). */
  disabledReason?: string;
  accessibilityHint?: string;
  color?: string;
  testID?: string;
  style?: ViewStyle;
}

export function IconButton({
  icon,
  accessibilityLabel,
  onPress,
  variant = "plain",
  disabled = false,
  disabledReason,
  accessibilityHint,
  color,
  testID,
  style,
}: IconButtonProps) {
  const theme = useTheme();
  const isDisabled = disabled || !!disabledReason;
  const fg = isDisabled ? theme.colors.text.disabled : (color ?? theme.colors.text.default);
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      accessibilityHint={disabledReason ?? accessibilityHint}
      accessibilityState={{ disabled: isDisabled }}
      disabled={isDisabled}
      onPress={isDisabled ? undefined : onPress}
      hitSlop={4}
      style={({ pressed }) => [
        {
          minWidth: TOUCH_TARGET,
          minHeight: TOUCH_TARGET,
          alignItems: "center",
          justifyContent: "center",
          borderRadius: theme.radius.full,
          backgroundColor: variant === "filled" ? theme.colors.surface.muted : "transparent",
          opacity: pressed ? 0.7 : 1,
        },
        style,
      ]}
    >
      <Icon name={icon} size={22} color={fg} />
    </Pressable>
  );
}
