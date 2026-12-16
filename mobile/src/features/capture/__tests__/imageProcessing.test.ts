// Y-02-T30: image processing — compression loop (12 MP photo → ≤ 2 MB JPEG), the perceptual hash
// (inflate + PNG decode + dHash on real PNG bytes) and the 90-day duplicate window per
// organisation. The native renders are faked with a size model of JPEG output.
import { deflateRawSync, deflateSync } from "node:zlib";

import { pngBase64, pngBytes, receiptPattern } from "@/test/capture";

import {
  DUPLICATE_WINDOW_DAYS,
  captureHistory,
  clearCaptureHistory,
  findDuplicate,
  recordCapture,
} from "../history";
import { base64ToBytes } from "../image/base64";
import { DUPLICATE_DISTANCE, dHash, hammingDistance } from "../image/dhash";
import { inflateRaw, inflateZlib } from "../image/inflate";
import { decodePngGray } from "../image/png";
import {
  MAX_UPLOAD_BYTES,
  compressToLimit,
  editActions,
  processImage,
  type ImageAction,
  type ImageOps,
  type RenderOptions,
} from "../image/processImage";

const DAY = 24 * 60 * 60 * 1000;
/** Pixel sizes of the fake source files (default 12 MP). */
const SOURCE_SIZES: Record<string, [number, number]> = {
  "file:///small.jpg": [1200, 900],
  "file:///c.jpg": [2000, 1500],
};
const ORG_A = "0b8f1c3e-1111-4111-8111-000000000001";
const ORG_B = "0b8f1c3e-2222-4222-8222-000000000002";

/**
 * A fake expo-image-manipulator: JPEG bytes ≈ pixels × (0.05 + 0.35 × quality) — a 12 MP
 * receipt photo at quality 0.82 is ~4 MB, as on a phone. PNG thumbnails come from `thumbnail`.
 */
function fakeOps(thumbnail: (uri: string) => number[] = () => receiptPattern(1)) {
  const files = new Map<string, number>();
  const removed: string[] = [];
  const renders: { uri: string; actions: readonly ImageAction[]; options: RenderOptions }[] = [];
  let n = 0;
  const ops: ImageOps = {
    async render(uri, actions, options) {
      renders.push({ uri, actions, options });
      n += 1;
      let [width, height] = SOURCE_SIZES[uri] ?? [4000, 3000];
      for (const action of actions) {
        if ("crop" in action) ({ width, height } = action.crop);
        if ("rotate" in action && action.rotate % 180 !== 0) [width, height] = [height, width];
        if ("resize" in action) {
          const { width: w, height: h } = action.resize;
          if (w && h) [width, height] = [w, h];
          else if (w) [width, height] = [w, Math.round((height * w) / width)];
          else if (h) [width, height] = [Math.round((width * h) / height), h];
        }
      }
      const out = `file:///cache/render-${n}.${options.format === "png" ? "png" : "jpg"}`;
      if (options.format === "png") {
        files.set(out, 300);
        return { uri: out, width, height, base64: pngBase64(9, 8, thumbnail(uri)) };
      }
      files.set(out, Math.round(width * height * (0.05 + 0.35 * options.quality)));
      return { uri: out, width, height };
    },
    async sizeOf(uri) {
      return files.get(uri) ?? 0;
    },
    remove(uri) {
      removed.push(uri);
      files.delete(uri);
    },
  };
  return { ops, renders, removed, files };
}

describe("inflate", () => {
  const text = Buffer.from(
    "Numo9 receipt — Tim Hortons, $4.25 GST/HST 0.55 ".repeat(40) + "fin. ".repeat(3),
  );

  test.each([
    ["stored blocks (level 0)", 0],
    ["fixed Huffman (level 1, short input)", 1],
    ["dynamic Huffman (level 9)", 9],
  ])("decodes %s like zlib", (_name, level) => {
    expect(Buffer.from(inflateZlib(deflateSync(text, { level })))).toEqual(text);
    expect(Buffer.from(inflateRaw(deflateRawSync(text, { level })))).toEqual(text);
  });

  test("tiny input uses a fixed block", () => {
    const small = Buffer.from("ab");
    expect(Buffer.from(inflateZlib(deflateSync(small)))).toEqual(small);
  });

  test("rejects what isn't zlib", () => {
    expect(() => inflateZlib(new Uint8Array([1, 2, 3]))).toThrow("not a zlib");
    expect(() => inflateZlib(deflateSync(text).subarray(0, 20))).toThrow();
  });
});

