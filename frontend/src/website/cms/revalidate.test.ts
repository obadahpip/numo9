import { createHmac } from "node:crypto";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { POST } from "@/app/api/cms/revalidate/route";

import { signBody, verifySignature } from "./signature";

/**
 * Q-03-T09: the website side of the on-publish webhook — real HMAC-SHA256 over the exact body,
 * the same scheme as the backend (the expected value is computed independently here).
 */
const revalidateTag = vi.hoisted(() => vi.fn());
vi.mock("next/cache", () => ({ revalidateTag }));

const SECRET = "test-cms-revalidate-secret";
const BODY = JSON.stringify({
  tags: ["cms:page:en-ca:pricing", "cms:pages:en-ca"],
  event: "page.published",
  sent_at: "2026-12-07T15:05:00+00:00",
});

function signed(body: string, header: string): Request {
  return new Request("https://www.numo9.test/api/cms/revalidate", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Numo9-Signature": header },
    body,
  });
}

beforeEach(() => vi.stubEnv("NUMO9_CMS_REVALIDATE_SECRET", SECRET));
afterEach(() => {
  vi.unstubAllEnvs();
  revalidateTag.mockClear();
});

describe("signature", () => {
  it("matches an independently computed HMAC and the backend's format", () => {
    const t = 1_700_000_000;
    const hex = createHmac("sha256", SECRET).update(`${t}.${BODY}`).digest("hex");
    expect(signBody(BODY, SECRET, t)).toBe(`t=${t},v1=${hex}`);
    expect(verifySignature(BODY, `t=${t},v1=${hex}`, SECRET, t + 10)).toBe(true);
  });

  it("refuses a changed body, another secret, an old or future time, garbage", () => {
    const t = 1_700_000_000;
    const header = signBody(BODY, SECRET, t);
    expect(verifySignature(BODY + " ", header, SECRET, t)).toBe(false);
    expect(verifySignature(BODY, header, "other", t)).toBe(false);
    expect(verifySignature(BODY, header, SECRET, t + 301)).toBe(false);
    expect(verifySignature(BODY, header, SECRET, t - 301)).toBe(false);
    expect(verifySignature(BODY, "t=abc,v1=zz", SECRET, t)).toBe(false);
    expect(verifySignature(BODY, null, SECRET, t)).toBe(false);
    expect(verifySignature(BODY, header, "", t)).toBe(false);
  });
});

describe("POST /api/cms/revalidate", () => {
  const now = () => Math.floor(Date.now() / 1000);

  it("revalidates every tag of a signed webhook", async () => {
    const response = await POST(signed(BODY, signBody(BODY, SECRET, now())));
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({
      revalidated: ["cms:page:en-ca:pricing", "cms:pages:en-ca"],
    });
    expect(revalidateTag.mock.calls).toEqual([["cms:page:en-ca:pricing"], ["cms:pages:en-ca"]]);
  });

  it("a bad signature changes nothing", async () => {
    const response = await POST(signed(BODY, signBody(BODY, "guess", now())));
    expect(response.status).toBe(401);
    vi.stubEnv("NUMO9_CMS_REVALIDATE_SECRET", "");
    expect((await POST(signed(BODY, signBody(BODY, "", now())))).status).toBe(401);
    expect(revalidateTag).not.toHaveBeenCalled();
  });

  it("refuses tags outside the CMS and malformed bodies", async () => {
    for (const body of [
      JSON.stringify({ tags: ["billing:secret"] }),
      JSON.stringify({ tags: [] }),
      JSON.stringify({ tags: "cms" }),
      "not json",
    ]) {
      const response = await POST(signed(body, signBody(body, SECRET, now())));
      expect(response.status).toBe(400);
    }
    expect(revalidateTag).not.toHaveBeenCalled();
  });
});
