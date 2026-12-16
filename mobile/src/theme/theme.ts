/**
 * The theme object (Y-01-T05): generated tokens (tokens.ts) + the phone's colour scheme and text
 * size. Components read it with `useTheme()`; they never import colours directly.
 */
import {
  colors,
  duration,
  elevation,
  fontWeight,
  palette,
  radius,
  size,
  space,
  typeScale,
  type ColorScheme,
  type SemanticColors,
} from "./tokens";

/** Text grows with the phone's font size up to 200 % (WCAG 1.4.4), never beyond. */
export const MAX_FONT_SCALE = 2;
/** From this text size on, rows stack their parts vertically instead of truncating them. */
export const LARGE_TEXT_SCALE = 1.5;
/** Minimum touch target (A-10 `size.touchTarget`, 44 pt iOS / ≥ 48 dp Android with hitSlop). */
export const TOUCH_TARGET = size.touchTarget;

export interface Theme {
  scheme: ColorScheme;
  colors: SemanticColors;
  palette: typeof palette;
  space: typeof space;
  radius: typeof radius;
  typeScale: typeof typeScale;
  fontWeight: typeof fontWeight;
  elevation: typeof elevation;
  size: typeof size;
  duration: typeof duration;
  /** The phone's font scale, clamped to 1…MAX_FONT_SCALE. */
  fontScale: number;
  /** fontScale ≥ LARGE_TEXT_SCALE: stack row content, put buttons one per line. */
  largeText: boolean;
}

export function clampFontScale(scale: number | undefined): number {
  if (!scale || !Number.isFinite(scale)) return 1;
  return Math.min(Math.max(scale, 1), MAX_FONT_SCALE);
}

/** A size (icon, spacer) that follows the text size like the text itself does. */
export function scaled(value: number, fontScale: number): number {
  return Math.round(value * clampFontScale(fontScale));
}

export function makeTheme(scheme: ColorScheme, fontScale = 1): Theme {
  const clamped = clampFontScale(fontScale);
  return {
    scheme,
    colors: colors[scheme],
    palette,
    space,
    radius,
    typeScale,
    fontWeight,
    elevation,
    size,
    duration,
    fontScale: clamped,
    largeText: clamped >= LARGE_TEXT_SCALE,
  };
}
