"use client";

/**
 * Sheet workspace (L-01, wireframes l01-138 … 140), `/o/:org/accounting/sheets/:id`: the title row
 * with the save state in words, a toolbar (undo / redo, number format), the formula bar, the
 * @numo9/ui SheetGrid of the active tab, the tabs and the status bar (Sum · Average · Count of the
 * selected numbers).
 *
 * - Every tab of the workbook is loaded (formulas may name other tabs) into a SheetDocument; the
 *   browser engine computes while you type, the server's values come back with each save.
 * - Edits are autosaved per tab (Autosave: debounced cell patches on an optimistic version);
 *   cells someone else saved first are outlined with "Keep mine" / "Use theirs".
 * - Ctrl+Z / Ctrl+Y undo and redo the last 100 edits (values and formulas); Ctrl+C / X / V copy,
 *   cut and paste — from Excel and Google Sheets too (TSV / HTML), 10,000 cells in one step.
 */
import {
  Button,
  Dialog,
  ErrorState,
  SheetGrid,
  cellAddress,
  cellSelection,
  selectionRange,
  type AppLocale,
  type CellRange,
  type FeatureDecision,
  type SheetCellView,
  type SheetEdit,
  type SheetSelection,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type KeyboardEvent,
} from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage, type FormatMessage } from "@/i18n";

import {
  refusalMessage,
  sheetsApi,
  type PatchConflict,
  type TabData,
  type TabSummary,
  type Workbook,
} from "./api";
import { Autosave, type SaveState } from "./autosave";
import { copyRange, planPaste } from "./clipboard";
import { SheetDocument } from "./document";
import {
  MAX_COLS,
  MAX_ROWS,
  address,
  isFormulaCell,
  type CellFormat,
  type CellObject,
  type StoredCell,
} from "./engine/cells";
import { ErrorValue, type JsonValue, type Scalar } from "./engine/values";
import { FormulaBar, type CommitMove } from "./FormulaBar";
import { drillHref, drillTarget, isLedgerCell } from "./ledger";
import { LedgerDialog } from "./LedgerDialog";
import { lm } from "./ledgerMessages";
import { tm } from "./templateMessages";
import { xm } from "./xlsxMessages";
import { SignOffChips, VersionPanel } from "./VersionPanel";
import { SheetTabs } from "./SheetTabs";
import { parsed } from "./engine/workbook";
import { ParseError, references } from "./engine/parser";
import { displayValue, editText, formatNumberAs, parseInput } from "./format";
import { sm } from "./messages";
import { KEYS_MESSAGES, SHORTCUTS } from "./shortcuts";

/** How often an open sheet with ledger values asks whether the ledger changed (and on focus). */
export const LEDGER_POLL_MS = 30_000;

/** Rows and columns a sheet shows: its data plus room to grow, within the limits. */
const MIN_ROWS = 200;
const MIN_COLS = 50;

export const FORMAT_MESSAGES: Record<CellFormat, (typeof sm)[keyof typeof sm]> = {
  general: sm.formatGeneral,
  number: sm.formatNumber,
  currency: sm.formatCurrency,
  percent: sm.formatPercent,
  date: sm.formatDate,
  text: sm.formatText,
};

const ERROR_KEYS: Record<string, string> = {
  "#REF!": "ref",
  "#DIV/0!": "div0",
  "#NAME?": "name",
  "#N/A": "na",
  "#NUM!": "num",
  "#VALUE!": "value",
  "#ERROR!": "error",
};

const asObject = (cell: StoredCell | undefined): CellObject | undefined =>
  cell === undefined ? undefined : typeof cell === "object" ? cell : { v: cell };

/** A stored cell from its parts, as small as possible (a bare literal when it can be). */
export function storedCell(parts: CellObject): StoredCell | undefined {
  const clean: CellObject = {};
  if (parts.f) clean.f = parts.f;
  if (parts.v !== undefined && !parts.f) clean.v = parts.v;
  if (parts.z && parts.z !== "general") clean.z = parts.z;
  if (parts.c) clean.c = parts.c;
  const keys = Object.keys(clean);
  if (!keys.length) return undefined;
  if (keys.length === 1 && clean.v !== undefined && typeof clean.v !== "object") return clean.v;
  return clean;
}

/** The reason of an error value, for its cell's description. */
export function errorReason(fm: FormatMessage, value: Scalar | JsonValue | undefined): string {
  const code =
    value instanceof ErrorValue
      ? value.code
      : value && typeof value === "object" && "error" in value
        ? value.error
        : null;
  if (code === "#NOACCESS") return fm(lm.noAccess);
  if (value instanceof ErrorValue) {
    if (value.code === "#CIRC") return fm(sm.circular, { path: (value.path ?? []).join(" → ") });
    return fm(sm.errorReason, { code: ERROR_KEYS[value.code] ?? "other" });
  }
  if (value && typeof value === "object" && "error" in value) {
    if (value.error === "#CIRC") return fm(sm.circular, { path: (value.path ?? []).join(" → ") });
    return fm(sm.errorReason, { code: ERROR_KEYS[value.error] ?? "other" });
  }
  return "";
}

