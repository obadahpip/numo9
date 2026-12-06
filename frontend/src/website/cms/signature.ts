import { createHmac, timingSafeEqual } from "node:crypto";

/**
 * Signature of the CMS revalidation webhook (Q-03-T09), the same scheme as the backend
 * (`numo9.website_cms.revalidation.sign`): `Numo9-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256
 * of "<t>.<raw body>">` with the shared secret `NUMO9_CMS_REVALIDATE_SECRET`.
 */
export const SIGNATURE_HEADER = "numo9-signature";
export const TOLERANCE_SECONDS = 300;

export function signBody(body: string, secret: string, timestamp: number): string {
  const digest = createHmac("sha256", secret).update(`${timestamp}.${body}`).digest("hex");
  return `t=${timestamp},v1=${digest}`;
}

/** Whether `header` is a valid signature of `body` made within the tolerance window. */
export function verifySignature(
  body: string,
  header: string | null,
  secret: string,
  nowSeconds: number = Math.floor(Date.now() / 1000),
): boolean {
  if (!header || !secret) return false;
  const parts = new Map(
    header.split(",").map((part) => {
      const at = part.indexOf("=");
      return [part.slice(0, at).trim(), part.slice(at + 1).trim()] as const;
    }),
  );
  const timestamp = Number(parts.get("t"));
  const given = parts.get("v1") ?? "";
  if (!Number.isInteger(timestamp) || Math.abs(nowSeconds - timestamp) > TOLERANCE_SECONDS) {
    return false;
  }
  const expected = signBody(body, secret, timestamp).split("v1=")[1]!;
  if (!/^[0-9a-f]{64}$/.test(given)) return false;
  return timingSafeEqual(Buffer.from(given, "hex"), Buffer.from(expected, "hex"));
}

/** Tags the webhook may name: `cms` and `cms:<kind>:…` (lower-case slugs only). */
export const TAG_PATTERN = /^cms(?::[a-z0-9-]+){0,3}$/;
export const MAX_TAGS = 50;
