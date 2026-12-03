/**
 * Undo / redo (L-01-T10): a stack of the last 100 edits. An edit is every cell one action changed
 * (typing a value, clearing a range, a paste of 10,000 cells, a format, a comment), with each
 * cell's stored form before and after — so undo restores the value **and** the formula, and redo
 * puts the edit back. A new edit clears the redo stack. Undo and redo are edits like any other for
 * autosave (the workspace queues the restored cells).
 */
import type { StoredCell } from "./engine/cells";

export const HISTORY_LIMIT = 100;

/** Two stored cells are the same (scalars compared directly, objects by content). */
export function sameCell(a: StoredCell | undefined, b: StoredCell | undefined): boolean {
  if (a === b) return true;
  if (typeof a !== "object" || typeof b !== "object") return false;
  return JSON.stringify(a) === JSON.stringify(b);
}

export interface CellEdit {
  cell: string;
  before: StoredCell | undefined;
  after: StoredCell | undefined;
}

export interface HistoryEntry {
  /** The tab the edit was made on. */
  tab: string;
  changes: CellEdit[];
}

/** What undo / redo asks the workspace to set: tab and each cell's stored form (undefined = blank). */
export interface Restore {
  tab: string;
  cells: { cell: string; value: StoredCell | undefined }[];
}

export class History {
  private done: HistoryEntry[] = [];
  private undone: HistoryEntry[] = [];

  constructor(private readonly limit = HISTORY_LIMIT) {}

  /** Record an edit (nothing when it changed nothing). */
  record(entry: HistoryEntry): void {
    const changes = entry.changes.filter((c) => !sameCell(c.before, c.after));
    if (!changes.length) return;
    this.done.push({ tab: entry.tab, changes });
    if (this.done.length > this.limit) this.done.splice(0, this.done.length - this.limit);
    this.undone = [];
  }

  get canUndo(): boolean {
    return this.done.length > 0;
  }

  get canRedo(): boolean {
    return this.undone.length > 0;
  }

  get size(): number {
    return this.done.length;
  }

  undo(): Restore | null {
    const entry = this.done.pop();
    if (!entry) return null;
    this.undone.push(entry);
    return { tab: entry.tab, cells: entry.changes.map((c) => ({ cell: c.cell, value: c.before })) };
  }

  redo(): Restore | null {
    const entry = this.undone.pop();
    if (!entry) return null;
    this.done.push(entry);
    return { tab: entry.tab, cells: entry.changes.map((c) => ({ cell: c.cell, value: c.after })) };
  }

  clear(): void {
    this.done = [];
    this.undone = [];
  }
}
