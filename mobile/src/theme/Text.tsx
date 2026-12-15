/**
 * Text (Y-01-T05) — every visible string in the app goes through it.
 *
 * - Variants map to the A-10 type scale; text follows the phone's font size (Dynamic Type /
 *   Android font scale) up to 200 % (`maxFontSizeMultiplier` 2.0, cannot be raised).
 * - Reflow-safe: no fixed heights, no truncation by default (`numberOfLines` only when a screen
 *   explicitly asks), `flexShrink: 1` so long French wraps inside rows instead of overflowing.
 * - Headings (display/title/heading) are announced as headers.
 */
import { Text as RNText, type TextProps as RNTextProps, type TextStyle } from "react-native";

import { MAX_FONT_SCALE, type Theme } from "./theme";
import { useTheme } from "./ThemeProvider";

export type TextVariant =
  | "display"
  | "title"
  | "heading"
  | "subheading"
  | "body"
  | "bodyStrong"
  | "label"
  | "caption"
  | "amount"
  | "amountLarge";

export type TextTone =
  | "default"
  | "muted"
  | "subtle"
  | "danger"
  | "success"
  | "warning"
  | "info"
  | "link"
  | "inverse"
  | "onAccent"
  | "disabled";

export interface TextProps extends RNTextProps {
  variant?: TextVariant;
  tone?: TextTone;
  align?: TextStyle["textAlign"];
}

const HEADER_VARIANTS: ReadonlySet<TextVariant> = new Set(["display", "title", "heading"]);

export function variantStyle(theme: Theme, variant: TextVariant): TextStyle {
  const { typeScale: t, fontWeight: w } = theme;
  switch (variant) {
    case "display":
      return { ...t["3xl"], fontWeight: w.bold };
    case "title":
      return { ...t["2xl"], fontWeight: w.semibold };
    case "heading":
      return { ...t.xl, fontWeight: w.semibold };
    case "subheading":
      return { ...t.lg, fontWeight: w.semibold };
    case "body":
      return { ...t.base, fontWeight: w.regular };
    case "bodyStrong":
      return { ...t.base, fontWeight: w.semibold };
    case "label":
      return { ...t.sm, fontWeight: w.medium };
    case "caption":
      return { ...t.xs, fontWeight: w.regular };
    case "amount":
      return { ...t.base, fontWeight: w.semibold, fontVariant: ["tabular-nums"] };
    case "amountLarge":
      return { ...t["3xl"], fontWeight: w.bold, fontVariant: ["tabular-nums"] };
  }
}

export function toneColor(theme: Theme, tone: TextTone): string {
  return theme.colors.text[tone];
}

export function Text({
  variant = "body",
  tone = "default",
  align,
  style,
  maxFontSizeMultiplier,
  accessibilityRole,
  ...rest
}: TextProps) {
  const theme = useTheme();
  return (
    <RNText
      {...rest}
      allowFontScaling
      maxFontSizeMultiplier={Math.min(maxFontSizeMultiplier ?? MAX_FONT_SCALE, MAX_FONT_SCALE)}
      accessibilityRole={accessibilityRole ?? (HEADER_VARIANTS.has(variant) ? "header" : undefined)}
      style={[
        variantStyle(theme, variant),
        { color: toneColor(theme, tone), flexShrink: 1 },
        align ? { textAlign: align } : null,
        style,
      ]}
    />
  );
}
