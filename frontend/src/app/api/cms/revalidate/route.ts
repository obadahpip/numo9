import { revalidateTag } from "next/cache";
import { NextResponse } from "next/server";

import { MAX_TAGS, SIGNATURE_HEADER, TAG_PATTERN, verifySignature } from "@/website/cms/signature";

export const runtime = "nodejs";

const MAX_BYTES = 16 * 1024;

/**
 * `POST /api/cms/revalidate` (Q-03-T09): the CMS's on-publish webhook. A valid HMAC signature
 * (shared secret `NUMO9_CMS_REVALIDATE_SECRET`, 5-minute window) and a list of `cms…` tags →
 * `revalidateTag` for each, so the next visitor gets the published content (ISR's own 60 s
 * revalidation is the fallback). Anything else changes nothing: 401 for a bad signature, 400 for
 * a bad body.
 */
export async function POST(request: Request): Promise<Response> {
  const body = await request.text();
  if (body.length > MAX_BYTES) return NextResponse.json({ error: "too_large" }, { status: 413 });
  const secret = process.env.NUMO9_CMS_REVALIDATE_SECRET ?? "";
  if (!verifySignature(body, request.headers.get(SIGNATURE_HEADER), secret)) {
    return NextResponse.json({ error: "bad_signature" }, { status: 401 });
  }
  let tags: unknown;
  try {
    tags = (JSON.parse(body) as { tags?: unknown }).tags;
  } catch {
    return NextResponse.json({ error: "bad_body" }, { status: 400 });
  }
  if (
    !Array.isArray(tags) ||
    tags.length === 0 ||
    tags.length > MAX_TAGS ||
    !tags.every((tag) => typeof tag === "string" && TAG_PATTERN.test(tag))
  ) {
    return NextResponse.json({ error: "bad_tags" }, { status: 400 });
  }
  for (const tag of tags as string[]) revalidateTag(tag);
  return NextResponse.json({ revalidated: tags }, { headers: { "Cache-Control": "no-store" } });
}
