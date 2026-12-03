/**
 * The open workbook in the browser (L-01-T09 … T12): every tab's cells, the browser engine's
 * values, and the edit history. Pure (no React): the workspace subscribes to it.
 *
 * - `edit(tab, cells)` sets cells (stored form; undefined = blank), records one undo step and tells
 *   listeners which cells changed (the workspace queues them for autosave);
 * - `merge(tab, cells)` applies cells others saved (autosave's `remote`) without an undo step;
 * - `undo()` / `redo()` restore the cells of the last step (value and formula) as a new edit for
 *   autosave;
 * - `values()` — every formula cell's value from the browser engine (recomputed after each change;
 *   server-only functions keep the server's cached value).
 */
import { isFormulaCell, type Cells, type StoredCell } from "./engine/cells";
import { recalculate, type Key, type Sheets } from "./engine/workbook";
import type { Scalar } from "./engine/values";
import { History, type CellEdit, type Restore } from "./history";

export interface DocTab {
  id: string;
  name: string;
  cells: Cells;
}

export type Listener = (change: { tab: string; cells: string[]; local: boolean }) => void;

export class SheetDocument {
  readonly history = new History();
  private readonly tabs = new Map<string, DocTab>();
  private order: string[] = [];
  private computed: Map<Key, Scalar> | null = null;
  private listeners = new Set<Listener>();
  /** Bumped on every change (React's useSyncExternalStore snapshot). */
  revision = 0;

  constructor(tabs: DocTab[] = []) {
    for (const tab of tabs) this.addTab(tab);
  }

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  addTab(tab: DocTab): void {
    this.tabs.set(tab.id, { ...tab, cells: { ...tab.cells } });
    if (!this.order.includes(tab.id)) this.order.push(tab.id);
    this.changed(tab.id, [], false);
  }

  /** Replace a tab's cells (load / reload) without an undo step. */
  load(tabId: string, cells: Cells): void {
    const tab = this.tabs.get(tabId);
    if (!tab) return;
    tab.cells = { ...cells };
    this.changed(tabId, Object.keys(cells), false);
  }

  renameTab(tabId: string, name: string): void {
    const tab = this.tabs.get(tabId);
    if (tab) tab.name = name;
    this.changed(tabId, [], false);
  }

  removeTab(tabId: string): void {
    this.tabs.delete(tabId);
    this.order = this.order.filter((id) => id !== tabId);
    this.changed(tabId, [], false);
  }

  setOrder(ids: string[]): void {
    this.order = ids.filter((id) => this.tabs.has(id));
    this.changed(this.order[0] ?? "", [], false);
  }

  tab(tabId: string): DocTab | undefined {
    return this.tabs.get(tabId);
  }

  tabList(): DocTab[] {
    return this.order.map((id) => this.tabs.get(id)!).filter(Boolean);
  }

  cell(tabId: string, where: string): StoredCell | undefined {
    return this.tabs.get(tabId)?.cells[where];
  }

  /** Set cells as one user edit (one undo step). Returns the cells that changed. */
  edit(tabId: string, cells: { cell: string; value: StoredCell | undefined }[]): CellEdit[] {
    const edits = this.apply(tabId, cells);
    this.history.record({ tab: tabId, changes: edits });
    if (edits.length)
      this.changed(
        tabId,
        edits.map((e) => e.cell),
        true,
      );
    return edits;
  }

  /** Cells others saved (no undo step, not sent back). */
  merge(tabId: string, cells: Record<string, StoredCell | null>): void {
    const edits = this.apply(
      tabId,
      Object.entries(cells).map(([cell, value]) => ({ cell, value: value ?? undefined })),
    );
    if (edits.length)
      this.changed(
        tabId,
        edits.map((e) => e.cell),
        false,
      );
  }

  undo(): Restore | null {
    return this.restore(this.history.undo());
  }

  redo(): Restore | null {
    return this.restore(this.history.redo());
  }

  /** Formula values of the whole workbook (browser engine), keyed `Tab name!A1`. */
  values(): Map<Key, Scalar> {
    if (!this.computed) {
      const sheets: Sheets = {};
      for (const tab of this.tabList()) sheets[tab.name] = tab.cells;
      this.computed = recalculate(sheets);
    }
    return this.computed;
  }

  value(tabId: string, where: string): Scalar | undefined {
    const tab = this.tabs.get(tabId);
    if (!tab) return undefined;
    const cell = tab.cells[where];
    if (!isFormulaCell(cell)) return undefined;
    return this.values().get(`${tab.name}!${where}`);
  }

  private restore(step: Restore | null): Restore | null {
    if (!step) return null;
    const edits = this.apply(step.tab, step.cells);
    if (edits.length)
      this.changed(
        step.tab,
        edits.map((e) => e.cell),
        true,
      );
    return step;
  }

  private apply(
    tabId: string,
    cells: { cell: string; value: StoredCell | undefined }[],
  ): CellEdit[] {
    const tab = this.tabs.get(tabId);
    if (!tab) return [];
    const edits: CellEdit[] = [];
    for (const { cell, value } of cells) {
      const before = tab.cells[cell];
      if (JSON.stringify(before) === JSON.stringify(value)) continue;
      if (value === undefined) delete tab.cells[cell];
      else tab.cells[cell] = value;
      edits.push({ cell, before, after: value });
    }
    return edits;
  }

  private changed(tab: string, cells: string[], local: boolean): void {
    this.computed = null;
    this.revision += 1;
    for (const listener of this.listeners) listener({ tab, cells, local });
  }
}
