// Y-01-T16…T19: building blocks shared by the sign-in screens.
import { useState, type ComponentRef, type ReactNode, type Ref } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, TextInput, View } from "react-native";

import { useT } from "@/i18n";
import { Icon, IconButton, Text, TextField, useTheme, type TextFieldProps } from "@/ui";

/** Scrolling, keyboard-aware column with a title and a lead paragraph. */
export function AuthScreen({
  title,
  lead,
  children,
  testID,
}: {
  title: string;
  lead?: string;
  children: ReactNode;
  testID?: string;
}) {
  const theme = useTheme();
  return (
    <KeyboardAvoidingView
      style={{ flex: 1, backgroundColor: theme.colors.surface.default }}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScrollView
        testID={testID}
        keyboardShouldPersistTaps="handled"
        contentInsetAdjustmentBehavior="automatic"
        contentContainerStyle={{
          flexGrow: 1,
          justifyContent: "center",
          gap: theme.space["4"],
          padding: theme.space["6"],
          paddingTop: theme.space["12"],
        }}
      >
        <Text variant="title">{title}</Text>
        {lead ? <Text tone="muted">{lead}</Text> : null}
        {children}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

/** A message for the whole form (error / info), announced, with an icon (not colour alone). */
export function FormMessage({
  message,
  tone = "danger",
  testID,
}: {
  message: string | null;
  tone?: "danger" | "info";
  testID?: string;
}) {
  const theme = useTheme();
  if (!message) return null;
  const colour = tone === "danger" ? theme.colors.text.danger : theme.colors.text.info;
  return (
    <View
      testID={testID}
      accessible
      accessibilityRole="alert"
      accessibilityLabel={message}
      accessibilityLiveRegion="assertive"
      style={{
        flexDirection: "row",
        gap: theme.space["2"],
        alignItems: "flex-start",
        padding: theme.space["3"],
        borderRadius: theme.radius.lg,
        borderWidth: 1,
        borderColor: tone === "danger" ? theme.colors.border.danger : theme.colors.border.default,
        backgroundColor: theme.colors.surface.muted,
      }}
    >
      <Icon name={tone === "danger" ? "error" : "info"} size={20} color={colour} />
      <Text style={{ flex: 1 }} tone={tone === "danger" ? "danger" : "default"}>
        {message}
      </Text>
    </View>
  );
}

/** Password with show / hide; `current-password` autofill (keychain, password managers). */
export function PasswordField(
  props: Omit<TextFieldProps, "secureTextEntry" | "trailing"> & {
    ref?: Ref<ComponentRef<typeof TextInput>>;
  },
) {
  const t = useT("auth.password");
  const [visible, setVisible] = useState(false);
  return (
    <TextField
      autoCapitalize="none"
      autoCorrect={false}
      textContentType="password"
      autoComplete="current-password"
      importantForAutofill="yes"
      {...props}
      secureTextEntry={!visible}
      trailing={
        <IconButton
          icon={visible ? "eyeOff" : "eye"}
          accessibilityLabel={visible ? t("hide") : t("show")}
          onPress={() => setVisible((v) => !v)}
        />
      }
    />
  );
}
