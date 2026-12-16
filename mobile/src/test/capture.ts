// Y-02-T30…T34: capture test helpers. PNG fixtures: encode luma values as a real PNG (Node zlib).
import { createHash } from "node:crypto";
import { deflateSync } from "node:zlib";

import {
  setCaptureServices,
  type CaptureServices,
  type ImageAction,
  type ImageOps,
  type PickedFile,
} from "@/features/capture";

import { apiUrl, http, HttpResponse } from "./msw";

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

// ---- capture services (src/features/capture/services.ts) in memory -------------------------

export interface CameraMockState {
  permission: { granted: boolean; canAskAgain: boolean; status: string; expires: string } | null;
  requestPermission: jest.Mock;
  takePicture: jest.Mock;
  lastProps: Record<string, unknown> | null;
  scannerAvailable: boolean;
  scan: jest.Mock;
}

/** The expo-camera mock of src/test/setup/50-capture.ts. */
export function cameraMock(): CameraMockState {
  return jest.requireMock<{ __camera: CameraMockState }>("expo-camera").__camera;
}

export interface FakeCaptureOptions {
  /** Thumbnail pattern seed per source URI (same seed → same perceptual hash). */
  seeds?: Record<string, number>;
  picked?: PickedFile[] | null;
  photos?: PickedFile[] | null;
  now?: () => number;
  /** What the system knows of a shared file (content:// URIs). */
  describe?: Record<string, { name: string | null; mimeType: string | null }>;
}

/**
 * In-memory capture services: files are byte arrays, renders follow a JPEG size model, the part
 * upload is a real `fetch` PUT (MSW sees it), SHA-256 is Node's.
 */
export function fakeCaptureServices(options: FakeCaptureOptions = {}) {
  const files = new Map<string, Uint8Array>();
  const seeds = new Map<string, number>(Object.entries(options.seeds ?? {}));
  const removed: string[] = [];
  const opened: string[] = [];
  const puts: { uri: string; offset: number; length: number; url: string }[] = [];
  let n = 0;
  const bytesOf = (size: number, fill = 7) => new Uint8Array(size).fill(fill);
  const image: ImageOps = {
    async render(uri, actions: readonly ImageAction[], render) {
      n += 1;
      let [width, height] = [3000, 4000];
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
      const seed = seeds.get(uri) ?? 1;
      const out = `file:///cache/render-${n}.${render.format === "png" ? "png" : "jpg"}`;
      seeds.set(out, seed);
      if (render.format === "png") {
        files.set(out, bytesOf(300));
        return { uri: out, width, height, base64: pngBase64(9, 8, receiptPattern(seed)) };
      }
      files.set(out, bytesOf(Math.round(width * height * (0.05 + 0.35 * render.quality)), seed));
      return { uri: out, width, height };
    },
    async sizeOf(uri) {
      return files.get(uri)?.length ?? 0;
    },
    remove(uri) {
      removed.push(uri);
      files.delete(uri);
    },
  };
  const services: CaptureServices = {
    image,
    files: {
      async keep(uri, name) {
        const bytes = files.get(uri) ?? bytesOf(1000);
        const kept = `file:///documents/captures/${files.size}-${name}`;
        files.set(kept, bytes);
        return { uri: kept, size: bytes.length };
      },
      exists: (uri) => files.has(uri),
      describe: (uri) => {
        opened.push(uri);
        return options.describe?.[uri] ?? { name: null, mimeType: null };
      },
      async size(uri) {
        return files.get(uri)?.length ?? 0;
      },
      async sha256(uri) {
        return createHash("sha256")
          .update(files.get(uri) ?? new Uint8Array())
          .digest("hex");
      },
      async readBase64(uri) {
        return Buffer.from(files.get(uri) ?? new Uint8Array()).toString("base64");
      },
      remove(uri) {
        removed.push(uri);
        files.delete(uri);
      },
      purge() {
        for (const key of [...files.keys()]) if (key.includes("/captures/")) files.delete(key);
      },
      async putPart(uri, part, onProgress) {
        const bytes = files.get(uri);
        if (!bytes) throw new Error("file gone");
        puts.push({ uri, offset: part.offset, length: part.length, url: part.url });
        const body = bytes.slice(part.offset, part.offset + part.length);
        onProgress(Math.floor(part.length / 2));
        const response = await fetch(part.url, { method: "PUT", body });
        if (!response.ok) {
          const { PartUploadError } =
            jest.requireActual<typeof import("@/features/capture")>("@/features/capture");
          throw new PartUploadError(response.status);
        }
        onProgress(part.length);
      },
    },
    pagesToPdf: jest.fn(async (pages: readonly { uri: string }[]) => {
      const out = `file:///cache/print-${pages.length}.pdf`;
      files.set(out, bytesOf(pages.length * 1000, 9));
      return out;
    }),
    pickDocuments: async () => options.picked ?? null,
    pickImages: async () => options.photos ?? null,
    scanner: { available: false, scan: async () => null },
    openSettings: jest.fn(),
    now: options.now ?? (() => Date.UTC(2026, 11, 16, 15, 42)),
  };
  setCaptureServices(services);
  return { services, files, removed, puts, seeds, opened };
}

/** Undo fakeCaptureServices (afterEach). */
export function resetCaptureServices(): void {
  setCaptureServices(null);
}

