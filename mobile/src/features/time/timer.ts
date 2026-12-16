// Y-03-T20: the timer — start / stop with a project (and task). Only the START TIMESTAMP is kept
// (MMKV "numo9.timer", one running timer per organisation, written at start), so the elapsed time
// is always `now − startedAt`: killing the app, or the phone restarting, never loses or freezes
// it — the next start reads the same timestamp back. Stopping records the time as an entry
// through the send queue (Y-03-T21: kept on the phone when the connection drops) and forgets the
// timer. Signing out forgets every timer of the phone.
import { createMMKV, type MMKV } from "react-native-mmkv";
import { create } from "zustand";

import { registerSignOutHook } from "@/auth";

export const TIMER_STORAGE_ID = "numo9.timer";
const KEY = "timers.v1";

export interface RunningTimer {
  orgId: string;
  projectId: string;
  /** "RENO-24 · Kitchen renovation" when started (shown before the projects load). */
  projectLabel: string;
  taskId: string | null;
  taskName: string | null;
  /** Epoch ms — the only clock the timer has. */
  startedAt: number;
}

let storage: MMKV | null = null;
function store(): MMKV {
  storage ??= createMMKV({ id: TIMER_STORAGE_ID });
  return storage;
}

function isTimer(value: unknown): value is RunningTimer {
  if (!value || typeof value !== "object") return false;
  const t = value as Record<string, unknown>;
  return (
    typeof t.orgId === "string" &&
    typeof t.projectId === "string" &&
    typeof t.startedAt === "number" &&
    Number.isFinite(t.startedAt)
  );
}

/** What is on disk (junk dropped). */
export function readTimers(): Record<string, RunningTimer> {
  try {
    const raw = store().getString(KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const found: Record<string, RunningTimer> = {};
    for (const [org, value] of Object.entries(parsed)) {
      if (isTimer(value) && value.orgId === org) found[org] = value;
    }
    return found;
  } catch {
    return {};
  }
}

function write(timers: Record<string, RunningTimer>): void {
  if (Object.keys(timers).length === 0) store().remove(KEY);
  else store().set(KEY, JSON.stringify(timers));
}

interface TimerState {
  timers: Record<string, RunningTimer>;
  start(timer: Omit<RunningTimer, "startedAt">, now?: number): RunningTimer;
  /** Forget the organisation's timer; returns it (null when none ran). */
  clear(orgId: string): RunningTimer | null;
}

export const useTimerStore = create<TimerState>((set, get) => ({
  timers: readTimers(),
  start(timer, now = Date.now()) {
    const running: RunningTimer = { ...timer, startedAt: now };
    const timers = { ...get().timers, [timer.orgId]: running };
    write(timers); // on disk before anything else: a kill right after start keeps it
    set({ timers });
    return running;
  },
  clear(orgId) {
    const found = get().timers[orgId] ?? null;
    if (!found) return null;
    const timers = { ...get().timers };
    delete timers[orgId];
    write(timers);
    set({ timers });
    return found;
  },
}));

/** Reload from disk — what a fresh app start does (tests simulate a kill / reopen with it). */
export function reloadTimers(): void {
  storage = null;
  useTimerStore.setState({ timers: readTimers() });
}

export function useRunningTimer(orgId: string | null): RunningTimer | null {
  return useTimerStore((s) => (orgId ? (s.timers[orgId] ?? null) : null));
}

/** Elapsed ms (never negative: a clock set back shows 0). */
export function elapsedMs(timer: Pick<RunningTimer, "startedAt">, now = Date.now()): number {
  return Math.max(0, now - timer.startedAt);
}

/** The minutes recorded on stop: rounded, at least 1, at most 24 h (the server's limit). */
export function recordedMinutes(ms: number): number {
  return Math.min(24 * 60, Math.max(1, Math.round(ms / 60_000)));
}

/** 5_400_000 → "1:30:00". */
export function clockText(ms: number): string {
  const total = Math.floor(ms / 1000);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

registerSignOutHook(() => {
  write({});
  useTimerStore.setState({ timers: {} });
});
