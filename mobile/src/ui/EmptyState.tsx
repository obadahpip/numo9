/**
 * EmptyState (Y-01-T08): what this place is for and the next step ("No invoices yet" +
 * "Create invoice"). Text comes from the screen's catalogue keys.
 */
import { View } from "react-native";

import { Text, useTheme } from "@/theme";

import { Button } from "./Button";
import { Icon, type IconName } from "./icons/Icon";

export interface EmptyStateAction {
  label: string;
  onPress: () => void;
  disabledReason?: string;
}

export interface EmptyStateProps {
  title: string;
  body?: string;
  icon?: IconName;
  action?: EmptyStateAction;
  secondaryAction?: EmptyStateAction;
  testID?: string;
}

export function EmptyState({
  title,
  body,
  icon = "document",
  action,
  secondaryAction,
  testID,
}: EmptyStateProps) {
  const theme = useTheme();
  return (
    <View
      testID={testID}
      style={{ alignItems: "center", gap: theme.space["3"], padding: theme.space["6"] }}
    >
      <View
        style={{
          padding: theme.space["4"],
          borderRadius: theme.radius.full,
          backgroundColor: theme.colors.surface.muted,
        }}
      >
        <Icon name={icon} size={32} color={theme.colors.text.muted} />
      </View>
      <Text variant="heading" align="center">
        {title}
      </Text>
      {body ? (
        <Text tone="muted" align="center">
          {body}
        </Text>
      ) : null}
      {action ? (
        <Button
          label={action.label}
          onPress={action.onPress}
          disabledReason={action.disabledReason}
        />
      ) : null}
      {secondaryAction ? (
        <Button
          label={secondaryAction.label}
          variant="secondary"
          onPress={secondaryAction.onPress}
          disabledReason={secondaryAction.disabledReason}
        />
      ) : null}
    </View>
  );
}
