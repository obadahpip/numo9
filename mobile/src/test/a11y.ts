// Y-02-T48 / Y-03-T28: the automated accessibility audit of a rendered screen (host tree).
//
//   const findings = auditA11y(screen.root);  // [] when the screen passes
//
// Rules (Phase 7 §3.1 principle 9, §3.6):
//   role      every touchable (host element with a press handler) has accessibilityRole / role
//   label     … and an accessible name (accessibilityLabel / aria-label or its text)
//   target    … and a touch target ≥ 44 pt (min/height + hitSlop, or padding + text line height);
//             inline links inside running text (a press handler on Text nested in Text) are exempt
//   truncate  no `numberOfLines` on a heading or an amount
//   image     every Image / SVG is decorative (hidden, or merged into an accessible parent) or
//             labelled
//   scale     no Text opts out of the phone's text size (allowFontScaling false, or a
//             maxFontSizeMultiplier below 2 = 200 %)
//   clip      no fixed `height` / `maxHeight` on a box that holds text (it would cut 200 % text)
// Plus helpers for the screen-level checks: `headers()`, `setFontScale()`, token `contrast()`.
import {
  computeAccessibleName,
  getRole,
  isHiddenFromAccessibility,
} from "@testing-library/react-native/dist/helpers/accessibility";
import { act } from "@testing-library/react-native";
import { Dimensions, StyleSheet } from "react-native";
import type { TestInstance } from "test-renderer";

export const MIN_TARGET = 44;

export interface Finding {
  rule: "role" | "label" | "target" | "truncate" | "image" | "scale" | "clip";
  element: string;
  detail: string;
}

type Style = Record<string, unknown>;
const flat = (style: unknown): Style => (StyleSheet.flatten(style as never) ?? {}) as Style;

function all(root: TestInstance): TestInstance[] {
  const out: TestInstance[] = [];
  const walk = (node: TestInstance) => {
    out.push(node);
    for (const child of node.children) if (typeof child !== "string") walk(child);
  };
  walk(root);
  return out;
}

function describe(node: TestInstance): string {
  const p = node.props as Record<string, unknown>;
  const id = p.testID ? `#${String(p.testID)}` : "";
  const name = computeAccessibleName(node) ?? "";
  return `${node.type}${id}${name ? ` "${name.slice(0, 60)}"` : ""}`;
}

function isPressable(node: TestInstance): boolean {
  if (node.type === "TextInput" || node.type.startsWith("RCT") || node.type.startsWith("RNSVG")) {
    return false;
  }
  const p = node.props as Record<string, unknown>;
  return typeof p.onClick === "function" || typeof p.onPress === "function";
}

function isInlineText(node: TestInstance): boolean {
  return node.type === "Text" && node.parent?.type === "Text";
}

function slop(hitSlop: unknown): { v: number; h: number } {
  if (typeof hitSlop === "number") return { v: hitSlop * 2, h: hitSlop * 2 };
  if (hitSlop && typeof hitSlop === "object") {
    const s = hitSlop as Record<string, number | undefined>;
    return { v: (s.top ?? 0) + (s.bottom ?? 0), h: (s.left ?? 0) + (s.right ?? 0) };
  }
  return { v: 0, h: 0 };
}

function padding(style: Style, side: "Top" | "Bottom" | "Left" | "Right"): number {
  const axis = side === "Top" || side === "Bottom" ? "paddingVertical" : "paddingHorizontal";
  return Number(style[`padding${side}`] ?? style[axis] ?? style.padding ?? 0);
}

/** The tallest text line inside a node (its children's line height or font size × 1.2). */
function contentHeight(node: TestInstance): number {
  let max = 0;
  for (const el of all(node)) {
    if (el === node) continue;
    const s = flat((el.props as Record<string, unknown>).style);
    const own = Number(s.minHeight ?? s.height ?? 0);
    const line = el.type === "Text" ? Number(s.lineHeight ?? Number(s.fontSize ?? 14) * 1.2) : own;
    max = Math.max(max, line);
  }
  return max;
}

/** The estimated touch size of a pressable host element (no layout pass in Jest). */
export function targetSize(node: TestInstance): { height: number; width: number | null } {
  const p = node.props as Record<string, unknown>;
  const s = flat(p.style);
  const extra = slop(p.hitSlop);
  const explicitH = Number(s.minHeight ?? s.height ?? 0);
  const padded = padding(s, "Top") + padding(s, "Bottom") + contentHeight(node);
  const height = Math.max(explicitH, padded) + extra.v;
  const explicitW = s.minWidth ?? s.width;
  const width = typeof explicitW === "number" ? explicitW + extra.h : null; // null = sized by content/flex
  return { height, width };
}

