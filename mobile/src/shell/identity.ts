// Y-01-T20 (wiring): who is signed in, for the query keys (`["u", <user>, …]`, @/query) and
// telemetry.
//
// The backend's profile (`GET /api/v1/me`) carries no user id, and the speed cache must be read
// before any request answers (ADR-0024: instant start). The session restores the person's email
// from the keychain at start-up, so the cache namespace is derived from it: a stable, one-way
// 64-bit FNV-1a digest of the normalised address (`e<16 hex>`). Two people signing in on one phone
// never share a cache entry; the address itself never appears in a key (the cache on disk is
// encrypted anyway).

let signedIn: string | null = null;

/** FNV-1a over UTF-16 code units, 64 bits as two 32-bit halves (no BigInt on old Hermes). */
function fnv1a64(text: string): string {
  let h1 = 0x84222325;
  let h2 = 0xcbf29ce4;
  for (let i = 0; i < text.length; i += 1) {
    h1 = (h1 ^ text.charCodeAt(i)) >>> 0;
    // multiply the 64-bit value by the FNV prime 0x100000001b3 (= 2^40 + 0x1b3)
    const lo = h1 * 0x1b3;
    const hi = h2 * 0x1b3 + h1 * 256 + Math.floor(lo / 0x100000000);
    h1 = lo >>> 0;
    h2 = hi >>> 0;
  }
  return h2.toString(16).padStart(8, "0") + h1.toString(16).padStart(8, "0");
}

/** The cache / telemetry id of a person, from their sign-in email. */
export function userKeyForEmail(email: string): string {
  return `e${fnv1a64(email.trim().toLowerCase())}`;
}

/** Set by the shell when the session knows the person (null at sign-out). */
export function setSignedInEmail(email: string | null): void {
  signedIn = email ? userKeyForEmail(email) : null;
}

/** The CurrentUserGetter registered with setCurrentUserGetter() (@/query). */
export function signedInUserKey(): string | null {
  return signedIn;
}
