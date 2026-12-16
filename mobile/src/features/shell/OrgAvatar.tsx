// Y-01-T20: the organisation's avatar — its initials on the brand yellow (black text: yellow is an
// accent, never text colour). Decorative: the name next to it is what screen readers read.
import { View } from "react-native";

import { scaled } from "@/theme";
import { Text, useTheme } from "@/ui";

/** "Birch Garage Ltd." → "BG"; one word → its first two letters; digits and accents kept. */
export function orgInitials(name: string): string {
  const words = name
    .replace(/[.,;:!?&+'’"()[\]{}\-_/\\|@#*]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
  if (words.length === 0) return "?";
  if (words.length === 1) return (words[0] ?? "").slice(0, 2).toLocaleUpperCase();
  return ((words[0]?.[0] ?? "") + (words[1]?.[0] ?? "")).toLocaleUpperCase();
}

export function OrgAvatar({ name, size = 32 }: { name: string; size?: number }) {
  const theme = useTheme();
  const px = scaled(size, theme.fontScale);
  return (
    <View
      accessible={false}
      importantForAccessibility="no-hide-descendants"
      accessibilityElementsHidden
      style={{
        width: px,
        height: px,
        borderRadius: theme.radius.full,
        backgroundColor: theme.colors.surface.accent,
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <Text variant="label" tone="onAccent" maxFontSizeMultiplier={1.5}>
        {orgInitials(name)}
      </Text>
    </View>
  );
}
