/**
 * Y-04-T18 / ADR-0025: checks for an over-the-air update each time the app comes back to the
 * foreground and offers "Restart" in a snackbar when one has been downloaded (./updateCheck.ts).
 * Mounted once inside the SnackbarProvider (src/shell/AppProviders.tsx); renders nothing.
 */
import * as Updates from "expo-updates";
import { useEffect, useRef } from "react";
import { AppState } from "react-native";

import { useT } from "@/i18n";
import { addTelemetryBreadcrumb } from "@/telemetry";
import { useSnackbar } from "@/ui";

import { createUpdateChecker, type UpdateChecker, type UpdatesApi } from "./updateCheck";

/** How long the "ready" snackbar stays (it is not urgent; the update also applies at next start). */
export const READY_SNACKBAR_MS = 15_000;

export const expoUpdatesApi: UpdatesApi = {
  isEnabled: Updates.isEnabled,
  checkForUpdateAsync: () => Updates.checkForUpdateAsync(),
  fetchUpdateAsync: () => Updates.fetchUpdateAsync(),
  reloadAsync: () => Updates.reloadAsync(),
};

export interface UpdateRuntimeProps {
  /** Injected in tests. */
  checker?: UpdateChecker;
}

export function UpdateRuntime({ checker }: UpdateRuntimeProps) {
  const t = useT("mobileUpdates");
  const snackbar = useSnackbar();
  const ref = useRef<UpdateChecker>(
    checker ?? createUpdateChecker(expoUpdatesApi, { dev: __DEV__ }),
  );

  // Cold start is expo-updates' own check (ON_LOAD): only a RETURN from the background counts.
  // A launch straight into the background (background task) counts its first "active".
  const previous = useRef<string>(AppState.currentState === "background" ? "background" : "active");

  useEffect(() => {
    const subscription = AppState.addEventListener("change", (next) => {
      const cameBack = previous.current !== "active" && next === "active";
      previous.current = next;
      if (!cameBack) return;
      void ref.current.check().then((outcome) => {
        if (outcome.kind === "error") {
          addTelemetryBreadcrumb("updates", "foreground update check failed");
        } else if (outcome.kind === "ready" && outcome.announce) {
          addTelemetryBreadcrumb("updates", `update ready ${outcome.updateId}`);
          snackbar.show({
            message: t("ready"),
            actionLabel: t("restart"),
            onUndo: () => void ref.current.restart(),
            durationMs: READY_SNACKBAR_MS,
          });
        }
      });
    });
    return () => subscription.remove();
  }, [snackbar, t]);

  return null;
}