const MONEY = /(^|\s|-)\$\s?\d|\d\s?\$($|\s)/;

export function auditA11y(root: TestInstance | null): Finding[] {
  if (!root) return [];
  const findings: Finding[] = [];
  const cache = new WeakMap<TestInstance, boolean>();
  const hidden = (n: TestInstance) => isHiddenFromAccessibility(n, { cache });
  for (const node of all(root)) {
    if (hidden(node)) continue;
    const p = node.props as Record<string, unknown>;
    if (isPressable(node)) {
      const role = getRole(node);
      const name = computeAccessibleName(node)?.trim();
      if (!role || role === "none" || (role === "text" && !p.accessibilityRole && !p.role)) {
        findings.push({ rule: "role", element: describe(node), detail: "no accessibilityRole" });
      }
      if (!name) findings.push({ rule: "label", element: describe(node), detail: "no label" });
      if (!isInlineText(node)) {
        const { height, width } = targetSize(node);
        if (height < MIN_TARGET || (width !== null && width < MIN_TARGET)) {
          findings.push({
            rule: "target",
            element: describe(node),
            detail: `≈${Math.round(height)}×${width ?? "auto"} pt`,
          });
        }
      }
    }
    if (node.type === "Text" && typeof p.numberOfLines === "number" && p.numberOfLines > 0) {
      const role = p.accessibilityRole ?? p.role;
      const text = computeAccessibleName(node) ?? "";
      if (
        role === "header" ||
        MONEY.test(text) ||
        /dollars?|cents?/.test(String(p.accessibilityLabel ?? ""))
      ) {
        findings.push({
          rule: "truncate",
          element: describe(node),
          detail: `numberOfLines=${String(p.numberOfLines)} on a ${role === "header" ? "heading" : "amount"}`,
        });
      }
    }
    if (node.type === "Text" && node.parent?.type !== "Text") {
      const max = p.maxFontSizeMultiplier;
      if (p.allowFontScaling === false || (typeof max === "number" && max > 0 && max < 2)) {
        findings.push({
          rule: "scale",
          element: describe(node),
          detail: "text does not scale to 200 %",
        });
      }
    }
    if (node.type === "View") {
      const s = flat(p.style);
      const fixed =
        typeof s.height === "number"
          ? s.height
          : typeof s.maxHeight === "number"
            ? s.maxHeight
            : null;
      // ≥ 200 pt is a viewport (FlashList's measured containers under Jest), not a text box.
      if (
        fixed !== null &&
        fixed > 1 &&
        fixed < 200 &&
        all(node).some((d) => d.type === "Text" && !hidden(d))
      ) {
        findings.push({
          rule: "clip",
          element: describe(node),
          detail: `fixed height ${fixed} holds text`,
        });
      }
    }
    const isImage =
      node.type === "Image" || node.type === "RNSVGSvgView" || node.type === "RNSVGSvgViewAndroid";
    if (isImage) {
      const labelled = Boolean(p.accessibilityLabel ?? p["aria-label"] ?? p.alt);
      let merged = false;
      for (let up = node.parent; up; up = up.parent) {
        const q = up.props as Record<string, unknown>;
        if (q.accessible === true || isPressable(up)) {
          merged = true;
          break;
        }
      }
      const decorative = p.accessible === false || p.importantForAccessibility === "no";
      if (!labelled && !merged && !decorative) {
        findings.push({
          rule: "image",
          element: describe(node),
          detail: "neither decorative nor labelled",
        });
      }
    }
  }
  return findings;
}

/** Headings the screen reader's rotor / headings navigation can jump to. */
export function headers(root: TestInstance | null): string[] {
  if (!root) return [];
  return all(root)
    .filter((n) => !isHiddenFromAccessibility(n) && getRole(n) === "header")
    .map((n) => computeAccessibleName(n) ?? "");
}

/** Change the phone's text size for mounted screens (ThemeProvider reads useWindowDimensions). */
export async function setFontScale(fontScale: number): Promise<void> {
  const window = Dimensions.get("window");
  const screenDims = Dimensions.get("screen");
  await act(async () => {
    Dimensions.set({
      window: { ...window, fontScale },
      screen: { ...screenDims, fontScale },
    });
  });
}

// WCAG 2.x relative luminance and contrast ratio (same formula as src/theme/__tests__/tokens.test.ts).
function luminance(hex: string): number {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r = 0, g = 0, b = 0] = channels.map((c) =>
    c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a: string, b: string): number {
  const [hi = 0, lo = 0] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

export function formatFindings(findings: readonly Finding[]): string[] {
  return findings.map((f) => `${f.rule}: ${f.element} — ${f.detail}`);
}
