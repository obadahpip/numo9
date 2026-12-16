/**
 * Button (Y-01-T06): primary (yellow), secondary (outlined), destructive (red), ghost.
 *
 * - `loading`: spinner + label kept (no layout jump), presses ignored, announced as busy.
 * - `disabledReason`: a disabled button always says why — shown under the button and read by
 *   screen readers as the hint ("Needs connection", "Your approval limit is $5,000.00").
 * - Touch target ≥ 44 pt (48 dp on Android); grows with the text, never truncates the label.
 */
import { ActivityIndicator, Platform, Pressable, View, type ViewStyle } from "react-native";

import { useT } from "@/i18n";
import { Text, TOUCH_TARGET, useTheme, type Theme } from "@/theme";

import { Icon, type IconName } from "./icons/Icon";

export type ButtonVariant = "primary" | "secondary" | "destructive" | "ghost";

export interface ButtonProps {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  loading?: boolean;
  disabled?: boolean;
  /** Why the button is disabled — shown and announced. Setting it disables the button. */
  disabledReason?: string;
  icon?: IconName;
  /** Stretch to the container width (default true). */
  fullWidth?: boolean;
  accessibilityHint?: string;
  testID?: string;
  style?: ViewStyle;
}

export const MIN_BUTTON_HEIGHT = Platform.OS === "android" ? 48 : TOUCH_TARGET;

function palette(theme: Theme, variant: ButtonVariant, inactive: boolean) {
  const c = theme.colors;
  if (inactive && variant !== "ghost") {
    return { bg: c.surface.muted, fg: c.text.disabled, border: c.border.default };
  }
  switch (variant) {
    case "primary":
      return { bg: c.surface.accent, fg: c.text.onAccent, border: c.surface.accent };
    case "secondary":
      return { bg: c.surface.default, fg: c.text.default, border: c.border.strong };
    case "destructive":
      return { bg: c.text.danger, fg: c.surface.default, border: c.text.danger };
    case "ghost":
      return {
        bg: "transparent",
        fg: inactive ? c.text.disabled : c.text.link,
        border: "transparent",
      };
  }
}

export function Button({
  label,
  onPress,
  variant = "primary",
  loading = false,
  disabled = false,
  disabledReason,
  icon,
  fullWidth = true,
  accessibilityHint,
  testID,
  style,
}: ButtonProps) {
  const theme = useTheme();
  const t = useT("mobileUi.button");
  const isDisabled = disabled || !!disabledReason;
  const colours = palette(theme, variant, isDisabled);
  const inactive = isDisabled || loading;
  return (
    <View style={[fullWidth ? { alignSelf: "stretch" } : { alignSelf: "flex-start" }, style]}>
      <Pressable
        testID={testID}
        accessibilityRole="button"
        accessibilityLabel={loading ? t("working", { label }) : label}
        accessibilityHint={disabledReason ?? accessibilityHint}
        accessibilityState={{ disabled: isDisabled, busy: loading }}
        aria-disabled={isDisabled}
        onPress={inactive ? undefined : onPress}
        disabled={inactive}
        hitSlop={4}
        style={({ pressed }) => ({
          minHeight: MIN_BUTTON_HEIGHT,
          minWidth: MIN_BUTTON_HEIGHT,
          paddingHorizontal: theme.space["4"],
          paddingVertical: theme.space["2"],
          borderRadius: theme.radius.lg,
          borderWidth: 1,
          borderColor: colours.border,
          backgroundColor: colours.bg,
          opacity: pressed ? 0.8 : 1,
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "center",
          gap: theme.space["2"],
        })}
      >
        {loading ? (
          <ActivityIndicator color={colours.fg} testID={testID ? `${testID}-spinner` : undefined} />
        ) : icon ? (
          <Icon name={icon} color={colours.fg} />
        ) : null}
        <Text variant="bodyStrong" align="center" style={{ color: colours.fg }}>
          {label}
        </Text>
      </Pressable>
      {disabledReason ? (
        <View
          style={{ flexDirection: "row", gap: theme.space["1"], marginTop: theme.space["1"] }}
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
        >
          <Icon name="info" size={16} color={theme.colors.text.muted} />
          <Text variant="caption" tone="muted">
            {disabledReason}
          </Text>
        </View>
      ) : null}
    </View>
  );
}
