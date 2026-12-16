// Y-02-T26: reason templates — quick replies under the reason field of the reject sheet. The
// built-in ones come from the catalogue (mobileApprovals.reasons.presets); the reasons this person
// typed are remembered on this phone, per person (the query layer's user key), most recent
// first, at most MAX_SAVED. Plain device store: the reasons are the person's own words, no
// amounts or ids.
import { useCallback, useState } from "react";

import { deviceStore } from "@/config";
import { currentUserId } from "@/query";

export const REASONS_STORE_ID = "numo9.approval-reasons";
export const MAX_SAVED = 5;
export const MAX_REASON_LENGTH = 2000;

function storageKey(user: string = currentUserId()): string {
  return `reasons:${user}`;
}

export function savedReasons(user?: string): string[] {
  const raw = deviceStore(REASONS_STORE_ID).getString(storageKey(user));
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed)
      ? parsed.filter((item): item is string => typeof item === "string").slice(0, MAX_SAVED)
      : [];
  } catch {
    return [];
  }
}

/** Remember a reason typed by the person (deduplicated, case-insensitively; newest first). */
export function rememberReason(reason: string, user?: string): string[] {
  const text = reason.trim().slice(0, MAX_REASON_LENGTH);
  if (!text) return savedReasons(user);
  const next = [
    text,
    ...savedReasons(user).filter((item) => item.toLocaleLowerCase() !== text.toLocaleLowerCase()),
  ].slice(0, MAX_SAVED);
  deviceStore(REASONS_STORE_ID).set(storageKey(user), JSON.stringify(next));
  return next;
}

/** The quick replies: the person's own reasons first, then the presets not already there. */
export function quickReplies(presets: readonly string[], saved: readonly string[]): string[] {
  const seen = new Set(saved.map((item) => item.toLocaleLowerCase()));
  return [...saved, ...presets.filter((item) => !seen.has(item.toLocaleLowerCase()))];
}

export function useSavedReasons() {
  const [saved, setSaved] = useState<string[]>(() => savedReasons());
  const remember = useCallback((reason: string) => setSaved(rememberReason(reason)), []);
  return { saved, remember };
}
