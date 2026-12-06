import { expect, test } from "@playwright/test";

/** Q-01-T21 — each page's Open Graph image (1200 × 630 PNG, page language) and the favicon set. */
function pngSize(buffer: Buffer): { width: number; height: number } {
  expect(buffer.subarray(1, 4).toString("ascii")).toBe("PNG");
  return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) };
}

for (const path of ["/en", "/fr", "/en/pricing", "/en/accountants", "/en/demo"]) {
  test(`og:image of ${path} is a 1200 × 630 PNG`, async ({ page, request }) => {
    await page.goto(path);
    const og = page.locator('meta[property="og:image"]');
    await expect(og).toHaveCount(1);
    const url = new URL((await og.getAttribute("content"))!);
    await expect(page.locator('meta[property="og:image:width"]')).toHaveAttribute(
      "content",
      "1200",
    );
    const image = await request.get(url.pathname + url.search);
    expect(image.status()).toBe(200);
    expect(image.headers()["content-type"]).toContain("image/png");
    expect(pngSize(await image.body())).toEqual({ width: 1200, height: 630 });
  });
}

test("favicon set: SVG icon and Apple touch icon", async ({ page, request }) => {
  await page.goto("/en");
  const icon = await page.locator('link[rel="icon"][type="image/svg+xml"]').getAttribute("href");
  expect(icon).toBeTruthy();
  const svg = await request.get(icon!);
  expect(svg.headers()["content-type"]).toContain("image/svg+xml");
  const apple = await page.locator('link[rel="apple-touch-icon"]').getAttribute("href");
  const png = await request.get(apple!);
  expect(pngSize(await png.body())).toEqual({ width: 180, height: 180 });
});
