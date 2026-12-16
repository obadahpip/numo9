/**
 * SegmentedFilter (Y-01-T07): one choice out of a few filters ("All · Draft · Overdue (3)").
 * Tabs for screen readers ("Overdue, 3, tab, 2 of 4, selected"); scrolls sideways when the
 * labels don't fit (French, 200 % text) instead of truncating them.
 */
import { Pressable, ScrollView, View } from "react-native";

import { Text, TOUCH_TARGET, useTheme } from "@/theme";

export interface SegmentOption<V extends string> {
  value: V;
  label: string;
  /** Shown after the label, e.g. the number of overdue invoices. */
  count?: number;
}

export interface SegmentedFilterProps<V extends string> {
  options: readonly SegmentOption<V>[];
  value: V;
  onChange: (value: V) => void;
  /** Name of the group for screen readers ("Invoice status"). */
  accessibilityLabel: string;
  testID?: string;
}

export function SegmentedFilter<V extends string>({
  options,
  value,
  onChange,
  accessibilityLabel,
  testID,
}: SegmentedFilterProps<V>) {
  const theme = useTheme();
  const c = theme.colors;
  return (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      accessibilityRole="tablist"
      accessibilityLabel={accessibilityLabel}
      testID={testID}
      contentContainerStyle={{ gap: theme.space["2"], paddingVertical: theme.space["1"] }}
    >
      {options.map((option, index) => {
        const selected = option.value === value;
        const countText = option.count !== undefined ? String(option.count) : null;
        return (
          <Pressable
            key={option.value}
            accessibilityRole="tab"
            accessibilityLabel={countText ? `${option.label}, ${countText}` : option.label}
            accessibilityState={{ selected }}
            accessibilityValue={{ min: 1, max: options.length, now: index + 1 }}
            onPress={() => onChange(option.value)}
            testID={testID ? `${testID}-${option.value}` : undefined}
            style={{
              minHeight: TOUCH_TARGET,
              minWidth: TOUCH_TARGET,
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "center",
              gap: theme.space["1"],
              paddingHorizontal: theme.space["4"],
              borderRadius: theme.radius.full,
              borderWidth: 1,
              borderColor: selected ? c.text.default : c.border.default,
              backgroundColor: selected ? c.surface.inverse : c.surface.default,
            }}
          >
            <Text variant="label" style={{ color: selected ? c.text.inverse : c.text.default }}>
              {option.label}
            </Text>
            {countText ? (
              <View
                style={{
                  paddingHorizontal: theme.space["1-5"],
                  borderRadius: theme.radius.full,
                  backgroundColor: selected ? c.surface.inverseHover : c.surface.muted,
                }}
              >
                <Text variant="caption" style={{ color: selected ? c.text.inverse : c.text.muted }}>
                  {countText}
                </Text>
              </View>
            ) : null}
          </Pressable>
        );
      })}
    </ScrollView>
  );
}
