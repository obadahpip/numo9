// Y-01-T20: the centre, raised tab button (Capture — UX §3.1 #2 thumb zone): a brand-yellow
// circle lifted above the tab bar, black icon (yellow is never text colour). It keeps the tab's
// role, label and selected state from the navigator.
import type { BottomTabBarButtonProps } from "expo-router/tabs";
import { Pressable, View } from "react-native";

import { TOUCH_TARGET } from "@/theme";
import { useTheme } from "@/ui";

export function RaisedTabButton(props: BottomTabBarButtonProps) {
  const theme = useTheme();
  const { children, onPress, onLongPress, testID, style } = props;
  const label = props["aria-label"] ?? props.accessibilityLabel;
  const selected = props["aria-selected"] ?? undefined;
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={label ?? undefined}
      accessibilityState={{ selected: selected === true }}
      onPress={onPress}
      onLongPress={onLongPress ?? undefined}
      style={[style, { alignItems: "center", justifyContent: "flex-start" }]}
    >
      <View
        style={{
          marginTop: -theme.space["4"],
          minWidth: TOUCH_TARGET + theme.space["4"],
          minHeight: TOUCH_TARGET + theme.space["4"],
          borderRadius: theme.radius.full,
          backgroundColor: theme.colors.surface.accent,
          borderWidth: 4,
          borderColor: theme.colors.surface.default,
          alignItems: "center",
          justifyContent: "center",
          ...theme.elevation["2"],
        }}
      >
        {children}
      </View>
    </Pressable>
  );
}