describe("PNG decode", () => {
  const gray = receiptPattern(7);

  test.each([0, 1, 2, 3, 4] as const)("gray, row filter %i", (filter) => {
    const image = decodePngGray(pngBytes(9, 8, gray, { filter }));
    expect(image.width).toBe(9);
    expect(image.height).toBe(8);
    expect(Array.from(image.pixels)).toEqual(gray);
  });

  test.each([2, 6] as const)("colour type %i (RGB / RGBA) gives the same luma", (colourType) => {
    const image = decodePngGray(pngBytes(9, 8, gray, { colourType, filter: 4 }));
    expect(Array.from(image.pixels)).toEqual(gray);
  });

  test("not a PNG", () => {
    expect(() => decodePngGray(new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8, 9]))).toThrow("not a PNG");
  });

  test("Base64 with a data: prefix", () => {
    const b64 = pngBase64(9, 8, gray);
    expect(Array.from(base64ToBytes(`data:image/png;base64,${b64}`))).toEqual(
      Array.from(Buffer.from(b64, "base64")),
    );
  });
});

describe("dHash", () => {
  test("64 bits: brighter-than-right-neighbour per row", () => {
    // Each row falls from left to right → every bit 1.
    const falling = Array.from({ length: 72 }, (_, i) => 255 - (i % 9) * 20);
    expect(dHash({ width: 9, height: 8, pixels: Uint8Array.from(falling) })).toBe(
      "ffffffffffffffff",
    );
    const rising = falling.map((v) => 255 - v);
    expect(dHash({ width: 9, height: 8, pixels: Uint8Array.from(rising) })).toBe(
      "0000000000000000",
    );
  });

  test("the same receipt with other light and noise stays within the duplicate distance", () => {
    const base = receiptPattern(3);
    const brighter = base.map((v, i) => Math.min(255, Math.round(v * 0.8 + 30 + (i % 3))));
    const a = dHash(decodePngGray(pngBytes(9, 8, base)));
    const b = dHash(decodePngGray(pngBytes(9, 8, brighter, { colourType: 6 })));
    expect(hammingDistance(a, b)).toBeLessThanOrEqual(DUPLICATE_DISTANCE);
  });

  test("different receipts are far apart", () => {
    const a = dHash(decodePngGray(pngBytes(9, 8, receiptPattern(3))));
    const b = dHash(decodePngGray(pngBytes(9, 8, receiptPattern(11))));
    expect(hammingDistance(a, b)).toBeGreaterThan(DUPLICATE_DISTANCE);
  });

  test("hashes that can't be compared are infinitely far", () => {
    expect(hammingDistance("ff", "ffff")).toBe(Number.POSITIVE_INFINITY);
    expect(hammingDistance("zz", "ff")).toBe(Number.POSITIVE_INFINITY);
    expect(hammingDistance("f0", "0f")).toBe(8);
  });
});

describe("compress to ≤ 2 MB", () => {
  test("a 12 MP photo (4000 × 3000) ends ≤ 2 MB, intermediates deleted", async () => {
    const { ops, renders, removed, files } = fakeOps();
    const result = await compressToLimit(
      { uri: "file:///photo.jpg", width: 4000, height: 3000 },
      ops,
    );
    expect(result.withinLimit).toBe(true);
    expect(result.size).toBeLessThanOrEqual(MAX_UPLOAD_BYTES);
    // First the size cap (3200 px), then quality steps; only the result is left on disk.
    expect(renders[0]!.actions).toEqual([{ resize: { width: 3200 } }]);
    expect(result.attempts).toBe(renders.length);
    expect(result.attempts).toBeGreaterThan(1);
    expect(removed).toHaveLength(result.attempts - 1);
    expect([...files.keys()]).toEqual([result.uri]);
    expect(result.quality).toBeLessThan(0.82);
  });

  test("a small photo that already fits is rendered once at the best quality", async () => {
    const { ops } = fakeOps();
    const result = await compressToLimit(
      { uri: "file:///small.jpg", width: 1200, height: 900 },
      ops,
      {
        actions: [],
        width: 1200,
        height: 900,
      },
    );
    expect(result.attempts).toBe(1);
    expect(result.quality).toBe(0.82);
  });

  test("when quality alone isn't enough the image gets smaller, never below the floor", async () => {
    const { ops, renders } = fakeOps();
    const result = await compressToLimit(
      { uri: "file:///huge.jpg", width: 4000, height: 3000 },
      ops,
      undefined,
      { maxBytes: 400_000 },
    );
    expect(result.withinLimit).toBe(true);
    expect(result.size).toBeLessThanOrEqual(400_000);
    const edges = renders.map((r) => {
      const resize = r.actions.find((a): a is { resize: { width: number } } => "resize" in a);
      return resize?.resize.width ?? 4000;
    });
    expect(Math.min(...edges)).toBeGreaterThanOrEqual(1000);
  });

  test("an impossible limit returns the smallest try, marked over the limit", async () => {
    const { ops } = fakeOps();
    const result = await compressToLimit(
      { uri: "file:///x.jpg", width: 4000, height: 3000 },
      ops,
      undefined,
      { maxBytes: 1000 },
    );
    expect(result.withinLimit).toBe(false);
    expect(result.quality).toBe(0.46);
  });

  test("crop then rotate: actions in that order, sizes follow", () => {
    expect(
      editActions(
        { width: 4000, height: 3000 },
        { crop: { originX: 500, originY: -20, width: 2000, height: 5000 }, rotate: 90 },
      ),
    ).toEqual({
      actions: [{ crop: { originX: 500, originY: 0, width: 2000, height: 3000 } }, { rotate: 90 }],
      width: 3000,
      height: 2000,
    });
    expect(editActions({ width: 10, height: 20 }, {})).toEqual({
      actions: [],
      width: 10,
      height: 20,
    });
  });
});