function useGridHeight(): number {
  const [height, setHeight] = useState(560);
  useEffect(() => {
    const measure = () => setHeight(Math.max(320, window.innerHeight - 330));
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);
  return height;
}

/** The save states of every tab as one line for the title row. */
function summarise(states: SaveState[]): SaveState {
  const pick = (status: SaveState["status"]) => states.find((s) => s.status === status);
  const conflicts = states.reduce((n, s) => n + s.conflicts, 0);
  const unsaved = states.reduce((n, s) => n + s.unsaved, 0);
  const savedAt = Math.max(0, ...states.map((s) => s.savedAt ?? 0)) || undefined;
  for (const status of ["error", "conflict", "offline", "saving", "pending"] as const) {
    const found = pick(status);
    if (found) return { ...found, status, conflicts, unsaved, savedAt };
  }
  return { status: savedAt ? "saved" : "idle", conflicts, unsaved, savedAt };
}

function SaveIndicator({ state, readOnly }: { state: SaveState; readOnly: boolean }) {
  const fm = useFormatMessage();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);
  let text: string;
  let tone = "text-fg-muted";
  if (readOnly) text = fm(sm.readOnly);
  else if (state.status === "saving") text = fm(sm.saving);
  else if (state.status === "pending") text = fm(sm.pending);
  else if (state.status === "offline") {
    text = fm(sm.offline, { count: state.unsaved });
    tone = "text-fg-warning";
  } else if (state.status === "conflict") {
    text = fm(sm.conflicts, { count: state.conflicts });
    tone = "text-fg-warning";
  } else if (state.status === "error") {
    text = fm(sm.saveRefused, { reason: state.message ?? "" });
    tone = "text-fg-danger";
  } else if (state.savedAt) {
    const seconds = Math.max(0, Math.round((Math.max(now, state.savedAt) - state.savedAt) / 1000));
    text =
      seconds < 60
        ? fm(sm.savedAgo, { seconds })
        : fm(sm.savedMinutes, { minutes: Math.floor(seconds / 60) });
    tone = "text-fg-success";
  } else text = fm(sm.allSaved);
  return (
    <p className={`text-sm font-semibold ${tone}`} data-save-state={state.status}>
      {text}
    </p>
  );
}

