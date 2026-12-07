"use client";

/**
 * SheetGrid (L-01-T06, ADR-0013): the spreadsheet grid of Sheets — rows and columns virtualised
 * with TanStack Virtual (only the visible cells are in the DOM: 200 × 50 scrolls at ≥ 55 fps,
 * e2e/sheet-grid.spec.ts), sticky column letters and row numbers, frozen rows / columns, a
 * selection range with an active cell, in-cell editing and Excel's keyboard map.
 *
 * It knows nothing about formulas: `getCell` gives each visible cell's display text and
 * `getEditText` the content to edit; edits are reported with `onCommit`. The edit state can be
 * controlled (`edit` / `onEditChange`) so a formula bar edits the same cell.
 *
 * Keyboard (focus on the grid): arrows move · Shift+arrows extend · Ctrl/⌘+arrows jump to the edge
 * of the data · Tab / Shift+Tab, Enter / Shift+Enter move · Home, Ctrl+Home, End, Ctrl+End ·
 * PageUp / PageDown · F2 edits · typing replaces · Delete / Backspace clear · Ctrl+A selects all ·
 * Ctrl+Z / Ctrl+Y (Ctrl+Shift+Z) undo / redo · Ctrl+C / X / V clipboard. While editing: Enter,
 * Tab (with Shift) commit and move, Esc cancels; arrows commit and move when the edit started by
 * typing, and move the caret after F2 or a double-click.
 *
 * ARIA: `role="grid"` with `aria-rowcount` / `aria-colcount`, `row`s, `columnheader`s,
 * `rowheader`s and `gridcell`s with their indexes, `aria-selected`, and `aria-activedescendant` on
 * the focused grid for the active cell.
 */
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  memo,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type ClipboardEvent as ReactClipboardEvent,
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";

import { cn } from "../primitives/cn";
import {
  cellSelection,
  clamp,
  inRange,
  jump,
  selectionRange,
  step,
  type CellPos,
  type CellRange,
  type Direction,
  type SheetSelection,
} from "./selection";

export interface SheetCellView {
  text: string;
  align?: "start" | "end" | "center";
  tone?: "error" | "muted";
  bold?: boolean;
  /** The cell has a comment (corner marker). */
  commented?: boolean;
  /** Someone else saved this cell first (dashed outline). */
  conflict?: boolean;
  /** The value comes from the ledger (L-02: link marker in the top-left corner). */
  linked?: boolean;
  /** A ledger value computed before the ledger last changed (L-02-T09: italic, muted). */
  stale?: boolean;
  /** Extra words for assistive technology (error reason, comment, conflict). */
  description?: string;
}

export interface SheetEdit {
  row: number;
  col: number;
  text: string;
  /** "enter": started by typing (arrows commit); "edit": F2 / double-click (arrows move the caret). */
  mode: "enter" | "edit";
  /** Where the caret is: the cell editor or an outside formula bar. */
  source: "cell" | "bar";
}

export interface SheetGridLabels {
  /** Accessible name of the grid (the tab's name). */
  grid: string;
  /** The top-left corner header. */
  corner: string;
  /** Accessible name of the in-cell editor, e.g. "Edit B3". */
  editor: (address: string) => string;
}

export interface ClipboardPayload {
  text: string;
  html?: string;
}

export interface SheetGridProps {
  rowCount: number;
  colCount: number;
  /** Display of a cell (0-based); null = blank. */
  getCell: (row: number, col: number) => SheetCellView | null;
  /** The content to edit (formula or value as typed). */
  getEditText: (row: number, col: number) => string;
  /** Whether a cell holds anything (Ctrl+arrows, End). Default: its display text isn't empty. */
  isFilled?: (row: number, col: number) => boolean;
  selection: SheetSelection;
  onSelectionChange: (selection: SheetSelection) => void;
  /** Controlled edit state (optional). */
  edit?: SheetEdit | null;
  onEditChange?: (edit: SheetEdit | null) => void;
  onCommit?: (row: number, col: number, text: string) => void;
  onClear?: (range: CellRange) => void;
  onUndo?: () => void;
  onRedo?: () => void;
  /** Copy / cut the range: the text (TSV) and HTML to put on the clipboard. */
  onCopy?: (range: CellRange, cut: boolean) => ClipboardPayload | null;
  onPaste?: (data: ClipboardPayload, at: CellPos) => void;
  /** Extra keys (comments, tabs…): return true when handled. */
  onKeyCommand?: (event: ReactKeyboardEvent<HTMLElement>) => boolean;
  frozenRows?: number;
  frozenCols?: number;
  colWidth?: (col: number) => number;
  rowHeight?: number;
  height: number;
  readOnly?: boolean;
  labels: SheetGridLabels;
  /** Something to show over the grid (e.g. a conflict popover), placed by the caller. */
  overlay?: ReactNode;
  className?: string;
}

