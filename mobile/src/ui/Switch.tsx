/**
 * Switch (Y-01-T07): a labelled row (the whole row toggles, ≥ 44 pt) with optional description
 * and disabled reason. Announced as a switch with its on/off state.
 */
import { Pressable, Switch as RNSwitch, View } from "react-native";

import { Text, TOUCH_TARGET, useTheme } from "@/theme";

export interface SwitchProps {
  label: string;
  value: boolean;
  onValueChange: (value: boolean) => void;
  description?: string;
  disabled?: boolean;
  /** Why it can't be changed; disables it and is read as the hint. */
  disabledReason?: string;
  testID?: string;
}

export function Switch({
  label,
  value,
  onValueChange,
  description,
  disabled = false,
  disabledReason,
  testID,
}: SwitchProps) {
  const theme = useTheme();
  const isDisabled = disabled || !!disabledReason;
  const c = theme.colors;
  return (
    <Pressable
      testID={testID}
      accessibilityRole="switch"
      accessibilityLabel={label}
      accessibilityHint={disabledReason ?? description}
      accessibilityState={{ checked: value, disabled: isDisabled }}
      disabled={isDisabled}
      onPress={isDisabled ? undefined : () => onValueChange(!value)}
      style={{
        minHeight: TOUCH_TARGET,
        flexDirection: "row",
        alignItems: "center",
        gap: theme.space["3"],
        paddingVertical: theme.space["2"],
      }}
    >
      <View style={{ flex: 1, gap: theme.space["0-5"] }}>
        <Text variant="body" tone={isDisabled ? "disabled" : "default"}>
          {label}
        </Text>
        {description || disabledReason ? (
          <Text variant="caption" tone="muted">
            {disabledReason ?? description}
          </Text>
        ) : null}
      </View>
      <RNSwitch
        value={value}
        onValueChange={onValueChange}
        disabled={isDisabled}
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
        trackColor={{ false: c.border.strong, true: c.text.success }}
        thumbColor={c.surface.default}
        ios_backgroundColor={c.border.strong}
      />
    </Pressable>
  );
}
