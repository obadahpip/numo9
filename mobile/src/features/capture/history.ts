// Y-02-T30: the duplicate-on-device guard — the perceptual hashes of the receipts captured on this
// phone in the last 90 days, per organisation. Before a new capture is queued, its hash is
// compared with them; a close match warns "You captured this receipt on Dec 2" (the server's E-05
// duplicate check still runs on the bill itself).
//
// Only hashes, organisation ids and times are kept (no image, amount or name) in a plain device
// store; the list is emptied at sign-out.
import { deviceStore, type KeyValueStore } from "@/config/storage";

import { DUPLICATE_DISTANCE, hammingDistance } from "./image/dhash";

export const CAPTURE_HISTORY_STORE = "numo9.capture-history";
const KEY = "records";
export const DUPLICATE_WINDOW_DAYS = 90;
const DAY_MS = 24 * 60 * 60 * 1000;
/** Upper bound of kept records (a heavy user captures far fewer in 90 days). */
const MAX_RECORDS = 2000;

export interface CaptureRecord {
  orgId: string;
  /** dHash, 16 hex characters. */
  hash: string;
  /** Epoch ms. */
  capturedAt: number;
}

export interface DuplicateMatch {
  record: CaptureRecord;
  distance: number;
}

function store(): KeyValueStore {
  return deviceStore(CAPTURE_HISTORY_STORE);
}

function read(): CaptureRecord[] {
  try {
    const value: unknown = JSON.parse(store().getString(KEY) ?? "[]");
    if (!Array.isArray(value)) return [];
    return value.filter(
      (item): item is CaptureRecord =>
        typeof item === "object" &&
        item !== null &&
        typeof (item as CaptureRecord).orgId === "string" &&
        typeof (item as CaptureRecord).hash === "string" &&
        typeof (item as CaptureRecord).capturedAt === "number",
    );
  } catch {
    return [];
  }
}

function inWindow(record: CaptureRecord, now: number): boolean {
  return record.capturedAt > now - DUPLICATE_WINDOW_DAYS * DAY_MS && record.capturedAt <= now;
}

/** The closest capture of the same organisation within 90 days, if close enough to be the same. */
export function findDuplicate(
  orgId: string,
  hash: string,
  now: number = Date.now(),
): DuplicateMatch | null {
  let best: DuplicateMatch | null = null;
  for (const record of read()) {
    if (record.orgId !== orgId || !inWindow(record, now)) continue;
    const distance = hammingDistance(record.hash, hash);
    if (distance > DUPLICATE_DISTANCE) continue;
    if (
      !best ||
      distance < best.distance ||
      (distance === best.distance && record.capturedAt > best.record.capturedAt)
    ) {
      best = { record, distance };
    }
  }
  return best;
}

/** Remember a queued capture (records older than 90 days are dropped on the way). */
export function recordCapture(record: CaptureRecord, now: number = Date.now()): void {
  const kept = read().filter((item) => inWindow(item, now));
  kept.push(record);
  store().set(KEY, JSON.stringify(kept.slice(-MAX_RECORDS)));
}

/** Every record (tests, diagnostics). */
export function captureHistory(): CaptureRecord[] {
  return read();
}

/** Sign-out. */
export function clearCaptureHistory(): void {
  store().set(KEY, "[]");
}
