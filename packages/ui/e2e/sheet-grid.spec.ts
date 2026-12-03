import { expect, test, type Page } from "@playwright/test";

/**
 * L-01-T06 acceptance: a 200 × 50 sheet scrolls at ≥ 55 fps — measured the way A-10-T10 measured
 * the DataGrid (data-grid.spec.ts): the grid is scrolled one step per animation frame for 3 s,
 * down and across, and frame durations come from requestAnimationFrame. Only the visible cells
 * are in the DOM (virtualised rows and columns).
 */
const STORY = "/iframe.html?id=data-sheetgrid--two-hundred-by-fifty&viewMode=story";

async function openSheet(page: Page) {
  await page.goto(STORY);
  const grid = page.getByRole("grid", { name: "Lead schedule" });
  await expect(grid).toHaveAttribute("aria-rowcount", "201");
  await expect(grid).toHaveAttribute("aria-colcount", "51");
  return grid;
}

test("200 × 50 scrolls at ≥ 55 fps with a bounded DOM", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openSheet(page);

  const result = await page.evaluate(async () => {
    const scroller = document.querySelector<HTMLElement>("[data-sheet-scroller]")!;
    const frames: number[] = [];
    let maxCells = 0;
    // Down to the bottom and back, then across to the right edge and back (3 s in all).
    const maxTop = scroller.scrollHeight - scroller.clientHeight;
    const maxLeft = scroller.scrollWidth - scroller.clientWidth;
    await new Promise<void>((done) => {
      let last = performance.now();
      const started = last;
      let vertical = 64;
      let horizontal = 48;
      const tick = (now: number) => {
        frames.push(now - last);
        last = now;
        if (now - started < 1500) {
          if (scroller.scrollTop >= maxTop || (vertical < 0 && scroller.scrollTop <= 0)) {
            vertical = -vertical;
          }
          scroller.scrollTop += vertical;
        } else {
          if (scroller.scrollLeft >= maxLeft || (horizontal < 0 && scroller.scrollLeft <= 0)) {
            horizontal = -horizontal;
          }
          scroller.scrollLeft += horizontal;
          scroller.scrollTop -= 16;
        }
        maxCells = Math.max(maxCells, scroller.querySelectorAll("[role=gridcell]").length);
        if (now - started < 3000) requestAnimationFrame(tick);
        else done();
      };
      requestAnimationFrame(tick);
    });
    frames.shift(); // the first delta includes the start-up wait
    const sorted = [...frames].sort((a, b) => a - b);
    const pct = (p: number) => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))]!;
    const total = frames.reduce((a, b) => a + b, 0);
    const budget = 1000 / 55; // the L-01 target: 55 fps
    return {
      frames: frames.length,
      onBudget: frames.filter((f) => f <= budget + 2).length / frames.length,
      fps: (frames.length * 1000) / total,
      median: pct(0.5),
      p95: pct(0.95),
      maxCells,
      maxTop,
      maxLeft,
    };
  });

  console.log(`SheetGrid 200×50 scroll: ${JSON.stringify(result)}`);
  expect(result.maxTop).toBeGreaterThan(3000);
  expect(result.maxLeft).toBeGreaterThan(2000);
  expect(result.maxCells).toBeLessThan(1500); // virtualised: never 10,000 cells in the DOM
  // ≥ 55 fps: the average and the typical (median) frame, and 95 % of the frames within budget.
  expect(result.fps).toBeGreaterThanOrEqual(55);
  expect(result.median).toBeLessThanOrEqual(1000 / 55);
  expect(result.onBudget).toBeGreaterThanOrEqual(0.95);
});

test("keyboard: Ctrl+End reaches the last cell that was not rendered; Ctrl+Home returns", async ({
  page,
}) => {
  const grid = await openSheet(page);
  await grid.focus();
  await page.keyboard.press("Control+End");
  await expect(page.getByTestId("active")).toHaveText("AX200");
  await expect(grid.locator('[data-cell="199:49"]')).toBeVisible();
  await page.keyboard.press("Control+Home");
  await expect(page.getByTestId("active")).toHaveText("A1");
  await page.keyboard.type("Opening balance");
  await page.keyboard.press("Enter");
  await expect(grid.locator('[data-cell="0:0"]')).toHaveText("Opening balance");
});
