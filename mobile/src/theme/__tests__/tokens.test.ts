// Y-01-T04: the generated tokens match tokens.json, dark mode keeps contrast, --check catches drift.
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { colors, elevation, fontSize, radius, size, space, typeScale } from "../tokens";

const mobile = join(__dirname, "..", "..", "..");
const script = join(mobile, "scripts", "gen-tokens.mjs");
const tokensJson = join(mobile, "..", "packages", "ui", "tokens", "tokens.json");
const pairsJson = join(mobile, "..", "packages", "ui", "tokens", "contrast-pairs.json");

function run(...args: string[]) {
  const result = spawnSync(process.execPath, [script, ...args], { encoding: "utf8", cwd: mobile });
  return { code: result.status, out: `${result.stdout}${result.stderr}` };
}

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r = 0, g = 0, b = 0] = channels.map((c) =>
    c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string): number {
  const [hi = 0, lo = 0] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

test("generated values resolve the A-10 aliases to literals and dimensions to numbers", () => {
  expect(colors.light.text.default).toBe("#111111");
  expect(colors.light.surface.accent).toBe("#ffd100");
  expect(colors.dark.surface.default).toBe("#111111");
  expect(colors.dark.text.default).toBe("#f5f6f8");
  expect(fontSize.base).toBe(16);
  expect(typeScale["2xl"]).toEqual({ fontSize: 24, lineHeight: 32 });
  expect(space["4"]).toBe(16);
  expect(space["0-5"]).toBe(2);
  expect(radius.full).toBe(9999);
  expect(size.touchTarget).toBe(44);
  expect(elevation["1"].boxShadow).toMatch(/^0px 1px 2px 0px #1118270f/);
});

test("light and dark have the same semantic tokens", () => {
  const keys = (tree: object) =>
    Object.entries(tree).flatMap(([group, values]) =>
      Object.keys(values as object).map((key) => `${group}.${key}`),
    );
  expect(keys(colors.dark)).toEqual(keys(colors.light));
});

test("every contrast pair of A-10 also holds in dark mode", () => {
  const { pairs, minRatio } = JSON.parse(readFileSync(pairsJson, "utf8")) as {
    minRatio: number;
    pairs: { foreground: string; background: string; minRatio?: number }[];
  };
  const pick = (path: string) => {
    const [, group, key] = path.split(".") as [string, string, string];
    return (colors.dark as unknown as Record<string, Record<string, string>>)[group]![key]!;
  };
  // A focus ring is drawn 2 px outside the control, on the page surface — a yellow ring can't
  // contrast with the yellow button itself in dark mode, so only that pair is exempt.
  const exempt = new Set(["semantic.border.focus|semantic.surface.accent"]);
  const failing = pairs
    .filter((p) => !exempt.has(`${p.foreground}|${p.background}`))
    .map((p) => ({ ...p, ratio: contrast(pick(p.foreground), pick(p.background)) }))
    .filter((p) => p.ratio < Math.max(minRatio, p.minRatio ?? 0));
  expect(failing).toEqual([]);
  expect(pairs.length).toBeGreaterThan(30);
});

test("--check passes on the committed file", () => {
  const { code, out } = run("--check");
  expect(out).toContain("tokens.ts: current");
  expect(code).toBe(0);
});

test("changing a web token makes --check fail and regenerating updates the mobile token", () => {
  const dir = mkdtempSync(join(tmpdir(), "gen-tokens-"));
  const tokens = JSON.parse(readFileSync(tokensJson, "utf8"));
  tokens.color.neutral["950"].$value = "#101010";
  const changed = join(dir, "tokens.json");
  writeFileSync(changed, JSON.stringify(tokens));
  const out = join(dir, "tokens.ts");
  writeFileSync(out, readFileSync(join(mobile, "src", "theme", "tokens.ts"), "utf8"));

  const stale = run("--check", "--tokens", changed, "--out", out);
  expect(stale.code).toBe(1);
  expect(stale.out).toMatch(/stale/);

  expect(run("--tokens", changed, "--out", out).code).toBe(0);
  const text = readFileSync(out, "utf8");
  expect(text).toContain('default: "#101010"'); // light text.default and dark surface.default
  expect(run("--check", "--tokens", changed, "--out", out).code).toBe(0);
});

test("a dark override outside `semantic` or of an unknown token fails", () => {
  const dir = mkdtempSync(join(tmpdir(), "gen-tokens-"));
  const bad = join(dir, "dark.json");
  writeFileSync(bad, JSON.stringify({ semantic: { text: { nope: { $value: "#000000" } } } }));
  const result = run("--check", "--dark", bad, "--out", join(dir, "x.ts"));
  expect(result.code).toBe(1);
  expect(result.out).toContain("semantic.text.nope is not a token");
  writeFileSync(bad, JSON.stringify({ space: {} }));
  expect(run("--check", "--dark", bad, "--out", join(dir, "x.ts")).out).toContain(
    'may only override "semantic"',
  );
});

test("a broken alias fails", () => {
  const dir = mkdtempSync(join(tmpdir(), "gen-tokens-"));
  const bad = join(dir, "dark.json");
  writeFileSync(
    bad,
    JSON.stringify({ semantic: { text: { default: { $value: "{color.nope.1}" } } } }),
  );
  const result = run("--check", "--dark", bad, "--out", join(dir, "x.ts"));
  expect(result.code).toBe(1);
});
