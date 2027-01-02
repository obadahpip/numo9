"use client";

import {
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type Row,
  type SortingState,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  Fragment,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";

import { IconSwap } from "../craft/IconSwap";
import { useGlide } from "../craft/useGlide";
import { useStage } from "../craft/useStage";
import { normaliseForSearch, queryWords } from "../org-switcher/search";
import { Button } from "../primitives/Button";
import { Checkbox } from "../primitives/Checkbox";
import { cn } from "../primitives/cn";
import { Input } from "../primitives/Input";
import { Select } from "../primitives/Select";
import { ChevronDownIcon, CloseIcon, SearchIcon } from "../shell/icons";
import { Skeleton, skeletonWidth } from "../states/Skeleton";
import { ColumnChooser, orderColumns } from "./ColumnChooser";
import {
  EMPTY_VIEW,
  ROW_HEIGHT,
  type DataGridColumn,
  type DataGridLabels,
  type Density,
  type GridViewState,
} from "./types";

export type DataGridStatus = "ready" | "loading" | "error";

export interface DataGridProps<T> {
  data: readonly T[];
  columns: DataGridColumn<T>[];
  getRowId: (row: T) => string;
  /** Text naming a row for screen readers (row checkbox), e.g. the organisation name. */
  getRowLabel: (row: T) => string;
  labels: DataGridLabels;
  /** Controlled view (sort, search, filters, columns, density) — pair with `useSavedViews`. */
  view?: GridViewState;
  onViewChange?: (view: GridViewState) => void;
  /** Row selection (checkboxes, Space, Shift+click range) and the bulk bar. */
  selectable?: boolean;
  selectedIds?: ReadonlySet<string>;
  onSelectionChange?: (ids: Set<string>) => void;
  /** Bulk bar actions for the selected rows (shown while rows are selected). */
  bulkActions?: (selected: T[]) => ReactNode;
  /**
   * List keys (D-09-T09): J / K move to the next / previous row, X selects or unselects the
   * focused row, Shift+X selects every row from the last one chosen to the focused one.
   */
  letterKeys?: boolean;
  /** Open a row: Enter on a focused row, or a click on it. */
  onRowOpen?: (row: T) => void;
  /**
   * Open a row in place (Z-03): a click or Enter grows the row into these details instead of
   * leaving the list — the row stays where it is, the rest of the page steps back, and Esc, the
   * same click or a click outside closes it. `labels.openRow` / `closeRow` name the button.
   */
  renderDetails?: (row: T) => ReactNode;
  /** Open a row in a new tab: Ctrl/⌘+Enter on a focused row, or Ctrl/⌘+click (V-01-T13). */
  onRowOpenNewTab?: (row: T) => void;
  /**
   * Server-side mode (V-01): `data` is already searched, filtered and sorted by the server; the
   * grid only renders it and reports view changes (sort, search) through `onViewChange`.
   */
  manual?: boolean;
  /** Manual mode: rows matching on the server (live region, `aria-rowcount`). */
  totalCount?: number;
  /** Manual mode: rows before search and filters (live region "143 of 2,000"). */
  unfilteredCount?: number;
  /** Placeholder of the search box, e.g. "Search name, BN, owner, tag…". */
  searchPlaceholder?: string;
  /** Manual mode: filters applied outside the grid's own chips (a filters panel) count too. */
  isFiltered?: boolean;
  status?: DataGridStatus;
  /** No data at all (first-run CTA) — `EmptyState` (A-10-T12). */
  emptyState?: ReactNode;
  /** Data exists but nothing matches the search/filters. */
  noResultsState?: ReactNode;
  /** Loading failed — `ErrorState` with retry (A-10-T12). */
  errorState?: ReactNode;
  /** Extra controls at the end of the toolbar (saved views menu, export…). */
  toolbar?: ReactNode;
  /** Height of the scrolling body in px (the header stays visible). */
  height?: number;
  className?: string;
}

const CHECKBOX_COLUMN_WIDTH = 48;
const OPEN_COLUMN_WIDTH = 56;
/** The least the columns without a width of their own take: the first is usually the name. */
const SHARED_MIN_WIDTH = { first: 200, other: 128 };

function leastWidth(columns: { width?: number }[]): number {
  const shared = columns.filter((column) => !column.width).length;
  const fixed = columns.reduce((sum, column) => sum + (column.width ?? 0), 0);
  return shared ? fixed + SHARED_MIN_WIDTH.first + (shared - 1) * SHARED_MIN_WIDTH.other : fixed;
}
/** The header row, for a grid that is only as tall as its rows. */
const HEAD_HEIGHT = 44;

const collator = new Intl.Collator("en-CA", { numeric: true, sensitivity: "base" });

/** Numbers numerically, text by collation (accents, case, embedded numbers: "Org 2" < "Org 10"). */
function compareValues(a: unknown, b: unknown): number {
  if (a === b) return 0;
  if (a === null || a === undefined || a === "") return 1;
  if (b === null || b === undefined || b === "") return -1;
  if (typeof a === "number" && typeof b === "number") return a - b;
  return collator.compare(String(a), String(b));
}

function cellText(value: unknown): string {
  if (value === null || value === undefined) return "";
  return String(value);
}

/**
 * Data grid (A-10-T10) — the one grid of every list (gap-01): TanStack Table for sorting and
 * filtering, TanStack Virtual so 10,000 rows scroll at 60 fps (only visible rows render).
 *
 * Search box over searchable columns (accent-insensitive, every word), filter chips per column,
 * column chooser, density (comfortable/compact), sticky header, row selection with a bulk bar,
 * loading / empty / no-results / error states. Keyboard: Tab into the rows, ↑/↓ (PageUp/PageDown,
 * Home/End) move, Space selects, Shift+↑/↓ extends, Enter opens; with `letterKeys` also J/K move,
 * X selects and Shift+X selects a range (D-09-T09).
 */
export function DataGrid<T>({
  data,
  columns,
  getRowId,
  getRowLabel,
  labels,
  view: controlledView,
  onViewChange,
  selectable = false,
  selectedIds,
  onSelectionChange,
  bulkActions,
  letterKeys = false,
  onRowOpen,
  onRowOpenNewTab,
  renderDetails,
  manual = false,
  totalCount,
  unfilteredCount,
  searchPlaceholder,
  isFiltered = false,
  status = "ready",
  emptyState,
  noResultsState,
  errorState,
  toolbar,
  height = 560,
  className,
}: DataGridProps<T>) {
  const [ownView, setOwnView] = useState<GridViewState>(EMPTY_VIEW);
  const view = controlledView ?? ownView;
  const setView = useCallback(
    (next: GridViewState) => {
      if (!controlledView) setOwnView(next);
      onViewChange?.(next);
    },
    [controlledView, onViewChange],
  );

  const [ownSelection, setOwnSelection] = useState<Set<string>>(new Set());
  const selection = selectedIds ?? ownSelection;
  const setSelection = useCallback(
    (next: Set<string>) => {
      if (!selectedIds) setOwnSelection(next);
      onSelectionChange?.(next);
    },
    [selectedIds, onSelectionChange],
  );

  const orderedColumns = useMemo(
    () => orderColumns(columns, view.columnOrder),
    [columns, view.columnOrder],
  );
  const visibleColumns = orderedColumns.filter((column) => !view.hiddenColumns.includes(column.id));

  const tableColumns = useMemo<ColumnDef<T>[]>(
    () =>
      columns.map((column) => ({
        id: column.id,
        accessorFn: (row: T) => column.accessor(row),
        enableSorting: column.sortable ?? false,
        sortingFn: (a: Row<T>, b: Row<T>, id: string) =>
          compareValues(a.getValue(id), b.getValue(id)),
        filterFn: (row: Row<T>, id: string, value: string) => cellText(row.getValue(id)) === value,
      })),
    [columns],
  );

  const searchable = useMemo(
    () => columns.filter((column) => column.searchable ?? true),
    [columns],
  );

  // Stable state objects: TanStack recomputes its row models (and queues internal resets)
  // whenever these change identity, so a new array per render would loop.
  const sorting = view.sorting as SortingState;
  const columnFilters = useMemo(
    () =>
      Object.entries(view.filters)
        .filter(([, value]) => value !== "")
        .map(([id, value]) => ({ id, value })),
    [view.filters],
  );

  const table = useReactTable({
    data: data as T[],
    columns: tableColumns,
    getRowId: (row) => getRowId(row),
    // No pagination or row expansion: never reset them (each reset is a state update).
    autoResetPageIndex: false,
    autoResetExpanded: false,
    state: manual ? { sorting } : { sorting, globalFilter: view.search, columnFilters },
    manualSorting: manual,
    manualFiltering: manual,
    onSortingChange: (updater) => {
      const next = typeof updater === "function" ? updater(view.sorting as SortingState) : updater;
      setView({ ...view, sorting: next.map(({ id, desc }) => ({ id, desc })) });
    },
    globalFilterFn: (row, _columnId, query: string) => {
      const words = queryWords(query);
      if (!words.length) return true;
      const text = normaliseForSearch(
        searchable.map((column) => cellText(column.accessor(row.original))).join(" "),
      );
      return words.every((word) => text.includes(word));
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  const rows = table.getRowModel().rows;
  const rowHeight = ROW_HEIGHT[view.density];
  const scroller = useRef<HTMLDivElement>(null);

  // ---- a row open in place ------------------------------------------------------------------
  const detailsId = useId();
  const [openId, setOpenId] = useState<string | null>(null);
  const [detailsHeight, setDetailsHeight] = useState(0);
  const openIndex = renderDetails && openId ? rows.findIndex((row) => row.id === openId) : -1;
  const openRowRef = useRef<HTMLTableRowElement>(null);
  const detailsRef = useRef<HTMLDivElement>(null);
  const closeRow = useCallback((returnFocus: boolean) => {
    if (returnFocus) openRowRef.current?.focus();
    setOpenId(null);
  }, []);
  useStage(openRowRef, openIndex >= 0, () => closeRow(false));
  // Esc closes it from anywhere on the page (a dialog opened from the row takes its own Esc).
  useEffect(() => {
    if (openIndex < 0) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (document.querySelector('[role="dialog"][data-state="open"]')) return;
      event.preventDefault();
      closeRow(true);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [openIndex, closeRow]);
  // The list changed under it (another tab, a search): nothing is open any more.
  useEffect(() => {
    if (openId && openIndex < 0) setOpenId(null);
  }, [openId, openIndex]);
  useLayoutEffect(() => {
    const element = detailsRef.current;
    if (openIndex < 0 || !element) {
      setDetailsHeight(0);
      return;
    }
    const measure = () => setDetailsHeight(element.scrollHeight);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    for (const child of Array.from(element.children)) observer.observe(child);
    return () => observer.disconnect();
  }, [openIndex]);
  useEffect(() => {
    if (openIndex < 0 || !detailsHeight) return;
    // Once grown, all of it is on screen.
    const timer = window.setTimeout(
      () => detailsRef.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" }),
      120,
    );
    return () => window.clearTimeout(timer);
  }, [openIndex, detailsHeight]);

  const sizeOf = (index: number) => rowHeight + (index === openIndex ? detailsHeight : 0);
  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scroller.current,
    estimateSize: sizeOf,
    overscan: 12,
    initialRect: { width: 1024, height },
  });
  // (row heights come from estimateSize; re-measure when density or the open row changes)
  useEffect(() => {
    virtualizer.measure();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rowHeight, openIndex, detailsHeight]);

  // ---- keyboard focus (roving tabindex over rows) -----------------------------------------
  const [activeIndex, setActiveIndex] = useState(0);
  const anchorIndex = useRef<number | null>(null);
  useEffect(() => {
    if (activeIndex > rows.length - 1) setActiveIndex(Math.max(0, rows.length - 1));
  }, [rows.length, activeIndex]);

  const focusRow = (index: number) => {
    const clamped = Math.min(Math.max(index, 0), rows.length - 1);
    setActiveIndex(clamped);
    virtualizer.scrollToIndex(clamped, { align: "auto" });
    const find = () =>
      scroller.current?.querySelector<HTMLElement>(`[data-row-index="${clamped}"]`);
    // Moving on closes the open row first: what stepped back can't take the focus.
    const leaving = openIndex >= 0 && clamped !== openIndex;
    if (leaving) closeRow(false);
    const rendered = find();
    if (rendered && !leaving) rendered.focus();
    else requestAnimationFrame(() => find()?.focus()); // row renders after the scroll
  };

  const toggleRow = (id: string, on?: boolean) => {
    const next = new Set(selection);
    if (on ?? !next.has(id)) next.add(id);
    else next.delete(id);
    setSelection(next);
  };

  const selectRange = (from: number, to: number) => {
    const next = new Set(selection);
    const [start, end] = from < to ? [from, to] : [to, from];
    for (let i = start; i <= end; i += 1) {
      const row = rows[i];
      if (row) next.add(row.id);
    }
    setSelection(next);
  };

  const onRowKey = (event: ReactKeyboardEvent<HTMLTableRowElement>, index: number, row: Row<T>) => {
    const page = Math.max(1, Math.floor(height / rowHeight) - 1);
    const moves: Record<string, number> = {
      ArrowDown: index + 1,
      ArrowUp: index - 1,
      PageDown: index + page,
      PageUp: index - page,
      Home: 0,
      End: rows.length - 1,
    };
    const letter = letterKeys && !event.ctrlKey && !event.metaKey && !event.altKey;
    const key = event.key.toLowerCase();
    if (letter && (key === "j" || key === "k")) {
      event.preventDefault();
      focusRow(key === "j" ? index + 1 : index - 1);
      return;
    }
    if (letter && selectable && key === "x") {
      event.preventDefault();
      if (event.shiftKey && anchorIndex.current !== null) {
        selectRange(anchorIndex.current, index);
      } else {
        anchorIndex.current = index;
        toggleRow(row.id);
      }
      return;
    }
    if (event.key in moves) {
      event.preventDefault();
      const target = moves[event.key]!;
      if (selectable && event.shiftKey && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
        anchorIndex.current ??= index;
        selectRange(anchorIndex.current, Math.min(Math.max(target, 0), rows.length - 1));
      } else {
        anchorIndex.current = null;
      }
      focusRow(target);
    } else if (event.key === " " && selectable) {
      event.preventDefault();
      anchorIndex.current = index;
      toggleRow(row.id);
    } else if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && onRowOpenNewTab) {
      event.preventDefault();
      onRowOpenNewTab(row.original);
    } else if (event.key === "Enter" && event.target === event.currentTarget) {
      if (renderDetails) {
        event.preventDefault();
        setOpenId(openId === row.id ? null : row.id);
      } else if (onRowOpen) {
        event.preventDefault();
        onRowOpen(row.original);
      }
    }
  };

  const onCheckboxClick = (event: ReactMouseEvent, index: number, row: Row<T>) => {
    if (event.shiftKey && anchorIndex.current !== null) {
      event.preventDefault();
      selectRange(anchorIndex.current, index);
    } else {
      anchorIndex.current = index;
    }
    setActiveIndex(index);
    void row;
  };

  // ---- derived states ------------------------------------------------------------------------
  const selectedRows = useMemo(
    () => (selection.size ? data.filter((row) => selection.has(getRowId(row))) : []),
    [data, selection, getRowId],
  );
  const filteredIds = rows.map((row) => row.id);
  const selectedInView = filteredIds.filter((id) => selection.has(id)).length;
  const allState: boolean | "indeterminate" =
    selectedInView === 0 ? false : selectedInView === filteredIds.length ? true : "indeterminate";
  const filtered =
    isFiltered || view.search.trim() !== "" || Object.values(view.filters).some(Boolean);

  const colCount = visibleColumns.length + (selectable ? 1 : 0) + (renderDetails ? 1 : 0);
  // Only as tall as its rows (up to `height`): no empty box under a short list.
  const fitted = Math.min(height, HEAD_HEIGHT + virtualizer.getTotalSize() + 2);
  const virtualRows = virtualizer.getVirtualItems();
  const padTop = virtualRows[0]?.start ?? 0;
  const padBottom = virtualizer.getTotalSize() - (virtualRows.at(-1)?.end ?? 0);

  let body: ReactNode;
  if (status === "loading") {
    body = Array.from({ length: 6 }, (_, i) => (
      <tr key={`skeleton-${i}`} aria-hidden="true" style={{ height: rowHeight }}>
        {Array.from({ length: colCount }, (_, c) => (
          <td key={c} className="border-b border-border-subtle px-3">
            <Skeleton width={skeletonWidth(i, c)} />
          </td>
        ))}
      </tr>
    ));
  } else if (status === "error" || (data.length === 0 ? true : rows.length === 0)) {
    // Manual mode: the server already filtered, so "no data" with a search or filter on is
    // "no results" (the practice has organisations, none match).
    const nothingAtAll = data.length === 0 && !(manual && filtered);
    const content =
      status === "error" ? errorState : nothingAtAll ? emptyState : (noResultsState ?? emptyState);
    body = (
      <tr>
        <td colSpan={colCount} className="p-0">
          <div
            className="pt-3"
            data-grid-state={status === "error" ? "error" : nothingAtAll ? "empty" : "no-results"}
          >
            {content}
          </div>
        </td>
      </tr>
    );
  } else {
    body = (
      <>
        {padTop > 0 ? (
          <tr aria-hidden="true" style={{ height: padTop }}>
            <td colSpan={colCount} />
          </tr>
        ) : null}
        {virtualRows.map((item) => {
          const row = rows[item.index]!;
          const selected = selection.has(row.id);
          const open = item.index === openIndex;
          const name = getRowLabel(row.original);
          const line = (
            <tr
              ref={open ? openRowRef : undefined}
              data-row-index={item.index}
              data-open={open ? "true" : undefined}
              aria-rowindex={item.index + 2}
              aria-selected={selectable ? selected : undefined}
              tabIndex={item.index === activeIndex ? 0 : -1}
              onFocus={() => setActiveIndex(item.index)}
              onKeyDown={(event) => onRowKey(event, item.index, row)}
              onClick={(event) => {
                if ((event.target as HTMLElement).closest("button, a, input, [role=checkbox]"))
                  return;
                if ((event.ctrlKey || event.metaKey) && onRowOpenNewTab) {
                  onRowOpenNewTab(row.original);
                  return;
                }
                if (renderDetails) setOpenId(open ? null : row.id);
                else onRowOpen?.(row.original);
              }}
              style={{ height: rowHeight }}
              className={cn(
                "n9-grid-row outline-none",
                (onRowOpen || renderDetails) && "cursor-pointer",
              )}
            >
              {selectable ? (
                <td
                  role="gridcell"
                  className="px-3"
                  onClickCapture={(event) => onCheckboxClick(event, item.index, row)}
                >
                  <Checkbox
                    aria-label={labels.selectRow(name)}
                    checked={selected}
                    tabIndex={-1}
                    onCheckedChange={(checked) => toggleRow(row.id, checked === true)}
                  />
                </td>
              ) : null}
              {visibleColumns.map((column) => {
                const content = column.cell
                  ? column.cell(row.original)
                  : cellText(column.accessor(row.original));
                return (
                  <td
                    key={column.id}
                    role="gridcell"
                    className={cn(
                      "truncate px-3 text-sm",
                      column.align === "end" && "text-end tabular-nums",
                      open && column.grows && "overflow-visible",
                    )}
                  >
                    {column.grows && renderDetails ? (
                      <span
                        data-grows={column.align === "end" ? "end" : "start"}
                        className="n9-grid-grows"
                      >
                        {content}
                      </span>
                    ) : (
                      content
                    )}
                  </td>
                );
              })}
              {renderDetails ? (
                <td role="gridcell" className="pe-1.5 text-end">
                  <button
                    type="button"
                    tabIndex={-1}
                    aria-expanded={open}
                    aria-controls={open ? detailsId : undefined}
                    aria-label={(open ? labels.closeRow : labels.openRow)?.(name) ?? name}
                    data-row-toggle=""
                    onClick={() => setOpenId(open ? null : row.id)}
                    className="n9-press inline-flex size-10 items-center justify-center rounded-md text-fg hover:bg-tone-tint"
                  >
                    <IconSwap on={open} from={<ChevronDownIcon />} to={<CloseIcon />} />
                  </button>
                </td>
              ) : null}
            </tr>
          );
          // The row keeps its place in the tree, open or not: the same element grows.
          return (
            <Fragment key={row.id}>
              {line}
              {open ? (
                <tr data-stage-mate="" data-row-details="">
                  <td colSpan={colCount} className="n9-grid-details p-0">
                    <div
                      ref={detailsRef}
                      id={detailsId}
                      role="region"
                      aria-label={name}
                      className="n9-grid-unfold"
                    >
                      <div className="px-4 pt-2 pb-5 md:px-6">{renderDetails?.(row.original)}</div>
                    </div>
                  </td>
                </tr>
              ) : null}
            </Fragment>
          );
        })}
        {padBottom > 0 ? (
          <tr aria-hidden="true" style={{ height: padBottom }}>
            <td colSpan={colCount} />
          </tr>
        ) : null}
      </>
    );
  }

  const filterColumns = columns.filter((column) => column.filterOptions?.length);

  return (
    <div
      className={cn("flex flex-col", className)}
      data-component="data-grid"
      data-density={view.density}
    >
      {/* Toolbar: search, filter chips, columns, density. The search field grows from its icon. */}
      <div className="flex flex-wrap items-center gap-2 pb-2">
        <div className="n9-grow-field" data-filled={view.search ? "true" : undefined}>
          <span aria-hidden="true" className="n9-grow-field-icon">
            <SearchIcon />
          </span>
          <Input
            type="search"
            aria-label={labels.search}
            value={view.search}
            placeholder={searchPlaceholder}
            data-grid-search=""
            onChange={(event) => setView({ ...view, search: event.target.value })}
            onKeyDown={(event) => {
              // ↓ from the search box moves into the rows (V-01-T13)
              if (event.key === "ArrowDown" && rows.length > 0 && status === "ready") {
                event.preventDefault();
                focusRow(activeIndex);
              }
            }}
            className="n9-grow-field-input"
          />
        </div>
        {filterColumns.map((column) => (
          <div key={column.id} className="w-44">
            <Select
              aria-label={column.header}
              value={view.filters[column.id] || "__all__"}
              onValueChange={(value) =>
                setView({
                  ...view,
                  filters: { ...view.filters, [column.id]: value === "__all__" ? "" : value },
                })
              }
              options={[
                { value: "__all__", label: labels.filterChip(column.header, labels.filterAll) },
                ...(column.filterOptions ?? []).map((option) => ({
                  value: option.value,
                  label: labels.filterChip(column.header, option.label),
                })),
              ]}
            />
          </div>
        ))}
        {filtered ? (
          <Button variant="ghost" onClick={() => setView({ ...view, search: "", filters: {} })}>
            {labels.clearFilters}
          </Button>
        ) : null}
        <div className="ms-auto flex flex-wrap items-center gap-2">
          {toolbar}
          <ColumnChooser
            label={labels.columns}
            columns={columns.map((column) => ({
              id: column.id,
              header: column.header,
              hideable: column.hideable ?? true,
            }))}
            hidden={view.hiddenColumns}
            onChange={(hiddenColumns) => setView({ ...view, hiddenColumns })}
            order={view.columnOrder}
            onOrderChange={
              labels.reorderHint ? (columnOrder) => setView({ ...view, columnOrder }) : undefined
            }
            reorderHint={labels.reorderHint}
            movedLabel={labels.columnMoved}
          />
          <DensityToggle
            density={view.density}
            labels={labels}
            onChange={(density) => setView({ ...view, density })}
          />
        </div>
      </div>

      {/* Bulk bar */}
      {selectable && selection.size > 0 ? (
        <div
          data-bulk-bar=""
          className="n9-pop mb-2 flex flex-wrap items-center gap-2 rounded-lg bg-tone-note px-4 py-2 text-tone-ink"
        >
          <span className="text-sm font-semibold">{labels.selectedCount(selection.size)}</span>
          <div className="flex flex-wrap gap-2 [&_button]:border-transparent [&_button]:bg-surface [&_button]:text-fg">
            {bulkActions?.(selectedRows)}
          </div>
          <button
            type="button"
            onClick={() => setSelection(new Set())}
            className="ms-auto min-h-touch-target rounded-md px-3 text-sm font-semibold underline"
          >
            {labels.clearSelection}
          </button>
        </div>
      ) : null}

      <p role="status" className="sr-only">
        {status === "loading"
          ? labels.loading
          : filtered
            ? manual
              ? labels.resultCount(totalCount ?? rows.length, unfilteredCount ?? rows.length)
              : labels.resultCount(rows.length, data.length)
            : ""}
      </p>

      <div
        ref={scroller}
        // While loading, or with no row, there is nothing focusable inside; a grid wider than a
        // phone still scrolls sideways, so the scroller itself takes focus then (axe
        // scrollable-region-focusable).
        tabIndex={status === "loading" || rows.length === 0 ? 0 : undefined}
        className="n9-grid-scroller relative overflow-auto"
        // `maxHeight` always: the height glides (an opening row), and on its way from "auto" it
        // would otherwise pass the full length of the list, with every row drawn.
        // No scroll anchoring: the virtualiser positions rows itself (anchoring fights it).
        style={{
          maxHeight: height,
          ...(status === "ready" && rows.length > 0 ? { height: fitted } : {}),
          overflowAnchor: "none",
        }}
        data-grid-scroller=""
      >
        <table
          role="grid"
          aria-label={labels.grid}
          aria-rowcount={
            status === "ready"
              ? (manual ? (totalCount ?? rows.length) : rows.length) + 1
              : undefined
          }
          aria-multiselectable={selectable || undefined}
          aria-busy={status === "loading" || undefined}
          className="w-full table-fixed border-separate border-spacing-0"
          // A column without a width shares the rest, down to this much: a phone scrolls sideways
          // instead of squeezing the name to nothing.
          style={{
            minWidth:
              (selectable ? CHECKBOX_COLUMN_WIDTH : 0) +
              (renderDetails ? OPEN_COLUMN_WIDTH : 0) +
              leastWidth(visibleColumns),
          }}
        >
          <colgroup>
            {selectable ? <col style={{ width: CHECKBOX_COLUMN_WIDTH }} /> : null}
            {visibleColumns.map((column) => (
              <col key={column.id} style={column.width ? { width: column.width } : undefined} />
            ))}
            {renderDetails ? <col style={{ width: OPEN_COLUMN_WIDTH }} /> : null}
          </colgroup>
          <thead>
            <tr aria-rowindex={1}>
              {selectable ? (
                <th
                  scope="col"
                  role="columnheader"
                  className="sticky top-0 z-10 border-b border-border bg-surface px-3"
                >
                  <Checkbox
                    aria-label={labels.selectAll}
                    checked={allState}
                    disabled={status !== "ready" || rows.length === 0}
                    onCheckedChange={() => {
                      const next = new Set(selection);
                      if (allState === true) filteredIds.forEach((id) => next.delete(id));
                      else filteredIds.forEach((id) => next.add(id));
                      setSelection(next);
                    }}
                  />
                </th>
              ) : null}
              {visibleColumns.map((column) => {
                const sort = view.sorting.find((s) => s.id === column.id);
                const ariaSort = sort
                  ? sort.desc
                    ? "descending"
                    : "ascending"
                  : column.sortable
                    ? "none"
                    : undefined;
                return (
                  <th
                    key={column.id}
                    scope="col"
                    role="columnheader"
                    aria-sort={ariaSort}
                    style={{ height: HEAD_HEIGHT }}
                    className={cn(
                      "sticky top-0 z-10 truncate border-b border-border bg-surface px-3 text-xs font-medium text-fg-muted",
                      column.align === "end" ? "text-end" : "text-start",
                    )}
                  >
                    {column.sortable ? (
                      <button
                        type="button"
                        onClick={() =>
                          table.getColumn(column.id)?.toggleSorting(sort ? !sort.desc : false)
                        }
                        className={cn(
                          "inline-flex min-h-8 items-center gap-1 hover:text-fg",
                          sort && "font-semibold text-fg",
                          column.align === "end" && "flex-row-reverse",
                        )}
                      >
                        {column.header}
                        <SortMark direction={sort ? (sort.desc ? "down" : "up") : null} />
                      </button>
                    ) : (
                      column.header
                    )}
                  </th>
                );
              })}
              {renderDetails ? (
                <th
                  scope="col"
                  role="columnheader"
                  className="sticky top-0 z-10 border-b border-border bg-surface"
                >
                  <span className="sr-only">{labels.openRow?.("") ?? ""}</span>
                </th>
              ) : null}
            </tr>
          </thead>
          <tbody>{body}</tbody>
        </table>
      </div>
    </div>
  );
}

/** Two small arrows; the one that sorts is solid. */
function SortMark({ direction }: { direction: "up" | "down" | null }) {
  return (
    <svg
      aria-hidden="true"
      data-sort={direction ?? "none"}
      width="9"
      height="14"
      viewBox="0 0 9 14"
      className="shrink-0"
      fill="currentColor"
    >
      <path d="M4.5 1 8 5.5H1z" opacity={direction === "up" ? 1 : 0.32} />
      <path d="M4.5 13 1 8.5h7z" opacity={direction === "down" ? 1 : 0.32} />
    </svg>
  );
}

function DensityToggle({
  density,
  labels,
  onChange,
}: {
  density: Density;
  labels: DataGridLabels;
  onChange: (density: Density) => void;
}) {
  const { list, pill } = useGlide<HTMLDivElement>({
    selector: '[aria-pressed="true"]',
    watch: density,
  });
  return (
    <div
      ref={list}
      role="group"
      aria-label={labels.density}
      className="group relative inline-flex rounded-[0.75rem] bg-tone-tint p-[3px] max-md:hidden"
    >
      <span ref={pill} aria-hidden="true" className="n9-glide rounded-[0.5625rem] bg-surface" />
      {(["comfortable", "compact"] as const).map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={density === option}
          onClick={() => onChange(option)}
          className={cn(
            "relative min-h-[2.125rem] rounded-[0.5625rem] px-3 text-xs font-semibold text-fg",
            density === option
              ? "group-[:not([data-glide-ready])]:bg-surface"
              : "opacity-75 hover:opacity-100",
          )}
        >
          {labels[option]}
        </button>
      ))}
    </div>
  );
}
