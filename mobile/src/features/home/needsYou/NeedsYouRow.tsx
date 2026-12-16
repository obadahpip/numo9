// Y-02-T07: one Needs-you item — title, what it is, amount, due date (overdue chip with text,
// never colour alone). A tap opens the item (its deep link `/org/<org>/<kind>/<id>`, which checks
// the organisation and opens the record screen).
//
// Swipes (full list only): right → "Approve" for bills / expense claims (opens the confirm sheet
// — never approves), "Open" for the others; left → "Snooze 1 day". The same two actions are
// screen-reader actions, so nothing depends on the gesture.
import { useRouter } from "expo-router";
import { useMemo, useState } from "react";
import {
  Animated,
  PanResponder,
  View,
  type AccessibilityActionEvent,
  type GestureResponderEvent,
  type PanResponderGestureState,
} from "react-native";

import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { AmountText, Icon, ListRow, StatusChip, Text, useReducedMotion, useTheme } from "@/ui";

import { useSpokenAmount } from "../HomeCards";
import { APPROVABLE, itemRoute, type NeedsYouItem } from "./needsYouData";

/** How far (points) a swipe must travel to trigger its action. */
export const SWIPE_THRESHOLD = 80;

export type SwipeOutcome = "right" | "left" | null;

/** The action a finished horizontal gesture asks for (pure, unit-tested). */
export function swipeOutcome(dx: number, dy: number = 0): SwipeOutcome {
  if (Math.abs(dy) > Math.abs(dx)) return null;
  if (dx >= SWIPE_THRESHOLD) return "right";
  if (dx <= -SWIPE_THRESHOLD) return "left";
  return null;
}

export interface NeedsYouRowProps {
  item: NeedsYouItem;
  /** Home preview: no swipe actions. */
  compact?: boolean;
  onApprove?: (item: NeedsYouItem) => void;
  onSnooze?: (item: NeedsYouItem) => void;
}

export function NeedsYouRow({ item, compact = false, onApprove, onSnooze }: NeedsYouRowProps) {
  const theme = useTheme();
  const t = useT("mobileHome.needsYou");
  const f = useFormat();
  const spoken = useSpokenAmount();
  const router = useRouter();
  const approvable = APPROVABLE.has(item.type);
  const open = () => router.push(itemRoute(item));
  const right = () => (approvable && onApprove ? onApprove(item) : open());
  const left = () => onSnooze?.(item);

  const [offset] = useState(() => new Animated.Value(0));
  // Y-02-T48: with Reduce motion the row jumps back instead of springing.
  const reduceMotion = useReducedMotion();
  const settle = () =>
    reduceMotion
      ? offset.setValue(0)
      : Animated.spring(offset, { toValue: 0, useNativeDriver: true }).start();
  const responder = useMemo(
    () =>
      PanResponder.create({
        onMoveShouldSetPanResponder: (_e: GestureResponderEvent, g: PanResponderGestureState) =>
          !compact && Math.abs(g.dx) > 12 && Math.abs(g.dx) > Math.abs(g.dy),
        onPanResponderMove: (_e, g) => offset.setValue(g.dx),
        onPanResponderRelease: (_e, g) => {
          const outcome = swipeOutcome(g.dx, g.dy);
          settle();
          if (outcome === "right") right();
          if (outcome === "left") left();
        },
        onPanResponderTerminate: settle,
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- handlers read the latest item
    [compact, item, onApprove, onSnooze, reduceMotion],
  );

  const typeLabel = t(`type.${item.type}`);
  const due = item.due_date
    ? item.overdue
      ? t("overdueSince", { date: f.date(item.due_date) })
      : t("due", { date: f.date(item.due_date) })
    : null;
  const rightLabel = approvable ? t("approve") : t("open");
  const actions = compact
    ? undefined
    : [
        { name: "swipeRight", label: rightLabel },
        { name: "snooze", label: t("snooze") },
      ];
  const onAction = (event: AccessibilityActionEvent) => {
    if (event.nativeEvent.actionName === "swipeRight") right();
    if (event.nativeEvent.actionName === "snooze") left();
  };

  const row = (
    <ListRow
      testID={`needs-you-item-${item.id}`}
      title={item.title}
      subtitle={[typeLabel, item.subtitle].filter(Boolean).join(" · ")}
      value={
        item.amount != null ? (
          <AmountText value={item.amount} currency={item.currency} />
        ) : undefined
      }
      detail={
        due ? <StatusChip tone={item.overdue ? "danger" : "neutral"} label={due} /> : undefined
      }
      accessibilityValueText={[
        item.amount != null ? spoken(item.amount, item.currency) : null,
        due,
        compact ? null : t("swipeHint", { action: rightLabel }),
      ]
        .filter(Boolean)
        .join(", ")}
      onPress={open}
      accessibilityActions={actions}
      onAccessibilityAction={compact ? undefined : onAction}
    />
  );
  if (compact) return row;

  return (
    <View style={{ overflow: "hidden" }} testID={`needs-you-swipe-${item.id}`}>
      <View
        style={{
          position: "absolute",
          top: 0,
          bottom: 0,
          left: 0,
          right: 0,
          flexDirection: "row",
          justifyContent: "space-between",
          alignItems: "center",
          paddingHorizontal: theme.space["4"],
          backgroundColor: theme.colors.surface.muted,
        }}
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
      >
        <View style={{ flexDirection: "row", gap: theme.space["1"], alignItems: "center" }}>
          <Icon name={approvable ? "check" : "chevronRight"} size={20} />
          <Text variant="bodyStrong">{rightLabel}</Text>
        </View>
        <View style={{ flexDirection: "row", gap: theme.space["1"], alignItems: "center" }}>
          <Text variant="bodyStrong">{t("snooze")}</Text>
          <Icon name="clock" size={20} />
        </View>
      </View>
      <Animated.View style={{ transform: [{ translateX: offset }] }} {...responder.panHandlers}>
        {row}
      </Animated.View>
    </View>
  );
}
