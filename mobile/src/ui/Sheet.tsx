/**
 * Sheet (Y-01-T07): a bottom sheet on React Native's Modal (no extra dependency).
 * Backdrop tap, the close button and Android back all call `onClose`; the content is a modal
 * region for screen readers (`accessibilityViewIsModal`). Grows with content up to 90 % of the
 * screen, then scrolls (long French text and 200 % text size stay reachable).
 */
import { useContext, type ReactNode } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, View } from "react-native";
import { SafeAreaInsetsContext } from "react-native-safe-area-context";

import { useT } from "@/i18n";
import { Text, useTheme } from "@/theme";

import { IconButton } from "./IconButton";
import { useReducedMotion } from "./motion";

export interface SheetProps {
  visible: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  /** Sticky actions under the scrolling content. */
  footer?: ReactNode;
  /** Hide the close button (e.g. a confirm sheet that has its own Cancel). */
  hideCloseButton?: boolean;
  /** Content scrolls (default true); turn off when a child is itself a list. */
  scrollable?: boolean;
  testID?: string;
}

export function Sheet({
  visible,
  onClose,
  title,
  children,
  footer,
  hideCloseButton = false,
  scrollable = true,
  testID,
}: SheetProps) {
  const theme = useTheme();
  const t = useT("mobileUi.sheet");
  // Context (not the hook): works without a SafeAreaProvider (tests, previews).
  const insets = useContext(SafeAreaInsetsContext) ?? { bottom: 0 };
  const reduceMotion = useReducedMotion();
  return (
    <Modal
      visible={visible}
      transparent
      animationType={reduceMotion ? "none" : "slide"}
      onRequestClose={onClose}
      statusBarTranslucent
      testID={testID}
    >
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={{ flex: 1, justifyContent: "flex-end" }}
      >
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={t("close")}
          onPress={onClose}
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: "#0000007a",
          }}
          testID={testID ? `${testID}-backdrop` : undefined}
        />
        <View
          accessibilityViewIsModal
          style={{
            maxHeight: "90%",
            backgroundColor: theme.colors.surface.default,
            borderTopLeftRadius: theme.radius.xl,
            borderTopRightRadius: theme.radius.xl,
            paddingBottom: Math.max(insets.bottom, theme.space["4"]),
            ...theme.elevation["4"],
          }}
        >
          <View style={{ alignItems: "center", paddingTop: theme.space["2"] }}>
            <View
              style={{
                width: 36,
                height: 4,
                borderRadius: 2,
                backgroundColor: theme.colors.border.strong,
              }}
            />
          </View>
          <View
            style={{
              flexDirection: "row",
              alignItems: "center",
              gap: theme.space["2"],
              paddingHorizontal: theme.space["4"],
              paddingVertical: theme.space["2"],
            }}
          >
            <View style={{ flex: 1 }}>
              <Text variant="subheading" accessibilityRole="header">
                {title}
              </Text>
            </View>
            {hideCloseButton ? null : (
              <IconButton icon="close" accessibilityLabel={t("close")} onPress={onClose} />
            )}
          </View>
          {scrollable ? (
            <ScrollView
              keyboardShouldPersistTaps="handled"
              contentContainerStyle={{
                paddingHorizontal: theme.space["4"],
                paddingBottom: theme.space["4"],
                gap: theme.space["3"],
              }}
            >
              {children}
            </ScrollView>
          ) : (
            <View
              style={{ flexShrink: 1, paddingHorizontal: theme.space["4"], gap: theme.space["3"] }}
            >
              {children}
            </View>
          )}
          {footer ? (
            <View
              style={{
                paddingHorizontal: theme.space["4"],
                paddingTop: theme.space["2"],
                gap: theme.space["2"],
              }}
            >
              {footer}
            </View>
          ) : null}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}
