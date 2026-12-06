import { readFileSync } from "node:fs";
import { join } from "node:path";

import { build, loadTokens, WEB_CSS, WEB_TOKENS_FILE } from "./build-tokens.mjs";
import { evaluatePairs } from "./contrast.mjs";
import { flatten, renderWebCss, themeVar } from "./tokens-lib.mjs";

/** Q-01-T02 — website tokens: aliases of the core palette, contrast audit, generated web.css. */
const core = loadTokens();
const web = loadTokens(WEB_TOKENS_FILE);
const all = [...core, ...web];
const pairs = JSON.parse(
  readFileSync(join(__dirname, "..", "tokens", "web-contrast-pairs.json"), "utf8"),
) as { minRatio: number; pairs: { foreground: string; background: string; minRatio?: number }[] };

describe("website tokens", () => {
  it("every website colour is an alias of a core token (one palette for app and site)", () => {
    const colours = web.filter((t) => t.type === "color");
    expect(colours.length).toBeGreaterThanOrEqual(15);
    for (const token of colours) expect(String(token.value)).toMatch(/^\{color\.[^}]+\}$/);
  });

  it("every website contrast pair reaches 4.5:1 and its raised minimum", () => {
    const results = evaluatePairs(all, pairs);
    expect(results.filter((r) => !r.pass)).toEqual([]);
    expect(results.every((r) => r.ratio >= 4.5)).toBe(true);
  });

  it("black-on-yellow and yellow-on-black pairs require 7:1 (brand rule)", () => {
    const yellowish = (path: string) => /\.(sun|sunHover|accentOnInk|focusOnInk)$/.test(path);
    const brandPairs = pairs.pairs.filter(
      (p) => yellowish(p.foreground) || yellowish(p.background),
    );
    expect(brandPairs.length).toBeGreaterThanOrEqual(5);
    for (const pair of brandPairs) expect(pair.minRatio).toBe(7);
  });

  it("never pairs yellow text with a light surface", () => {
    const light = /\.(paper|mist|sunSoft)$/;
    for (const pair of pairs.pairs) {
      if (light.test(pair.background)) {
        expect(pair.foreground).not.toMatch(/\.(sun|accentOnInk|sunHover)$/);
      }
    }
  });

  it("generated web.css is up to date with web-tokens.json", () => {
    expect(build({ check: true }).stale).toEqual([]);
    expect(readFileSync(WEB_CSS, "utf8")).toBe(renderWebCss(all, web));
  });

  it("maps website tokens to Tailwind namespaces", () => {
    expect(themeVar(["web", "color", "accentOnInk"])).toBe("--color-web-accent-on-ink");
    expect(themeVar(["web", "font", "size", "display-xl"])).toBe("--text-web-display-xl");
    expect(themeVar(["web", "font", "lineHeight", "lead"])).toBe("--text-web-lead--line-height");
    expect(themeVar(["web", "radius", "card"])).toBe("--radius-web-card");
    expect(themeVar(["web", "size", "container"])).toBe("--spacing-web-container");
    expect(themeVar(["web", "space", "sectionLg"])).toBeNull();
  });

  it("renderWebCss refuses a broken alias", () => {
    const broken = flatten({ web: { color: { $type: "color", x: { $value: "{color.nope}" } } } });
    expect(() => renderWebCss([...core, ...broken], broken)).toThrow(/unknown token alias/);
  });
});

describe("per-pair minimum", () => {
  it("a pair's minRatio raises the document minimum", () => {
    const tokens = flatten({
      color: { $type: "color", grey: { $value: "#595959" }, paper: { $value: "#FFFFFF" } },
    });
    const [plain, raised] = evaluatePairs(tokens, {
      minRatio: 4.5,
      pairs: [
        { foreground: "color.grey", background: "color.paper", use: "" },
        { foreground: "color.grey", background: "color.paper", use: "", minRatio: 7.5 },
      ],
    });
    expect(plain?.pass).toBe(true); // 7.0:1
    expect(raised?.pass).toBe(false);
    expect(raised?.min).toBe(7.5);
  });
});
