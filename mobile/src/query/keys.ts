// Y-01-T22: query keys. EVERY key starts with the signed-in user and, for organisation data, the
// organisation — two users, or two organisations of one user, never share a cache entry:
//
//   orgKey(orgId, "invoices", { status: "draft" })  → ["u", "<user>", "o", "<org>", "invoices", …]
//   userKey("organisations")                         → ["u", "<user>", "organisations"]
//
// The user id comes from the CurrentUserGetter the auth layer registers with
// setCurrentUserGetter() (none registered / signed out → "anon").
import type { QueryKey } from "@tanstack/react-query";

import { useActiveOrgId } from "@/state/org";

/** The signed-in user's public id, or null when signed out. */
export type CurrentUserGetter = () => string | null;

export const ANONYMOUS_USER = "anon";

let currentUser: CurrentUserGetter = () => null;

/** Registered by the auth layer once it knows the user. */
export function setCurrentUserGetter(getter: CurrentUserGetter): void {
  currentUser = getter;
}

export function currentUserId(): string {
  return currentUser() ?? ANONYMOUS_USER;
}

/** Key of user-level data (profile, organisation list, notification preferences). */
export function userKey(...parts: readonly unknown[]): QueryKey {
  return ["u", currentUserId(), ...parts];
}

/** Key of organisation data. */
export function orgKey(orgId: string, ...parts: readonly unknown[]): QueryKey {
  if (!orgId) throw new Error("orgKey needs an organisation id");
  return ["u", currentUserId(), "o", orgId, ...parts];
}

/** The organisation id of a key made by orgKey(), else null. */
export function orgIdOfKey(key: QueryKey): string | null {
  return key[0] === "u" && key[2] === "o" && typeof key[3] === "string" ? key[3] : null;
}

/** The user id of a key made by userKey() / orgKey(), else null. */
export function userIdOfKey(key: QueryKey): string | null {
  return key[0] === "u" && typeof key[1] === "string" ? key[1] : null;
}

/** orgKey() for the active organisation; null while none is chosen (disable the query then). */
export function useOrgKey(...parts: readonly unknown[]): QueryKey | null {
  const orgId = useActiveOrgId();
  return orgId ? orgKey(orgId, ...parts) : null;
}
