// Y-02-T30: what happens to a receipt photo before it is queued — shared with the employee's
// expense-claim capture (Y-03-T15):
//
//   const page = await processImage({ uri, width, height }, { crop, rotate: 90 });
//   // → { uri, width, height, size, quality, hash, withinLimit }
//
// 1. the person's adjustments (crop to the guide / their rectangle, then rotate by quarter turns);
// 2. compress to a JPEG of at most 2 MB (`compressToLimit`): quality steps first, then a smaller
//    image — a 12 MP photo lands around 1–2 MB, still sharp enough for the E-05 reader;
// 3. the perceptual hash (dHash of a 9×8 grayscale thumbnail) for the 90-day duplicate guard.
//
// The native work goes through `ImageOps` (expo-image-manipulator) and `sizeOf`
// (expo-file-system), both injectable: Jest drives the loop with fakes.
import { base64ToBytes } from "./base64";
import { HASH_HEIGHT, HASH_WIDTH, dHash } from "./dhash";
import { expoImageOps } from "./expoImageOps";
import { decodePngGray } from "./png";

export const MAX_UPLOAD_BYTES = 2 * 1024 * 1024;

export interface Rect {
  originX: number;
  originY: number;
  width: number;
  height: number;
}

export type QuarterTurn = 0 | 90 | 180 | 270;

export interface ImageEdits {
  /** In the source image's pixels (applied before the rotation). */
  crop?: Rect | null;
  /** Clockwise. */
  rotate?: QuarterTurn;
}

export interface SourceImage {
  uri: string;
  width: number;
  height: number;
}

export type ImageAction =
  { crop: Rect } | { rotate: number } | { resize: { width?: number; height?: number } };

export interface RenderOptions {
  format: "jpeg" | "png";
  /** 0–1 (JPEG). */
  quality: number;
  base64?: boolean;
}

export interface RenderedImage {
  uri: string;
  width: number;
  height: number;
  base64?: string;
}

export interface ImageOps {
  render(
    uri: string,
    actions: readonly ImageAction[],
    options: RenderOptions,
  ): Promise<RenderedImage>;
  /** Bytes of a local file. */
  sizeOf(uri: string): Promise<number>;
  /** Delete a temporary file (best effort). */
  remove(uri: string): void;
}

export interface CompressOptions {
  maxBytes?: number;
  /** Longest edge of the first attempt (a 12 MP photo is 4000 px). */
  maxLongEdge?: number;
  /** Never shrink below this longest edge (receipts must stay readable). */
  minLongEdge?: number;
  qualities?: readonly number[];
  /** Each smaller step multiplies the longest edge by this. */
  scaleStep?: number;
}

export interface CompressedImage extends RenderedImage {
  size: number;
  quality: number;
  /** Renders made (tests, telemetry). */
  attempts: number;
  /** False only when even the smallest step stayed above the limit (still ≤ the 25 MB upload). */
  withinLimit: boolean;
}

export interface ProcessedImage extends CompressedImage {
  /** dHash (16 hex characters), or null when it couldn't be computed. */
  hash: string | null;
}

const DEFAULTS: Required<CompressOptions> = {
  maxBytes: MAX_UPLOAD_BYTES,
  maxLongEdge: 3200,
  minLongEdge: 1000,
  qualities: [0.82, 0.7, 0.58, 0.46],
  scaleStep: 0.75,
};

/** The actions of the edits, and the size of the image they give. */
export function editActions(
  source: Pick<SourceImage, "width" | "height">,
  edits: ImageEdits = {},
): { actions: ImageAction[]; width: number; height: number } {
  const actions: ImageAction[] = [];
  let width = source.width;
  let height = source.height;
  const crop = edits.crop ? clampRect(edits.crop, source) : null;
  if (crop && (crop.width < width || crop.height < height)) {
    actions.push({ crop });
    width = crop.width;
    height = crop.height;
  }
  const rotate = edits.rotate ?? 0;
  if (rotate) {
    actions.push({ rotate });
    if (rotate === 90 || rotate === 270) [width, height] = [height, width];
  }
  return { actions, width, height };
}

