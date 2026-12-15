/**
 * `security.txt` (RFC 9116, S-03-T12), served at `/.well-known/security.txt` on every host (the
 * website and the app share the frontend). Fields:
 *
 * - `Contact` — `NUMO9_SECURITY_CONTACT` (a `mailto:` or `https:` URI; default
 *   `mailto:security@numo9.ca`): the mailbox of the vulnerability disclosure policy
 *   (docs/security/security-policy.md);
 * - `Expires` — one year after the start of the current month (RFC 9116 asks for less than a year
 *   ahead; computed, so the file never goes stale while the site runs);
 * - `Policy` — the website's Security page (`/en/legal/security`), which carries the policy;
 * - `Canonical` — this file's own address on the website (`NUMO9_SITE_URL`);
 * - `Preferred-Languages` — `en, fr`.
 *
 * No `Encryption` field: no public PGP key is published yet (see the policy).
 */
import { absoluteUrl, siteUrl } from "@/web/seo/site";

export const DEFAULT_SECURITY_CONTACT = "mailto:security@numo9.ca";

/** A contact the file may name: `mailto:` with an address, or an `https:` URL. */
export function securityContact(raw = process.env.NUMO9_SECURITY_CONTACT): string {
  const value = raw?.trim() ?? "";
  if (/^mailto:[^\s@]+@[^\s@]+\.[^\s@]+$/i.test(value)) return value;
  if (/^https:\/\/[^\s]+$/i.test(value)) return value;
  return DEFAULT_SECURITY_CONTACT;
}

/** Less than a year ahead (RFC 9116 §2.5.5): the first of this month, plus one year, minus 1 s. */
export function securityTxtExpires(now: Date): string {
  const end = new Date(Date.UTC(now.getUTCFullYear() + 1, now.getUTCMonth(), 1) - 1000);
  return end.toISOString().replace(/\.\d{3}Z$/, ".000Z");
}

export function securityTxt(
  now: Date = new Date(),
  { contact = securityContact(), origin = siteUrl() }: { contact?: string; origin?: string } = {},
): string {
  return [
    `Contact: ${contact}`,
    `Expires: ${securityTxtExpires(now)}`,
    `Policy: ${absoluteUrl("/en/legal/security", origin)}`,
    `Canonical: ${absoluteUrl("/.well-known/security.txt", origin)}`,
    "Preferred-Languages: en, fr",
    "",
  ].join("\n");
}
