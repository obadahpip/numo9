/**
 * Snackbar with Undo (Y-01-T08) — "undo over confirm where safe" (§3.3): reject/archive a draft,
 * then 5 s to take it back. Announced to screen readers; when a screen reader is on the time is
 * doubled (WCAG 2.2.1). Use `SnackbarProvider` once near the root and `useSnackbar().show()`.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { AccessibilityInfo, View } from "react-native";

import { useT } from "@/i18n";
import { Text, useTheme } from "@/theme";

import { Button } from "./Button";
import { IconButton } from "./IconButton";

export const SNACKBAR_DURATION_MS = 5000;

export interface SnackbarMessage {
  message: string;
  /** Shows "Undo"; called when tapped (before the timeout). */
  onUndo?: () => void;
  /** Another action instead of "Undo" (e.g. "Open" on a push banner, Y-01-T27); uses onUndo. */
  actionLabel?: string;
  /** Called when the snackbar goes away without Undo (commit the action then). */
  onTimeout?: () => void;
  durationMs?: number;
}

interface Shown extends SnackbarMessage {
  id: number;
}

export interface SnackbarProps {
  message: string;
  onUndo?: () => void;
  actionLabel?: string;
  onDismiss: () => void;
  testID?: string;
}

/** The bar itself (presentational). */
export function Snackbar({ message, onUndo, actionLabel, onDismiss, testID }: SnackbarProps) {
  const theme = useTheme();
  const t = useT("mobileUi.snackbar");
  return (
    <View
      testID={testID}
      accessibilityLiveRegion="polite"
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: theme.space["2"],
        margin: theme.space["4"],
        paddingLeft: theme.space["4"],
        paddingVertical: theme.space["1"],
        borderRadius: theme.radius.lg,
        backgroundColor: theme.colors.surface.inverse,
        ...theme.elevation["3"],
      }}
    >
      <View style={{ flex: 1, paddingVertical: theme.space["2"] }}>
        <Text variant="body" tone="inverse">
          {message}
        </Text>
      </View>
      {onUndo ? (
        <Button
          label={actionLabel ?? t("undo")}
          variant="primary"
          fullWidth={false}
          onPress={onUndo}
          icon={actionLabel ? undefined : "undo"}
        />
      ) : null}
      <IconButton
        icon="close"
        accessibilityLabel={t("dismiss")}
        color={theme.colors.text.inverse}
        onPress={onDismiss}
      />
    </View>
  );
}

interface SnackbarApi {
  show: (message: SnackbarMessage) => void;
  hide: () => void;
}

const SnackbarContext = createContext<SnackbarApi | null>(null);

export function SnackbarProvider({ children }: { children: ReactNode }) {
  const [current, setCurrent] = useState<Shown | null>(null);
  const currentRef = useRef<Shown | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const screenReader = useRef(false);
  const counter = useRef(0);

  useEffect(() => {
    AccessibilityInfo.isScreenReaderEnabled?.()
      .then((on) => {
        screenReader.current = on;
      })
      .catch(() => undefined);
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  /** Close `shown` (if still current); without Undo the action is committed (onTimeout). */
  const finish = useCallback((shown: Shown | null, undone: boolean) => {
    if (!shown || currentRef.current?.id !== shown.id) return;
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    currentRef.current = null;
    setCurrent(null);
    if (undone) shown.onUndo?.();
    else shown.onTimeout?.();
  }, []);

  const show = useCallback(
    (message: SnackbarMessage) => {
      finish(currentRef.current, false); // a new message commits the previous one
      counter.current += 1;
      const shown: Shown = { ...message, id: counter.current };
      currentRef.current = shown;
      setCurrent(shown);
      AccessibilityInfo.announceForAccessibility?.(message.message);
      const duration =
        (message.durationMs ?? SNACKBAR_DURATION_MS) * (screenReader.current ? 2 : 1);
      timer.current = setTimeout(() => finish(shown, false), duration);
    },
    [finish],
  );

  const hide = useCallback(() => finish(currentRef.current, false), [finish]);
  const api = useMemo(() => ({ show, hide }), [show, hide]);
  return (
    <SnackbarContext.Provider value={api}>
      {children}
      {current ? (
        <View
          pointerEvents="box-none"
          style={{ position: "absolute", left: 0, right: 0, bottom: 0 }}
        >
          <Snackbar
            testID="snackbar"
            message={current.message}
            onDismiss={() => finish(current, false)}
            onUndo={current.onUndo ? () => finish(current, true) : undefined}
            actionLabel={current.actionLabel}
          />
        </View>
      ) : null}
    </SnackbarContext.Provider>
  );
}

export function useSnackbar(): SnackbarApi {
  const api = useContext(SnackbarContext);
  if (!api) throw new Error("useSnackbar() needs a <SnackbarProvider> above it");
  return api;
}
