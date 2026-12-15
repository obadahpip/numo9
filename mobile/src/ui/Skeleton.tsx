/**
 * Skeletons (Y-01-T08): grey placeholders in the shape of the content while it loads.
 * One "Loading…" announcement per region (the blocks themselves are hidden); the pulse stops
 * when the phone asks for reduced motion.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AccessibilityInfo, Animated, View, type DimensionValue } from "react-native";

import { useT } from "@/i18n";
import { useTheme } from "@/theme";

export interface SkeletonProps {
  width?: DimensionValue;
  height?: number;
  radius?: number;
  testID?: string;
}

function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    let alive = true;
    AccessibilityInfo.isReduceMotionEnabled?.()
      .then((value) => alive && setReduced(value))
      .catch(() => undefined);
    const sub = AccessibilityInfo.addEventListener?.("reduceMotionChanged", setReduced);
    return () => {
      alive = false;
      sub?.remove();
    };
  }, []);
  return reduced;
}

export function Skeleton({ width = "100%", height = 16, radius, testID }: SkeletonProps) {
  const theme = useTheme();
  const reduced = useReducedMotion();
  const opacity = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    if (reduced) return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(opacity, { toValue: 0.5, duration: 700, useNativeDriver: true }),
        Animated.timing(opacity, { toValue: 1, duration: 700, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [opacity, reduced]);
  return (
    <Animated.View
      testID={testID}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={{
        width,
        height,
        borderRadius: radius ?? theme.radius.md,
        backgroundColor: theme.colors.surface.muted,
        opacity,
      }}
    />
  );
}

/** A loading region: announces "Loading…" once and marks itself busy. */
export function LoadingRegion({
  children,
  label,
  testID,
}: {
  children: ReactNode;
  label?: string;
  testID?: string;
}) {
  const t = useT("mobileUi");
  const theme = useTheme();
  return (
    <View
      testID={testID}
      accessible
      accessibilityRole="progressbar"
      accessibilityLabel={label ?? t("loading")}
      accessibilityState={{ busy: true }}
      style={{ gap: theme.space["3"] }}
    >
      {children}
    </View>
  );
}

/** Lines of text; the last one shorter. */
export function SkeletonText({ lines = 3, testID }: { lines?: number; testID?: string }) {
  const theme = useTheme();
  const height = theme.typeScale.base.fontSize * theme.fontScale;
  return (
    <LoadingRegion testID={testID}>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} height={height} width={i === lines - 1 && lines > 1 ? "60%" : "100%"} />
      ))}
    </LoadingRegion>
  );
}

/** Rows shaped like ListRow (title + subtitle, value on the right). */
export function SkeletonList({ rows = 5, testID }: { rows?: number; testID?: string }) {
  const theme = useTheme();
  const line = theme.typeScale.base.fontSize * theme.fontScale;
  return (
    <LoadingRegion testID={testID}>
      {Array.from({ length: rows }, (_, i) => (
        <View
          key={i}
          style={{
            flexDirection: "row",
            alignItems: "center",
            gap: theme.space["3"],
            minHeight: 44,
            paddingHorizontal: theme.space["4"],
          }}
        >
          <View style={{ flex: 1, gap: theme.space["1"] }}>
            <Skeleton height={line} width="70%" />
            <Skeleton height={line * 0.8} width="45%" />
          </View>
          <Skeleton height={line} width={72} />
        </View>
      ))}
    </LoadingRegion>
  );
}
