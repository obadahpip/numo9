/**
 * Y-04-T18 / ADR-0025: the foreground OTA update check — throttle, no double checks, announce
 * each downloaded update once, swallow errors — and the "Update ready / Restart" snackbar.
 */
import { act, fireEvent, screen } from "@testing-library/react-native";
import { AppState, type AppStateStatus } from "react-native";

import { renderWithProviders } from "@/test/render";
import { SnackbarProvider } from "@/ui";

import {
  createUpdateChecker,
  MIN_CHECK_INTERVAL_MS,
  READY_SNACKBAR_MS,
  UpdateRuntime,
  type UpdatesApi,
} from "..";

function fakeUpdates(over: Partial<UpdatesApi> = {}): UpdatesApi & {
  checks: number;
  fetches: number;
  reloads: number;
} {
  const api = {
    isEnabled: true,
    checks: 0,
    fetches: 0,
    reloads: 0,
    checkForUpdateAsync: jest.fn(async () => {
      api.checks += 1;
      return { isAvailable: true };
    }),
    fetchUpdateAsync: jest.fn(async () => {
      api.fetches += 1;
      return { isNew: true, manifest: { id: "update-1" } };
    }),
    reloadAsync: jest.fn(async () => {
      api.reloads += 1;
    }),
    ...over,
  };
  return api;
}

describe("createUpdateChecker", () => {
  test("off when updates are disabled or in development", async () => {
    const off = fakeUpdates({ isEnabled: false });
    expect(await createUpdateChecker(off).check(0)).toEqual({
      kind: "skipped",
      reason: "disabled",
    });
    const dev = fakeUpdates();
    expect(await createUpdateChecker(dev, { dev: true }).check(0)).toMatchObject({
      reason: "disabled",
    });
    expect(off.checkForUpdateAsync).not.toHaveBeenCalled();
    expect(dev.checkForUpdateAsync).not.toHaveBeenCalled();
  });

  test("downloads an available update and announces it once", async () => {
    const api = fakeUpdates();
    const checker = createUpdateChecker(api, { minIntervalMs: 0 });
    expect(await checker.check(1)).toEqual({ kind: "ready", updateId: "update-1", announce: true });
    expect(await checker.check(2)).toEqual({
      kind: "ready",
      updateId: "update-1",
      announce: false,
    });
    expect(api.fetches).toBe(2);
    await checker.restart();
    expect(api.reloads).toBe(1);
  });

  test("nothing new: no download, nothing to announce", async () => {
    const api = fakeUpdates({
      checkForUpdateAsync: jest.fn(async () => ({ isAvailable: false })),
    });
    expect(await createUpdateChecker(api).check(0)).toEqual({ kind: "none" });
    expect(api.fetchUpdateAsync).not.toHaveBeenCalled();
    const stale = fakeUpdates({ fetchUpdateAsync: jest.fn(async () => ({ isNew: false })) });
    expect(await createUpdateChecker(stale).check(0)).toEqual({ kind: "none" });
  });

  test("a rollback to the embedded bundle (ADR-0025 rollback) is also offered once", async () => {
    const api = fakeUpdates({
      checkForUpdateAsync: jest.fn(async () => ({
        isAvailable: false,
        isRollBackToEmbedded: true,
      })),
      fetchUpdateAsync: jest.fn(async () => ({ isNew: false, isRollBackToEmbedded: true })),
    });
    expect(await createUpdateChecker(api).check(0)).toEqual({
      kind: "ready",
      updateId: "embedded",
      announce: true,
    });
  });

  test("at most one check per interval, never two at once", async () => {
    let release: () => void = () => undefined;
    const api = fakeUpdates({
      checkForUpdateAsync: jest.fn(
        () =>
          new Promise<{ isAvailable: boolean }>((resolve) => {
            release = () => resolve({ isAvailable: false });
          }),
      ),
    });
    const checker = createUpdateChecker(api);
    const first = checker.check(1_000);
    expect(await checker.check(1_001 + MIN_CHECK_INTERVAL_MS)).toEqual({
      kind: "skipped",
      reason: "in-flight",
    });
    release();
    expect(await first).toEqual({ kind: "none" });
    expect(await checker.check(1_000 + MIN_CHECK_INTERVAL_MS - 1)).toEqual({
      kind: "skipped",
      reason: "throttled",
    });
    const later = checker.check(1_000 + MIN_CHECK_INTERVAL_MS);
    release();
    expect(await later).toEqual({ kind: "none" });
    expect(api.checkForUpdateAsync).toHaveBeenCalledTimes(2);
  });

  test("errors (offline, server down) are swallowed and the next check can run", async () => {
    const api = fakeUpdates({
      checkForUpdateAsync: jest.fn(async () => {
        throw new Error("network");
      }),
    });
    const checker = createUpdateChecker(api, { minIntervalMs: 0 });
    const outcome = await checker.check(0);
    expect(outcome.kind).toBe("error");
    expect((await checker.check(1)).kind).toBe("error");
  });
});

