/** Sample sheet for SheetGrid stories and tests (L-01-T06). */
import { useCallback, useMemo, useState } from "react";

import { SheetGrid, cellAddress, type SheetCellView, type SheetGridProps } from "./SheetGrid";
import { cellSelection, type CellRange, type SheetSelection } from "./selection";

export const sheetLabels = {
  grid: "Lead schedule",
  corner: "Rows and columns",
  editor: (address: string) => `Edit ${address}`,
};

/** `rows` × `cols` cells: labels in column A, amounts elsewhere, a few blanks. */
export function sampleValues(rows: number, cols: number): Map<string, string> {
  const values = new Map<string, string>();
  for (let r = 0; r < rows; r += 1) {
    values.set(`${r}:0`, `Account ${1000 + r}`);
    for (let c = 1; c < cols; c += 1) {
      if ((r * 7 + c) % 11 === 0) continue;
      values.set(`${r}:${c}`, (r * 1000 + c * 13.37).toFixed(2));
    }
  }
  return values;
}

/** A small stateful sheet: edits and clears change the values. */
export function DemoSheet({
  rows = 200,
  cols = 50,
  height = 480,
  values: initial,
  ...props
}: Partial<SheetGridProps> & {
  rows?: number;
  cols?: number;
  values?: Map<string, string>;
}) {
  const [values, setValues] = useState(() => initial ?? sampleValues(rows, cols));
  const [selection, setSelection] = useState<SheetSelection>(cellSelection(0, 0));
  const getCell = useCallback(
    (row: number, col: number): SheetCellView | null => {
      const text = values.get(`${row}:${col}`);
      if (text === undefined) return null;
      return { text, align: /^-?[\d.]+$/.test(text) ? "end" : "start" };
    },
    [values],
  );
  const clear = useCallback((range: CellRange) => {
    setValues((current) => {
      const next = new Map(current);
      for (let r = range.top; r <= range.bottom; r += 1) {
        for (let c = range.left; c <= range.right; c += 1) next.delete(`${r}:${c}`);
      }
      return next;
    });
  }, []);
  const widths = useMemo(() => (col: number) => (col === 0 ? 160 : 96), []);
  return (
    <div>
      <SheetGrid
        rowCount={rows}
        colCount={cols}
        getCell={getCell}
        getEditText={(row, col) => values.get(`${row}:${col}`) ?? ""}
        selection={selection}
        onSelectionChange={setSelection}
        onCommit={(row, col, text) =>
          setValues((current) => new Map(current).set(`${row}:${col}`, text))
        }
        onClear={clear}
        colWidth={widths}
        height={height}
        labels={sheetLabels}
        {...props}
      />
      <p data-testid="active">{cellAddress(selection.anchor.row, selection.anchor.col)}</p>
    </div>
  );
}
