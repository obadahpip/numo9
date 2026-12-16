/** Card (Y-01-T06): a surface with border, radius and elevation 1; pressable when `onPress`. */
import type { ReactNode } from "react";
import { Pressable, View, type ViewStyle } from "react-native";

import { useTheme } from "@/theme";

export interface CardProps {
  children: ReactNode;
  onPress?: () => void;
  /** Required with `onPress`: what the card opens. */
  accessibilityLabel?: string;
  accessibilityHint?: string;
  padded?: boolean;
  tone?: "default" | "subtle" | "accent";
  style?: ViewStyle;
  testID?: string;
}

export function Card({
  children,
  onPress,
  accessibilityLabel,
  accessibilityHint,
  padded = true,
  tone = "default",
  style,
  testID,
}: CardProps) {
  const theme = useTheme();
  const base: ViewStyle = {
    backgroundColor:
      tone === "accent"
        ? theme.colors.surface.accentSubtle
        : tone === "subtle"
          ? theme.colors.surface.subtle
          : theme.colors.surface.default,
    borderColor: theme.colors.border.default,
    borderWidth: 1,
    borderRadius: theme.radius.xl,
    padding: padded ? theme.space["4"] : 0,
    gap: theme.space["2"],
    ...(theme.scheme === "light" ? theme.elevation["1"] : null),
  };
  if (!onPress) {
    return (
      <View testID={testID} style={[base, style]}>
        {children}
      </View>
    );
  }
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      accessibilityHint={accessibilityHint}
      onPress={onPress}
      style={({ pressed }) => [base, { minHeight: 44, opacity: pressed ? 0.85 : 1 }, style]}
    >
      {children}
    </Pressable>
  );
}