describe("UpdateRuntime (snackbar)", () => {
  function captureAppState() {
    const listeners: ((state: AppStateStatus) => void)[] = [];
    jest.spyOn(AppState, "addEventListener").mockImplementation((_type, listener) => {
      listeners.push(listener as (state: AppStateStatus) => void);
      return { remove: () => undefined } as ReturnType<typeof AppState.addEventListener>;
    });
    return (state: AppStateStatus) => listeners.forEach((listener) => listener(state));
  }

  afterEach(() => {
    jest.restoreAllMocks();
    jest.useRealTimers();
  });

  async function mount(api: UpdatesApi, locale?: "fr-CA") {
    const emit = captureAppState();
    const checker = createUpdateChecker(api, { minIntervalMs: 0 });
    await renderWithProviders(
      <SnackbarProvider>
        <UpdateRuntime checker={checker} />
      </SnackbarProvider>,
      locale ? { locale } : {},
    );
    return emit;
  }

  test("back in the foreground with an update downloaded: snackbar, Restart reloads", async () => {
    const api = fakeUpdates();
    const emit = await mount(api);
    expect(screen.queryByTestId("snackbar")).toBeNull();
    await act(async () => {
      emit("background");
      emit("active");
    });
    expect(await screen.findByText("A new version of Numo9 is ready.")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Restart" }));
    expect(api.reloadAsync).toHaveBeenCalledTimes(1);
  });

  test("non-blocking: it goes away by itself and the same update is not offered again", async () => {
    jest.useFakeTimers();
    const api = fakeUpdates();
    const emit = await mount(api);
    await act(async () => {
      emit("background");
      emit("active");
    });
    expect(screen.getByTestId("snackbar")).toBeTruthy();
    await act(async () => {
      jest.advanceTimersByTime(READY_SNACKBAR_MS + 10);
    });
    expect(screen.queryByTestId("snackbar")).toBeNull();
    await act(async () => {
      emit("background");
      emit("active");
    });
    expect(api.fetches).toBe(2);
    expect(screen.queryByTestId("snackbar")).toBeNull();
    expect(api.reloadAsync).not.toHaveBeenCalled();
  });

  test("no update, an error, or no return from background: nothing is shown", async () => {
    const api = fakeUpdates({
      checkForUpdateAsync: jest.fn(async () => {
        throw new Error("offline");
      }),
    });
    const emit = await mount(api);
    await act(async () => emit("active")); // already active at start: not a return
    expect(api.checkForUpdateAsync).not.toHaveBeenCalled();
    await act(async () => {
      emit("background");
      emit("active");
    });
    expect(api.checkForUpdateAsync).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId("snackbar")).toBeNull();
  });

  test("French", async () => {
    const emit = await mount(fakeUpdates(), "fr-CA");
    await act(async () => {
      emit("background");
      emit("active");
    });
    expect(await screen.findByText("Une nouvelle version de Numo9 est prête.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Redémarrer" })).toBeTruthy();
  });
});
