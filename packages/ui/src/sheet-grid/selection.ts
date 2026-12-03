/**
 * Selection model of the SheetGrid (L-01-T06): pure helpers, 0-based rows and columns.
 *
 * A selection has an **anchor** (the active cell — where typing goes) and a **head** (the other
 * corner Shift+arrows move); the selected range is the rectangle between them, as in Excel.
 */
export interface CellPos {
  row: number;
  col: number;
}

export interface SheetSelection {
  anchor: CellPos;
  head: CellPos;
}

export interface CellRange {
  top: number;
  left: number;
  bottom: number;
  right: number;
}

export const cellSelection = (row: number, col: number): SheetSelection => ({
  anchor: { row, col },
  head: { row, col },
});

export function selectionRange({ anchor, head }: SheetSelection): CellRange {
  return {
    top: Math.min(anchor.row, head.row),
    left: Math.min(anchor.col, head.col),
    bottom: Math.max(anchor.row, head.row),
    right: Math.max(anchor.col, head.col),
  };
}

export const inRange = (range: CellRange, row: number, col: number) =>
  row >= range.top && row <= range.bottom && col >= range.left && col <= range.right;

export const rangeSize = (range: CellRange) =>
  (range.bottom - range.top + 1) * (range.right - range.left + 1);

export type Direction = "up" | "down" | "left" | "right";

const STEP: Record<Direction, [number, number]> = {
  up: [-1, 0],
  down: [1, 0],
  left: [0, -1],
  right: [0, 1],
};

export function clamp(pos: CellPos, rows: number, cols: number): CellPos {
  return {
    row: Math.min(Math.max(pos.row, 0), rows - 1),
    col: Math.min(Math.max(pos.col, 0), cols - 1),
  };
}

export function step(pos: CellPos, direction: Direction, by = 1): CellPos {
  const [dr, dc] = STEP[direction];
  return { row: pos.row + dr * by, col: pos.col + dc * by };
}

/**
 * Ctrl+arrow (Excel): from a filled cell whose neighbour is filled, go to the last filled cell
 * of the block; otherwise to the next filled cell; with none, to the sheet's edge.
 */
export function jump(
  pos: CellPos,
  direction: Direction,
  filled: (row: number, col: number) => boolean,
  rows: number,
  cols: number,
): CellPos {
  const inside = (p: CellPos) => p.row >= 0 && p.row < rows && p.col >= 0 && p.col < cols;
  let current = pos;
  let next = step(current, direction);
  if (!inside(next)) return current;
  if (filled(current.row, current.col) && filled(next.row, next.col)) {
    while (inside(next) && filled(next.row, next.col)) {
      current = next;
      next = step(current, direction);
    }
    return current;
  }
  while (inside(next)) {
    current = next;
    if (filled(current.row, current.col)) return current;
    next = step(current, direction);
  }
  return current;
}
