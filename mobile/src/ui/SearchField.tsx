/** SearchField (Y-01-T07): search role, magnifier, clear button, "search" return key, ≥ 44 pt. */
import type { ComponentRef, Ref } from "react";
import { TextInput, View, type TextInputProps } from "react-native";

import { useT } from "@/i18n";
import { MAX_FONT_SCALE, TOUCH_TARGET, useTheme } from "@/theme";

import { IconButton } from "./IconButton";
import { Icon } from "./icons/Icon";

export interface SearchFieldProps extends Omit<
  TextInputProps,
  "style" | "value" | "onChangeText" | "editable"
> {
  value: string;
  onChangeText: (text: string) => void;
  /** Called on the keyboard's search key. */
  onSubmit?: (text: string) => void;
  /** Default "Search". */
  label?: string;
  disabled?: boolean;
  ref?: Ref<ComponentRef<typeof TextInput>>;
  testID?: string;
}

export function SearchField({
  value,
  onChangeText,
  onSubmit,
  label,
  placeholder,
  disabled = false,
  ref,
  testID,
  ...input
}: SearchFieldProps) {
  const theme = useTheme();
  const t = useT("mobileUi.search");
  const c = theme.colors;
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: theme.space["2"],
        minHeight: TOUCH_TARGET,
        paddingLeft: theme.space["3"],
        borderRadius: theme.radius.full,
        backgroundColor: c.surface.muted,
      }}
    >
      <Icon name="search" color={c.text.muted} />
      <TextInput
        ref={ref}
        testID={testID}
        {...input}
        value={value}
        onChangeText={onChangeText}
        onSubmitEditing={() => onSubmit?.(value)}
        editable={!disabled}
        role="searchbox"
        accessibilityRole="search"
        accessibilityLabel={label ?? t("placeholder")}
        placeholder={placeholder ?? t("placeholder")}
        placeholderTextColor={c.text.subtle}
        returnKeyType="search"
        autoCorrect={false}
        clearButtonMode="never"
        allowFontScaling
        maxFontSizeMultiplier={MAX_FONT_SCALE}
        style={{
          flex: 1,
          minHeight: TOUCH_TARGET,
          color: c.text.default,
          fontSize: theme.typeScale.base.fontSize,
        }}
      />
      {value ? (
        <IconButton
          icon="close"
          accessibilityLabel={t("clear")}
          onPress={() => onChangeText("")}
          testID={testID ? `${testID}-clear` : undefined}
        />
      ) : (
        <View style={{ width: theme.space["3"] }} />
      )}
    </View>
  );
}