// ---- the resumable upload-session API (Y-02-T32) as a stateful MSW server ---------------------

export const BUCKET = "https://bucket.numo9.test";

export interface FakeUploadSession {
  id: string;
  org: string;
  key: string;
  filename: string;
  size: number;
  sha256: string;
  partSize: number;
  parts: Map<number, number>; // number → bytes received
  completed: boolean;
  documentId: string;
}

export interface UploadServerOptions {
  partSize?: number;
  /** Answer the PUT of these part numbers with an error, once each (e.g. { 2: 0 } = network). */
  failPartOnce?: Record<number, number>;
  /** The org a session's header must name. */
  duplicateDocument?: boolean;
}

/** MSW handlers + state of the upload-session endpoints and the bucket's presigned PUTs. */
export function uploadServer(options: UploadServerOptions = {}) {
  const partSize = options.partSize ?? 5 * 1024 * 1024;
  const sessions = new Map<string, FakeUploadSession>();
  const created: string[] = [];
  const putCalls: { session: string; part: number; bytes: number }[] = [];
  const completeCalls: string[] = [];
  const failOnce = new Map<number, number>(
    Object.entries(options.failPartOnce ?? {}).map(([k, v]) => [Number(k), v]),
  );
  const describe = (s: FakeUploadSession) => {
    const count = Math.max(1, Math.ceil(s.size / s.partSize));
    const parts = Array.from({ length: count }, (_, i) => {
      const number = i + 1;
      const size = number < count ? s.partSize : s.size - s.partSize * (count - 1);
      const done = s.completed || s.parts.get(number) === size;
      return { number, size, done, url: done ? null : `${BUCKET}/${s.id}/${number}` };
    });
    return {
      id: s.id,
      status: s.completed ? "completed" : "open",
      filename: s.filename,
      content_type: "",
      size: s.size,
      sha256: s.sha256,
      idempotency_key: s.key,
      part_size: s.partSize,
      part_count: count,
      parts,
      parts_done: parts.filter((p) => p.done).length,
      urls_expire_at: null,
      expires_at: "2026-12-17T15:00:00Z",
      max_size: 25 * 1024 * 1024,
      error_code: null,
      document: s.completed
        ? {
            id: s.documentId,
            name: s.filename,
            status: "scanning",
            duplicate: options.duplicateDocument ?? false,
          }
        : null,
    };
  };
  const handlers = [
    http.post(apiUrl("/api/v1/documents/upload-sessions"), async ({ request }) => {
      const org = request.headers.get("X-Numo9-Org") ?? "";
      const body = (await request.json()) as {
        filename: string;
        size: number;
        sha256: string;
        idempotency_key: string;
      };
      const existing = [...sessions.values()].find((s) => s.key === body.idempotency_key);
      if (existing) return HttpResponse.json(describe(existing), { status: 200 });
      if (body.size > 25 * 1024 * 1024) {
        return HttpResponse.json(
          { code: "files.too_large", detail: "Files can be up to 25 MB." },
          { status: 413 },
        );
      }
      const id = `5e55e55e-0000-4000-8000-${String(sessions.size + 1).padStart(12, "0")}`;
      const session: FakeUploadSession = {
        id,
        org,
        key: body.idempotency_key,
        filename: body.filename,
        size: body.size,
        sha256: body.sha256,
        partSize,
        parts: new Map(),
        completed: false,
        documentId: `d0c00000-0000-4000-8000-${String(sessions.size + 1).padStart(12, "0")}`,
      };
      sessions.set(id, session);
      created.push(id);
      return HttpResponse.json(describe(session), { status: 201 });
    }),
    http.get(apiUrl("/api/v1/documents/upload-sessions/:id"), ({ params }) => {
      const session = sessions.get(String(params.id));
      if (!session) return HttpResponse.json({ detail: "Not found." }, { status: 404 });
      return HttpResponse.json(describe(session));
    }),
    http.post(apiUrl("/api/v1/documents/upload-sessions/:id/complete"), ({ params }) => {
      const session = sessions.get(String(params.id));
      if (!session) return HttpResponse.json({ detail: "Not found." }, { status: 404 });
      completeCalls.push(session.id);
      const missing = describe(session).parts.filter((p) => !p.done);
      if (missing.length > 0 && !session.completed) {
        return HttpResponse.json(
          {
            code: "files.upload_session.incomplete",
            detail: "Some parts haven't arrived yet.",
            missing_parts: missing.map((p) => p.number),
          },
          { status: 409 },
        );
      }
      session.completed = true;
      return HttpResponse.json(describe(session));
    }),
    http.put(`${BUCKET}/:session/:part`, async ({ params, request }) => {
      const part = Number(params.part);
      const failure = failOnce.get(part);
      if (failure !== undefined) {
        failOnce.delete(part);
        if (failure === 0) return HttpResponse.error();
        return new HttpResponse(null, { status: failure });
      }
      const bytes = (await request.arrayBuffer()).byteLength;
      const session = sessions.get(String(params.session));
      if (!session) return new HttpResponse(null, { status: 404 });
      putCalls.push({ session: session.id, part, bytes });
      session.parts.set(part, bytes);
      return new HttpResponse(null, { status: 200, headers: { ETag: `"etag-${part}"` } });
    }),
  ];
  return { handlers, sessions, created, putCalls, completeCalls };
}