export function SheetWorkspace({ org, id }: { org: string; id: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const height = useGridHeight();
  const docRef = useRef<SheetDocument | null>(null);
  docRef.current ??= new SheetDocument();
  const doc = docRef.current;
  const revision = useSyncExternalStore(
    useCallback((callback: () => void) => doc.subscribe(callback), [doc]),
    () => doc.revision,
    () => doc.revision,
  );

  const [workbook, setWorkbook] = useState<Workbook | null>(null);
  const [tabs, setTabs] = useState<TabSummary[]>([]);
  const [active, setActive] = useState("");
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [selections, setSelections] = useState<Record<string, SheetSelection>>({});
  const [edit, setEdit] = useState<SheetEdit | null>(null);
  const [conflicts, setConflicts] = useState<Record<string, Record<string, PatchConflict>>>({});
  const [saveStates, setSaveStates] = useState<Record<string, SaveState>>({});
  const [announcement, setAnnouncement] = useState("");
  const [commenting, setCommenting] = useState<{ cell: string; text: string } | null>(null);
  const [tabError, setTabError] = useState("");
  const [showKeys, setShowKeys] = useState(false);
  const [inserting, setInserting] = useState(false);
  const [ledgerVersion, setLedgerVersion] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [showVersions, setShowVersions] = useState(false);
  const [signoffsCleared, setSignoffsCleared] = useState(false);
  const savers = useRef(new Map<string, Autosave>());
  const readOnly = Boolean(workbook?.read_only);

  // ---- load the workbook and every tab -------------------------------------------------------
  const track = useCallback(
    (data: TabData) => {
      savers.current.get(data.id)?.dispose();
      savers.current.set(
        data.id,
        new Autosave({
          version: data.version,
          send: (base, changes) => sheetsApi.patch(org, id, data.id, base, changes),
          onState: (state) => setSaveStates((all) => ({ ...all, [data.id]: state })),
          onAnswer: (answer) => {
            if (answer.signoffs_cleared) {
              setSignoffsCleared(true);
              setWorkbook((book) =>
                book ? { ...book, signoffs: { prepared: null, reviewed: null } } : book,
              );
            }
            doc.merge(data.id, answer.remote);
            const stale: Record<string, StoredCell> = {};
            for (const [where, value] of Object.entries(answer.values)) {
              const cell = doc.cell(data.id, where);
              if (isFormulaCell(cell) && JSON.stringify(cell.v) !== JSON.stringify(value)) {
                stale[where] = { ...cell, v: value };
              }
            }
            if (Object.keys(stale).length) doc.merge(data.id, stale);
            if (answer.conflicts.length) {
              setConflicts((all) => {
                const mine = { ...(all[data.id] ?? {}) };
                for (const conflict of answer.conflicts) mine[conflict.cell] = conflict;
                return { ...all, [data.id]: mine };
              });
            }
          },
        }),
      );
    },
    [org, id, doc],
  );

  /** (Re)load the workbook and every tab; false when it failed. */
  const loadAll = useCallback(async (): Promise<boolean | "gated"> => {
    const book = await sheetsApi.get(org, id);
    const decision = book.status === 402 ? decisionFromError(book.body) : null;
    if (decision) {
      setGated(decision);
      return "gated";
    }
    if (book.status !== 200 || !Array.isArray(book.body?.tabs)) return false;
    const loaded = await Promise.all(book.body.tabs.map((t) => sheetsApi.tab(org, id, t.id)));
    if (loaded.some((r) => r.status !== 200)) return false;
    for (const known of doc.tabList()) {
      if (!book.body.tabs.some((t) => t.id === known.id)) doc.removeTab(known.id);
    }
    for (const result of loaded) {
      const data = result.body;
      if (doc.tab(data.id)) {
        doc.renameTab(data.id, data.name);
        doc.load(data.id, data.cells);
      } else doc.addTab({ id: data.id, name: data.name, cells: data.cells });
      track(data);
    }
    doc.setOrder(book.body.tabs.map((t) => t.id));
    setLedgerVersion(loaded.find((r) => r.body.ledger_version)?.body.ledger_version ?? null);
    setStale(false);
    setWorkbook(book.body);
    setTabs(book.body.tabs);
    setActive((current) =>
      book.body.tabs.some((t) => t.id === current) ? current : book.body.tabs[0]?.id || "",
    );
    return true;
  }, [org, id, doc, track]);

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    void loadAll().then((ok) => {
      if (!cancelled && ok !== "gated") setStatus(ok ? "ready" : "error");
    });
    return () => {
      cancelled = true;
    };
  }, [loadAll, attempt]);

  // Local edits (typing, paste, undo / redo) go to the tab's autosave.
  useEffect(
    () =>
      doc.subscribe(({ tab, cells, local }) => {
        if (!local) return;
        const saver = savers.current.get(tab);
        for (const where of cells) saver?.queue(where, doc.cell(tab, where) ?? null);
        setConflicts((all) => {
          const mine = all[tab];
          if (!mine || !cells.some((c) => c in mine)) return all;
          const rest = { ...mine };
          for (const where of cells) delete rest[where];
          return { ...all, [tab]: rest };
        });
      }),
    [doc],
  );
  useEffect(() => {
    const flush = () => {
      for (const saver of savers.current.values()) void saver.flush();
    };
    window.addEventListener("beforeunload", flush);
    return () => {
      window.removeEventListener("beforeunload", flush);
      flush();
    };
  }, []);

  // ---- ledger values: stale indicator and Refresh all (L-02-T09) ---------------------------------
  const ledgerCells = useMemo(() => {
    let count = 0;
    for (const sheet of doc.tabList()) {
      for (const cell of Object.values(sheet.cells)) if (isLedgerCell(cell)) count += 1;
    }
    return count;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc, revision]);
  useEffect(() => {
    if (!ledgerCells || !ledgerVersion || stale) return;
    let cancelled = false;
    const check = () =>
      void sheetsApi.ledgerStatus(org, id, ledgerVersion).then((result) => {
        if (!cancelled && result.status === 200 && result.body.stale) setStale(true);
      });
    const timer = setInterval(check, LEDGER_POLL_MS);
    window.addEventListener("focus", check);
    return () => {
      cancelled = true;
      clearInterval(timer);
      window.removeEventListener("focus", check);
    };
  }, [org, id, ledgerCells, ledgerVersion, stale]);

  const refreshAll = async () => {
    setRefreshing(true);
    for (const saver of savers.current.values()) await saver.flush();
    const result = await sheetsApi.refresh(org, id);
    setRefreshing(false);
    if (result.status !== 200) {
      setTabError(fm(lm.refreshFailed));
      return;
    }
    for (const fresh of result.body.tabs) {
      const changed: Record<string, StoredCell> = {};
      for (const [where, value] of Object.entries(fresh.values)) {
        const cell = doc.cell(fresh.id, where);
        if (isFormulaCell(cell) && JSON.stringify(cell.v) !== JSON.stringify(value)) {
          changed[where] = { ...cell, v: value };
        }
      }
      if (Object.keys(changed).length) doc.merge(fresh.id, changed);
    }
    setLedgerVersion(result.body.ledger_version);
    setStale(false);
    setTabError("");
    setAnnouncement(fm(lm.refreshed));
  };

  // ---- the active tab ---------------------------------------------------------------------------
  const tab = tabs.find((t) => t.id === active);
  const selection = selections[active] ?? cellSelection(0, 0);
  const setSelection = useCallback(
    (next: SheetSelection) => setSelections((all) => ({ ...all, [active]: next })),
    [active],
  );
  const range = selectionRange(selection);
  const tabConflicts = conflicts[active] ?? {};
  const widths = tab?.col_widths;
  const colWidth = useCallback(
    (col: number) => widths?.[cellAddress(0, col).replace(/\d+$/, "")] ?? (col === 0 ? 180 : 110),
    [widths],
  );

  const extent = useMemo(() => {
    let rows = 0;
    let cols = 0;
    for (const where of Object.keys(doc.tab(active)?.cells ?? {})) {
      const match = /^([A-Z]+)(\d+)$/.exec(where);
      if (!match) continue;
      let col = 0;
      for (const letter of match[1]!) col = col * 26 + letter.charCodeAt(0) - 64;
      rows = Math.max(rows, Number(match[2]));
      cols = Math.max(cols, col);
    }
    return {
      rows: Math.min(MAX_ROWS, Math.max(MIN_ROWS, rows + 50)),
      cols: Math.min(MAX_COLS, Math.max(MIN_COLS, cols + 10)),
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc, active, revision]);

  const valueOf = useCallback(
    (where: string): Scalar | JsonValue | undefined => {
      const cell = doc.cell(active, where);
      if (cell === undefined) return undefined;
      if (isFormulaCell(cell)) return doc.value(active, where);
      return typeof cell === "object" ? cell.v : cell;
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [doc, active, revision],
  );

  const getCell = useCallback(
    (row: number, col: number): SheetCellView | null => {
      const where = address(row + 1, col + 1);
      const cell = doc.cell(active, where);
      const conflict = tabConflicts[where];
      if (cell === undefined && !conflict) return null;
      const object = asObject(cell);
      const value = valueOf(where);
      const shown = displayValue(value, object?.z, locale);
      const linked = isLedgerCell(cell);
      const notes = [
        linked ? fm(lm.linked) : "",
        linked && stale ? fm(lm.staleCell) : "",
        errorReason(fm, value),
        object?.c?.text ?? "",
      ];
      if (conflict) {
        notes.push(fm(sm.conflictCell, { name: conflict.by || fm(sm.conflictSomeone) }));
      }
      return {
        text: shown.text,
        align: shown.align,
        tone: shown.tone,
        commented: Boolean(object?.c),
        conflict: Boolean(conflict),
        linked,
        stale: linked && stale,
        description: notes.filter(Boolean).join(". ") || undefined,
      };
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [doc, active, revision, tabConflicts, locale, fm, valueOf, stale],
  );

  const getEditText = useCallback(
    (row: number, col: number) => editText(doc.cell(active, address(row + 1, col + 1)), locale),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [doc, active, revision, locale],
  );

  // ---- editing ----------------------------------------------------------------------------------
  const commitText = (row: number, col: number, text: string) => {
    if (readOnly) return;
    const where = address(row + 1, col + 1);
    const object = asObject(doc.cell(active, where));
    const parsed = parseInput(text, locale, object?.z);
    let next: StoredCell | undefined;
    if (parsed.kind === "empty") next = storedCell({ z: object?.z, c: object?.c });
    else if (parsed.kind === "formula")
      next = storedCell({ f: parsed.formula, z: object?.z, c: object?.c });
    else next = storedCell({ v: parsed.value, z: parsed.format ?? object?.z, c: object?.c });
    doc.edit(active, [{ cell: where, value: next }]);
  };

  const clearRange = (target: CellRange) => {
    if (readOnly) return;
    const cells: { cell: string; value: StoredCell | undefined }[] = [];
    for (let r = target.top; r <= target.bottom; r += 1) {
      for (let c = target.left; c <= target.right; c += 1) {
        const where = address(r + 1, c + 1);
        const object = asObject(doc.cell(active, where));
        if (object) cells.push({ cell: where, value: storedCell({ z: object.z, c: object.c }) });
      }
    }
    doc.edit(active, cells);
  };

  const applyFormat = (format: CellFormat) => {
    if (readOnly) return;
    const cells: { cell: string; value: StoredCell | undefined }[] = [];
    for (let r = range.top; r <= range.bottom; r += 1) {
      for (let c = range.left; c <= range.right; c += 1) {
        const where = address(r + 1, c + 1);
        const object = asObject(doc.cell(active, where)) ?? {};
        cells.push({ cell: where, value: storedCell({ ...object, z: format }) });
      }
    }
    doc.edit(active, cells);
  };

  const undoRedo = (which: "undo" | "redo") => {
    if (readOnly) return;
    const restored = which === "undo" ? doc.undo() : doc.redo();
    if (!restored) return;
    if (restored.tab !== active) setActive(restored.tab);
    const first = restored.cells[0];
    const match = first ? /^([A-Z]+)(\d+)$/.exec(first.cell) : null;
    if (match) {
      let col = 0;
      for (const letter of match[1]!) col = col * 26 + letter.charCodeAt(0) - 64;
      setSelections((all) => ({
        ...all,
        [restored.tab]: cellSelection(Number(match[2]) - 1, col - 1),
      }));
    }
  };

  const commitFromBar = (move: CommitMove) => {
    if (!edit) return;
    commitText(edit.row, edit.col, edit.text);
    setEdit(null);
    const steps: Record<string, [number, number]> = {
      down: [1, 0],
      up: [-1, 0],
      right: [0, 1],
      left: [0, -1],
    };
    const [dr, dc] = move ? steps[move]! : [0, 0];
    setSelection(
      cellSelection(
        Math.min(extent.rows - 1, Math.max(0, edit.row + dr)),
        Math.min(extent.cols - 1, Math.max(0, edit.col + dc)),
      ),
    );
    document.querySelector<HTMLElement>("[data-sheet-scroller]")?.focus();
  };

  const onKeyCommand = (event: KeyboardEvent<HTMLElement>) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "/") {
      event.preventDefault();
      setShowKeys(true);
      return true;
    }
    if (event.key === "F2" && event.shiftKey) {
      event.preventDefault();
      openComment();
      return true;
    }
    if ((event.ctrlKey || event.metaKey) && (event.key === "PageDown" || event.key === "PageUp")) {
      event.preventDefault();
      const index = tabs.findIndex((t) => t.id === active);
      const next = tabs[index + (event.key === "PageDown" ? 1 : -1)];
      if (next) setActive(next.id);
      return true;
    }
    return false;
  };

  // ---- tabs, freeze panes, comments (L-01-T12) ---------------------------------------------------
  const tabFailed = (body: unknown) =>
    setTabError(fm(sm.tabFailed, { reason: refusalMessage(body) ?? "" }));

  const addTab = async () => {
    let number = tabs.length + 1;
    const taken = new Set(tabs.map((t) => t.name.toLowerCase()));
    while (taken.has(fm(sm.newTabName, { number }).toLowerCase())) number += 1;
    const result = await sheetsApi.addTab(org, id, fm(sm.newTabName, { number }));
    if (result.status !== 201) return tabFailed(result.body);
    setTabError("");
    const created = result.body;
    doc.addTab({ id: created.id, name: created.name, cells: {} });
    track({ ...created, version: 0, cells: {}, values: {} });
    const next = [...tabs, created];
    doc.setOrder(next.map((t) => t.id));
    setTabs(next);
    setActive(created.id);
  };

  const renameTab = async (tabId: string, name: string): Promise<string | null> => {
    const current = tabs.find((t) => t.id === tabId);
    if (!current || name.trim() === current.name) return null;
    for (const saver of savers.current.values()) await saver.flush();
    const result = await sheetsApi.updateTab(org, id, tabId, { name: name.trim() });
    if (result.status !== 200) return refusalMessage(result.body) ?? fm(sm.loadFailed);
    setTabError("");
    await loadAll(); // formulas naming the tab were rewritten on the server
    return null;
  };

  const moveTab = async (tabId: string, by: -1 | 1) => {
    const index = tabs.findIndex((t) => t.id === tabId);
    const result = await sheetsApi.updateTab(org, id, tabId, { position: index + by });
    if (result.status !== 200) return tabFailed(result.body);
    const next = [...tabs];
    const [moved] = next.splice(index, 1);
    next.splice(index + by, 0, moved!);
    doc.setOrder(next.map((t) => t.id));
    setTabs(next.map((t, position) => ({ ...t, position })));
  };

  const deleteTab = async (tabId: string) => {
    await savers.current.get(tabId)?.flush();
    const result = await sheetsApi.removeTab(org, id, tabId);
    if (result.status !== 204) return tabFailed(result.body);
    savers.current.get(tabId)?.dispose();
    savers.current.delete(tabId);
    doc.removeTab(tabId);
    const next = tabs.filter((t) => t.id !== tabId);
    setTabs(next);
    if (active === tabId) setActive(next[0]?.id ?? "");
  };

  /** Formulas on other tabs that name `tabId` (for the delete dialog). */
  const referencesTo = (tabId: string): string[] => {
    const target = tabs.find((t) => t.id === tabId)?.name.toLowerCase();
    const found: string[] = [];
    for (const other of doc.tabList()) {
      if (other.id === tabId) continue;
      for (const [where, cell] of Object.entries(other.cells)) {
        if (!isFormulaCell(cell)) continue;
        const node = parsed(cell.f);
        if (node instanceof ParseError) continue;
        if (references(node).some((ref) => ref.sheet?.toLowerCase() === target)) {
          found.push(`${other.name}!${where}`);
        }
      }
    }
    return found;
  };

  const freeze = async (choice: string) => {
    if (!tab || !choice) return;
    const rows = { none: 0, row: 1, rows: selection.anchor.row }[choice];
    const cols = { none: 0, col: 1, cols: selection.anchor.col }[choice];
    const change = {
      ...(rows !== undefined ? { frozen_rows: rows } : {}),
      ...(cols !== undefined ? { frozen_cols: cols } : {}),
      ...(choice === "none" ? { frozen_rows: 0, frozen_cols: 0 } : {}),
    };
    const result = await sheetsApi.updateTab(org, id, tab.id, change);
    if (result.status !== 200) return tabFailed(result.body);
    setTabs((all) => all.map((t) => (t.id === tab.id ? { ...t, ...result.body } : t)));
  };

  const openComment = () => {
    if (readOnly) return;
    const where = address(selection.anchor.row + 1, selection.anchor.col + 1);
    setCommenting({ cell: where, text: asObject(doc.cell(active, where))?.c?.text ?? "" });
  };
  const saveComment = (text: string | null) => {
    if (!commenting) return;
    const object = asObject(doc.cell(active, commenting.cell)) ?? {};
    const comment = text?.trim() ? { ...object.c, text: text.trim() } : undefined;
    doc.edit(active, [{ cell: commenting.cell, value: storedCell({ ...object, c: comment }) }]);
    setCommenting(null);
    document.querySelector<HTMLElement>("[data-sheet-scroller]")?.focus();
  };

  // ---- conflicts --------------------------------------------------------------------------------
  const activeWhere = address(selection.anchor.row + 1, selection.anchor.col + 1);
  const activeConflict = tabConflicts[activeWhere];

  // ---- Insert ledger value (L-02-T07) -------------------------------------------------------------
  const insertLedger = (formula: string) => {
    setInserting(false);
    if (readOnly) return;
    const object = asObject(doc.cell(active, activeWhere));
    doc.edit(active, [
      {
        cell: activeWhere,
        value: storedCell({ f: formula, z: object?.z ?? "currency", c: object?.c }),
      },
    ]);
    setAnnouncement(fm(sm.announceFormula, { cell: activeWhere, value: "", formula }));
    document.querySelector<HTMLElement>("[data-sheet-scroller]")?.focus();
  };

  const resolve = (keep: "mine" | "theirs") => {
    const saver = savers.current.get(active);
    if (!activeConflict || !saver) return;
    if (keep === "mine") saver.queue(activeWhere, doc.cell(active, activeWhere) ?? null, true);
    else {
      saver.dropConflict(activeWhere);
      doc.merge(active, { [activeWhere]: activeConflict.theirs });
    }
    setConflicts((all) => {
      const rest = { ...(all[active] ?? {}) };
      delete rest[activeWhere];
      return { ...all, [active]: rest };
    });
  };
  const show = (cell: StoredCell | null | undefined) => {
    const object = asObject(cell ?? undefined);
    if (object?.f) return object.f;
    return displayValue(object?.v, object?.z, locale).text;
  };

  // ---- screen-reader announcement of the active cell (L-01-T15) ---------------------------------
  // The focused grid points at the active cell (aria-activedescendant), which reads its value and
  // description; this polite announcement adds the address and the formula ("B3, 1,234.50,
  // formula =SUM(B1:B2)"), or the range and its size while extending a selection.
  const [cellAnnouncement, setCellAnnouncement] = useState("");
  const anchorRow = selection.anchor.row;
  const anchorCol = selection.anchor.col;
  const headRow = selection.head.row;
  const headCol = selection.head.col;
  useEffect(() => {
    if (status !== "ready") return;
    const timer = setTimeout(() => {
      const where = address(anchorRow + 1, anchorCol + 1);
      if (anchorRow !== headRow || anchorCol !== headCol) {
        const top = Math.min(anchorRow, headRow);
        const left = Math.min(anchorCol, headCol);
        const bottom = Math.max(anchorRow, headRow);
        const right = Math.max(anchorCol, headCol);
        setCellAnnouncement(
          fm(sm.announceRange, {
            range: `${cellAddress(top, left)}:${cellAddress(bottom, right)}`,
            count: (bottom - top + 1) * (right - left + 1),
          }),
        );
        return;
      }
      const cell = doc.cell(active, where);
      if (cell === undefined) return setCellAnnouncement(fm(sm.announceEmpty, { cell: where }));
      const object = asObject(cell);
      const value = displayValue(valueOf(where), object?.z, locale).text;
      const notes = [errorReason(fm, valueOf(where)), object?.c?.text ?? ""].filter(Boolean);
      const base = object?.f
        ? fm(sm.announceFormula, { cell: where, value, formula: object.f })
        : fm(sm.announceCell, { cell: where, value });
      setCellAnnouncement([base, ...notes].join(". "));
    }, 120);
    return () => clearTimeout(timer);
  }, [status, active, anchorRow, anchorCol, headRow, headCol, doc, valueOf, locale, fm]);

  // ---- status bar -------------------------------------------------------------------------------
  const stats = useMemo(() => {
    let sum = 0;
    let numbers = 0;
    let filled = 0;
    const size = (range.bottom - range.top + 1) * (range.right - range.left + 1);
    if (size > 50_000) return null;
    for (let r = range.top; r <= range.bottom; r += 1) {
      for (let c = range.left; c <= range.right; c += 1) {
        const value = valueOf(address(r + 1, c + 1));
        if (value === undefined) continue;
        filled += 1;
        if (typeof value === "number") {
          sum += value;
          numbers += 1;
        }
      }
    }
    return { sum, numbers, filled };
  }, [range.top, range.left, range.bottom, range.right, valueOf]);

  if (gated) return <GatedPanel decision={gated} />;
  if (status === "error") {
    return (
      <ErrorState
        title={fm(sm.loadFailed)}
        retryLabel={fm(sm.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );
  }
  if (status === "loading" || !workbook || !tab) return null;

  const rangeText =
    range.top === range.bottom && range.left === range.right
      ? cellAddress(range.top, range.left)
      : `${cellAddress(range.top, range.left)}:${cellAddress(range.bottom, range.right)}`;
  const activeFormat = asObject(doc.cell(active, activeWhere))?.z ?? "general";
  const drill = drillTarget(doc.cell(active, activeWhere));
  const save = summarise(Object.values(saveStates));
  const number = (value: number) => formatNumberAs(value, "number", locale);

  return (
    <section className="flex flex-col gap-3" aria-labelledby="sheet-title" data-sheet={workbook.id}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h1 id="sheet-title" className="text-2xl font-semibold tracking-tight text-fg">
            {workbook.name}
          </h1>
          {workbook.tags.map((tag) => (
            <span key={tag} className="rounded-full border border-border px-2 text-xs">
              {tag}
            </span>
          ))}
          <SaveIndicator state={save} readOnly={readOnly} />
          <SignOffChips
            org={org}
            workbook={workbook}
            onChange={(next) => {
              setSignoffsCleared(false);
              setWorkbook((book) => (book ? { ...book, signoffs: next.signoffs } : book));
            }}
          />
        </div>
        <Link className="text-sm text-fg-link underline" href={`/o/${org}/accounting/sheets`}>
          {fm(sm.backToList)}
        </Link>
      </div>

      <div
        role="toolbar"
        aria-label={fm(sm.toolbar)}
        className="flex flex-wrap items-center gap-2 rounded-sm border border-border bg-surface-subtle p-2"
      >
        <Button
          variant="secondary"
          onClick={() => undoRedo("undo")}
          disabled={readOnly || !doc.history.canUndo}
        >
          {fm(sm.undo)}
        </Button>
        <Button
          variant="secondary"
          onClick={() => undoRedo("redo")}
          disabled={readOnly || !doc.history.canRedo}
        >
          {fm(sm.redo)}
        </Button>
        <label className="flex items-center gap-2 text-sm font-medium">
          {fm(sm.format)}
          <select
            className="min-h-9 rounded-sm border border-border bg-surface px-2"
            value={activeFormat}
            disabled={readOnly}
            onChange={(event) => applyFormat(event.target.value as CellFormat)}
          >
            {(Object.keys(FORMAT_MESSAGES) as CellFormat[]).map((format) => (
              <option key={format} value={format}>
                {fm(FORMAT_MESSAGES[format])}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm font-medium">
          {fm(sm.freeze)}
          <select
            className="min-h-9 rounded-sm border border-border bg-surface px-2"
            value=""
            disabled={readOnly}
            onChange={(event) => void freeze(event.target.value)}
          >
            <option value="">{fm(sm.freezeChoose)}</option>
            <option value="none">{fm(sm.freezeNone)}</option>
            <option value="row">{fm(sm.freezeRow)}</option>
            {selection.anchor.row > 0 ? (
              <option value="rows">{fm(sm.freezeRows, { row: selection.anchor.row })}</option>
            ) : null}
            <option value="col">{fm(sm.freezeCol)}</option>
            {selection.anchor.col > 0 ? (
              <option value="cols">
                {fm(sm.freezeCols, {
                  col: cellAddress(0, selection.anchor.col - 1).replace(/\d+$/, ""),
                })}
              </option>
            ) : null}
          </select>
        </label>
        {tab.frozen_rows || tab.frozen_cols ? (
          <span className="text-sm text-fg-muted" data-frozen="">
            {fm(sm.frozenState, {
              rows: tab.frozen_rows,
              cols: tab.frozen_cols,
              both: tab.frozen_rows && tab.frozen_cols ? "yes" : "no",
            })}
          </span>
        ) : null}
        <Button variant="secondary" onClick={openComment} disabled={readOnly}>
          {fm(sm.comment)}
        </Button>
        <Button
          variant="secondary"
          onClick={() => setInserting(true)}
          disabled={readOnly}
          data-insert-ledger=""
        >
          {fm(lm.insert)}
        </Button>
        {ledgerCells ? (
          <Button
            variant="secondary"
            onClick={() => void refreshAll()}
            disabled={refreshing}
            data-refresh-ledger=""
          >
            {fm(refreshing ? lm.refreshing : lm.refresh)}
          </Button>
        ) : null}
        {drill ? (
          <Link
            className="text-sm font-semibold text-fg-link underline"
            href={drillHref(org, drill)}
            aria-label={fm(lm.drillAbout, { cell: activeWhere, account: drill.account })}
            data-ledger-drill=""
          >
            {fm(lm.drill)}
          </Link>
        ) : null}
        <a
          className="text-sm font-semibold text-fg-link underline"
          href={sheetsApi.exportUrl(org, id)}
          download
          data-xlsx-export=""
        >
          {fm(xm.export)}
        </a>
        <Button
          variant="secondary"
          aria-pressed={showVersions}
          onClick={() => setShowVersions((open) => !open)}
        >
          {fm(tm.versionsButton)}
        </Button>
        <Button variant="secondary" onClick={() => setShowKeys(true)}>
          {fm(KEYS_MESSAGES.title)}
        </Button>
      </div>
      {signoffsCleared ? (
        <p role="status" className="text-sm font-semibold text-fg-warning" data-signoffs-cleared="">
          {fm(tm.cleared)}
        </p>
      ) : null}
      {workbook.lock ? (
        <div
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-sm border border-border-strong bg-surface-subtle p-3 text-sm"
          data-period-lock=""
        >
          <div className="flex flex-col gap-1">
            <strong>{fm(tm.locked)}</strong>
            <span>{workbook.lock.message}</span>
            <span>{fm(tm.lockedHint)}</span>
          </div>
          <Link
            className="font-semibold text-fg-link underline"
            href={`/o/${org}/settings/lock-dates`}
          >
            {fm(tm.openLockDates)}
          </Link>
        </div>
      ) : null}
      {stale ? (
        <div
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-sm border border-border bg-surface-warning-subtle p-2 text-sm"
          data-ledger-stale=""
        >
          <span>{fm(lm.stale, { count: ledgerCells })}</span>
          <Button onClick={() => void refreshAll()} disabled={refreshing}>
            {fm(refreshing ? lm.refreshing : lm.refresh)}
          </Button>
        </div>
      ) : null}
      {tabError ? (
        <p role="alert" className="text-sm text-fg-danger">
          {tabError}
        </p>
      ) : null}

      <FormulaBar
        address={rangeText}
        value={edit ? edit.text : editText(doc.cell(active, activeWhere), locale)}
        editing={Boolean(edit)}
        readOnly={readOnly}
        onStart={() => {
          if (!edit) {
            setEdit({
              row: selection.anchor.row,
              col: selection.anchor.col,
              text: editText(doc.cell(active, activeWhere), locale),
              mode: "edit",
              source: "bar",
            });
          } else if (edit.source !== "bar") setEdit({ ...edit, source: "bar" });
        }}
        onChange={(text) =>
          setEdit(
            edit
              ? { ...edit, text, source: "bar" }
              : {
                  row: selection.anchor.row,
                  col: selection.anchor.col,
                  text,
                  mode: "edit",
                  source: "bar",
                },
          )
        }
        onCommit={commitFromBar}
        onCancel={() => {
          setEdit(null);
          document.querySelector<HTMLElement>("[data-sheet-scroller]")?.focus();
        }}
      />

      {activeConflict ? (
        <div
          role="region"
          aria-label={fm(sm.conflictTitle, {
            name: activeConflict.by || fm(sm.conflictSomeone),
            cell: activeWhere,
          })}
          className="flex flex-wrap items-center gap-3 rounded-sm border-2 border-dashed border-border-danger bg-surface-warning-subtle p-3 text-sm"
          data-conflict={activeWhere}
        >
          <strong>
            {fm(sm.conflictTitle, {
              name: activeConflict.by || fm(sm.conflictSomeone),
              cell: activeWhere,
            })}
          </strong>
          <span>{fm(sm.conflictTheirs, { value: show(activeConflict.theirs) })}</span>
          <span>{fm(sm.conflictMine, { value: show(doc.cell(active, activeWhere)) })}</span>
          <Button onClick={() => resolve("mine")}>{fm(sm.keepMine)}</Button>
          <Button variant="secondary" onClick={() => resolve("theirs")}>
            {fm(sm.useTheirs)}
          </Button>
        </div>
      ) : null}

      <div className="flex flex-col gap-3 lg:flex-row">
        <div className="min-w-0 flex-1">
          <SheetGrid
            key={active}
            rowCount={extent.rows}
            colCount={extent.cols}
            getCell={getCell}
            getEditText={getEditText}
            isFilled={(row, col) => doc.cell(active, address(row + 1, col + 1)) !== undefined}
            selection={selection}
            onSelectionChange={(next) => {
              setSelection(next);
              if (edit && (next.anchor.row !== edit.row || next.anchor.col !== edit.col))
                setEdit(null);
            }}
            edit={edit}
            onEditChange={setEdit}
            onCommit={commitText}
            onClear={clearRange}
            onUndo={() => undoRedo("undo")}
            onRedo={() => undoRedo("redo")}
            onCopy={(target, cut) => {
              const payload = copyRange(doc, active, target, locale);
              if (cut) clearRange(target);
              return payload;
            }}
            onPaste={(data, at) => {
              const plan = planPaste(data, at, locale, (where) => doc.cell(active, where));
              doc.edit(active, plan.cells);
              setSelection({
                anchor: at,
                head: {
                  row: Math.min(MAX_ROWS - 1, at.row + Math.max(0, plan.rows - 1)),
                  col: Math.min(MAX_COLS - 1, at.col + Math.max(0, plan.cols - 1)),
                },
              });
              setAnnouncement(
                fm(plan.clipped ? sm.pasteClipped : sm.pasted, { count: plan.cells.length }),
              );
            }}
            onKeyCommand={onKeyCommand}
            frozenRows={tab.frozen_rows}
            frozenCols={tab.frozen_cols}
            colWidth={colWidth}
            height={height}
            readOnly={readOnly}
            labels={{
              grid: tab.name,
              corner: fm(sm.corner),
              editor: (cell) => fm(sm.editCell, { cell }),
            }}
          />
        </div>
        {showVersions ? (
          <VersionPanel org={org} workbook={workbook} onClose={() => setShowVersions(false)} />
        ) : null}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <SheetTabs
          tabs={tabs}
          active={active}
          readOnly={readOnly}
          onSelect={(tabId) => {
            setEdit(null);
            setActive(tabId);
          }}
          onAdd={() => void addTab()}
          onRename={renameTab}
          onMove={(tabId, by) => void moveTab(tabId, by)}
          onDelete={(tabId) => void deleteTab(tabId)}
          references={referencesTo}
        />
        <p
          role="status"
          aria-label={fm(sm.statusBar)}
          className="text-sm font-semibold text-fg-muted tabular-nums"
          data-status-bar=""
        >
          {stats && stats.numbers > 0
            ? [
                fm(sm.sum, { value: number(stats.sum) }),
                fm(sm.average, { value: number(stats.sum / stats.numbers) }),
                fm(sm.count, { value: stats.filled }),
              ].join(" · ")
            : stats && stats.filled > 1
              ? fm(sm.count, { value: stats.filled })
              : null}
        </p>
      </div>
      <Dialog
        open={Boolean(commenting)}
        onOpenChange={(open) => {
          if (!open) setCommenting(null);
        }}
        title={fm(sm.commentTitle, { cell: commenting?.cell ?? "" })}
        closeLabel={fm(sm.close)}
        footer={
          <>
            {commenting && asObject(doc.cell(active, commenting.cell))?.c ? (
              <Button variant="secondary" onClick={() => saveComment(null)}>
                {fm(sm.deleteComment)}
              </Button>
            ) : null}
            <Button onClick={() => saveComment(commenting?.text ?? "")}>{fm(sm.save)}</Button>
          </>
        }
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {fm(sm.commentText)}
          <textarea
            className="min-h-24 rounded-sm border border-border bg-surface p-2"
            maxLength={2000}
            value={commenting?.text ?? ""}
            onChange={(event) =>
              setCommenting((current) =>
                current ? { ...current, text: event.target.value } : current,
              )
            }
          />
        </label>
        {(() => {
          const note = commenting ? asObject(doc.cell(active, commenting.cell))?.c : undefined;
          return note?.by ? (
            <p className="mt-2 text-xs text-fg-muted">
              {fm(sm.commentBy, { name: note.by, when: note.at ?? "" })}
            </p>
          ) : null;
        })()}
      </Dialog>
      <Dialog
        open={showKeys}
        onOpenChange={setShowKeys}
        title={fm(KEYS_MESSAGES.title)}
        closeLabel={fm(sm.close)}
        size="lg"
      >
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border-strong text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(KEYS_MESSAGES.keysColumn)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(KEYS_MESSAGES.actionColumn)}
                </th>
              </tr>
            </thead>
            <tbody>
              {SHORTCUTS.map(([keys, action]) => (
                <tr key={keys.id} className="border-b border-border">
                  <th scope="row" className="py-1 pe-4 text-start font-semibold whitespace-nowrap">
                    {fm(keys)}
                  </th>
                  <td className="py-1">{fm(action)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-fg-muted">{fm(KEYS_MESSAGES.mac)}</p>
      </Dialog>
      {inserting ? (
        <LedgerDialog
          org={org}
          open={inserting}
          cell={activeWhere}
          onClose={() => setInserting(false)}
          onInsert={insertLedger}
        />
      ) : null}
      <p className="sr-only" aria-live="polite">
        {announcement}
      </p>
      <p className="sr-only" aria-live="polite" data-cell-announcement="">
        {cellAnnouncement}
      </p>
    </section>
  );
}
