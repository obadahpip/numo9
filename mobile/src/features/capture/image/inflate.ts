// Y-02-T30: a small DEFLATE decoder (RFC 1951) for the PNG thumbnails the perceptual hash reads.
// The app has no zlib binding in JS and no new dependency may be added; the thumbnails are a few
// hundred bytes, so a straightforward table-based decoder is plenty fast.

class Tree {
  readonly counts = new Uint16Array(16);
  readonly symbols = new Uint16Array(288);
}

const LENGTH_BASE = [
  3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131,
  163, 195, 227, 258,
];
const LENGTH_EXTRA = [
  0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0,
];
const DIST_BASE = [
  1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049,
  3073, 4097, 6145, 8193, 12289, 16385, 24577,
];
const DIST_EXTRA = [
  0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13,
];
/** Order of the code-length code lengths in a dynamic block header. */
const CLC_ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];

function buildTree(tree: Tree, lengths: ArrayLike<number>, offset: number, count: number): void {
  tree.counts.fill(0);
  for (let i = 0; i < count; i += 1) tree.counts[lengths[offset + i] ?? 0]! += 1;
  tree.counts[0] = 0;
  const offsets = new Uint16Array(16);
  let sum = 0;
  for (let i = 0; i < 16; i += 1) {
    offsets[i] = sum;
    sum += tree.counts[i]!;
  }
  for (let i = 0; i < count; i += 1) {
    const length = lengths[offset + i] ?? 0;
    if (length) {
      tree.symbols[offsets[length]!] = i;
      offsets[length]! += 1;
    }
  }
}

const FIXED_LITERALS = new Tree();
const FIXED_DISTANCES = new Tree();
(() => {
  const lengths = new Uint8Array(288);
  lengths.fill(8, 0, 144);
  lengths.fill(9, 144, 256);
  lengths.fill(7, 256, 280);
  lengths.fill(8, 280, 288);
  buildTree(FIXED_LITERALS, lengths, 0, 288);
  buildTree(FIXED_DISTANCES, new Uint8Array(30).fill(5), 0, 30);
})();

export class InflateError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "InflateError";
  }
}

class Reader {
  private pos = 0;
  private bitBuffer = 0;
  private bitCount = 0;
  constructor(private readonly data: Uint8Array) {}

  bit(): number {
    if (this.bitCount === 0) {
      if (this.pos >= this.data.length) throw new InflateError("unexpected end of data");
      this.bitBuffer = this.data[this.pos]!;
      this.pos += 1;
      this.bitCount = 8;
    }
    const bit = this.bitBuffer & 1;
    this.bitBuffer >>= 1;
    this.bitCount -= 1;
    return bit;
  }

  bits(count: number, base = 0): number {
    let value = 0;
    for (let i = 0; i < count; i += 1) value |= this.bit() << i;
    return value + base;
  }

  symbol(tree: Tree): number {
    let sum = 0;
    let cur = 0;
    let length = 0;
    do {
      cur = 2 * cur + this.bit();
      length += 1;
      if (length > 15) throw new InflateError("bad Huffman code");
      sum += tree.counts[length]!;
      cur -= tree.counts[length]!;
    } while (cur >= 0);
    return tree.symbols[sum + cur]!;
  }

  /** Stored block: skip to the byte boundary, then read LEN / NLEN and the raw bytes. */
  alignedBytes(): Uint8Array {
    this.bitCount = 0;
    if (this.pos + 4 > this.data.length) throw new InflateError("unexpected end of data");
    const length = this.data[this.pos]! | (this.data[this.pos + 1]! << 8);
    const inverse = this.data[this.pos + 2]! | (this.data[this.pos + 3]! << 8);
    if (length !== (~inverse & 0xffff)) throw new InflateError("bad stored block length");
    this.pos += 4;
    if (this.pos + length > this.data.length) throw new InflateError("unexpected end of data");
    const bytes = this.data.subarray(this.pos, this.pos + length);
    this.pos += length;
    return bytes;
  }
}

