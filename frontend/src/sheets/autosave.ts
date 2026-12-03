/**
 * Autosave of one worksheet (L-01-T09): edits are queued per cell and sent as one patch about a
 * second after the last edit (debounced), on the version the browser last saw (optimistic).
 *
 * - One patch in flight at a time; edits made meanwhile wait for the next one (a cell edited
 *   again while its first value is on the way is sent again).
 * - The answer brings the new version, the cells others changed (`remote`, merged by the caller),
 *   the formula values and the **conflicts** — cells someone else saved first: the caller outlines
 *   them; "Keep mine" queues the cell again with `force`, "Use theirs" takes their value.
 * - Offline (no answer): the changes are kept and retried with a growing pause (2 s … 30 s).
 * - Refused (400 / 409): the state says so with the server's message; the changes are kept.
 */
import type { ApiResult } from "@/auth/client";

import { refusalMessage, type PatchAnswer, type PatchChange, type Refusal } from "./api";
import type { StoredCell } from "./engine/cells";

export type SaveStatus = "idle" | "pending" | "saving" | "saved" | "offline" | "conflict" | "error";

export interface SaveState {
  status: SaveStatus;
  /** When the last save succeeded (ms since epoch). */
  savedAt?: number;
  /** Cells with an unresolved conflict. */
  conflicts: number;
  /** Changes not saved yet. */
  unsaved: number;
  message?: string;
}

export interface AutosaveOptions {
  version: number;
  send: (baseVersion: number, changes: PatchChange[]) => Promise<ApiResult<PatchAnswer & Refusal>>;
  onState: (state: SaveState) => void;
  onAnswer: (answer: PatchAnswer) => void;
  delay?: number;
  now?: () => number;
  setTimer?: (callback: () => void, ms: number) => unknown;
  clearTimer?: (handle: unknown) => void;
}

export class Autosave {
  version: number;
  private pending = new Map<string, PatchChange>();
  private inFlight: Map<string, PatchChange> | null = null;
  private timer: unknown = null;
  private retries = 0;
  private conflicts = new Set<string>();
  private savedAt: number | undefined;
  private disposed = false;
  private readonly delay: number;
  private readonly now: () => number;
  private readonly setTimer: (callback: () => void, ms: number) => unknown;
  private readonly clearTimer: (handle: unknown) => void;

  constructor(private readonly options: AutosaveOptions) {
    this.version = options.version;
    this.delay = options.delay ?? 800;
    this.now = options.now ?? Date.now;
    this.setTimer = options.setTimer ?? ((callback, ms) => setTimeout(callback, ms));
    this.clearTimer = options.clearTimer ?? ((handle) => clearTimeout(handle as number));
  }

  /** Queue a cell's new stored form (null clears it). */
  queue(cell: string, set: StoredCell | null, force = false): void {
    this.pending.set(cell, { cell, set, ...(force ? { force: true } : {}) });
    if (force) this.conflicts.delete(cell);
    this.report("pending");
    this.schedule(this.delay);
  }

  /** "Use theirs": drop a conflicting change (the caller shows their value). */
  dropConflict(cell: string): void {
    this.conflicts.delete(cell);
    this.pending.delete(cell);
    this.report(this.conflicts.size ? "conflict" : this.savedAt ? "saved" : "idle");
  }

  get hasConflicts(): boolean {
    return this.conflicts.size > 0;
  }

  /** Send now (e.g. before leaving the page). */
  async flush(): Promise<void> {
    if (this.timer !== null) {
      this.clearTimer(this.timer);
      this.timer = null;
    }
    if (this.inFlight || !this.pending.size || this.disposed) return;
    const batch = this.pending;
    this.pending = new Map();
    this.inFlight = batch;
    this.report("saving");
    const result = await this.options.send(this.version, [...batch.values()]);
    this.inFlight = null;
    if (this.disposed) return;
    if (result.status === 200 || result.status === 201) {
      const answer = result.body;
      this.version = answer.version;
      this.retries = 0;
      this.savedAt = this.now();
      for (const conflict of answer.conflicts) this.conflicts.add(conflict.cell);
      this.options.onAnswer(answer);
      if (this.pending.size) this.schedule(this.delay);
      this.report(this.conflicts.size ? "conflict" : this.pending.size ? "pending" : "saved");
      return;
    }
    // Keep the batch, unless a newer edit of the same cell is already waiting.
    for (const [cell, change] of batch) if (!this.pending.has(cell)) this.pending.set(cell, change);
    if (result.status === 0 || result.status >= 500 || result.status === 429) {
      this.retries += 1;
      this.report("offline");
      this.schedule(Math.min(30_000, 2000 * 2 ** (this.retries - 1)));
      return;
    }
    this.report("error", refusalMessage(result.body) ?? undefined);
  }

  dispose(): void {
    this.disposed = true;
    if (this.timer !== null) this.clearTimer(this.timer);
  }

  private schedule(ms: number): void {
    if (this.timer !== null) this.clearTimer(this.timer);
    this.timer = this.setTimer(() => {
      this.timer = null;
      void this.flush();
    }, ms);
  }

  private report(status: SaveStatus, message?: string): void {
    this.options.onState({
      status,
      savedAt: this.savedAt,
      conflicts: this.conflicts.size,
      unsaved: this.pending.size + (this.inFlight?.size ?? 0),
      message,
    });
  }
}
