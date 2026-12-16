/**
 * TextField (Y-01-T07): a visible label (never placeholder-only), hint, error with icon (not
 * colour alone), ≥ 44 pt, text scales to 200 %. Screen readers get the label, then the error or
 * hint. Pass `ref` for focus chaining (React 19 ref-as-prop).
 */
import type { ComponentRef, ReactNode, Ref } from "react";
import { TextInput, View, type TextInputProps } from "react-native";

import { useT } from "@/i18n";
import { MAX_FONT_SCALE, Text, TOUCH_TARGET, useTheme } from "@/theme";

import { Icon } from "./icons/Icon";

export interface TextFieldProps extends Omit<TextInputProps, "style" | "editable"> {
  label: string;
  hint?: string;
  error?: string | null;
  /** Show "Optional" next to the label. */
  optional?: boolean;
  disabled?: boolean;
  /** Node at the start of the input (icon). */
  leading?: ReactNode;
  /** Node at the end (clear button, unit). */
  trailing?: ReactNode;
  ref?: Ref<ComponentRef<typeof TextInput>>;
  testID?: string;
}

export function TextField({
  label,
  hint,
  error,
  optional = false,
  disabled = false,
  leading,
  trailing,
  ref,
  testID,
  multiline,
  ...input
}: TextFieldProps) {
  const theme = useTheme();
  const t = useT("mobileUi.field");
  const c = theme.colors;
  const describedBy = error ? t("error", { message: error }) : hint;
  return (
    <View style={{ gap: theme.space["1"] }}>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["1"] }}>
        <Text variant="label" nativeID={testID ? `${testID}-label` : undefined}>
          {label}
        </Text>
        {optional ? (
          <Text variant="label" tone="muted">
            {`(${t("optional")})`}
          </Text>
        ) : null}
      </View>
      <View
        style={{
          flexDirection: "row",
          alignItems: multiline ? "flex-start" : "center",
          gap: theme.space["2"],
          minHeight: TOUCH_TARGET,
          paddingHorizontal: theme.space["3"],
          borderWidth: error ? 2 : 1,
          borderColor: error ? c.border.danger : c.border.strong,
          borderRadius: theme.radius.lg,
          backgroundColor: disabled ? c.surface.muted : c.surface.default,
        }}
      >
        {leading}
        <TextInput
          ref={ref}
          testID={testID}
          {...input}
          multiline={multiline}
          editable={!disabled}
          accessibilityLabel={input.accessibilityLabel ?? label}
          accessibilityHint={describedBy}
          accessibilityState={{ disabled }}
          aria-invalid={!!error}
          allowFontScaling
          maxFontSizeMultiplier={MAX_FONT_SCALE}
          placeholderTextColor={c.text.subtle}
          style={{
            flex: 1,
            minHeight: TOUCH_TARGET,
            paddingVertical: theme.space["2"],
            color: disabled ? c.text.disabled : c.text.default,
            fontSize: theme.typeScale.base.fontSize,
            textAlignVertical: multiline ? "top" : "center",
          }}
        />
        {trailing}
      </View>
      {error ? (
        <View
          style={{ flexDirection: "row", gap: theme.space["1"], alignItems: "flex-start" }}
          accessibilityLiveRegion="polite"
        >
          <Icon name="error" size={16} color={c.text.danger} />
          <Text variant="caption" tone="danger" testID={testID ? `${testID}-error` : undefined}>
            {error}
          </Text>
        </View>
      ) : hint ? (
        <Text variant="caption" tone="muted">
          {hint}
        </Text>
      ) : null}
    </View>
  );
}
