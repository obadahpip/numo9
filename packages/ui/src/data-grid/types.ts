import type { ReactNode } from "react";

export type Density = "comfortable" | "compact";

/** Row heights from the tokens (size.row.comfortable / size.row.compact). */
export const ROW_HEIGHT: Record<Density, number> = { comfortable: 52, compact: 38 };

export interface DataGridColumn<T> {
  id: string;
  /** Column heading (i18n). */
  header: string;
  /** Value used for sorting, filtering and the default cell. */
  accessor: (row: T) => string | number | boolean | null | undefined;
  /** Custom cell content; default: the accessor value. */
  cell?: (row: T) => ReactNode;
  sortable?: boolean;
  /** Figures align to the end (amounts). */
  align?: "start" | "end";
  /** Width in px (default: share the rest). */
  width?: number;
  /** Can be hidden in the column chooser (default true). */
  hideable?: boolean;
  /** Filter chip in the filter bar: one of these values (exact match on the accessor). */
  filterOptions?: { value: string; label: string }[];
  /** Included in the search box (default true for text columns). */
  searchable?: boolean;
  /** Gets bigger while its row is open (the number, the amount) — see `renderDetails`. */
  grows?: boolean;
}

/** Everything a saved view stores (A-10-T10 saved views hook; V-01 persists it server-side). */
export interface GridViewState {
  sorting: { id: string; desc: boolean }[];
  search: string;
  filters: Record<string, string>;
  hiddenColumns: string[];
  density: Density;
  /** Column ids in display order (V-01 column chooser reorder); absent = the columns' order. */
  columnOrder?: string[];
}

export const EMPTY_VIEW: GridViewState = {
  sorting: [],
  search: "",
  filters: {},
  hiddenColumns: [],
  density: "comfortable",
};

export interface DataGridLabels {
  /** Accessible name of the grid, e.g. "Organisations". */
  grid: string;
  search: string;
  columns: string;
  density: string;
  comfortable: string;
  compact: string;
  /** Filter chip "any value" option, e.g. "All". */
  filterAll: string;
  /** Filter chip text, e.g. ("Province", "Ontario") → "Province: Ontario". */
  filterChip: (column: string, value: string) => string;
  clearFilters: string;
  selectAll: string;
  /** Row checkbox name, e.g. (row) → "Select Maple Leaf Supply Ltd.". */
  selectRow: (rowLabel: string) => string;
  /** Bulk bar count, e.g. (12) → "12 selected". */
  selectedCount: (count: number) => string;
  clearSelection: string;
  /** Column chooser reorder hint, e.g. "Drag to reorder, or Alt+↑/↓" (V-01). */
  reorderHint?: string;
  /** Column chooser: announced after a move, e.g. ("BN", 2, 9) → "BN moved to position 2 of 9". */
  columnMoved?: (column: string, position: number, total: number) => string;
  /** Live region after filtering, e.g. (143, 2000) → "143 of 2,000 organisations". */
  resultCount: (shown: number, total: number) => string;
  loading: string;
  /** The button that opens a row in place, e.g. (row) → "Show INV-0042" (with `renderDetails`). */
  openRow?: (rowLabel: string) => string;
  /** The same button while the row is open, e.g. "Close INV-0042". */
  closeRow?: (rowLabel: string) => string;
}
