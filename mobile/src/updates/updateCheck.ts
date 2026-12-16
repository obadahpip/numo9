/**
 * Y-04-T18 / ADR-0025: the in-app over-the-air update check.
 *
 * expo-updates already checks at cold start (`checkAutomatically: ON_LOAD`, start never waits)
 * and applies a downloaded update at the next cold start. People keep the app in the background
 * for days, so the app also checks when it comes back to the **foreground**:
 *
 *   check → download in the background → "Update ready" snackbar with **Restart**
 *   (non-blocking: ignore it and the update applies at the next cold start).
 *
 * Rules (tested in __tests__/updateCheck.test.ts):
 * - nothing when updates are off (development, local builds without EAS_PROJECT_ID, Expo Go);
 * - at most one check every `MIN_CHECK_INTERVAL_MS` (30 min), and never two at once;
 * - each downloaded update is announced once (by update id; a rollback to the embedded bundle has
 *   no id and is announced once per session);
 * - errors (offline, server down, another check running) are swallowed: an update check never
 *   shows an error and never blocks anything.
 */
export const MIN_CHECK_INTERVAL_MS = 30 * 60 * 1000;

/** The part of `expo-updates` the check uses (injected in tests). */
export interface UpdatesApi {
  isEnabled: boolean;
  checkForUpdateAsync(): Promise<{ isAvailable: boolean; isRollBackToEmbedded?: boolean }>;
  fetchUpdateAsync(): Promise<{
    isNew: boolean;
    isRollBackToEmbedded?: boolean;
    manifest?: { id?: string } | undefined;
  }>;
  reloadAsync(): Promise<void>;
}

export type CheckOutcome =
  | { kind: "skipped"; reason: "disabled" | "throttled" | "in-flight" }
  | { kind: "none" }
  | { kind: "ready"; updateId: string; announce: boolean }
  | { kind: "error"; error: unknown };

export interface UpdateChecker {
  /** Run a check (on foreground). Resolves with what happened; never rejects. */
  check(now?: number): Promise<CheckOutcome>;
  /** Restart into the downloaded update (the snackbar's action). */
  restart(): Promise<void>;
}

const ROLLBACK_ID = "embedded";

export function createUpdateChecker(
  api: UpdatesApi,
  options: { minIntervalMs?: number; dev?: boolean } = {},
): UpdateChecker {
  const minInterval = options.minIntervalMs ?? MIN_CHECK_INTERVAL_MS;
  let lastCheck: number | null = null;
  let inFlight = false;
  const announced = new Set<string>();

  return {
    async check(now = Date.now()) {
      if (!api.isEnabled || options.dev) return { kind: "skipped", reason: "disabled" };
      if (inFlight) return { kind: "skipped", reason: "in-flight" };
      if (lastCheck !== null && now - lastCheck < minInterval) {
        return { kind: "skipped", reason: "throttled" };
      }
      inFlight = true;
      lastCheck = now;
      try {
        const available = await api.checkForUpdateAsync();
        if (!available.isAvailable && !available.isRollBackToEmbedded) return { kind: "none" };
        const fetched = await api.fetchUpdateAsync();
        const updateId = fetched.isRollBackToEmbedded
          ? ROLLBACK_ID
          : fetched.isNew
            ? (fetched.manifest?.id ?? "unknown")
            : null;
        if (updateId === null) return { kind: "none" };
        const announce = !announced.has(updateId);
        announced.add(updateId);
        return { kind: "ready", updateId, announce };
      } catch (error) {
        return { kind: "error", error };
      } finally {
        inFlight = false;
      }
    },
    async restart() {
      await api.reloadAsync();
    },
  };
}
