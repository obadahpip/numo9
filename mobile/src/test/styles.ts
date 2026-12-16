/** Style assertions for component tests. */
import { StyleSheet } from "react-native";

export const flat = (style: unknown) =>
  (StyleSheet.flatten(style as never) ?? {}) as Record<string, unknown>;

/** The host element's minimum touch size (Pressable has already resolved its style function). */
export function touchSize(element: { props: { style?: unknown } }) {
  const style = flat(element.props.style);
  return {
    minHeight: Number(style.minHeight ?? style.height ?? 0),
    minWidth: Number(style.minWidth ?? style.width ?? 0),
  };
}
