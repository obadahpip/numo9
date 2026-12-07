import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

import { findLayoutProblems } from "./clipping";

/**
 * X-01-T18 — every @numo9/ui story in the pseudo-locale en-XA (the Storybook `pseudo` global:
 * every text node accented and +30 % long, .storybook/pseudo.ts) and in French (stories with a
 * `locale` arg render with `locale: "fr-CA"`): no text cut off, no horizontal scroll, and a
 * baseline screenshot per story and locale.
 *
 * Baselines: e2e/__screenshots__/i18n-visual.spec.ts/<locale>-<story-id>.png.
 */
interface IndexEntry {
  id: string;
  type: "story" | "docs";
  title: string;
  name: string;
  tags?: string[];
}

const index = JSON.parse(
  readFileSync(fileURLToPath(new URL("../storybook-static/index.json", import.meta.url)), "utf8"),
) as { entries: Record<string, IndexEntry> };

const STORIES = Object.values(index.entries).filter(
  (entry) => entry.type === "story" && !entry.tags?.includes("no-visual"),
);
const FIXED_NOW = new Date("2026-10-26T14:00:00-04:00");
const VARIANTS = [
  { locale: "en-XA", query: "&globals=pseudo:en-XA" },
  { locale: "fr-CA", query: "&globals=locale:fr-CA" },
] as const;

test.describe("@i18n-visual components", () => {
  test.use({ viewport: { width: 1024, height: 768 } });

  for (const variant of VARIANTS) {
    for (const story of STORIES) {
      test(`${variant.locale} ${story.title} › ${story.name}`, async ({ page }) => {
        await page.clock.setFixedTime(FIXED_NOW);
        await page.goto(`/iframe.html?id=${story.id}&viewMode=story${variant.query}`);
        await expect(page.locator("#storybook-root > *").first()).toBeAttached();
        await page.evaluate(() => document.fonts.ready);
        const problems = await page.locator("#storybook-root").evaluate(findLayoutProblems);
        expect(problems).toEqual([]);
        await expect(page).toHaveScreenshot(`${variant.locale}-${story.id}.png`);
      });
    }
  }
});