class Output {
  private buffer: Uint8Array;
  length = 0;
  constructor(size: number) {
    this.buffer = new Uint8Array(Math.max(size, 64));
  }
  private ensure(extra: number): void {
    if (this.length + extra <= this.buffer.length) return;
    const next = new Uint8Array(Math.max(this.buffer.length * 2, this.length + extra));
    next.set(this.buffer.subarray(0, this.length));
    this.buffer = next;
  }
  push(byte: number): void {
    this.ensure(1);
    this.buffer[this.length] = byte;
    this.length += 1;
  }
  pushAll(bytes: Uint8Array): void {
    this.ensure(bytes.length);
    this.buffer.set(bytes, this.length);
    this.length += bytes.length;
  }
  copy(distance: number, count: number): void {
    if (distance > this.length) throw new InflateError("distance too far back");
    this.ensure(count);
    for (let i = 0; i < count; i += 1) {
      this.buffer[this.length] = this.buffer[this.length - distance]!;
      this.length += 1;
    }
  }
  bytes(): Uint8Array {
    return this.buffer.slice(0, this.length);
  }
}

function inflateBlock(reader: Reader, out: Output, literals: Tree, distances: Tree): void {
  for (;;) {
    const symbol = reader.symbol(literals);
    if (symbol === 256) return;
    if (symbol < 256) {
      out.push(symbol);
      continue;
    }
    const index = symbol - 257;
    if (index >= 29) throw new InflateError("bad length symbol");
    const length = reader.bits(LENGTH_EXTRA[index]!, LENGTH_BASE[index]!);
    const distSymbol = reader.symbol(distances);
    if (distSymbol >= 30) throw new InflateError("bad distance symbol");
    const distance = reader.bits(DIST_EXTRA[distSymbol]!, DIST_BASE[distSymbol]!);
    out.copy(distance, length);
  }
}

function dynamicTrees(reader: Reader): [Tree, Tree] {
  const literalCount = reader.bits(5, 257);
  const distanceCount = reader.bits(5, 1);
  const codeLengthCount = reader.bits(4, 4);
  const lengths = new Uint8Array(288 + 32);
  for (let i = 0; i < codeLengthCount; i += 1) lengths[CLC_ORDER[i]!] = reader.bits(3);
  const codeTree = new Tree();
  buildTree(codeTree, lengths, 0, 19);
  lengths.fill(0, 0, 19);
  const total = literalCount + distanceCount;
  let n = 0;
  while (n < total) {
    const symbol = reader.symbol(codeTree);
    if (symbol < 16) {
      lengths[n] = symbol;
      n += 1;
      continue;
    }
    let repeat: number;
    let value = 0;
    if (symbol === 16) {
      if (n === 0) throw new InflateError("repeat with no previous length");
      value = lengths[n - 1]!;
      repeat = reader.bits(2, 3);
    } else if (symbol === 17) {
      repeat = reader.bits(3, 3);
    } else {
      repeat = reader.bits(7, 11);
    }
    if (n + repeat > total) throw new InflateError("too many code lengths");
    lengths.fill(value, n, n + repeat);
    n += repeat;
  }
  const literalTree = new Tree();
  const distanceTree = new Tree();
  buildTree(literalTree, lengths, 0, literalCount);
  buildTree(distanceTree, lengths, literalCount, distanceCount);
  return [literalTree, distanceTree];
}

/** Decode a raw DEFLATE stream. */
export function inflateRaw(data: Uint8Array, sizeHint = data.length * 4): Uint8Array {
  const reader = new Reader(data);
  const out = new Output(sizeHint);
  let final = 0;
  do {
    final = reader.bit();
    const type = reader.bits(2);
    if (type === 0) out.pushAll(reader.alignedBytes());
    else if (type === 1) inflateBlock(reader, out, FIXED_LITERALS, FIXED_DISTANCES);
    else if (type === 2) {
      const [literals, distances] = dynamicTrees(reader);
      inflateBlock(reader, out, literals, distances);
    } else throw new InflateError("bad block type");
  } while (!final);
  return out.bytes();
}

/** Decode a zlib stream (RFC 1950: 2-byte header, DEFLATE data, Adler-32 not checked). */
export function inflateZlib(data: Uint8Array, sizeHint?: number): Uint8Array {
  if (data.length < 2) throw new InflateError("zlib header missing");
  const cmf = data[0]!;
  const flg = data[1]!;
  if ((cmf & 0x0f) !== 8 || ((cmf << 8) | flg) % 31 !== 0) {
    throw new InflateError("not a zlib DEFLATE stream");
  }
  if (flg & 0x20) throw new InflateError("preset dictionary not supported");
  return inflateRaw(data.subarray(2), sizeHint);
}