describe("processImage", () => {
  test("adjusts, compresses and hashes the compressed result", async () => {
    const { ops, renders } = fakeOps(() => receiptPattern(5));
    const page = await processImage(
      { uri: "file:///camera.jpg", width: 4000, height: 3000 },
      { crop: { originX: 400, originY: 100, width: 3200, height: 2800 }, rotate: 90 },
      ops,
    );
    expect(page.size).toBeLessThanOrEqual(MAX_UPLOAD_BYTES);
    expect(page.hash).toBe(dHash(decodePngGray(pngBytes(9, 8, receiptPattern(5)))));
    expect(renders[0]!.actions.slice(0, 2)).toEqual([
      { crop: { originX: 400, originY: 100, width: 3200, height: 2800 } },
      { rotate: 90 },
    ]);
    const thumb = renders.at(-1)!;
    expect(thumb.uri).toBe(page.uri);
    expect(thumb.options).toEqual({ format: "png", quality: 1, base64: true });
    expect(thumb.actions).toEqual([{ resize: { width: 9, height: 8 } }]);
  });

  test("a hash failure never blocks the capture", async () => {
    const { ops } = fakeOps();
    const broken: ImageOps = {
      ...ops,
      async render(uri, actions, options) {
        const out = await ops.render(uri, actions, options);
        return options.format === "png" ? { ...out, base64: "bm90IGEgcG5n" } : out;
      },
    };
    const page = await processImage(
      { uri: "file:///c.jpg", width: 2000, height: 1500 },
      {},
      broken,
    );
    expect(page.hash).toBeNull();
    expect(page.withinLimit).toBe(true);
  });
});

describe("duplicate-on-device window (90 days, per organisation)", () => {
  const now = Date.UTC(2026, 11, 16, 15, 0);
  const hash = "0f0f0f0f0f0f0f0f";
  const near = "0f0f0f0f0f0f0f0e"; // 1 bit away
  const far = "f0f0f0f0f0f0f0f0";

  beforeEach(() => clearCaptureHistory());

  test("the same receipt twice warns", () => {
    expect(findDuplicate(ORG_A, hash, now)).toBeNull();
    recordCapture({ orgId: ORG_A, hash, capturedAt: now - 2 * DAY }, now - 2 * DAY);
    const match = findDuplicate(ORG_A, near, now);
    expect(match?.distance).toBe(1);
    expect(match?.record.capturedAt).toBe(now - 2 * DAY);
  });

  test("a different receipt doesn't", () => {
    recordCapture({ orgId: ORG_A, hash, capturedAt: now - DAY }, now - DAY);
    expect(findDuplicate(ORG_A, far, now)).toBeNull();
  });

  test("another organisation's captures never match", () => {
    recordCapture({ orgId: ORG_B, hash, capturedAt: now - DAY }, now - DAY);
    expect(findDuplicate(ORG_A, hash, now)).toBeNull();
  });

  test("89 days ago matches, 91 days ago doesn't — and old records are dropped", () => {
    recordCapture({ orgId: ORG_A, hash, capturedAt: now - 91 * DAY }, now - 91 * DAY);
    expect(findDuplicate(ORG_A, hash, now)).toBeNull();
    recordCapture({ orgId: ORG_A, hash: near, capturedAt: now - 89 * DAY }, now - 89 * DAY);
    expect(findDuplicate(ORG_A, hash, now)?.record.capturedAt).toBe(now - 89 * DAY);
    recordCapture({ orgId: ORG_A, hash: far, capturedAt: now }, now);
    expect(captureHistory().map((r) => r.capturedAt)).toEqual([now - 89 * DAY, now]);
    expect(DUPLICATE_WINDOW_DAYS).toBe(90);
  });

  test("the closest, then the most recent, match is reported", () => {
    recordCapture({ orgId: ORG_A, hash: near, capturedAt: now - 3 * DAY }, now);
    recordCapture({ orgId: ORG_A, hash, capturedAt: now - 5 * DAY }, now);
    recordCapture({ orgId: ORG_A, hash, capturedAt: now - 4 * DAY }, now);
    expect(findDuplicate(ORG_A, hash, now)).toEqual({
      record: { orgId: ORG_A, hash, capturedAt: now - 4 * DAY },
      distance: 0,
    });
  });
});
