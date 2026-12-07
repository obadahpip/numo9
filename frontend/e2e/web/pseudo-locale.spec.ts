import { expect, test } from "@playwright/test";

/**
 * Q-01-T24 — every website page with the pseudo-locale en-XA (accented, +30 % text, A-10-T13):
 * no clipped text and no horizontal overflow at phone and desktop width. The pseudo-locale is
 * chosen with the locale cookie and replaces English on /en pages (src/web/locale.ts).
 */
const PAGES = [
  "/en",
  "/en/pricing",
  "/en/accountants",
  "/en/demo",
  "/en/start/trial",
  "/en/start/accountant",
  "/en/nowhere",
];

for (const width of [360, 1280] as const) {
  test.describe(`${width} px`, () => {
    test.use({ viewport: { width, height: 900 } });

    for (const path of PAGES) {
      test(`en-XA ${path}: no clipped text`, async ({ page, context, baseURL }) => {
        await context.addCookies([{ name: "numo9_locale", value: "en-XA", url: baseURL! }]);
        await page.goto(path);
        await expect(page.locator("html")).toHaveAttribute("lang", "en-XA");
        const h1 = await page.getByRole("heading", { level: 1 }).textContent();
        expect(h1).toMatch(/[ÀÁÂÃÄÅÈÉÊËÌÍÎÏÒÓÔÕÖÙÚÛÜàáâãäåèéêëìíîïòóôõöùúûüçÇñÑ]/); // pseudo text is on
        const problems = await page.evaluate(() => {
          const out: string[] = [];
          if (document.documentElement.scrollWidth > window.innerWidth + 1)
            out.push(
              `page overflows: ${document.documentElement.scrollWidth} > ${window.innerWidth}`,
            );
          const selector = "h1, h2, h3, p, a, button, label, legend, li, th, td, summary";
          for (const el of Array.from(document.querySelectorAll<HTMLElement>(selector))) {
            const style = getComputedStyle(el);
            if (
              style.display === "none" ||
              style.visibility === "hidden" ||
              el.closest("[hidden], .sr-only")
            )
              continue;
            if (el.offsetParent === null && style.position !== "fixed") continue;
            // inside a horizontal scroll box (the matrix on phones) nothing is clipped
            let box = el.parentElement;
            let scrolls = false;
            while (box && box !== document.body) {
              if (["auto", "scroll"].includes(getComputedStyle(box).overflowX)) scrolls = true;
              box = box.parentElement;
            }
            if (scrolls) continue;
            const clipsX =
              el.scrollWidth > el.clientWidth + 1 && ["hidden", "clip"].includes(style.overflowX);
            const clipsY =
              el.scrollHeight > el.clientHeight + 1 && ["hidden", "clip"].includes(style.overflowY);
            const outside = el.getBoundingClientRect().right > window.innerWidth + 1;
            if (clipsX || clipsY || outside)
              out.push(
                `${el.tagName.toLowerCase()} "${(el.textContent ?? "").trim().slice(0, 40)}"`,
              );
          }
          return out;
        });
        expect(problems).toEqual([]);
      });
    }
  });
}
