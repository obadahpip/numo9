// Runs scripts/check-i18n.mjs as CI does (node child process) on fixture catalogues.
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const script = join(__dirname, "..", "check-i18n.mjs");

function run(en: object, fr: object) {
  const dir = mkdtempSync(join(tmpdir(), "check-i18n-"));
  writeFileSync(join(dir, "en-CA.json"), JSON.stringify(en));
  writeFileSync(join(dir, "fr-CA.json"), JSON.stringify(fr));
  const result = spawnSync(process.execPath, [script, "--dir", dir], { encoding: "utf8" });
  return { code: result.status, out: `${result.stdout}${result.stderr}` };
}

test("the committed mobile catalogues pass", () => {
  const result = spawnSync(process.execPath, [script, "--quiet"], { encoding: "utf8" });
  expect(result.stderr).not.toMatch(/error:/);
  expect(result.status).toBe(0);
});

test("a key missing in fr-CA (or en-CA) fails", () => {
  const { code, out } = run(
    { ns: { a: "Save", b: "Cancel" } },
    { ns: { a: "Enregistrer", c: "Extra" } },
  );
  expect(code).toBe(1);
  expect(out).toContain("missing in fr-CA: ns.b");
  expect(out).toContain("missing in en-CA: ns.c");
});

test("invalid ICU, empty messages and different arguments fail", () => {
  const { code, out } = run(
    { ns: { a: "{n, plural, one {# day} other {# days}}", b: "Hi {name}", c: "x" } },
    { ns: { a: "{n, plural, one {# jour", b: "Bonjour {nom}", c: "" } },
  );
  expect(code).toBe(1);
  expect(out).toContain("invalid ICU message in fr-CA: ns.a");
  expect(out).toContain("different ICU arguments in ns.b");
  expect(out).toContain("empty message in fr-CA: ns.c");
});

test("a fr-CA string more than 30 % longer only warns", () => {
  const { code, out } = run(
    { ns: { ok: "Save draft", long: "Retry" } },
    { ns: { ok: "Enregistrer", long: "Réessayer maintenant" } },
  );
  expect(code).toBe(0);
  expect(out).toContain("warning: fr-CA 300 % longer than en-CA: ns.long");
  expect(out).not.toContain("ns.ok");
  expect(out).toContain("1 length warning(s)");
});