/** A rectangle inside the image, in whole pixels, at least 1×1. */
export function clampRect(rect: Rect, image: Pick<SourceImage, "width" | "height">): Rect {
  const originX = Math.max(0, Math.min(image.width - 1, Math.round(rect.originX)));
  const originY = Math.max(0, Math.min(image.height - 1, Math.round(rect.originY)));
  const width = Math.max(1, Math.min(image.width - originX, Math.round(rect.width)));
  const height = Math.max(1, Math.min(image.height - originY, Math.round(rect.height)));
  return { originX, originY, width, height };
}

function resizeFor(width: number, height: number, longEdge: number): ImageAction | null {
  if (Math.max(width, height) <= longEdge) return null;
  return width >= height ? { resize: { width: longEdge } } : { resize: { height: longEdge } };
}

/**
 * Re-encode as JPEG until it is at most `maxBytes`: every quality step at the largest size, then
 * the same at a smaller size, down to `minLongEdge`. Intermediate files are deleted.
 */
export async function compressToLimit(
  source: SourceImage,
  ops: ImageOps,
  base: { actions: readonly ImageAction[]; width: number; height: number } = {
    actions: [],
    width: source.width,
    height: source.height,
  },
  options: CompressOptions = {},
): Promise<CompressedImage> {
  const o = { ...DEFAULTS, ...options };
  let attempts = 0;
  let last: CompressedImage | null = null;
  if (base.width <= 0 || base.height <= 0) {
    // Size unknown (e.g. a scanner page): the first render measures it, and may already fit.
    const first = await ops.render(source.uri, base.actions, {
      format: "jpeg",
      quality: o.qualities[0] ?? 0.82,
    });
    attempts += 1;
    const size = await ops.sizeOf(first.uri);
    last = {
      ...first,
      size,
      quality: o.qualities[0] ?? 0.82,
      attempts,
      withinLimit: size <= o.maxBytes,
    };
    if (last.withinLimit) return last;
    base = { actions: base.actions, width: first.width, height: first.height };
  }
  const longest = Math.max(base.width, base.height);
  const edges: number[] = [];
  for (let edge = Math.min(longest, o.maxLongEdge); ; edge = Math.round(edge * o.scaleStep)) {
    edges.push(edge);
    if (edge * o.scaleStep < o.minLongEdge || edge <= o.minLongEdge) break;
  }
  for (const edge of edges) {
    const resize = resizeFor(base.width, base.height, edge);
    const actions = resize ? [...base.actions, resize] : [...base.actions];
    for (const quality of o.qualities) {
      const rendered = await ops.render(source.uri, actions, { format: "jpeg", quality });
      attempts += 1;
      const size = await ops.sizeOf(rendered.uri);
      if (last) ops.remove(last.uri);
      last = { ...rendered, size, quality, attempts, withinLimit: size <= o.maxBytes };
      if (last.withinLimit) return last;
    }
  }
  if (!last) throw new Error("nothing rendered");
  return last;
}

/** dHash of an image (the base actions applied first). */
export async function perceptualHash(
  uri: string,
  ops: ImageOps,
  actions: readonly ImageAction[] = [],
): Promise<string> {
  const thumb = await ops.render(
    uri,
    [...actions, { resize: { width: HASH_WIDTH, height: HASH_HEIGHT } }],
    { format: "png", quality: 1, base64: true },
  );
  try {
    if (!thumb.base64) throw new Error("no thumbnail data");
    return dHash(decodePngGray(base64ToBytes(thumb.base64)));
  } finally {
    ops.remove(thumb.uri);
  }
}

/** Adjust, compress to ≤ 2 MB and hash one photo (module comment). */
export async function processImage(
  source: SourceImage,
  edits: ImageEdits = {},
  ops?: ImageOps,
  options: CompressOptions = {},
): Promise<ProcessedImage> {
  const io = ops ?? expoImageOps;
  const base = editActions(source, edits);
  const compressed = await compressToLimit(source, io, base, options);
  let hash: string | null = null;
  try {
    // From the compressed result: the same pixels that are uploaded, and a small file to read.
    hash = await perceptualHash(compressed.uri, io);
  } catch {
    hash = null; // the guard is a convenience; never block a capture on it
  }
  return { ...compressed, hash };
}
