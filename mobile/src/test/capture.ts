// Y-02-T30…T34: capture test helpers. PNG fixtures: encode luma values as a real PNG (Node zlib).
import { deflateSync } from "node:zlib";

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    table[n] = c >>> 0;
  }
  return table;
})();

function crc32(bytes: Buffer): number {
  let c = 0xffffffff;
  for (const byte of bytes) c = CRC_TABLE[(c ^ byte) & 0xff]! ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function chunk(type: string, body: Buffer): Buffer {
  const head = Buffer.alloc(8);
  head.writeUInt32BE(body.length, 0);
  head.write(type, 4, "ascii");
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([Buffer.from(type, "ascii"), body])), 0);
  return Buffer.concat([head, body, crc]);
}

export interface PngOptions {
  /** 0 gray, 2 RGB, 6 RGBA. */
  colourType?: 0 | 2 | 6;
  /** Row filter used for every row (0–4). */
  filter?: 0 | 1 | 2 | 3 | 4;
  level?: number;
}

function paeth(a: number, b: number, c: number): number {
  const p = a + b - c;
  const pa = Math.abs(p - a);
  const pb = Math.abs(p - b);
  const pc = Math.abs(p - c);
  if (pa <= pb && pa <= pc) return a;
  return pb <= pc ? b : c;
}

/** `gray` row-major luma values; expanded to the colour type. */
export function pngBytes(width: number, height: number, gray: number[], options: PngOptions = {}) {
  const { colourType = 0, filter = 0, level = 6 } = options;
  const channels = colourType === 0 ? 1 : colourType === 2 ? 3 : 4;
  const stride = width * channels;
  const rows = Buffer.alloc(stride * height);
  for (let i = 0; i < width * height; i += 1) {
    const v = gray[i] ?? 0;
    for (let c = 0; c < channels; c += 1) rows[i * channels + c] = c === 3 ? 255 : v;
  }
  const raw = Buffer.alloc((stride + 1) * height);
  for (let y = 0; y < height; y += 1) {
    raw[y * (stride + 1)] = filter;
    for (let x = 0; x < stride; x += 1) {
      const value = rows[y * stride + x]!;
      const left = x >= channels ? rows[y * stride + x - channels]! : 0;
      const up = y > 0 ? rows[(y - 1) * stride + x]! : 0;
      const upLeft = y > 0 && x >= channels ? rows[(y - 1) * stride + x - channels]! : 0;
      const predicted = [0, left, up, (left + up) >> 1, paeth(left, up, upLeft)][filter]!;
      raw[y * (stride + 1) + 1 + x] = (value - predicted) & 0xff;
    }
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header[8] = 8;
  header[9] = colourType;
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(raw, { level })),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

export function pngBase64(width: number, height: number, gray: number[], options?: PngOptions) {
  return pngBytes(width, height, gray, options).toString("base64");
}

/** A 9×8 "receipt" pattern from a seed (different seeds → very different hashes). */
export function receiptPattern(seed: number): number[] {
  let state = seed * 2654435761;
  return Array.from({ length: 72 }, () => {
    state = (state * 1103515245 + 12345) & 0x7fffffff;
    return state % 256;
  });
}
