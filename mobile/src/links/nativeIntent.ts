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

export function redirectLink(path: string): string {
  try {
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
