import enCA from "../../messages/en-CA.json";
import frCA from "../../messages/fr-CA.json";

/**
 * M-05-T11 — every hrdocs.* message (and the HR documents route name) exists in en-CA and fr-CA
 * and is translated: French copy, not English placeholders.
 */
type Tree = { [key: string]: string | Tree };

function flat(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const id = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? { ...all, [id]: value } : { ...all, ...flat(value, id) };
  }, {});
}

const SAME_IN_BOTH = new Set([
  "hrdocs.editor.version",
  // Policy library (M-05-T09): the same words in French.
  "hrdocs.policies.colActions",
  "hrdocs.policies.colVersion",
  "hrdocs.policies.fieldDescription",
  "hrdocs.policies.versions",
]);

test("hrdocs messages exist in both catalogues and are translated", () => {
  const en = flat(enCA as Tree);
  const fr = flat(frCA as Tree);
  const keys = Object.keys(en).filter(
    (k) => k.startsWith("hrdocs.") || k === "routes.hrDocuments" || k === "routes.policies",
  );
  expect(keys.length).toBeGreaterThan(20);
  for (const key of keys) {
    expect(fr[key], key).toBeTruthy();
    if (!SAME_IN_BOTH.has(key)) expect(fr[key], key).not.toBe(en[key]);
  }
});