export const DEFAULT_COL_WIDTH = 100;
export const ROW_HEADER_WIDTH = 52;
const HEADER_HEIGHT = 26;

export function columnName(col: number): string {
  let letters = "";
  let n = col + 1;
  while (n > 0) {
    const rest = (n - 1) % 26;
    letters = String.fromCharCode(65 + rest) + letters;
    n = Math.floor((n - 1) / 26);
  }
  return letters;
}

export const cellAddress = (row: number, col: number) => `${columnName(col)}${row + 1}`;

const ARROWS: Record<string, Direction> = {
  ArrowUp: "up",
  ArrowDown: "down",
  ArrowLeft: "left",
  ArrowRight: "right",
};

interface CellProps {
  id: string;
  row: number;
  col: number;
  left: number;
  width: number;
  height: number;
  text: string;
  align: "start" | "end" | "center";
  tone?: "error" | "muted";
  bold?: boolean;
  commented?: boolean;
  conflict?: boolean;
  linked?: boolean;
  stale?: boolean;
  description?: string;
  selected: boolean;
  active: boolean;
  sticky?: boolean;
  /** The in-cell editor while this cell is edited. */
  editor?: ReactNode;
}

const Cell = memo(function Cell(props: CellProps) {
  const describedBy = props.description ? `${props.id}-d` : undefined;
  return (
    <div
      id={props.id}
      role="gridcell"
      aria-colindex={props.col + 2}
      aria-selected={props.selected}
      aria-describedby={describedBy}
      data-cell={`${props.row}:${props.col}`}
      className={cn(
        "box-border border-e border-b border-border px-1.5 text-[13px] leading-none",
        props.editor ? "z-20 overflow-visible whitespace-nowrap" : "truncate",
        props.sticky ? "relative" : "absolute top-0",
        props.selected ? "bg-surface-info-subtle" : "bg-surface",
        props.active && "outline-2 -outline-offset-2 outline-border-focus",
        props.conflict && "border-2 border-dashed border-border-danger",
        props.tone === "error" && "text-fg-danger",
        props.tone === "muted" && "text-fg-muted",
        props.bold && "font-bold",
        props.stale && "text-fg-muted italic",
        props.align === "end" && "text-end tabular-nums",
        props.align === "center" && "text-center",
      )}
      style={{
        left: props.sticky ? undefined : props.left,
        width: props.width,
        height: props.height,
        lineHeight: `${props.height}px`,
        flex: props.sticky ? "none" : undefined,
      }}
    >
      {props.text}
      {props.editor}
      {props.commented ? (
        <span
          aria-hidden="true"
          className="absolute top-0 end-0 size-0 border-t-[7px] border-s-[7px] border-t-fg-warning border-s-transparent"
        />
      ) : null}
      {props.linked ? (
        <span
          aria-hidden="true"
          data-linked=""
          className="absolute top-0 start-0 size-0 border-t-[7px] border-e-[7px] border-t-fg-link border-e-transparent"
        />
      ) : null}
      {props.description ? (
        <span id={describedBy} className="sr-only">
          {props.description}
        </span>
      ) : null}
    </div>
  );
});

