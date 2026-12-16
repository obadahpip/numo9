// Y-02-T30: decode a small PNG (the 9×8 thumbnail expo-image-manipulator renders for the
// perceptual hash) into grayscale pixels. 8-bit, non-interlaced images of every colour type —
// what iOS (UIImage PNG) and Android (Bitmap.compress) write.
import { inflateZlib } from "./inflate";

export interface GrayImage {
  width: number;
  height: number;
  /** Luma 0–255, row-major. */
  pixels: Uint8Array;
}

export class PngError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "PngError";
  }
}

const SIGNATURE = [137, 80, 78, 71, 13, 10, 26, 10];
/** Channels per colour type: 0 gray, 2 RGB, 3 palette, 4 gray+alpha, 6 RGBA. */
const CHANNELS: Record<number, number> = { 0: 1, 2: 3, 3: 1, 4: 2, 6: 4 };

function u32(bytes: Uint8Array, at: number): number {
  return (
    ((bytes[at]! << 24) | (bytes[at + 1]! << 16) | (bytes[at + 2]! << 8) | bytes[at + 3]!) >>> 0
  );
}

function paeth(a: number, b: number, c: number): number {
  const p = a + b - c;
  const pa = Math.abs(p - a);
  const pb = Math.abs(p - b);
  const pc = Math.abs(p - c);
  if (pa <= pb && pa <= pc) return a;
  return pb <= pc ? b : c;
}

/** ITU-R BT.601 luma, alpha composited on white (a transparent margin reads as paper). */
function luma(r: number, g: number, b: number, alpha = 255): number {
  const y = 0.299 * r + 0.587 * g + 0.114 * b;
  return Math.round((y * alpha + 255 * (255 - alpha)) / 255);
}

export function decodePngGray(bytes: Uint8Array): GrayImage {
  if (bytes.length < 8 || SIGNATURE.some((value, i) => bytes[i] !== value)) {
    throw new PngError("not a PNG file");
  }
  let at = 8;
  let width = 0;
  let height = 0;
  let depth = 0;
  let colourType = -1;
  let interlace = 0;
  let palette: Uint8Array | null = null;
  let transparency: Uint8Array | null = null;
  const data: Uint8Array[] = [];
  while (at + 8 <= bytes.length) {
    const length = u32(bytes, at);
    const type = String.fromCharCode(...bytes.subarray(at + 4, at + 8));
    const body = bytes.subarray(at + 8, at + 8 + length);
    if (body.length !== length) throw new PngError("truncated chunk");
    if (type === "IHDR") {
      width = u32(body, 0);
      height = u32(body, 4);
      depth = body[8]!;
      colourType = body[9]!;
      interlace = body[12]!;
    } else if (type === "PLTE") palette = body;
    else if (type === "tRNS") transparency = body;
    else if (type === "IDAT") data.push(body);
    else if (type === "IEND") break;
    at += 12 + length;
  }
  const channels = CHANNELS[colourType];
  if (!width || !height || channels === undefined) throw new PngError("bad header");
  if (depth !== 8) throw new PngError(`bit depth ${depth} not supported`);
  if (interlace !== 0) throw new PngError("interlaced PNG not supported");
  if (colourType === 3 && !palette) throw new PngError("palette missing");

  const total = data.reduce((sum, chunk) => sum + chunk.length, 0);
  const compressed = new Uint8Array(total);
  let offset = 0;
  for (const chunk of data) {
    compressed.set(chunk, offset);
    offset += chunk.length;
  }
  const stride = width * channels;
  const raw = inflateZlib(compressed, (stride + 1) * height);
  if (raw.length < (stride + 1) * height) throw new PngError("image data too short");

  // Undo the per-row filters (bpp = channels for 8-bit samples).
  const rows = new Uint8Array(stride * height);
  for (let y = 0; y < height; y += 1) {
    const filter = raw[y * (stride + 1)]!;
    const src = y * (stride + 1) + 1;
    const dst = y * stride;
    for (let x = 0; x < stride; x += 1) {
      const value = raw[src + x]!;
      const left = x >= channels ? rows[dst + x - channels]! : 0;
      const up = y > 0 ? rows[dst - stride + x]! : 0;
      const upLeft = y > 0 && x >= channels ? rows[dst - stride + x - channels]! : 0;
      let out: number;
      switch (filter) {
        case 0:
          out = value;
          break;
        case 1:
          out = value + left;
          break;
        case 2:
          out = value + up;
          break;
        case 3:
          out = value + ((left + up) >> 1);
          break;
        case 4:
          out = value + paeth(left, up, upLeft);
          break;
        default:
          throw new PngError(`bad filter ${filter}`);
      }
      rows[dst + x] = out & 0xff;
    }
  }

  const pixels = new Uint8Array(width * height);
  for (let i = 0; i < width * height; i += 1) {
    const p = i * channels;
    switch (colourType) {
      case 0:
        pixels[i] = rows[p]!;
        break;
      case 4:
        pixels[i] = luma(rows[p]!, rows[p]!, rows[p]!, rows[p + 1]!);
        break;
      case 2:
        pixels[i] = luma(rows[p]!, rows[p + 1]!, rows[p + 2]!);
        break;
      case 6:
        pixels[i] = luma(rows[p]!, rows[p + 1]!, rows[p + 2]!, rows[p + 3]!);
        break;
      case 3: {
        const index = rows[p]!;
        const pal = palette!;
        const alpha = transparency && index < transparency.length ? transparency[index]! : 255;
        pixels[i] = luma(
          pal[index * 3] ?? 0,
          pal[index * 3 + 1] ?? 0,
          pal[index * 3 + 2] ?? 0,
          alpha,
        );
        break;
      }
    }
  }
  return { width, height, pixels };
}
