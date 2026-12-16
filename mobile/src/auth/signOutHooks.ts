// Y-01-T18: what else must go when the person signs out (or the session ends) — the query cache,
// the org store and the send queue register a purge here, without the auth layer importing them:
//
//   const unregister = registerSignOutHook(async () => { await queue.purge(); });
//
// Hooks run after the secure storage is cleared, all of them, even when one throws.

export type SignOutReason =
  /** The person tapped "Sign out". */
  | "user"
  /** The refresh token was refused (revoked from the web, rotated elsewhere, expired). */
  | "session_ended"
  /** Biometric set changed or too many failed unlocks: a full sign-in is needed. */
  | "security";

export type SignOutHook = (reason: SignOutReason) => void | Promise<void>;

const hooks = new Set<SignOutHook>();

/** Run `hook` at every sign-out; returns the function that unregisters it. */
export function registerSignOutHook(hook: SignOutHook): () => void {
  hooks.add(hook);
  return () => {
    hooks.delete(hook);
  };
}

/** Run every hook; returns the errors of the ones that failed (reported, never rethrown). */
export async function runSignOutHooks(reason: SignOutReason): Promise<unknown[]> {
  const results = await Promise.allSettled([...hooks].map(async (hook) => hook(reason)));
  return results.flatMap((r) => (r.status === "rejected" ? [r.reason as unknown] : []));
}