export function SheetGrid({
  rowCount,
  colCount,
  getCell,
  getEditText,
  isFilled,
  selection,
  onSelectionChange,
  edit: controlledEdit,
  onEditChange,
  onCommit,
  onClear,
  onUndo,
  onRedo,
  onCopy,
  onPaste,
  onKeyCommand,
  frozenRows = 0,
  frozenCols = 0,
  colWidth = () => DEFAULT_COL_WIDTH,
  rowHeight = 24,
  height,
  readOnly = false,
  labels,
  overlay,
  className,
}: SheetGridProps) {
  const gridId = useId().replace(/:/g, "");
  const scroller = useRef<HTMLDivElement>(null);
  const editor = useRef<HTMLInputElement>(null);
  const [localEdit, setLocalEdit] = useState<SheetEdit | null>(null);
  const edit = controlledEdit !== undefined ? controlledEdit : localEdit;
  const setEdit = useCallback(
    (next: SheetEdit | null) => {
      if (controlledEdit === undefined) setLocalEdit(next);
      onEditChange?.(next);
    },
    [controlledEdit, onEditChange],
  );

  const frozenR = Math.min(frozenRows, rowCount);
  const frozenC = Math.min(frozenCols, colCount);
  let frozenWidth = 0;
  for (let c = 0; c < frozenC; c += 1) frozenWidth += colWidth(c);
  const rowMargin = HEADER_HEIGHT + frozenR * rowHeight;
  const colMargin = ROW_HEADER_WIDTH + frozenWidth;

  const rows = useVirtualizer({
    count: rowCount - frozenR,
    getScrollElement: () => scroller.current,
    estimateSize: () => rowHeight,
    overscan: 8,
    scrollMargin: rowMargin,
    initialRect: { width: 1280, height },
  });
  const cols = useVirtualizer({
    horizontal: true,
    count: colCount - frozenC,
    getScrollElement: () => scroller.current,
    estimateSize: (index) => colWidth(index + frozenC),
    overscan: 3,
    scrollMargin: colMargin,
    initialRect: { width: 1280, height },
  });
  useEffect(() => {
    cols.measure();
    rows.measure();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [colWidth, frozenC, frozenR, rowHeight]);

  const totalWidth = colMargin + cols.getTotalSize();
  const range = selectionRange(selection);
  const { anchor, head } = selection;
  const filled = useCallback(
    (row: number, col: number) =>
      isFilled ? isFilled(row, col) : Boolean(getCell(row, col)?.text),
    [getCell, isFilled],
  );
  const cellId = (row: number, col: number) => `${gridId}-r${row}-c${col}`;

  // ---- keep the head visible (below the sticky headers / frozen panes) -----------------------
  const colStart = (col: number) => {
    if (col < frozenC) {
      let left = ROW_HEADER_WIDTH;
      for (let c = 0; c < col; c += 1) left += colWidth(c);
      return left;
    }
    const item = cols.measurementsCache[col - frozenC];
    return item ? item.start : colMargin;
  };
  useEffect(() => {
    const element = scroller.current;
    if (!element) return;
    if (head.row >= frozenR) {
      const top = rowMargin + (head.row - frozenR) * rowHeight;
      if (top < element.scrollTop + rowMargin) element.scrollTop = top - rowMargin;
      else if (top + rowHeight > element.scrollTop + element.clientHeight) {
        element.scrollTop = top + rowHeight - element.clientHeight;
      }
    }
    if (head.col >= frozenC) {
      const left = colStart(head.col);
      const width = colWidth(head.col);
      if (left < element.scrollLeft + colMargin) element.scrollLeft = left - colMargin;
      else if (left + width > element.scrollLeft + element.clientWidth) {
        element.scrollLeft = left + width - element.clientWidth;
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [head.row, head.col]);

  const select = (next: SheetSelection) => {
    onSelectionChange({
      anchor: clamp(next.anchor, rowCount, colCount),
      head: clamp(next.head, rowCount, colCount),
    });
  };
  const moveTo = (pos: CellPos) => select(cellSelection(pos.row, pos.col));
  const focusGrid = () => scroller.current?.focus({ preventScroll: true });

  const startEdit = (text: string, mode: SheetEdit["mode"]) => {
    if (readOnly) return;
    setEdit({ row: anchor.row, col: anchor.col, text, mode, source: "cell" });
  };

  const commit = (move: Direction | null) => {
    if (!edit) return;
    onCommit?.(edit.row, edit.col, edit.text);
    setEdit(null);
    const from = { row: edit.row, col: edit.col };
    if (move) moveTo(clamp(step(from, move), rowCount, colCount));
    focusGrid();
  };

  const visibleRows = () => Math.max(1, Math.floor((height - rowMargin) / rowHeight) - 1);

  const onGridKey = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.target !== scroller.current) return;
    if (onKeyCommand?.(event)) return;
    const mod = event.ctrlKey || event.metaKey;
    const direction = ARROWS[event.key];
    if (direction) {
      event.preventDefault();
      const from = event.shiftKey ? head : anchor;
      const to = mod
        ? jump(from, direction, filled, rowCount, colCount)
        : clamp(step(from, direction), rowCount, colCount);
      select(event.shiftKey ? { anchor, head: to } : cellSelection(to.row, to.col));
      return;
    }
    switch (event.key) {
      case "Tab":
        event.preventDefault();
        moveTo(clamp(step(anchor, event.shiftKey ? "left" : "right"), rowCount, colCount));
        return;
      case "Enter":
        event.preventDefault();
        moveTo(clamp(step(anchor, event.shiftKey ? "up" : "down"), rowCount, colCount));
        return;
      case "Home":
        event.preventDefault();
        moveTo(mod ? { row: 0, col: 0 } : { row: anchor.row, col: 0 });
        return;
      case "End": {
        event.preventDefault();
        if (mod) {
          let lastRow = 0;
          let lastCol = 0;
          for (let r = rowCount - 1; r >= 0 && !lastRow; r -= 1) {
            for (let c = 0; c < colCount; c += 1) if (filled(r, c)) lastRow = r;
          }
          for (let c = colCount - 1; c >= 0 && !lastCol; c -= 1) {
            for (let r = 0; r <= lastRow; r += 1) if (filled(r, c)) lastCol = c;
          }
          moveTo({ row: lastRow, col: lastCol });
        } else {
          let col = colCount - 1;
          while (col > 0 && !filled(anchor.row, col)) col -= 1;
          moveTo({ row: anchor.row, col });
        }
        return;
      }
      case "PageDown":
      case "PageUp": {
        event.preventDefault();
        const by = visibleRows() * (event.key === "PageDown" ? 1 : -1);
        moveTo(clamp({ row: anchor.row + by, col: anchor.col }, rowCount, colCount));
        return;
      }
      case "F2":
        event.preventDefault();
        startEdit(getEditText(anchor.row, anchor.col), "edit");
        return;
      case "Delete":
      case "Backspace":
        event.preventDefault();
        if (!readOnly) onClear?.(range);
        return;
      case "Escape":
        select(cellSelection(anchor.row, anchor.col));
        return;
      default:
        break;
    }
    const key = event.key.toLowerCase();
    if (mod && !event.altKey) {
      if (key === "z") {
        event.preventDefault();
        if (event.shiftKey) onRedo?.();
        else onUndo?.();
      } else if (key === "y") {
        event.preventDefault();
        onRedo?.();
      } else if (key === "a") {
        event.preventDefault();
        select({ anchor, head: { row: rowCount - 1, col: colCount - 1 } });
      }
      return;
    }
    if (!event.altKey && event.key.length === 1) {
      event.preventDefault();
      startEdit(event.key, "enter");
    }
  };

  const onEditorKey = (event: ReactKeyboardEvent<HTMLInputElement>) => {
    const direction = ARROWS[event.key];
    if (event.key === "Enter") {
      event.preventDefault();
      commit(event.shiftKey ? "up" : "down");
    } else if (event.key === "Tab") {
      event.preventDefault();
      commit(event.shiftKey ? "left" : "right");
    } else if (event.key === "Escape") {
      event.preventDefault();
      setEdit(null);
      focusGrid();
    } else if (direction && edit?.mode === "enter") {
      event.preventDefault();
      commit(direction);
    }
  };

  // ---- mouse ------------------------------------------------------------------------------------
  const dragging = useRef(false);
  const posOf = (target: EventTarget | null): CellPos | null => {
    const element = (target as HTMLElement | null)?.closest?.("[data-cell]");
    const [r, c] = (element?.getAttribute("data-cell") ?? "").split(":");
    if (r === undefined || c === undefined || r === "") return null;
    return { row: Number(r), col: Number(c) };
  };
  const onMouseDown = (event: ReactMouseEvent<HTMLDivElement>) => {
    if (event.button !== 0 || (event.target as HTMLElement).closest("input")) return;
    const header = (event.target as HTMLElement).closest<HTMLElement>("[data-header]");
    if (header) {
      event.preventDefault();
      const [kind, index] = (header.getAttribute("data-header") ?? "").split(":");
      const at = Number(index);
      if (edit) commit(null);
      if (kind === "col")
        select({ anchor: { row: 0, col: at }, head: { row: rowCount - 1, col: at } });
      if (kind === "row")
        select({ anchor: { row: at, col: 0 }, head: { row: at, col: colCount - 1 } });
      focusGrid();
      return;
    }
    const pos = posOf(event.target);
    if (!pos) return;
    event.preventDefault();
    if (edit) commit(null);
    select(event.shiftKey ? { anchor, head: pos } : cellSelection(pos.row, pos.col));
    dragging.current = true;
    focusGrid();
  };
  const onMouseOver = (event: ReactMouseEvent<HTMLDivElement>) => {
    if (!dragging.current || !(event.buttons & 1)) {
      dragging.current = false;
      return;
    }
    const pos = posOf(event.target);
    if (pos && (pos.row !== head.row || pos.col !== head.col)) select({ anchor, head: pos });
  };
  useEffect(() => {
    const stop = () => {
      dragging.current = false;
    };
    window.addEventListener("mouseup", stop);
    return () => window.removeEventListener("mouseup", stop);
  }, []);
  const onDoubleClick = (event: ReactMouseEvent<HTMLDivElement>) => {
    const pos = posOf(event.target);
    if (pos && !readOnly) {
      setEdit({
        row: pos.row,
        col: pos.col,
        text: getEditText(pos.row, pos.col),
        mode: "edit",
        source: "cell",
      });
    }
  };

  // ---- clipboard (native events on the focused grid) -------------------------------------------
  const onClipboardOut = (event: ReactClipboardEvent<HTMLDivElement>, cut: boolean) => {
    if (event.target !== scroller.current || !onCopy) return;
    const payload = onCopy(range, cut && !readOnly);
    if (!payload) return;
    event.preventDefault();
    event.clipboardData.setData("text/plain", payload.text);
    if (payload.html) event.clipboardData.setData("text/html", payload.html);
  };
  const onClipboardIn = (event: ReactClipboardEvent<HTMLDivElement>) => {
    if (event.target !== scroller.current || !onPaste || readOnly) return;
    event.preventDefault();
    onPaste(
      {
        text: event.clipboardData.getData("text/plain"),
        html: event.clipboardData.getData("text/html") || undefined,
      },
      { row: range.top, col: range.left },
    );
  };

  // ---- rendering --------------------------------------------------------------------------------
  const colItems = cols.getVirtualItems();
  const editor_ =
    edit && !readOnly ? (
      <input
        ref={editor}
        aria-label={labels.editor(cellAddress(edit.row, edit.col))}
        value={edit.text}
        autoFocus={edit.source === "cell"}
        spellCheck={false}
        onChange={(event) => setEdit({ ...edit, text: event.target.value })}
        onKeyDown={onEditorKey}
        onFocus={() => {
          if (edit.source !== "cell") setEdit({ ...edit, source: "cell" });
        }}
        className="absolute top-0 start-0 z-20 box-border border-2 border-border-focus bg-surface px-1 text-[13px] text-fg outline-none"
        style={{
          height: rowHeight,
          width: Math.min(640, Math.max(colWidth(edit.col), edit.text.length * 8 + 24)),
        }}
        data-cell-editor=""
      />
    ) : null;

  const cellProps = (row: number, col: number, left: number, sticky = false): CellProps => {
    const view = getCell(row, col);
    return {
      id: cellId(row, col),
      row,
      col,
      left,
      width: colWidth(col),
      height: rowHeight,
      text: view?.text ?? "",
      align: view?.align ?? "start",
      tone: view?.tone,
      bold: view?.bold,
      commented: view?.commented,
      conflict: view?.conflict,
      linked: view?.linked,
      stale: view?.stale,
      description: view?.description,
      selected: inRange(range, row, col),
      active: row === anchor.row && col === anchor.col,
      sticky,
      editor: edit && edit.row === row && edit.col === col ? editor_ : undefined,
    };
  };

  const renderRow = (row: number, top: number) => {
    const rowSelected = row >= range.top && row <= range.bottom;
    const frozenCells: ReactNode[] = [];
    for (let c = 0; c < frozenC; c += 1) {
      frozenCells.push(<Cell key={c} {...cellProps(row, c, 0, true)} />);
    }
    return (
      <div
        key={row}
        role="row"
        aria-rowindex={row + 2}
        data-row={row}
        className="absolute start-0"
        style={{ top, height: rowHeight, width: totalWidth }}
      >
        <div
          className="sticky start-0 z-10 flex"
          style={{ width: ROW_HEADER_WIDTH + frozenWidth, height: rowHeight }}
        >
          <div
            role="rowheader"
            aria-colindex={1}
            data-header={`row:${row}`}
            className={cn(
              "box-border flex-none cursor-default border-e border-b border-border-strong text-center text-xs leading-none text-fg-muted select-none",
              rowSelected ? "bg-surface-accent-subtle font-bold text-fg" : "bg-surface-subtle",
            )}
            style={{ width: ROW_HEADER_WIDTH, height: rowHeight, lineHeight: `${rowHeight}px` }}
          >
            {row + 1}
          </div>
          {frozenCells}
          {frozenC > 0 ? (
            <span
              aria-hidden="true"
              className="absolute top-0 end-0 h-full w-0.5 bg-border-strong"
            />
          ) : null}
        </div>
        {colItems.map((item) => {
          const col = item.index + frozenC;
          return <Cell key={col} {...cellProps(row, col, item.start)} />;
        })}
      </div>
    );
  };

  const frozenRowsNodes: ReactNode[] = [];
  for (let r = 0; r < frozenR; r += 1)
    frozenRowsNodes.push(renderRow(r, HEADER_HEIGHT + r * rowHeight));

  const header = (col: number, left: number, sticky = false) => (
    <div
      key={col}
      role="columnheader"
      aria-colindex={col + 2}
      data-header={`col:${col}`}
      className={cn(
        "box-border cursor-default border-e border-b border-border-strong text-center text-xs leading-none text-fg-muted select-none",
        sticky ? "relative flex-none" : "absolute top-0",
        col >= range.left && col <= range.right
          ? "bg-surface-accent-subtle font-bold text-fg"
          : "bg-surface-subtle",
      )}
      style={{
        left: sticky ? undefined : left,
        width: colWidth(col),
        height: HEADER_HEIGHT,
        lineHeight: `${HEADER_HEIGHT}px`,
      }}
    >
      {columnName(col)}
    </div>
  );
  const frozenHeaders: ReactNode[] = [];
  for (let c = 0; c < frozenC; c += 1) frozenHeaders.push(header(c, 0, true));

  const activeRendered =
    (anchor.row < frozenR ||
      rows.getVirtualItems().some((item) => item.index + frozenR === anchor.row)) &&
    (anchor.col < frozenC || colItems.some((item) => item.index + frozenC === anchor.col));

  return (
    <div className={cn("relative", className)}>
      <div
        ref={scroller}
        role="grid"
        tabIndex={0}
        aria-label={labels.grid}
        aria-rowcount={rowCount + 1}
        aria-colcount={colCount + 1}
        aria-multiselectable="true"
        aria-readonly={readOnly || undefined}
        aria-activedescendant={activeRendered && !edit ? cellId(anchor.row, anchor.col) : undefined}
        data-sheet-scroller=""
        className="relative overflow-auto rounded-sm border border-border bg-surface outline-none focus-visible:outline-2 focus-visible:outline-border-focus"
        style={{ height, overflowAnchor: "none" }}
        onKeyDown={onGridKey}
        onMouseDown={onMouseDown}
        onMouseOver={onMouseOver}
        onDoubleClick={onDoubleClick}
        onCopy={(event) => onClipboardOut(event, false)}
        onCut={(event) => onClipboardOut(event, true)}
        onPaste={onClipboardIn}
      >
        <div className="relative" style={{ width: totalWidth }}>
          <div
            role="rowgroup"
            className="sticky top-0 z-30"
            style={{ height: rowMargin, width: totalWidth }}
          >
            <div
              role="row"
              aria-rowindex={1}
              className="absolute top-0 start-0"
              style={{ height: HEADER_HEIGHT, width: totalWidth }}
            >
              <div
                className="sticky start-0 z-10 flex"
                style={{ width: ROW_HEADER_WIDTH + frozenWidth, height: HEADER_HEIGHT }}
              >
                <div
                  role="columnheader"
                  aria-colindex={1}
                  className="box-border flex-none border-e border-b border-border-strong bg-surface-subtle"
                  style={{ width: ROW_HEADER_WIDTH, height: HEADER_HEIGHT }}
                >
                  <span className="sr-only">{labels.corner}</span>
                </div>
                {frozenHeaders}
              </div>
              {colItems.map((item) => header(item.index + frozenC, item.start))}
            </div>
            {frozenRowsNodes}
            {frozenR > 0 ? (
              <span
                aria-hidden="true"
                className="absolute bottom-0 start-0 h-0.5 bg-border-strong"
                style={{ width: totalWidth }}
              />
            ) : null}
          </div>
          <div role="rowgroup" className="relative" style={{ height: rows.getTotalSize() }}>
            {rows
              .getVirtualItems()
              .map((item) => renderRow(item.index + frozenR, item.start - rowMargin))}
          </div>
        </div>
      </div>
      {overlay}
    </div>
  );
}
