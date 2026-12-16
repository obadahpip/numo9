// Y-02-T25: the arithmetic of the attachment image's zoom (pinch, double-tap, pan) — pure, so it is
// tested without a gesture system; ZoomableImage applies it with the core PanResponder (no extra
// native dependency).

export const MIN_SCALE = 1;
export const MAX_SCALE = 4;
/** The double-tap zoom: 1× ↔ DOUBLE_TAP_SCALE. */
export const DOUBLE_TAP_SCALE = 2.5;
export const DOUBLE_TAP_MS = 300;
/** A tap moves less than this (points). */
export const TAP_SLOP = 8;

export interface Point {
  x: number;
  y: number;
}

export function clampScale(scale: number): number {
  if (!Number.isFinite(scale)) return MIN_SCALE;
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));
}

export function distance(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

/** The distance between the first two fingers; 0 with fewer than two. */
export function spread(touches: readonly Point[]): number {
  const [a, b] = touches;
  return a && b ? distance(a, b) : 0;
}

/** The scale while pinching: the base scale times how much the fingers spread. */
export function pinchScale(base: number, startDistance: number, currentDistance: number): number {
  if (startDistance <= 0) return clampScale(base);
  return clampScale(base * (currentDistance / startDistance));
}

/** Double-tap: zoomed → back to 1×; at 1× → DOUBLE_TAP_SCALE. */
export function toggleScale(scale: number): number {
  return scale > MIN_SCALE + 0.01 ? MIN_SCALE : DOUBLE_TAP_SCALE;
}

export function isDoubleTap(previousTapAt: number | null, now: number): boolean {
  return previousTapAt !== null && now - previousTapAt <= DOUBLE_TAP_MS;
}

/**
 * How far the zoomed image may move: half of the overflow on each side, so its edge never
 * leaves the frame.
 */
export function clampOffset(offset: number, size: number, scale: number): number {
  const limit = Math.max(0, (size * scale - size) / 2);
  return Math.min(limit, Math.max(-limit, offset));
}

/** The zoom as the screen reader says it ("250 %" in fr-CA): a whole percentage. */
export function zoomPercent(scale: number): number {
  return Math.round(clampScale(scale) * 100);
}
