// Y-01-T28: Expo Router's `redirectSystemPath` (app/+native-intent.tsx) — every URL the system
// hands the app (scheme, universal link, App Link) goes through here first.
//
// - a record link in any form → remembered, and the app goes to "/": the gate opens it as
//   "/org/<org>/<kind>/<id>" once the session and the organisations are ready (a cold start is
//   still restoring the session; a signed-out or locked phone signs in / unlocks first). The
//   record routes are protected, so they are never the first route of a start;
// - another link of ours → its path; a foreign or broken one → "/" (never a crash).
import { linkPathOf, linkRoute, parseRecordLink } from "./parse";
import { rememberLink } from "./pending";

/**
 * Y-02-T31: a file another app hands to Numo9 ("Open in Numo9" from Files / Mail on iOS — a
 * file:// URL in the app's Inbox; "Open with" on Android — a content:// URI) → the capture import
 * screen, opened like a record link once the shell is ready.
 */
export function sharedFileRoute(url: string): string | null {
  return /^(file|content):\/\//i.test(url.trim())
    ? `/capture-import?uri=${encodeURIComponent(url.trim())}`
    : null;
}

export function redirectLink(path: string): string {
  try {
    const shared = sharedFileRoute(path);
    if (shared) {
      rememberLink(shared);
      return "/";
    }
    const record = parseRecordLink(path);
    if (record) {
      rememberLink(linkRoute(record));
      return "/";
    }
    return linkPathOf(path) ?? "/";
  } catch {
    return "/";
  }
}
