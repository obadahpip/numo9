// Run: node --experimental-strip-types --test mobile/src/i18n/contract.test.ts (pnpm test).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { apiLocale, i18nextResources, resolveMobileLocale } from "./contract.ts";

const device = (...tags: string[]) =>
  tags.map((tag) => ({ languageTag: tag, languageCode: tag.split("-")[0]! }));

test("profile first, then the device's languages in order, then en-CA", () => {
  assert.equal(resolveMobileLocale(device("en-CA"), "fr-ca"), "fr-CA");
  assert.equal(resolveMobileLocale(device("de-DE", "fr-FR", "en-US")), "fr-CA");
  assert.equal(resolveMobileLocale(device("en-GB", "fr-CA")), "en-CA");
  assert.equal(resolveMobileLocale(device("de-DE", "es-MX")), "en-CA");
  assert.equal(resolveMobileLocale([], "de-de"), "en-CA");
  assert.equal(apiLocale("fr-CA"), "fr-ca");
});

test("the exported catalogues have the same keys in both locales and load as resources", () => {
  const load = (locale: string) =>
    JSON.parse(
      readFileSync(
        fileURLToPath(new URL(`../../locales/${locale}.json`, import.meta.url).href),
        "utf8",
      ),
    );
  const en = load("en-CA");
  const fr = load("fr-CA");
  const keys = (tree: Record<string, unknown>, prefix = ""): string[] =>
    Object.entries(tree).flatMap(([k, v]) =>
      typeof v === "string"
        ? [`${prefix}${k}`]
        : keys(v as Record<string, unknown>, `${prefix}${k}.`),
    );
  assert.deepEqual(keys(fr), keys(en));
  assert.ok(keys(en).length > 100);
  const resources = i18nextResources({ "en-CA": en, "fr-CA": fr });
  assert.equal(resources["fr-CA"].translation.common, fr.common);
});
